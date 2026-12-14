"""history.log of the GSF instance package must list every file that the package ships.

On upgrade, init.py of the package deletes the files listed in history.log and renders the template again.
A shipped file missing from the committed history.log is not replaced on upgrade, and once it is removed from
the template it stays in instance repositories for good: the build only adds the files it sees at that moment.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = Path("gsf_packages/envgene_instance_project/git-system-follower-package/scripts/templates/default"
                "/{{ cookiecutter.gsf_repository_name }}")
ACTION = ROOT / ".github/actions/build-gsf-instance/action.yml"
STAGING_STEPS = ("Copy schemas to git_hooks", "Copy envgene packages to git_hooks", "Update history.log")


def _history(path: Path) -> set[str]:
    return {line.strip() for line in path.read_text().splitlines() if line.strip()}


@pytest.fixture
def bash():
    executable = shutil.which("bash")
    if not executable:
        pytest.skip("bash is required to run the build-gsf-instance steps")
    return executable


@pytest.fixture
def staged_package(tmp_path, bash):
    """The package template after the steps that build-gsf-instance runs before docker build."""
    shutil.copytree(ROOT / "gsf_packages/envgene_instance_project", tmp_path / "gsf_packages/envgene_instance_project")
    shutil.copytree(ROOT / "schemas", tmp_path / "schemas")
    for package in ("envgene-common", "envgene-yaml", "envgene-crypto"):
        shutil.copytree(ROOT / "modules" / package / "envgene", tmp_path / "modules" / package / "envgene",
                        ignore=shutil.ignore_patterns("__pycache__"))
    (tmp_path / ".github/scripts").mkdir(parents=True)
    shutil.copy(ROOT / ".github/scripts/update_history.py", tmp_path / ".github/scripts/update_history.py")

    steps = {step.get("name"): step for step in yaml.safe_load(ACTION.read_text())["runs"]["steps"]}
    for name in STAGING_STEPS:
        subprocess.run([bash, "-ec", steps[name]["run"]], cwd=tmp_path, check=True, capture_output=True, text=True)
    return tmp_path / TEMPLATE


def test_hooks_code_is_staged_before_history_update():
    names = [step.get("name") for step in yaml.safe_load(ACTION.read_text())["runs"]["steps"]]
    assert names.index("Copy envgene packages to git_hooks") < names.index("Update history.log")


def test_committed_history_lists_every_shipped_file(staged_package):
    committed = _history(ROOT / TEMPLATE / "history.log")
    built = _history(staged_package / "history.log")

    assert built - committed == set(), "add these paths to history.log and keep them there after removal"


def test_hooks_code_is_shipped_without_bytecode(staged_package):
    shipped = {path.relative_to(staged_package).as_posix() for path in staged_package.rglob("*") if path.is_file()}

    assert "git_hooks/envgene/crypto/cli.py" in shipped
    assert not [path for path in shipped if "__pycache__" in path]


def test_hooks_ship_only_the_subpackages_the_hook_imports(staged_package):
    shipped = {path.name for path in (staged_package / "git_hooks/envgene").iterdir()}

    assert shipped == {"common", "files", "yaml", "crypto"}


def test_hooks_code_imports_only_from_git_hooks(staged_package):
    hooks = staged_package / "git_hooks"
    code = ("import sys, envgene.crypto.cli\n"
            "for name, module in sys.modules.items():\n"
            "    if name.startswith('envgene.') and getattr(module, '__file__', None):\n"
            "        print(module.__file__)")
    env = {**os.environ, "PYTHONPATH": str(hooks), "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run([sys.executable, "-c", code], cwd=hooks, env=env,
                            check=True, capture_output=True, text=True)
    loaded = [Path(line) for line in result.stdout.splitlines()]

    assert loaded
    assert [path for path in loaded if not path.is_relative_to(hooks)] == []
