
from envgene.crypto.cred_store import current_cred_store
from envgene.core.enums import CredentialMode
from envgene.instance.store import current_env_instance_store
from envgene.yaml.io import dump_as_yaml_format, openYaml, yaml
from envgene.files.ops import extractNameFromFile, getDirName
from envgene.instance.environment import find_cloud_name_from_passport, find_cloud_passport_definition
from envgene.creds.macros import get_cred_id_from_cred_macros
from envgene.common.logging import logger
from envgene.core.models.registry import merge_dict_key_with_comment, store_value_to_yaml
from envgene.yaml.schema import validate_yaml_by_scheme_or_fail
from envgene.creds.external import extract_external_cred

# const
CLOUD_SUBSTITUTIONS = {
    "apiUrl": "CLOUD_API_HOST",
    "apiPort": "CLOUD_API_PORT",
    "privateUrl": "CLOUD_PRIVATE_HOST",
    "publicUrl": "CLOUD_PUBLIC_HOST",
    "dashboardUrl": "CLOUD_DASHBOARD_URL",
    "defaultCredentialsId": "CLOUD_DEPLOY_TOKEN",
    "protocol": "CLOUD_PROTOCOL",

    "productionMode":"PRODUCTION_MODE"
}

def process_and_update_key(targetKey, targetYaml, sourceKey, sourceYaml, comment) :
    merge_dict_key_with_comment(targetKey, targetYaml, sourceKey, sourceYaml, comment)
    del sourceYaml[sourceKey]

def mergeDeployParametersFromPassport(cloudPassportYaml, cloudYaml, comment, credential_mode) :
    for domain in cloudPassportYaml:
        if domain == "version": continue
        for paramKey, paramValue in cloudPassportYaml[domain].items():
            if credential_mode == CredentialMode.EXTERNAL and paramKey == "SECRET_FLOW" and paramKey in cloudYaml["deployParameters"]:
                continue
            store_value_to_yaml(cloudYaml["deployParameters"], paramKey, paramValue, comment)

def process_cloud_definition(cloudPassportYaml, env_dir, comment, credential_mode) :
    cloud_schema = "cloud.schema.json"
    # cloud
    cloudYamlPath = f"{env_dir}/cloud.yml"
    cloudYaml = current_env_instance_store().get(cloudYamlPath)
    for cloudKey, passportKey in CLOUD_SUBSTITUTIONS.items() :
        process_and_update_key(cloudKey, cloudYaml, passportKey, cloudPassportYaml["cloud"], comment)
        if (passportKey == "CLOUD_DASHBOARD_URL"):
          # CLOUD_DASHBOARD_URL variable should be both in cloud section and in deploy parameters
          store_value_to_yaml(cloudYaml["deployParameters"], "CLOUD_DASHBOARD_URL", cloudYaml[cloudKey], comment)
    # maas
    if "maas" in cloudPassportYaml :
        maasPassportYaml = cloudPassportYaml["maas"]
        # if maas is presented in cloud passport - than maas is enabled
        store_value_to_yaml(cloudYaml["maasConfig"], "enable", True, comment)
        store_value_to_yaml(cloudYaml["maasConfig"], "credentialsId", extract_cred_id(maasPassportYaml["MAAS_CREDENTIALS_USERNAME"], credential_mode), comment)
        process_and_update_key("maasUrl", cloudYaml["maasConfig"], "MAAS_SERVICE_ADDRESS", maasPassportYaml, comment)
        process_and_update_key("maasInternalAddress", cloudYaml["maasConfig"], "MAAS_INTERNAL_ADDRESS", maasPassportYaml, comment)
        del cloudPassportYaml["maas"]
    else:
        store_value_to_yaml(cloudYaml["maasConfig"], "enable", False)
    if "vault" in cloudPassportYaml :
        vaultPassportYaml = cloudPassportYaml["vault"]
        vaultUrl = vaultPassportYaml["VAULT_ADDR"]
        if vaultUrl :
            store_value_to_yaml(cloudYaml["vaultConfig"], "credentialsId", extract_cred_id(vaultPassportYaml["VAULT_AUTH_ROLE_ID"], credential_mode), comment)
            store_value_to_yaml(cloudYaml["vaultConfig"], "enable", True, comment)
            store_value_to_yaml(cloudYaml["vaultConfig"], "url", vaultUrl, comment)
        else :
            store_value_to_yaml(cloudYaml["vaultConfig"], "credentialsId", "", comment)
            store_value_to_yaml(cloudYaml["vaultConfig"], "enable", False, comment)
            store_value_to_yaml(cloudYaml["vaultConfig"], "url", "", comment)
        del cloudPassportYaml["vault"]
    else:
        store_value_to_yaml(cloudYaml["vaultConfig"], "enable", False)
    if "dbaas" in cloudPassportYaml :
        dbaasPassportYaml = cloudPassportYaml["dbaas"]
        if "dbaasConfigs" not in cloudYaml or len(cloudYaml["dbaasConfigs"]) != 1 :
            dbaasConfigs = yaml.load("[]")
            dbaasConfigs.append(yaml.load("enable: false"))
            cloudYaml["dbaasConfigs"] = dbaasConfigs
        dbaasConfigYaml = cloudYaml["dbaasConfigs"][0]
        store_value_to_yaml(dbaasConfigYaml, "credentialsId", extract_cred_id(dbaasPassportYaml["DBAAS_CLUSTER_DBA_CREDENTIALS_USERNAME"], credential_mode), comment)
        store_value_to_yaml(dbaasConfigYaml, "enable", True, comment)
        process_and_update_key("apiUrl", dbaasConfigYaml, "API_DBAAS_ADDRESS", dbaasPassportYaml, comment)
        process_and_update_key("aggregatorUrl", dbaasConfigYaml, "DBAAS_AGGREGATOR_ADDRESS", dbaasPassportYaml, comment)
        del cloudPassportYaml["dbaas"]
    else:
        for cfg in cloudYaml["dbaasConfigs"]:
            store_value_to_yaml(cfg, "enable", False)
    if "consul" in cloudPassportYaml :
          consulPassportYaml = cloudPassportYaml["consul"]
          consulConfigYaml = cloudYaml["consulConfig"]
          store_value_to_yaml(consulConfigYaml, "tokenSecret", extract_cred_id(consulPassportYaml["CONSUL_ADMIN_TOKEN"], credential_mode), comment)
          process_and_update_key("enabled", consulConfigYaml, "CONSUL_ENABLED", consulPassportYaml, comment)
          process_and_update_key("publicUrl", consulConfigYaml, "CONSUL_PUBLIC_URL", consulPassportYaml, comment)
          process_and_update_key("internalUrl", consulConfigYaml, "CONSUL_URL", consulPassportYaml, comment)
          # CONSUL_ENABLED variable should be both in consul section and in deploy parameters
          store_value_to_yaml(cloudYaml["deployParameters"], "CONSUL_ENABLED", consulConfigYaml['enabled'], comment)
          del cloudPassportYaml["consul"]
    else:
        store_value_to_yaml(cloudYaml["consulConfig"], "enabled", False)
        
    # adding rest of cloud passport parameters to cloud deploy parameters
    logger.debug(f"Rest of params from cloud passport are: \n{dump_as_yaml_format(cloudPassportYaml)}")
    mergeDeployParametersFromPassport(cloudPassportYaml, cloudYaml, comment, credential_mode)
    # storing cloud yaml
    current_env_instance_store().beautify(cloudYamlPath, cloud_schema)

