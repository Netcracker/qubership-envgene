import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from envgene_shared.utils.business_utils import get_envgene_config_yaml

# The Inventory Template CLI package lives under supplementary-tools, outside the test PYTHONPATH (repo root + scripts);
# put it on sys.path so `inventory_template` imports during collection.
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "supplementary-tools" / "inventory-template"))

SCHEMAS_DIR = Path(__file__).resolve().parents[3] / "schemas"


def write_yaml(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def read_yaml_file(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def make_repo(root: Path) -> Path:
    """Instance repository with encryption switched off."""
    write_yaml(root / "configuration" / "config.yml", {"crypt": False})
    return root


def git_commit_all(repo: Path) -> None:
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q",
                    "--allow-empty", "-m", "state"], check=True)


@pytest.fixture(autouse=True)
def _environment(monkeypatch):
    get_envgene_config_yaml.cache_clear()
    monkeypatch.setenv("JSON_SCHEMAS_DIR", str(SCHEMAS_DIR))
    for name in ("ENV_NAMES", "ENV_TEMPLATE_VERSION", "ENV_TEMPLATE_VERSION_UPDATE_MODE"):
        monkeypatch.delenv(name, raising=False)
    yield
    get_envgene_config_yaml.cache_clear()
