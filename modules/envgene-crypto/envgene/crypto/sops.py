import base64
import os
import shlex
import subprocess
import tempfile
from pathlib import Path
import sys

from envgene.common.env import getenv_with_error
from envgene.crypto.files import get_crypt
from envgene.yaml.io import openYaml, readYaml, get_or_create_nested_yaml_attribute
from envgene.common.logging import logger

from envgene.crypto.constants import SOPS_MODES

ENVGENE_AGE_PRIVATE_KEY = None
PUBLIC_AGE_KEYS = None
REPOSITORY_AGE_KEYS = None
PIPELINE_AGE_KEY_SCOPES: list[tuple[Path, str]] = []

DCL2ARGO_AGE_PUBLIC_KEY_PARAM = "DCL_CONFIG_SOPS_DCL2ARGO_AGE_PUBLIC_KEY"


def _normalize_age_keys(public_keys):
    return list(dict.fromkeys([key.strip() for key in public_keys.split(",") if key.strip()]))


def _collect_sops_age_recipients(items):
    if not isinstance(items, list):
        return
    for item in items:
        if isinstance(item, dict) and item.get("recipient"):
            yield str(item["recipient"])


def _sops_age_recipients(encrypted_data):
    doc = readYaml(encrypted_data.decode("utf-8"))
    if not isinstance(doc, dict):
        return []
    metadata = doc.get("sops")
    if not isinstance(metadata, dict):
        return []

    recipients = {}
    key_groups = metadata.get("key_groups")
    if isinstance(key_groups, list):
        for group in key_groups:
            if isinstance(group, dict):
                recipients.update(dict.fromkeys(_collect_sops_age_recipients(group.get("age"))))
    else:
        recipients.update(dict.fromkeys(_collect_sops_age_recipients(metadata.get("age"))))
    return list(recipients)


def _read_file_bytes(file_path):
    with open(file_path, "rb") as f:
        return f.read()


def _write_sops_update_keys_config(age_keys):
    with tempfile.NamedTemporaryFile(delete=False, suffix=".sops.yaml", mode="w", encoding="utf-8") as config:
        config.write("creation_rules:\n")
        config.write("  - path_regex: '.*'\n")
        config.write(f'    age: "{",".join(age_keys)}"\n')
        return config.name


def _get_public_age_keys():
    global PUBLIC_AGE_KEYS
    if PUBLIC_AGE_KEYS is None:
        PUBLIC_AGE_KEYS = getenv_with_error("PUBLIC_AGE_KEYS", no_log=True)
    return PUBLIC_AGE_KEYS


def repository_age_keys() -> list[str]:
    if REPOSITORY_AGE_KEYS is None:
        return _normalize_age_keys(_get_public_age_keys())
    return _normalize_age_keys(REPOSITORY_AGE_KEYS)


def _pipeline_age_keys_for(file_path) -> list[str]:
    path = Path(file_path).resolve()
    return [key for env_dir, age_keys in PIPELINE_AGE_KEY_SCOPES if path.is_relative_to(env_dir)
            for key in _normalize_age_keys(age_keys)]


def expected_age_recipients_for(file_path) -> list[str]:
    return list(dict.fromkeys(repository_age_keys() + _pipeline_age_keys_for(file_path)))


def _missing_age_recipients(encrypted_data, expected_age_keys):
    """Return the file's age recipients and the expected recipients the file lacks.

    Recipients the file has beyond expected_age_keys are kept: an extra recipient does not stop
    EnvGene from decrypting the file.
    """
    current_recipients = _sops_age_recipients(encrypted_data)
    if not current_recipients:
        return current_recipients, []
    return current_recipients, [key for key in expected_age_keys if key not in current_recipients]


def sops_age_recipients_missing(encrypted_data: bytes, expected_age_keys: list[str]) -> bool:
    text = encrypted_data.decode("utf-8")
    if all(key in text for key in expected_age_keys):
        return False
    _, missing = _missing_age_recipients(encrypted_data, expected_age_keys)
    return bool(missing)


def _add_sops_age_recipients(file_path, current_recipients, missing):
    expected = current_recipients + missing
    config_path = _write_sops_update_keys_config(expected)
    try:
        _run_SOPS(["--config", config_path, "updatekeys", "--yes", str(file_path)])
    finally:
        if os.path.exists(config_path):
            os.remove(config_path)

    updated_recipients = _sops_age_recipients(_read_file_bytes(file_path))
    if set(updated_recipients) != set(expected):
        raise subprocess.SubprocessError(
            f"sops updatekeys did not set expected age recipients for {file_path}: "
            f"{len(updated_recipients)} recipients, expected {len(expected)}"
        )


