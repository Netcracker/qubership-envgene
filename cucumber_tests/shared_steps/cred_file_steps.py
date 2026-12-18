import re
import shutil
import subprocess

import yaml
from pytest_bdd import given, then, when, parsers

from cucumber_tests.framework.workspace import EnvGeneWorkspace, TEST_AGE_EXTRA_PUBLIC_KEY, TEST_AGE_PUBLIC_KEY
from cucumber_tests.shared_steps.calculator_cli_steps import _find_app_file
from cucumber_tests.shared_steps.unified_pipeline_steps import set_pipeline_parameter
from envgene_shared.crypto.sops_handler import is_encrypted_SOPS_text
from envgene_shared.utils.file_utils import is_cred_file
from envgenehelper.git_helper import GitRepoManager


def _cred_files(workspace: EnvGeneWorkspace):
    return sorted(
        path for path in workspace.base_dir.rglob("*")
        if path.is_file() and not path.is_relative_to(workspace.base_dir / "artifacts")
        and is_cred_file(str(path.relative_to(workspace.base_dir)))
    )


def _encrypt_cred_files(workspace: EnvGeneWorkspace, public_keys: str):
    for path in _cred_files(workspace):
        text = path.read_text(encoding="utf-8")
        if not text.strip() or text.strip() == "{}" or is_encrypted_SOPS_text(text):
            continue
        subprocess.run(
            ["sops", "encrypt", "--in-place", "--age", public_keys, "--encrypted-regex", "^data$", str(path)],
            check=True, capture_output=True, text=True,
        )


@given("the cred files of the environment are SOPS-encrypted with the test key")
def encrypt_cred_files(workspace: EnvGeneWorkspace):
    _encrypt_cred_files(workspace, TEST_AGE_PUBLIC_KEY)


@given("the cred files of the environment are SOPS-encrypted with the test key and the added AGE recipient")
def encrypt_cred_files_with_added_recipient(workspace: EnvGeneWorkspace):
    _encrypt_cred_files(workspace, f"{TEST_AGE_PUBLIC_KEY},{TEST_AGE_EXTRA_PUBLIC_KEY}")


@given("the cred files are recorded as a baseline")
@when("the cred files are recorded as a baseline")
def record_cred_files_baseline(workspace: EnvGeneWorkspace):
    workspace.cred_baseline = {path: path.read_bytes() for path in _cred_files(workspace)}


@then("every cred file is byte-equal to the baseline")
def every_cred_file_byte_equal(workspace: EnvGeneWorkspace):
    current = {path: path.read_bytes() for path in _cred_files(workspace)}
    changed = [str(path) for path in set(current) | set(workspace.cred_baseline)
               if current.get(path) != workspace.cred_baseline.get(path)]
    assert not changed, f"Cred files differ from the baseline: {changed}"


@then(parsers.parse('the cred file "{path}" is byte-equal to the baseline'))
def cred_file_byte_equal(workspace: EnvGeneWorkspace, path: str):
    file_path = workspace.base_dir / path
    assert file_path.read_bytes() == workspace.cred_baseline[file_path], f"{path} differs from the baseline"


@then(parsers.parse('the cred file "{path}" is SOPS-encrypted'))
def cred_file_is_sops_encrypted(workspace: EnvGeneWorkspace, path: str):
    file_path = workspace.base_dir / path
    workspace.assert_file_exists(file_path)
    assert is_encrypted_SOPS_text(file_path.read_text(encoding="utf-8")), f"{path} is not SOPS-encrypted"


@then(parsers.parse('the decrypted cred file "{path}" has "{key}" equal to "{expected}"'))
def decrypted_cred_file_value(workspace: EnvGeneWorkspace, path: str, key: str, expected: str):
    value = workspace.get_decrypted_yaml(workspace.base_dir / path)
    for part in key.split("."):
        value = value[part]
    assert value == expected, f"{path}: {key} is '{value}', expected '{expected}'"


def _leaves(value, prefix=""):
    if isinstance(value, dict):
        return {key: leaf for name, child in value.items() if name != "sops"
                for key, leaf in _leaves(child, f"{prefix}{name}.").items()}
    return {prefix.rstrip("."): value}


def _raw_value(file_path, key):
    return _leaves(yaml.safe_load(file_path.read_text(encoding="utf-8")))[key]


def _is_ciphertext(value):
    return isinstance(value, str) and value.startswith("ENC[")


