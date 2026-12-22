"""Every module of the envgene packages and of scripts/ imports.

A broken import in a module that no other test loads would otherwise show up only in the pipeline run.
"""
import importlib
import pkgutil
import sys
from pathlib import Path

import envgene
import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
NOT_IMPORTABLE = {
    "pipeline.pipeline_manager": "dead module, imports `orchestrator` that is not on PYTHONPATH",
    "report": "a script that runs on import",
}
LINUX_ONLY = "fcntl"


def _envgene_modules() -> list[str]:
    return [module.name for module in pkgutil.walk_packages(envgene.__path__, "envgene.")]


def _scripts_modules() -> list[str]:
    modules = []
    for path in sorted(SCRIPTS.rglob("*.py")):
        relative = path.relative_to(SCRIPTS)
        if relative.parts[0] == "tests" or path.name == "conftest.py":
            continue
        modules.append(".".join(relative.with_suffix("").parts).removesuffix(".__init__"))
    return modules


def test_envgene_modules_are_found():
    assert "envgene.crypto.cli" in _envgene_modules()


@pytest.mark.parametrize("name", _envgene_modules() + [m for m in _scripts_modules() if m not in NOT_IMPORTABLE])
def test_module_imports(name):
    try:
        importlib.import_module(name)
    except ModuleNotFoundError as error:
        if error.name == LINUX_ONLY and sys.platform == "win32":
            pytest.skip(f"{LINUX_ONLY} is Linux-only")
        raise