def _sops_subprocess_env(secret_key=None, **extra):
    global ENVGENE_AGE_PRIVATE_KEY
    env = os.environ.copy()
    if secret_key:
        env['SOPS_AGE_KEY'] = secret_key
    else:
        envgene_key = ENVGENE_AGE_PRIVATE_KEY or os.environ.get("ENVGENE_AGE_PRIVATE_KEY")
        if envgene_key:
            # ENVGENE_AGE_PRIVATE_KEY is the documented EnvGene key and takes precedence over a
            # stray SOPS_AGE_KEY inherited from the runner or the CI environment.
            if not ENVGENE_AGE_PRIVATE_KEY:
                ENVGENE_AGE_PRIVATE_KEY = envgene_key
            inherited = env.get('SOPS_AGE_KEY')
            if inherited and inherited != envgene_key:
                logger.warning("A SOPS_AGE_KEY is set in the environment; decrypting with "
                               "ENVGENE_AGE_PRIVATE_KEY instead of the inherited SOPS_AGE_KEY")
            env['SOPS_AGE_KEY'] = envgene_key
        elif not env.get('SOPS_AGE_KEY'):
            ENVGENE_AGE_PRIVATE_KEY = getenv_with_error("ENVGENE_AGE_PRIVATE_KEY", no_log=True)
            env['SOPS_AGE_KEY'] = ENVGENE_AGE_PRIVATE_KEY
    env.update(extra)
    return env


def _run_SOPS(cmd_arg, secret_key=None, return_codes_to_ignore=None, stdin_text=None, **env_extra):
    return_codes_to_ignore = return_codes_to_ignore if return_codes_to_ignore else []
    cmd = ['sops'] + cmd_arg
    env = _sops_subprocess_env(secret_key, **env_extra)
    result = subprocess.run(
        cmd, shell=False, capture_output=True, text=True, timeout=25, env=env, input=stdin_text
    )
    if "metadata not found" in result.stderr:
        raise ValueError('File was already decrypted')
    if "The file you have provided contains a top-level entry called 'sops'" in result.stderr:
        raise ValueError('File was already encrypted')
    if result.returncode != 0 and result.returncode not in return_codes_to_ignore:
        file_path = cmd[-1] if len(cmd) > 1 else 'unknown'
        stderr = (result.stderr or '').strip()
        stdout = (result.stdout or '').strip()
        detail = stderr or stdout or f'exit code {result.returncode}'
        logger.error(f"command: {' '.join(cmd)}")
        logger.error(f"Error: {result.stderr} {result.stdout}")
        raise subprocess.SubprocessError(
            f'sops command failed for {file_path}: {detail}'
        )
    return result


def _create_replace_content_sh(content_bytes):
    """Build an executable SOPS EDITOR script that writes plaintext bytes exactly."""
    payload = base64.b64encode(content_bytes).decode('ascii')
    script_content = f"""import base64
import sys

from ruyaml import YAML

if len(sys.argv) < 2:
    raise SystemExit("No target file specified.")
yaml = YAML(typ="safe")
new_bytes = base64.b64decode({payload!r})
with open(sys.argv[1], "rb") as f:
    old_content = yaml.load(f)
if old_content != yaml.load(new_bytes):
    with open(sys.argv[1], "wb") as out:
        out.write(new_bytes)
"""
    script = tempfile.NamedTemporaryFile(delete=False, suffix=".py", mode='w', encoding='utf-8')
    script.write(script_content)
    script.close()

    return script.name


def _sops_edit(encrypted_path, plaintext_path, public_key, secret_key=None):
    with open(plaintext_path, 'rb') as f:
        plaintext_bytes = f.read()
    editor_path = _create_replace_content_sh(plaintext_bytes)
    try:
        sops_args = ["edit", "--age", public_key, str(encrypted_path)]
        editor = f"{shlex.quote(sys.executable)} {shlex.quote(editor_path)}"
        _run_SOPS(sops_args, secret_key=secret_key, return_codes_to_ignore=[200], EDITOR=editor)
    finally:
        if os.path.exists(editor_path):
            os.remove(editor_path)


def _return_sops_result(file_path, mode, in_place, load_result, result=None):
    logger.debug(f'The file has been {mode}ed. Path: {file_path}')
    if not in_place:
        if isinstance(result, str):
            return readYaml(result)
        return result
    return openYaml(file_path) if load_result else None