@then(parsers.parse('in the cred file "{path}" the value of "{key}" is encrypted'))
def cred_value_is_encrypted(workspace: EnvGeneWorkspace, path: str, key: str):
    value = _raw_value(workspace.base_dir / path, key)
    assert _is_ciphertext(value), f"{path}: {key} is not encrypted: {value}"


@then(parsers.parse('in the cred file "{path}" the value of "{key}" is plain'))
def cred_value_is_plain(workspace: EnvGeneWorkspace, path: str, key: str):
    value = _raw_value(workspace.base_dir / path, key)
    assert not _is_ciphertext(value), f"{path}: {key} is encrypted: {value}"


@then(parsers.parse('in the cred file "{path}" only the value of "{key}" has a new ciphertext'))
def only_one_ciphertext_changed(workspace: EnvGeneWorkspace, path: str, key: str):
    file_path = workspace.base_dir / path
    before = _leaves(yaml.safe_load(workspace.cred_baseline[file_path].decode("utf-8")))
    after = _leaves(yaml.safe_load(file_path.read_text(encoding="utf-8")))
    changed = sorted(name for name in set(before) | set(after) if before.get(name) != after.get(name))
    assert changed == [key], f"{path}: changed values {changed}, expected only {key}"


@then(parsers.parse('the "{app_name}" collision-credentials.yaml is SOPS-encrypted'))
def collision_credentials_is_sops_encrypted(workspace: EnvGeneWorkspace, app_name: str):
    file_path = _find_app_file(workspace, "collision-credentials.yaml", app_name)
    assert is_encrypted_SOPS_text(file_path.read_text(encoding="utf-8")), f"{file_path} is not SOPS-encrypted"


@when(parsers.parse('the custom-params.yaml for application "{app_name}" is set to plaintext "{key_value}"'))
def set_custom_params_plaintext(workspace: EnvGeneWorkspace, app_name: str, key_value: str):
    file_path = _find_app_file(workspace, "custom-params.yaml", app_name)
    file_path.write_text(f"{key_value}\n", encoding="utf-8")


@then(parsers.parse('the custom-params.yaml for application "{app_name}" is SOPS-encrypted'))
def custom_params_is_sops_encrypted(workspace: EnvGeneWorkspace, app_name: str):
    file_path = _find_app_file(workspace, "custom-params.yaml", app_name)
    assert is_encrypted_SOPS_text(file_path.read_text(encoding="utf-8")), f"{file_path} is not SOPS-encrypted"


@then(parsers.parse('in the custom-params.yaml for application "{app_name}" the value of "{key}" is encrypted'))
def custom_params_value_is_encrypted(workspace: EnvGeneWorkspace, app_name: str, key: str):
    file_path = _find_app_file(workspace, "custom-params.yaml", app_name)
    value = _raw_value(file_path, key)
    assert _is_ciphertext(value), f"{file_path}: {key} is not encrypted"


@then(parsers.parse('the decrypted custom-params.yaml for application "{app_name}" has "{key}" equal to "{expected}"'))
def decrypted_custom_params_value(workspace: EnvGeneWorkspace, app_name: str, key: str, expected: str):
    file_path = _find_app_file(workspace, "custom-params.yaml", app_name)
    data = workspace.get_decrypted_yaml(file_path)
    assert data.get(key) == expected, f"{file_path}: {key} is {data.get(key)!r}, expected {expected!r}"


@then(parsers.parse('in the "{app_name}" collision-credentials.yaml the value of "{key}" is encrypted'))
def collision_credentials_value_is_encrypted(workspace: EnvGeneWorkspace, app_name: str, key: str):
    file_path = _find_app_file(workspace, "collision-credentials.yaml", app_name)
    value = _raw_value(file_path, key)
    assert _is_ciphertext(value), f"{file_path}: {key} is not encrypted: {value}"


@then(parsers.parse('the "{app_name}" collision-credentials.yaml is byte-equal to the baseline'))
def collision_credentials_byte_equal(workspace: EnvGeneWorkspace, app_name: str):
    file_path = _find_app_file(workspace, "collision-credentials.yaml", app_name)
    assert file_path.read_bytes() == workspace.cred_baseline[file_path], f"{file_path} differs from the baseline"