def read_cloud_passport_creds(cloud_passport_name, cloud_passport_file_path):
    logger.info(f"Searching credentials for cloud passport {cloud_passport_file_path}")
    credsSchema = "credential.schema.json"
    # first searching in subfolder
    passportSubfolderPath = f'{getDirName(cloud_passport_file_path)}/credentials/{cloud_passport_name}.yml'
    # then searching in the same folder with name pattern "{cloud_passport_name}-creds.yml"
    passportSameFolderPath = f'{getDirName(cloud_passport_file_path)}/{cloud_passport_name}-creds.yml'
    if current_cred_store().exists(passportSubfolderPath):
        passportCredsYaml = current_cred_store().load_decrypted(passportSubfolderPath)
        logger.info(f"Adding cloud passport credentials from {passportSubfolderPath}")
    elif current_cred_store().exists(passportSameFolderPath):
        passportCredsYaml = current_cred_store().load_decrypted(passportSameFolderPath)
        validate_yaml_by_scheme_or_fail(input_yaml_content=passportCredsYaml, schema_name=credsSchema)
        logger.info(f"Adding cloud passport credentials from {passportSameFolderPath}")
    else:
        logger.error(f"No cloud pasport credentials files found in either {passportSubfolderPath} or {passportSameFolderPath}.")
        raise ReferenceError(f"No cloud pasport credentials files found. See logs above")
    return passportCredsYaml

def extract_cred_id(param, credential_mode):
    if credential_mode == CredentialMode.EXTERNAL:
        if isinstance(param, dict):
            cred_id = extract_external_cred(param)
            if cred_id is None:
                raise ValueError(f"Invalid external cred: expected '$type'='credRef' with valid 'credId' in {param} in cloud passport")
            return cred_id
        else:
            return get_cred_id_from_cred_macros(param)
    return get_cred_id_from_cred_macros(param)


def update_env_definition_with_cloud_name(inventoryYaml, source_env_dir, all_instances_dir):
    cloudName = find_cloud_name_from_passport(source_env_dir, all_instances_dir, inventoryYaml)
    if cloudName:
        logger.info(f"Env definition for {source_env_dir} updated with cloud name: {cloudName}")
        inventoryYaml["inventory"]["passportCloudName"] = cloudName
    else:
        logger.info(f"No cloud name found for env {source_env_dir} from passport")

def process_cloud_passport(env_instances_dir, instances_dir, inventoryYaml) :
    logger.info(f"Trying to find cloud passport definition file")
    cloudPassportFilePath = find_cloud_passport_definition(env_instances_dir, instances_dir, inventoryYaml)
    cloudPassportFileName = extractNameFromFile(cloudPassportFilePath)
    if cloudPassportFilePath:
        logger.info(f"Processing cloud passport: {cloudPassportFilePath}")
        cloudPassportYaml = openYaml(cloudPassportFilePath)
        comment = f"cloud passport: {cloudPassportFileName} version: {cloudPassportYaml['version']}"
        process_cloud_definition(cloudPassportYaml, env_instances_dir, comment,
                                 current_env_instance_store().credential_mode)
        return read_cloud_passport_creds(cloudPassportFileName, cloudPassportFilePath), comment
    logger.info("No cloud passport definition found. Cloud passport processing skipped...")
    return {}, ""
