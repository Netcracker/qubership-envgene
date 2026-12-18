import pytest

import envgene_shared.crypto.sops_handler as sops_handler
from envgene_shared.crypto.cred_store import CredStore
from envgene_shared.crypto.sops_handler import DCL2ARGO_AGE_PUBLIC_KEY_PARAM, crypt_SOPS, encrypt_SOPS_bytes, \
    expected_age_recipients_for, merge_pipeline_age_key_into_public_keys, repository_age_keys
from envgene_shared.tests.crypto.test_crypt import crypt_test_data
from envgene_shared.utils.business_utils import get_envgene_config_yaml
from envgene_shared.utils.yaml_utils import readYaml

REPO_KEY = "age1repokey0000000000000000000000000000000000000000000000000000"
SECOND_REPO_KEY = "age1secondrepokey0000000000000000000000000000000000000000000"
PIPELINE_KEY = "age1pipelinekey000000000000000000000000000000000000000000000"
OTHER_PIPELINE_KEY = "age1otherpipelinekey00000000000000000000000000000000000"
REAL_PRIVATE_KEY = crypt_test_data[0]["secret_key"]
REAL_REPO_KEY = crypt_test_data[0]["public_key"]
REAL_PIPELINE_KEY = "age196vkex39py4dtkccfh9gg57vxh8z2tyytk4flht3vdldtfl6pa5s4salhv"

SOPS_TEXT = """secret: ENC[AES256_GCM,data]
sops:
    age:
{recipients}
    version: 3.9.0
"""


def sops_text(*recipients):
    return SOPS_TEXT.format(recipients="".join(
        f"        - recipient: {recipient}\n          enc: xxxx\n" for recipient in recipients))


@pytest.fixture(autouse=True)
def public_age_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLIC_AGE_KEYS", f"{REPO_KEY}, {SECOND_REPO_KEY}")
    monkeypatch.setattr(sops_handler, "PUBLIC_AGE_KEYS", None)
    monkeypatch.setattr(sops_handler, "REPOSITORY_AGE_KEYS", None)
    monkeypatch.setattr(sops_handler, "PIPELINE_AGE_KEY_SCOPES", [])
    monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path / "instance-repo"))
    get_envgene_config_yaml.cache_clear()
    yield
    get_envgene_config_yaml.cache_clear()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "instance-repo"
    (root / "configuration" / "credentials").mkdir(parents=True)
    (root / "environments" / "credentials").mkdir(parents=True)
    for cluster, env in (("cluster-a", "env-1"), ("cluster-a", "env-2"), ("cluster-b", "env-3")):
        (root / "environments" / cluster / env / "credentials").mkdir(parents=True, exist_ok=True)
        (root / "environments" / cluster / env / "effective-set" / "pipeline").mkdir(parents=True, exist_ok=True)
        (root / "environments" / cluster / "credentials").mkdir(parents=True, exist_ok=True)
        (root / "environments" / cluster / "Credentials" / "nested").mkdir(parents=True, exist_ok=True)
        (root / "environments" / cluster / "shared-credentials").mkdir(parents=True, exist_ok=True)
        (root / "environments" / cluster / "cloud-passport").mkdir(parents=True, exist_ok=True)
    return root


def merge_for(repo, cluster, env, key=PIPELINE_KEY):
    (repo / "environments" / cluster / env / "effective-set" / "pipeline" / "parameters.yaml").write_text(
        f"{DCL2ARGO_AGE_PUBLIC_KEY_PARAM}: {key}\n")
    merge_pipeline_age_key_into_public_keys(repo / "environments" / cluster / env / "effective-set")