@then("the deployment credentials files are not SOPS-encrypted")
def deployment_credentials_not_encrypted(workspace: EnvGeneWorkspace):
    env_dir = workspace.base_dir / "environments" / workspace.cluster_name / workspace.env_name
    deployment_dir = env_dir / "effective-set" / "deployment"
    files = list(deployment_dir.rglob("credentials.yaml"))
    assert files, f"No credentials.yaml under {deployment_dir}"
    encrypted = [str(f) for f in files if is_encrypted_SOPS_text(f.read_text(encoding="utf-8"))]
    assert not encrypted, f"SOPS-encrypted deployment credentials files: {encrypted}"


def _sops_age_recipients(path):
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    metadata = doc.get("sops")
    if not isinstance(metadata, dict):
        return set()

    recipients = set()
    key_groups = metadata.get("key_groups")
    if isinstance(key_groups, list):
        for group in key_groups:
            for item in group.get("age", []) if isinstance(group, dict) else []:
                if isinstance(item, dict) and item.get("recipient"):
                    recipients.add(str(item["recipient"]))
        return recipients

    for item in metadata.get("age", []):
        if isinstance(item, dict) and item.get("recipient"):
            recipients.add(str(item["recipient"]))
    return recipients


@given('the added AGE recipient is enabled in the pipeline parameters')
@when('the added AGE recipient is enabled in the pipeline parameters')
def enable_added_age_recipient(workspace: EnvGeneWorkspace):
    set_pipeline_parameter(workspace, "PUBLIC_AGE_KEYS", f"{TEST_AGE_PUBLIC_KEY},{TEST_AGE_EXTRA_PUBLIC_KEY}")


@then(parsers.parse('the "{app_name}" collision-credentials.yaml has the default AGE recipient'))
def collision_credentials_default_age_recipient(workspace: EnvGeneWorkspace, app_name: str):
    file_path = _find_app_file(workspace, "collision-credentials.yaml", app_name)
    actual = _sops_age_recipients(file_path)
    assert actual == {TEST_AGE_PUBLIC_KEY}, f"{file_path}: AGE recipients are {sorted(actual)}"


@then(parsers.parse('the "{app_name}" collision-credentials.yaml has the default and added AGE recipients'))
def collision_credentials_default_and_added_age_recipients(workspace: EnvGeneWorkspace, app_name: str):
    file_path = _find_app_file(workspace, "collision-credentials.yaml", app_name)
    expected = {TEST_AGE_PUBLIC_KEY, TEST_AGE_EXTRA_PUBLIC_KEY}
    actual = _sops_age_recipients(file_path)
    assert actual == expected, f"{file_path}: AGE recipients are {sorted(actual)}, expected {sorted(expected)}"


@then(parsers.parse('the decrypted "{app_name}" collision-credentials.yaml has "{key}" equal to "{expected}"'))
def decrypted_collision_credentials_value(workspace: EnvGeneWorkspace, app_name: str, key: str, expected: str):
    file_path = _find_app_file(workspace, "collision-credentials.yaml", app_name)
    value = workspace.get_decrypted_yaml(file_path)[key]
    assert value == expected, f"{file_path}: {key} is '{value}', expected '{expected}'"


@then(parsers.parse('in the cred file "{path}" no value has a new ciphertext'))
def no_ciphertext_changed(workspace: EnvGeneWorkspace, path: str):
    file_path = workspace.base_dir / path
    before = _leaves(yaml.safe_load(workspace.cred_baseline[file_path].decode("utf-8")))
    after = _leaves(yaml.safe_load(file_path.read_text(encoding="utf-8")))
    encrypted = [name for name, value in before.items() if _is_ciphertext(value)]
    assert encrypted, f"{path}: no encrypted values in the baseline"
    changed = sorted(name for name in encrypted if before[name] != after.get(name))
    assert not changed, f"{path}: values with a new ciphertext {changed}"


@when("the added AGE recipient is removed from the pipeline parameters")
def remove_added_age_recipient(workspace: EnvGeneWorkspace):
    set_pipeline_parameter(workspace, "PUBLIC_AGE_KEYS", TEST_AGE_PUBLIC_KEY)


@then(parsers.parse('the cred file "{path}" has the default and added AGE recipients'))
def cred_file_default_and_added_age_recipients(workspace: EnvGeneWorkspace, path: str):
    expected = {TEST_AGE_PUBLIC_KEY, TEST_AGE_EXTRA_PUBLIC_KEY}
    actual = _sops_age_recipients(workspace.base_dir / path)
    assert actual == expected, f"{path}: AGE recipients are {sorted(actual)}, expected {sorted(expected)}"


