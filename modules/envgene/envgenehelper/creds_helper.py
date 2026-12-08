import re
import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from envgene_shared.utils.business_utils import getenv_with_error
from envgene_shared.utils.logger import logger
from envgene_shared.crypto.cred_store import current_cred_store, is_cred_store_open
from envgene_shared.crypto.crypt import decrypt_file
from envgenehelper import get_env_instances_dir, getEnvCredentialsPath
from envgenehelper.errors import ReferenceError, ValidationError
from .models import CredentialMode
from .collections_helper import dict_merge
from .current_env_instance_store import current_env_instance_store
from .models import YamlBacked
from envgenehelper.yaml_helper import findAllYamlsInDir, store_value_to_yaml, yaml
from envgenehelper.external_credential_helper import resolve_external_credential_reference, resolve_external_credential_data, is_external_credential_reference

# const
CRED_TYPE_SECRET = "secret"
CRED_TYPE_USERPASS = "usernamePassword"
CRED_TYPE_VAULT = "vaultAppRole"

CRED_VALUE_TYPE_USERNAME = "username"
CRED_VALUE_TYPE_PASSWORD = "password"
CRED_VALUE_TYPE_SECRET = "secret"
CONCEALED_SECRET_MASK = "*****"

CRED_FIELD_DATA = "data"
EXTERNAL_CREDENTIAL_TYPE = "external"

CRED_MACRO_PATTERN = re.compile(
    r"""\$\{[^{}]*?creds\.get\(\s*\\?["']\s*([^"'\\]+?)\s*\\?["']\s*\)\.(\w+)\s*\}""")
CRED_MACRO_PROPERTY_TYPES = {
    "username": CRED_TYPE_USERPASS,
    "password": CRED_TYPE_USERPASS,
    "secret": CRED_TYPE_SECRET,
    "roleId": CRED_TYPE_VAULT,
    "secretId": CRED_TYPE_VAULT,
    "path": CRED_TYPE_VAULT,
    "namespace": CRED_TYPE_VAULT,
}

CRED_KEY_RE = re.compile(r'#(?:creds|credscl|credsns)\{(.+)\s*,\s*(.+)\}')
CRED_VALUE_RE = re.compile(
    r'\${.*creds\.get.*\.(?:username|password|secret|roleId|secretId|path|namespace)}'
)


def check_is_cred(param_key, param_value):
    if not isinstance(param_value, str):
        return False
    if isinstance(param_key, str):
        credKey = param_key.replace(" ", "")
        if CRED_KEY_RE.match(credKey):  
            return True
    if "creds.get" not in param_value:
        return False
    return bool(CRED_VALUE_RE.search(param_value))


def create_cred_definition(cred_id, cred_type):
    cred = {}
    cred["credentialsId"] = cred_id
    cred["type"] = cred_type
    return cred


def get_cred_list_from_param(param_key, param_value, update_cred_id=False, tenant_name="", cloud_name="",
                             namespace_name=""):
    # as param value can contain multiple creds (e.g. json format or multiline string) we are returning list
    result = []
    _process_cred_in_string(param_key, param_value, tenant_name, cloud_name, namespace_name, result, update_cred_id)
    return result


def _process_cred_in_string(param_key, param_value, tenant_name, cloud_name, namespace_name, cred_list, update_cred_id):
    while check_is_cred(param_key, param_value):
        credDef, param_key, param_value = _get_cred_from_string(param_key, param_value, tenant_name, cloud_name,
                                                                namespace_name, update_cred_id)
        cred_list.append(credDef)