class TestExpectedRecipientsByLayer:
    @pytest.mark.unit
    def test_without_pipeline_age_key_only_public_age_keys_are_expected(self, repo):
        path = repo / "environments" / "cluster-a" / "env-1" / "credentials" / "creds.yml"

        assert expected_age_recipients_for(path) == [REPO_KEY, SECOND_REPO_KEY]
        assert repository_age_keys() == [REPO_KEY, SECOND_REPO_KEY]

    @pytest.mark.unit
    def test_effective_set_of_run_environment_gains_pipeline_age_key(self, repo):
        merge_for(repo, "cluster-a", "env-1")
        path = repo / "environments" / "cluster-a" / "env-1" / "effective-set" / "credentials" / "creds.yml"
        path.parent.mkdir(parents=True, exist_ok=True)

        assert expected_age_recipients_for(path) == [REPO_KEY, SECOND_REPO_KEY, PIPELINE_KEY]

    @pytest.mark.unit
    def test_credentials_of_run_environment_gain_pipeline_age_key(self, repo):
        merge_for(repo, "cluster-a", "env-1")
        path = repo / "environments" / "cluster-a" / "env-1" / "credentials" / "creds.yml"

        assert expected_age_recipients_for(path) == [REPO_KEY, SECOND_REPO_KEY, PIPELINE_KEY]

    @pytest.mark.unit
    @pytest.mark.parametrize("shared_dir", ["credentials", "Credentials", "shared-credentials", "cloud-passport"])
    def test_cluster_shared_directories_of_run_cluster_keep_repository_age_keys(self, repo, shared_dir):
        merge_for(repo, "cluster-a", "env-1")
        path = repo / "environments" / "cluster-a" / shared_dir / "nested" / "creds.yml"
        path.parent.mkdir(parents=True, exist_ok=True)

        assert expected_age_recipients_for(path) == [REPO_KEY, SECOND_REPO_KEY]

    @pytest.mark.unit
    def test_other_environment_of_same_cluster_keeps_repository_age_keys(self, repo):
        merge_for(repo, "cluster-a", "env-1")
        path = repo / "environments" / "cluster-a" / "env-2" / "credentials" / "creds.yml"

        assert expected_age_recipients_for(path) == [REPO_KEY, SECOND_REPO_KEY]

    @pytest.mark.unit
    def test_environment_of_other_cluster_keeps_repository_age_keys(self, repo):
        merge_for(repo, "cluster-a", "env-1")
        path = repo / "environments" / "cluster-b" / "env-3" / "effective-set" / "credentials" / "creds.yml"
        path.parent.mkdir(parents=True, exist_ok=True)

        assert expected_age_recipients_for(path) == [REPO_KEY, SECOND_REPO_KEY]

    @pytest.mark.unit
    @pytest.mark.parametrize("relative", [
        "configuration/credentials/creds.yml",
        "environments/credentials/creds.yml",
        "environments/Credentials/creds.yml",
    ])
    def test_repository_layer_keeps_repository_age_keys(self, repo, relative):
        merge_for(repo, "cluster-a", "env-1")

        assert expected_age_recipients_for(repo / relative) == [REPO_KEY, SECOND_REPO_KEY]

    @pytest.mark.unit
    def test_each_run_environment_gets_its_own_pipeline_age_key(self, repo):
        merge_for(repo, "cluster-a", "env-1", PIPELINE_KEY)
        merge_for(repo, "cluster-a", "env-2", OTHER_PIPELINE_KEY)

        assert expected_age_recipients_for(
            repo / "environments" / "cluster-a" / "env-1" / "credentials" / "creds.yml") == [
                   REPO_KEY, SECOND_REPO_KEY, PIPELINE_KEY]
        assert expected_age_recipients_for(
            repo / "environments" / "cluster-a" / "env-2" / "credentials" / "creds.yml") == [
                   REPO_KEY, SECOND_REPO_KEY, OTHER_PIPELINE_KEY]

    @pytest.mark.unit
    def test_public_age_keys_keep_the_pipeline_age_key_for_the_effective_set(self, repo):
        merge_for(repo, "cluster-a", "env-1")

        assert sops_handler.PUBLIC_AGE_KEYS == f"{REPO_KEY},{SECOND_REPO_KEY},{PIPELINE_KEY}"


