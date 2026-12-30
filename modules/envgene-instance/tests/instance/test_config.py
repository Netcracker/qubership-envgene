import json
from pathlib import Path

import pytest

from envgene.yaml.schema import get_schema
from envgene.instance.config import (
    APPDEFS_DIRNAME,
    REGDEFS_DIRNAME,
    appregdef_lookup_dirs,
    definition_dirs,
    definition_write_dirs,
    get_app_reg_defs_placement,
    get_artifact_coordinate_source,
    get_sbom_cache_enabled,
)
from envgene.core.enums import AppRegDefsPlacement, ArtifactCoordinateSource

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
    ("crypt: false\n", AppRegDefsPlacement.ROOT),
    ("crypt: false\napp_reg_defs_placement: root\n", AppRegDefsPlacement.ROOT),
    ("crypt: false\napp_reg_defs_placement: env\n", AppRegDefsPlacement.ENV),
    ("crypt: false\napp_reg_defs_placement: dual\n", AppRegDefsPlacement.DUAL),
    ("crypt: false\napp_reg_defs_placement: ROOT\n", AppRegDefsPlacement.ROOT),
    ("crypt: false\napp_reg_defs_placement: Env\n", AppRegDefsPlacement.ENV),
    ("crypt: false\napp_reg_defs_placement: DUAL\n", AppRegDefsPlacement.DUAL),
])
def test_app_reg_defs_placement_from_config(tmp_path, monkeypatch, config_text, expected):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text(config_text)

    assert get_app_reg_defs_placement() is expected


@pytest.mark.parametrize("value", ["unknown", "rooted", "null"])
def test_unknown_app_reg_defs_placement_fails_config_validation(tmp_path, monkeypatch, value):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text(f"crypt: false\napp_reg_defs_placement: {value}\n")

    with pytest.raises(ValueError, match="Validation failed"):
        get_app_reg_defs_placement()


@pytest.mark.parametrize("placement, expected_appdefs, expected_regdefs", [
    (AppRegDefsPlacement.ROOT, "repo/appdefs", "repo/regdefs"),
    (AppRegDefsPlacement.ENV, "repo/environments/cluster-01/env-01/AppDefs",
     "repo/environments/cluster-01/env-01/RegDefs"),
    (AppRegDefsPlacement.DUAL, "repo/environments/cluster-01/env-01/AppDefs",
     "repo/environments/cluster-01/env-01/RegDefs"),
])
def test_definition_dirs_follows_placement(tmp_path, placement, expected_appdefs, expected_regdefs):
    dirs = definition_dirs(tmp_path / "repo", "cluster-01/env-01", placement)

    assert dirs == {
        APPDEFS_DIRNAME: tmp_path / expected_appdefs,
        REGDEFS_DIRNAME: tmp_path / expected_regdefs,
    }


@pytest.mark.parametrize("placement", ["root", "env", "dual"])
def test_definition_write_dirs_follows_placement(tmp_path, placement):
    dirs = definition_write_dirs(tmp_path / "repo", "cluster-01/env-01", AppRegDefsPlacement(placement))

    env_dir = tmp_path / "repo" / "environments" / "cluster-01" / "env-01"
    expected_appdefs = []
    if placement in ("root", "dual"):
        expected_appdefs.append(tmp_path / "repo" / "appdefs")
    if placement in ("env", "dual"):
        expected_appdefs.append(env_dir / "AppDefs")
    assert dirs[APPDEFS_DIRNAME] == expected_appdefs


def test_definition_dirs_reads_placement_from_config(tmp_path, monkeypatch):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    (tmp_path / "configuration").mkdir()
    (tmp_path / "configuration" / "config.yml").write_text("crypt: false\napp_reg_defs_placement: env\n")

    dirs = definition_dirs(tmp_path, "cluster-01/env-01")

    assert dirs[APPDEFS_DIRNAME] == tmp_path / "environments" / "cluster-01" / "env-01" / "AppDefs"


@pytest.mark.parametrize("placement", ["root", "env", "dual", None])
def test_appregdef_lookup_dirs_is_root_first_in_every_mode(tmp_path, monkeypatch, placement):
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    if placement is not None:
        (tmp_path / "configuration").mkdir()
        (tmp_path / "configuration" / "config.yml").write_text(
            f"crypt: false\napp_reg_defs_placement: {placement}\n")

    dirs = appregdef_lookup_dirs(tmp_path, "cluster-01/env-01")

    env_dir = tmp_path / "environments" / "cluster-01" / "env-01"
    assert dirs == {
        APPDEFS_DIRNAME: [tmp_path / "appdefs", env_dir / "AppDefs"],
        REGDEFS_DIRNAME: [tmp_path / "regdefs", env_dir / "RegDefs"],
    }