def _get_cred_from_string(param_key, param_value, tenant_name, cloud_name, namespace_name, update_cred_id):
    credId = ""
    credType = ""
    if isinstance(param_value, str):
        # if we are iterationg through array, than cred macros can't be in key (it is integer)
        credKey = param_key.replace(" ", "") if isinstance(param_key, str) else ""
        credValue = param_value.replace("'", "\"")
        if re.match(r'#creds{(.+)\s*,\s*(.+)}', credKey):
            credId = credValue
            credType = CRED_TYPE_USERPASS
        elif re.match(r'#credscl{(.+)\s*,\s*(.+)}', credKey):
            credId = tenant_name + "-" + cloud_name + "-" + credValue if update_cred_id else credValue
            credType = CRED_TYPE_USERPASS
        elif re.match(r'#credsns{(.+)\s*,\s*(.+)}', credKey):
            if update_cred_id:
                if not namespace_name:
                    logger.error(
                        f"Namespace level cred {credValue} is defined not on NAMESPACE level. Parameter: {param_key}={param_value}")
                    raise ReferenceError(f"Error during credentials preparation. See logs above.")
                credId = tenant_name + "-" + cloud_name + "-" + namespace_name + "-" + credValue
            else:
                credId = credValue
            credType = CRED_TYPE_USERPASS
        elif re.search(r'\${.*creds\.get.*\.username}', credValue) or re.search(r'\${.*creds\.get.*\.password}',
                                                                                credValue):
            credId = _get_cred_id_from_cred_macros(credValue)
            credType = CRED_TYPE_USERPASS
        elif re.search(r'\${.*creds\.get.*\.secret}', credValue):
            credId = _get_cred_id_from_cred_macros(credValue)
            credType = CRED_TYPE_SECRET
        elif re.search(r'\${.*creds\.get.*\.roleId}', credValue) or re.search(r'\${.*creds\.get.*\.secretId}',
                                                                              credValue) \
                or re.search(r'\${.*creds\.get.*\.path}', credValue) or re.search(r'\${.*creds\.get.*\.namespace}',
                                                                                  credValue):
            credId = _get_cred_id_from_cred_macros(credValue)
            credType = CRED_TYPE_VAULT
    if (credId):
        returnKey = ""
        returnValue = _remove_first_cred_from_input(credValue)
        return create_cred_definition(credId, credType), returnKey, returnValue
    else:
        logger.error(f"Can't parse cred from param: {param_key}={param_value}")
        raise ReferenceError(f"Error during credentials preparation. See logs above.")


def _get_cred_id_from_cred_macros(value):
    match = re.search(r'.*\${.*creds\.get\((.*)\).*}.*', value)
    if (match):
        return match.group(1).strip().strip("\\\"").strip("\"")
    else:
        logger.error(f"Can't obtain credId from: {value}")
        raise ReferenceError(f"Error during credentials preparation. See logs above.")


def get_cred_id_from_cred_macros(value):
    if (value):
        credValue = value.replace("'", "\"").strip().strip("\\\"").strip("\"")
        return _get_cred_id_from_cred_macros(credValue) if credValue else ""
    return ""


def _remove_first_cred_from_input(value):
    return re.sub(r'\${.*creds\.get\(.*\).*}', "", value, 1)


# #creds, #credscl, #credsns macros are not supported
# vault creds are not supported
def expand_cred_macro_and_return_value(param_key, param_value, env_creds):
    credValue = param_value.strip()
    credKey = param_key.replace(" ", "") if isinstance(param_key, str) else ""
    if re.match(r'#creds{(.+)\s*,\s*(.+)}', credKey) or re.match(r'#credscl{(.+)\s*,\s*(.+)}', credKey) or re.match(
            r'#credsns{(.+)\s*,\s*(.+)}', credKey):
        logger.error(f"Credential macros for parameter is not supported: {param_key}={param_value}")
        raise ReferenceError(f"Error during credentials preparation. See logs above.")
    elif re.search(r'\${.*creds\.get.*\.roleId}', credValue) or re.search(r'\${.*creds\.get.*\.secretId}', credValue) \
            or re.search(r'\${.*creds\.get.*\.path}', credValue) or re.search(r'\${.*creds\.get.*\.namespace}',
                                                                              credValue):
        logger.error(f"Credential macros for parameter is not supported: {param_key}={param_value}")
        raise ReferenceError(f"Error during credentials preparation. See logs above.")
    credList = get_cred_list_from_param(param_key, param_value)
    for cred in credList:
        credId = cred["credentialsId"]
        if match := re.search(r'\${.*creds\.get.*(' + re.escape(credId) + r').*\.username}', credValue):
            value = get_value_from_cred(credId, CRED_VALUE_TYPE_USERNAME, env_creds)
            credValue = credValue.replace(match.group(0), value)
        elif match := re.search(r'\${.*creds\.get.*(' + re.escape(credId) + r').*\.password}', credValue):
            value = get_value_from_cred(credId, CRED_VALUE_TYPE_PASSWORD, env_creds)
            credValue = credValue.replace(match.group(0), value)
        elif match := re.search(r'\${.*creds\.get.*(' + re.escape(credId) + r').*\.secret}', credValue):
            value = get_value_from_cred(credId, CRED_VALUE_TYPE_SECRET, env_creds)
            credValue = credValue.replace(match.group(0), value)
        else:
            logger.error(f"Macros for credentialsId {credId} is not found in parameter: {param_key}={param_value}")
            raise ReferenceError(f"Error during credentials preparation. See logs above.")
    return credValue