class TestCredStoreKeepsForeignFilesUntouched:
    @pytest.mark.unit
    def test_repository_layer_file_is_not_rewritten(self, repo):
        merge_for(repo, "cluster-a", "env-1")
        cred_file = repo / "configuration" / "credentials" / "creds.yml"
        cred_file.write_text(sops_text(REPO_KEY, SECOND_REPO_KEY))
        before = cred_file.read_bytes()

        store = CredStore([str(cred_file)])
        assert store._files_missing_recipients({}) == {}
        store.write_changed()

        assert cred_file.read_bytes() == before

    @pytest.mark.unit
    def test_other_environment_file_of_same_cluster_is_not_collected(self, repo):
        merge_for(repo, "cluster-a", "env-1")
        foreign = repo / "environments" / "cluster-a" / "env-2" / "credentials" / "creds.yml"
        foreign.write_text(sops_text(REPO_KEY, SECOND_REPO_KEY))

        assert CredStore([str(foreign)])._files_missing_recipients({}) == {}

    @pytest.mark.unit
    def test_environment_file_that_already_carries_pipeline_age_key_is_not_collected(self, repo):
        merge_for(repo, "cluster-a", "env-1")
        env_file = repo / "environments" / "cluster-a" / "env-1" / "credentials" / "creds.yml"
        env_file.write_text(sops_text(REPO_KEY, SECOND_REPO_KEY, PIPELINE_KEY))

        assert CredStore([str(env_file)])._files_missing_recipients({}) == {}


class TestRecipientsWithRealSops:
    @pytest.mark.unit
    @pytest.mark.parametrize("relative, recipients_before, recipients_after", [
        ("environments/credentials/creds.yml", [REAL_REPO_KEY, REAL_PIPELINE_KEY], [REAL_REPO_KEY, REAL_PIPELINE_KEY]),
        ("environments/credentials/creds.yml", [REAL_REPO_KEY], [REAL_REPO_KEY]),
        ("environments/cluster-a/env-1/credentials/creds.yml", [REAL_REPO_KEY], [REAL_REPO_KEY, REAL_PIPELINE_KEY]),
    ])
    def test_edited_file_recipients(self, repo, monkeypatch, relative, recipients_before, recipients_after):
        monkeypatch.setenv("PUBLIC_AGE_KEYS", REAL_REPO_KEY)
        monkeypatch.setenv("SOPS_AGE_KEY", REAL_PRIVATE_KEY)
        merge_for(repo, "cluster-a", "env-1", REAL_PIPELINE_KEY)
        cred_file = repo / relative
        cred_file.write_text("cred:\n  type: secret\n  data:\n    secret: old value\n")
        crypt_SOPS(cred_file, REAL_PRIVATE_KEY, True, ",".join(recipients_before), "encrypt", load_result=False,
                   encrypted_regex="^data$")

        edited = encrypt_SOPS_bytes(b"cred:\n  type: secret\n  data:\n    secret: new value\n", cred_file,
                                    old_data=cred_file.read_bytes())

        cred_file.write_bytes(edited)
        assert {item["recipient"] for item in readYaml(edited.decode("utf-8"))["sops"]["age"]} == set(recipients_after)
        decrypted = crypt_SOPS(cred_file, REAL_PRIVATE_KEY, False, REAL_REPO_KEY, "decrypt")
        assert decrypted["cred"]["data"]["secret"] == "new value"

    @pytest.mark.unit
    def test_existing_effective_set_file_gains_pipeline_age_key_on_disk(self, repo, monkeypatch):
        monkeypatch.setenv("PUBLIC_AGE_KEYS", REAL_REPO_KEY)
        monkeypatch.setenv("SOPS_AGE_KEY", REAL_PRIVATE_KEY)
        merge_for(repo, "cluster-a", "env-1", REAL_PIPELINE_KEY)
        es_file = repo / "environments" / "cluster-a" / "env-1" / "effective-set" / "deployment" / "credentials.yaml"
        es_file.parent.mkdir(parents=True)
        es_file.write_text("password: value\n")
        crypt_SOPS(es_file, REAL_PRIVATE_KEY, True, REAL_REPO_KEY, "encrypt", load_result=False)
        encrypted_before = readYaml(es_file.read_text())

        CredStore([str(es_file)]).write_changed()

        encrypted_after = readYaml(es_file.read_text())
        assert {item["recipient"] for item in encrypted_after["sops"]["age"]} == {REAL_REPO_KEY, REAL_PIPELINE_KEY}
        assert encrypted_after["password"] == encrypted_before["password"]
        assert crypt_SOPS(es_file, REAL_PRIVATE_KEY, False, REAL_REPO_KEY, "decrypt")["password"] == "value"
