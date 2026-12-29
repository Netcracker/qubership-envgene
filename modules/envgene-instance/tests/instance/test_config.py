import json
from functools import partial
from pathlib import Path

import pytest

from envgene.yaml.schema import get_schema
from envgene.instance.config import (get_artifact_coordinate_source, get_artifact_download_max_connections,
                                     get_artifact_download_max_retries, get_artifact_download_request_timeout,
                                     get_artifact_download_retry_backoff, get_sbom_cache_enabled)
from envgene.core.enums import ArtifactCoordinateSource

SCHEMAS_DIR = Path(__file__).resolve().parents[4] / "schemas"


@pytest.mark.unit
def test_regdef_schemas_load_from_configured_root_schema_directory(monkeypatch):
    schemas_dir = Path(__file__).resolve().parents[4] / "schemas"
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(schemas_dir))

    assert get_schema("regdef.schema.json")["properties"]["credentialsId"]["type"] == "string"
    assert get_schema("regdef-v2.schema.json")["properties"]["authConfig"]["type"] == "object"
    for schema_path in schemas_dir.glob("*.schema.json"):
        assert get_schema(schema_path.name) == json.loads(schema_path.read_text())


@pytest.mark.parametrize("config_text, expected", [
    ("crypt: false\n", ArtifactCoordinateSource.AUTO),
    ("crypt: false\nartifact_coordinate_source: auto\n", ArtifactCoordinateSource.AUTO),
    ("crypt: false\nartifact_coordinate_source: regdef\n", ArtifactCoordinateSource.REGDEF),
])
def test_artifact_coordinate_source_from_config(tmp_path, monkeypatch, config_text, expected):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text(config_text)

    assert get_artifact_coordinate_source() == expected


def test_unknown_artifact_coordinate_source_fails_config_validation(tmp_path, monkeypatch):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text("crypt: false\nartifact_coordinate_source: dd\n")

    with pytest.raises(ValueError):
        get_artifact_coordinate_source()


@pytest.mark.parametrize("config_text, expected", [
    ("crypt: false\n", True),
    ("sbom_cache: {}\n", True),
    ("sbom_cache:\n  enabled: true\n", True),
    ("sbom_cache:\n  enabled: false\n", False),
])
def test_sbom_cache_enabled_from_config(tmp_path, monkeypatch, config_text, expected):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text(config_text)

    assert get_sbom_cache_enabled() is expected


@pytest.mark.parametrize("value", ['"false"', "0", "null", "[]", "{}"])
def test_non_boolean_sbom_cache_enabled_fails_validation(tmp_path, monkeypatch, value):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text(f"sbom_cache:\n  enabled: {value}\n")

    with pytest.raises(ValueError):
        get_sbom_cache_enabled()


@pytest.mark.parametrize("config_text, expected", [
    ("crypt: false\n", 3),
    ("artifact_download: {}\n", 3),
    ("artifact_download:\n  max_retries: 0\n", 0),
    ("artifact_download:\n  max_retries: 5\n", 5),
])
def test_artifact_download_max_retries_from_config(tmp_path, monkeypatch, config_text, expected):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text(config_text)

    assert get_artifact_download_max_retries() == expected


def test_artifact_download_max_retries_defaults_without_a_config_file():
    assert get_artifact_download_max_retries() == 3


@pytest.mark.parametrize("value", ["-1", "6", "1.5", '"3"', "true", "null"])
def test_invalid_artifact_download_max_retries_fails_validation(tmp_path, monkeypatch, value):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text(f"artifact_download:\n  max_retries: {value}\n")

    with pytest.raises(ValueError):
        get_artifact_download_max_retries()


@pytest.mark.parametrize("value, expected", [("0", 0), ("5", 5), ("", 2)])
def test_artifact_download_max_retries_variable_overrides_config(tmp_path, monkeypatch, value, expected):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    monkeypatch.setenv("ARTIFACT_DOWNLOAD_MAX_RETRIES", value)
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text("artifact_download:\n  max_retries: 2\n")

    assert get_artifact_download_max_retries() == expected


@pytest.mark.parametrize("value", ["-1", "6", "1.5", "many"])
def test_invalid_artifact_download_max_retries_variable_is_rejected(monkeypatch, value):
    monkeypatch.setenv("ARTIFACT_DOWNLOAD_MAX_RETRIES", value)

    with pytest.raises(ValueError, match="ARTIFACT_DOWNLOAD_MAX_RETRIES must be an integer from 0 to 5"):
        get_artifact_download_max_retries()


def _backoff(name):
    key = f"retry_backoff_{name}"
    return partial(get_artifact_download_retry_backoff, key), key, f"ARTIFACT_DOWNLOAD_{key.upper()}"


_FACTOR, _MAX, _JITTER, _SCALE = map(_backoff, ("factor", "max", "jitter", "scale"))
_TIMEOUT = (get_artifact_download_request_timeout, "request_timeout", "ARTIFACT_DOWNLOAD_REQUEST_TIMEOUT")