def get_value_from_cred(cred_id, cred_val_type, env_creds):
    if cred_id in env_creds:
        credData = env_creds[cred_id]
        return credData["data"][cred_val_type]
    else:
        logger.error(f"Credential for env {cred_id} is not found in environment credentials.")
        raise ReferenceError(f"Credential for env {cred_id} is not found in environment credentials.")


def check_is_envgen_cred(value):
    credValue = value.strip().replace("'", "\"")
    if re.search(r'envgen\.creds\.get.*\.username', credValue) or re.search(r'envgen\.creds\.get.*\.password',
                                                                            credValue):
        return True
    elif re.search(r'envgen\.creds\.get.*\.secret', credValue):
        return True
    return False


def get_cred_id_and_property_from_cred_macros(value):
    credValue = value.replace("'", "\"").strip().strip("\\\"").strip("\"")
    pattern = r'.*\${.*creds\.get\((.*)\).(\w+)}.*'
    # if it is not a cred we assume it is envgen cred
    if check_is_envgen_cred(credValue):
        pattern = r'envgen\.creds\.get\((.*)\).(\w+)'

    match = re.search(pattern, credValue)
    if (match):
        credId = match.group(1).strip().strip("\\\"").strip("\"")
        credProperty = match.group(2).strip().strip("\\\"").strip("\"")
        return credId, credProperty
    else:
        logger.error(f"Can't obtain credId from: {value}")
        raise ReferenceError(f"Error during credentials preparation. See logs above.")


def mask_sensitive(data: dict,
                   keys_to_mask=(CRED_VALUE_TYPE_SECRET, CRED_VALUE_TYPE_PASSWORD, CRED_VALUE_TYPE_USERNAME)) -> dict:
    masked = {}
    for k, v in data.items():
        if isinstance(v, dict):
            masked[k] = mask_sensitive(v, keys_to_mask)
        elif any(key in k.lower() for key in keys_to_mask):
            masked[k] = CONCEALED_SECRET_MASK
        else:
            masked[k] = v
    return masked


def fetch_cred_value(val, cred_config) -> str:
    if is_external_credential_reference(val):
        return resolve_external_credential_reference(val, cred_config)
    
    match = re.search(r".*\('([^']+)'\)\.(\w+)", val)
    if match:
        cred_name = match.group(1)
        cred_property = match.group(2)
        try:
            return cred_config[cred_name]["data"][cred_property]
        except (KeyError, TypeError) as e:
            raise ReferenceError(
                f"Credential '{cred_name}' with property '{cred_property}' was not found in the credentials."
                f"Please check that configuration/credentials/credentials.yml exists and contains the expected credential ID and property."
            ) from e
    else:
        raise ValueError(f"Value '{val}' does not match expected format")


_extra_creds: ContextVar[dict | None] = ContextVar("extra_creds", default=None)


@contextmanager
def extra_creds_scope():
    token = _extra_creds.set({})
    try:
        yield
    finally:
        _extra_creds.reset(token)


def register_extra_creds(creds: dict) -> None:
    current = _extra_creds.get()
    if current is None:
        _extra_creds.set(dict(creds))
    else:
        current.update(creds)


def get_cred_config():
    base_dir = getenv_with_error('CI_PROJECT_DIR')
    cred_path = Path(f"{base_dir}/configuration/credentials/credentials.yml")
    cred_config = current_cred_store().load_decrypted(cred_path, allow_default=True)
    if not cred_config:
        logger.warning(f"{cred_path} is either missing or empty, using empty credentials.")
    extra_creds = _extra_creds.get()
    return dict_merge(cred_config, extra_creds) if extra_creds else cred_config


