from pathlib import Path

import pytest
import yaml

from dpg.v1.utils.data_provider.local_client import LocalClient

APP_DEF = {
    "name": "app-1",
    "groupId": "org.example",
    "artifactId": "app-1",
    "solutionDescriptor": False,
    "registryName": "registry-1",
}

REG_DEF = {
    "name": "registry-1",
    "credentialsId": "credentials-1",
    "mavenConfig": {
        "repositoryDomainName": "https://maven.example.com/",
        "targetSnapshot": "snapshot",
        "targetStaging": "staging",
        "targetRelease": "release",
    },
    "dockerConfig": {},
    "helmConfig": {},
    "helmAppConfig": {},
}


def _write(path: Path, content: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(content))


def test_root_appdef_wins_over_env_appdef(tmp_path, monkeypatch):
    env_dir = tmp_path / "environments" / "cluster-01" / "env-01"
    _write(tmp_path / "appdefs" / "app-1.yml", {**APP_DEF, "artifactId": "root-artifact"})
    _write(env_dir / "AppDefs" / "app-1.yml", {**APP_DEF, "artifactId": "env-artifact"})
    monkeypatch.setenv("LOCAL_APPDEFS_PATH", str(env_dir / "AppDefs"))

    app_def = LocalClient(root_dir=tmp_path).get_app_def("app-1")

    assert app_def.artifact_id == "root-artifact"


def test_env_regdef_is_used_when_root_has_none(tmp_path, monkeypatch):
    env_dir = tmp_path / "environments" / "cluster-01" / "env-01"
    _write(env_dir / "RegDefs" / "registry-1.yml", REG_DEF)
    monkeypatch.setenv("LOCAL_REGDEFS_PATH", str(env_dir / "RegDefs"))

    reg_def = LocalClient(root_dir=tmp_path).get_reg_def("registry-1")

    assert reg_def.name == "registry-1"


def test_missing_definition_names_both_searched_dirs(tmp_path, monkeypatch):
    env_dir = tmp_path / "environments" / "cluster-01" / "env-01"
    monkeypatch.setenv("LOCAL_APPDEFS_PATH", str(env_dir / "AppDefs"))

    with pytest.raises(Exception) as excinfo:
        LocalClient(root_dir=tmp_path).get_app_def("app-1")

    message = str(excinfo.value)
    assert "app-1" in message
    assert "appdefs" in message
    assert repr(str(env_dir / "AppDefs")) in message