@pytest.mark.parametrize("setting, config_value, variable, expected", [
    (_FACTOR, None, None, 0.5),
    (_FACTOR, "2.5", "", 2.5),
    (_FACTOR, "2.5", "0", 0),
    (_MAX, None, None, 8),
    (_MAX, "60", None, 60),
    (_MAX, "60", "300", 300),
    (_JITTER, None, None, 0.5),
    (_JITTER, "0", None, 0),
    (_JITTER, "0", "1.5", 1.5),
    (_SCALE, None, None, 1),
    (_SCALE, "2", None, 2),
    (_SCALE, "2", "0.5", 0.5),
    (_TIMEOUT, None, None, 30),
    (_TIMEOUT, "60", "", 60),
    (_TIMEOUT, "60", "300", 300),
])
def test_artifact_download_backoff_and_timeout(tmp_path, monkeypatch, setting, config_value, variable, expected):
    getter, key, env_name = setting
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    if variable is not None:
        monkeypatch.setenv(env_name, variable)
    (tmp_path / "configuration").mkdir()
    config_text = f"artifact_download:\n  {key}: {config_value}\n" if config_value else "crypt: false\n"
    (tmp_path / "configuration" / "config.yml").write_text(config_text)

    assert getter() == expected


@pytest.mark.parametrize("setting, value", [
    *((_FACTOR, value) for value in ("-1", "31", '"3"', "null")),
    *((_MAX, value) for value in ("-1", "301")),
    *((_JITTER, value) for value in ("-1", "31")),
    *((_SCALE, value) for value in ("-1", "11")),
    *((_TIMEOUT, value) for value in ("0", "301", "1.5", "null")),
])
def test_invalid_artifact_download_backoff_and_timeout_fail_validation(tmp_path, monkeypatch, setting, value):
    getter, key, _ = setting
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text(f"artifact_download:\n  {key}: {value}\n")

    with pytest.raises(ValueError):
        getter()


@pytest.mark.parametrize("setting, value", [
    *((_FACTOR, value) for value in ("-1", "31", "nan", "many")),
    *((_MAX, value) for value in ("-1", "301")),
    *((_JITTER, value) for value in ("-1", "31")),
    *((_SCALE, value) for value in ("-1", "11")),
    *((_TIMEOUT, value) for value in ("0", "301", "1.5", "many")),
])
def test_invalid_artifact_download_backoff_and_timeout_variables_are_rejected(monkeypatch, setting, value):
    getter, _, env_name = setting
    monkeypatch.setenv(env_name, value)

    with pytest.raises(ValueError, match=f"{env_name} must be"):
        getter()


@pytest.mark.parametrize("config_text, variable, expected", [
    ("crypt: false\n", None, 3),
    ("artifact_download:\n  max_retries: 1\n", None, 3),
    ("artifact_download:\n  max_connections: 8\n", None, 8),
    ("artifact_download:\n  max_connections: 8\n", "", 8),
    ("artifact_download:\n  max_connections: 8\n", "16", 16),
])
def test_artifact_download_max_connections(tmp_path, monkeypatch, config_text, variable, expected):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    if variable is not None:
        monkeypatch.setenv("TCP_CONNECTION_LIMIT", variable)
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text(config_text)

    assert get_artifact_download_max_connections() == expected


@pytest.mark.parametrize("value", ["0", "-1", "1.5", '"3"', "null"])
def test_invalid_artifact_download_max_connections_fails_validation(tmp_path, monkeypatch, value):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text(f"artifact_download:\n  max_connections: {value}\n")

    with pytest.raises(ValueError):
        get_artifact_download_max_connections()


@pytest.mark.parametrize("value", ["0", "-1", "many"])
def test_invalid_tcp_connection_limit_is_rejected(monkeypatch, value):
    monkeypatch.setenv("TCP_CONNECTION_LIMIT", value)

    with pytest.raises(ValueError, match="TCP_CONNECTION_LIMIT must be a positive integer"):
        get_artifact_download_max_connections()


_AWS_SECRET_AUTH = {"provider": "aws", "authMethod": "secret", "credentialsId": "c", "awsRegion": "us-east-1",
                    "awsDomain": "my-domain"}
_AWS_MAVEN_URL = "https://my-domain-123456789012.d.codeartifact.us-east-1.amazonaws.com/maven/my-repo"


def _aws_regdef_v2(auth: dict) -> dict:
    return {"version": "2.0", "name": "aws-codeartifact", "authConfig": {"aws-auth": auth},
            "mavenConfig": {"authConfig": "aws-auth", "repositoryDomainName": _AWS_MAVEN_URL}}


def _aws_artifact_definition_v2(auth: dict) -> dict:
    registry = {key: value for key, value in _aws_regdef_v2(auth).items() if key != "version"}
    return {"version": "2.0", "name": "env-template", "groupId": "com.example", "artifactId": "env-template",
            "registry": registry}


@pytest.mark.parametrize("schema_name, document", [
    ("regdef-v2.schema.json", _aws_regdef_v2),
    ("artifact-definition-v2.schema.json", _aws_artifact_definition_v2),
])
@pytest.mark.parametrize("missing", ["awsRegion", "awsDomain"])
def test_aws_secret_auth_requires_region_and_codeartifact_domain(schema_name, document, missing):
    import jsonschema

    schema = json.loads((SCHEMAS_DIR / schema_name).read_text())
    jsonschema.validate(document(_AWS_SECRET_AUTH), schema)
    auth = {key: value for key, value in _AWS_SECRET_AUTH.items() if key != missing}

    with pytest.raises(jsonschema.ValidationError, match=missing):
        jsonschema.validate(document(auth), schema)