# Disk reads are only for validate_creds and get_deployer_config: the CMDB import plugin calls them
# after git commit, when the cred store is closed. Other code reads cred files through the cred store.
def list_cred_files(dir_path):
    if is_cred_store_open():
        return current_cred_store().list(dir_path)
    return findAllYamlsInDir(str(dir_path))


def read_cred_file(path):
    if is_cred_store_open():
        return current_cred_store().load_decrypted(path)
    return decrypt_file(path, in_place=False)


def validate_creds(creds_path: str = ""):
    if not creds_path:
        environment_name = getenv_with_error('ENVIRONMENT_NAME')
        cluster_name = getenv_with_error('CLUSTER_NAME')
        instances_dir = f"{getenv_with_error('CI_PROJECT_DIR')}/environments"
        env_dir = get_env_instances_dir(environment_name, cluster_name, instances_dir)
        creds_path = Path(getEnvCredentialsPath(env_dir)).parent

    credsErrors = []
    logger.info(f"Starting validation of credentials")
    for credListPath in list_cred_files(creds_path):
        credListYaml = read_cred_file(credListPath)
        for key, value in credListYaml.items() :
            errorCheck = check_cred_value(key, value)
            if errorCheck :
                credsErrors.append(errorCheck)
    if len(credsErrors) > 0:
        errorMessage = "Error while validating credentials: \n"
        for err in credsErrors:
            errorMessage += f"\t{err}\n"
        raise ValidationError(errorMessage)

    logger.info(f"Validation of credentials is completed")


def check_cred_value(credId, credValue) -> str:
    result = ""
    type = credValue["type"]
    data = credValue.get("data", {})
    match type:
        case _ if type == CRED_TYPE_USERPASS:
            if is_envgenenullvalue(data["username"]) or is_envgenenullvalue(data["password"]):
                result = f"credId: {credId} - username or password is not set"
        case _ if type == CRED_TYPE_SECRET:
            if is_envgenenullvalue(data["secret"]):
                result = f"credId: {credId} - secret is not set"
        case _ if type == CRED_TYPE_VAULT:
            if is_envgenenullvalue(data["secretId"]):
                result = f"credId: {credId} - secretId is not set"
        case _:
            result = ""
    return result


def is_envgenenullvalue(value: object) -> bool:
    if not isinstance(value, str):
        return False
    if value.lower() == "envgenenullvalue":
        return True
    return False


def validate_cred_types(creds_map, credential_mode, cred_file):
    types = {
        v.get("type")
        for v in creds_map.values()
        if isinstance(v, (dict, YamlBacked)) and v.get("type")
    }
    if not types:
        return
    if credential_mode == CredentialMode.EXTERNAL:
        if types != {EXTERNAL_CREDENTIAL_TYPE}:
            raise ValueError(f"Only external credentials allowed. Found: {types} in {cred_file}")
    else:
        if EXTERNAL_CREDENTIAL_TYPE in types:
            raise ValueError(f"External credentials not allowed in local only environment. Found: {types} in {cred_file}")


def copy_creds_to_env_creds_file(env_dir, creds_yaml_content, comment, creds_schema):
    env_instance_store = current_env_instance_store()
    env_credentials_path = f"{env_dir}/Credentials/credentials.yml"
    if not env_instance_store.exists(env_credentials_path):
        env_instance_store.put(env_credentials_path, yaml.load("{}"))
    env_instance_store.beautify(env_credentials_path, creds_schema)
    env_creds_yaml = env_instance_store.get(env_credentials_path)
    for key, value in creds_yaml_content.items():
        store_value_to_yaml(env_creds_yaml, key, value)
    

def get_cred_data(cred_id: str, env_creds: dict) -> dict:
    if not env_creds or cred_id not in env_creds:       
        return {}        
    credential = env_creds[cred_id]    
    if credential.get("type") == EXTERNAL_CREDENTIAL_TYPE:
        return resolve_external_credential_data(cred_id, env_creds)
    logger.info(f"Using local credential '{cred_id}'")
    return credential.get(CRED_FIELD_DATA, {})