def crypt_SOPS(file_path, secret_key, in_place, public_key, mode, load_result=True,
               encrypted_regex=None, *args, **kwargs):
    global ENVGENE_AGE_PRIVATE_KEY, PUBLIC_AGE_KEYS
    if not secret_key or not public_key:
        if ENVGENE_AGE_PRIVATE_KEY is None:
            ENVGENE_AGE_PRIVATE_KEY = getenv_with_error("ENVGENE_AGE_PRIVATE_KEY", no_log=True)
            PUBLIC_AGE_KEYS = getenv_with_error("PUBLIC_AGE_KEYS", no_log=True)
    if not secret_key:
        secret_key = ENVGENE_AGE_PRIVATE_KEY
    if not public_key:
        public_key = PUBLIC_AGE_KEYS

    sops_args = [f"--{SOPS_MODES[mode]}"]
    if mode != "decrypt" and encrypted_regex is not None:
        sops_args.extend(["--encrypted-regex", encrypted_regex])
    if in_place:
        sops_args.append("--in-place")
    sops_args.extend(["-age", public_key, str(file_path)])
    try:
        run_result = _run_SOPS(sops_args, secret_key=secret_key)
        stdout = run_result.stdout if not in_place else None
    except ValueError as e:
        logger.warning(f'{str(e)}. Path: {file_path}')
        return openYaml(file_path) if load_result else None

    return _return_sops_result(file_path, mode, in_place, load_result, stdout)


def decrypt_SOPS_bytes(data: bytes, file_path, secret_key=None) -> str:
    sops_args = ["decrypt", "--input-type", "yaml", "--output-type", "yaml", "--filename-override", str(file_path),
                 "/dev/stdin"]
    return _run_SOPS(sops_args, secret_key=secret_key, stdin_text=data.decode("utf-8")).stdout


def encrypt_SOPS_bytes(data: bytes, file_path, encrypted_regex=None, old_data: bytes = None) -> bytes:
    expected_age_keys = expected_age_recipients_for(file_path)
    public_keys = ",".join(expected_age_keys)
    if old_data is not None:
        current_recipients, missing = _missing_age_recipients(old_data, expected_age_keys)
        with tempfile.TemporaryDirectory() as tmp:
            old_path = os.path.join(tmp, "old.yml")
            new_path = os.path.join(tmp, "new.yml")
            with open(old_path, "wb") as f:
                f.write(old_data)
            with open(new_path, "wb") as f:
                f.write(data)
            _sops_edit(old_path, new_path, public_keys)
            if missing:
                _add_sops_age_recipients(old_path, current_recipients, missing)
            with open(old_path, "rb") as f:
                return f.read()
    sops_args = ["encrypt", "--input-type", "yaml", "--output-type", "yaml", "--age", public_keys]
    if encrypted_regex is not None:
        sops_args.extend(["--encrypted-regex", encrypted_regex])
    sops_args.extend(["--filename-override", str(file_path), "/dev/stdin"])
    return _run_SOPS(sops_args, stdin_text=data.decode("utf-8")).stdout.encode("utf-8")


def merge_pipeline_age_key_into_public_keys(effective_set_dir) -> None:
    global PUBLIC_AGE_KEYS, REPOSITORY_AGE_KEYS
    if not get_crypt():
        return
    params_path = effective_set_dir / "pipeline" / "parameters.yaml"
    params = openYaml(params_path, allow_default=True) or {}
    age_public_key = str(params.get(DCL2ARGO_AGE_PUBLIC_KEY_PARAM) or "").strip()
    if not age_public_key:
        logger.warning(f"{DCL2ARGO_AGE_PUBLIC_KEY_PARAM} not found in pipeline context {params_path}, "
                       "encrypting with PUBLIC_AGE_KEYS only")
        return
    public_age_keys = getenv_with_error("PUBLIC_AGE_KEYS", no_log=True)
    if REPOSITORY_AGE_KEYS is None:
        REPOSITORY_AGE_KEYS = public_age_keys
    scope = (Path(effective_set_dir).resolve().parent, age_public_key)
    if scope not in PIPELINE_AGE_KEY_SCOPES:
        PIPELINE_AGE_KEY_SCOPES.append(scope)
    existing_keys = [key.strip() for key in public_age_keys.split(",") if key.strip()]
    if age_public_key not in existing_keys:
        existing_keys.append(age_public_key)
    combined = ",".join(existing_keys)
    os.environ["PUBLIC_AGE_KEYS"] = combined
    PUBLIC_AGE_KEYS = combined
    logger.info(f"PUBLIC_AGE_KEYS combined recipients: {combined}")


def extract_value_SOPS(file_path, attribute_str):
    attribute_list = attribute_str.split('.')
    attribute_param = ''.join(f'["{item}"]' for item in attribute_list)
    sops_args = ["--extract", attribute_param, str(file_path)]
    try:
        result = _run_SOPS(sops_args).stdout
    except ValueError:
        logger.warning(f'The {file_path} file is already not encrypted')
        result = get_or_create_nested_yaml_attribute(openYaml(file_path), attribute_str)
    return result


def is_encrypted_SOPS(file_path):
    try:
        with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
            text = f.read()
    except OSError:
        return False
    return is_encrypted_SOPS_text(text)


def is_encrypted_SOPS_text(text: str) -> bool:
    if not text:
        return False
    for line in reversed(text.splitlines()):
        if line.startswith('sops:'):
            return True
    return False