@then(parsers.parse('the cred file "{path}" has only the default AGE recipient'))
def cred_file_only_default_age_recipient(workspace: EnvGeneWorkspace, path: str):
    actual = _sops_age_recipients(workspace.base_dir / path)
    assert actual == {TEST_AGE_PUBLIC_KEY}, f"{path}: AGE recipients are {sorted(actual)}"


def _git(directory, *arguments):
    return subprocess.run(["git", *arguments], cwd=directory, check=True, capture_output=True, text=True).stdout.strip()


@given(parsers.parse('the environment "{source_env}" is copied to "{target_env}"'))
def copy_environment(workspace: EnvGeneWorkspace, source_env: str, target_env: str):
    cluster_dir = workspace.environments_dir / workspace.cluster_name
    shutil.copytree(cluster_dir / source_env, cluster_dir / target_env)
    definition_path = cluster_dir / target_env / "Inventory" / "env_definition.yml"
    definition = yaml.safe_load(definition_path.read_text(encoding="utf-8"))
    definition["inventory"]["environmentName"] = target_env
    definition_path.write_text(yaml.safe_dump(definition), encoding="utf-8")


@given("the workspace is committed to a local Git remote")
def commit_workspace_to_local_remote(workspace: EnvGeneWorkspace, monkeypatch):
    for ci_variable in ("GITHUB_ACTIONS", "GITLAB_CI"):
        monkeypatch.delenv(ci_variable, raising=False)
    monkeypatch.setenv("IS_LOCAL_DEV_TEST_ENVGENE", "true")
    workspace.write_config()
    workspace.git_remote = workspace.base_dir.parent / f"{workspace.base_dir.name}-remote.git"
    _git(workspace.base_dir, "init", "-b", "local")
    _git(workspace.base_dir.parent, "init", "--bare", "-b", "local", str(workspace.git_remote))
    workspace.git_manager = GitRepoManager(workspace.base_dir)
    workspace.git_manager.configure()
    remote_url = workspace.git_manager._resolve_remote_url()
    _git(workspace.base_dir, "config", f"url.{workspace.git_remote.as_uri()}.insteadOf", remote_url)
    _git(workspace.base_dir, "remote", "add", "origin", remote_url)
    _git(workspace.base_dir, "add", "--all")
    _git(workspace.base_dir, "commit", "-m", "Initial state")
    _git(workspace.base_dir, "push", "origin", "local")


@when(parsers.parse('the pipeline runs for "{first_env}" and "{second_env}" from the same commit'))
def run_pipeline_for_environments_from_same_commit(workspace: EnvGeneWorkspace, first_env: str, second_env: str):
    workspace.run_commits = []
    for env_name in (first_env, second_env):
        workspace.env_name = env_name
        workspace.run_pipeline(extra_env=workspace.extra_env)
        workspace.assert_success(f"Pipeline failed for {env_name}")
        created_commit = re.search(r"Created hidden commit ([0-9a-f]{40})", workspace.stdout + workspace.stderr)
        assert created_commit, f"No commit for {env_name}.\nSTDOUT: {workspace.stdout}\nSTDERR: {workspace.stderr}"
        workspace.run_commits.append(created_commit.group(1))
        _git(workspace.base_dir, "reset", "--hard", "local")
        _git(workspace.base_dir, "clean", "-fdq")
    parents = {_git(workspace.base_dir, "rev-parse", f"{commit}^") for commit in workspace.run_commits}
    assert parents == {_git(workspace.base_dir, "rev-parse", "local")}, f"Runs started from commits {parents}"


@when("the commits of both runs are cherry-picked and pushed one after another")
def push_run_commits(workspace: EnvGeneWorkspace, monkeypatch):
    monkeypatch.setenv("IS_LOCAL_DEV_TEST_ENVGENE", "false")
    for commit in workspace.run_commits:
        workspace.git_manager._cherry_pick_and_push(commit)


@then("the Git remote has the commits of both runs")
def remote_has_run_commits(workspace: EnvGeneWorkspace):
    pushed = _git(workspace.git_remote, "log", "--format=%s", "local").splitlines()
    assert len(pushed) == len(workspace.run_commits) + 1, f"Commits in the Git remote: {pushed}"
    assert _git(workspace.base_dir, "rev-parse", "HEAD") == _git(workspace.git_remote, "rev-parse", "local")
