"""The envgene-* distributions share the `envgene` and `envgene.core` namespace packages (PEP 420).

An `__init__.py` in one of them turns the directory into a regular package, and then the modules that the other
distributions install under the same name stop being importable.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DISTRIBUTIONS = sorted(path for path in (ROOT / "modules").glob("envgene-*") if (path / "envgene").is_dir())
NAMESPACES = ("envgene", "envgene/core")


def test_envgene_distributions_are_found():
    assert len(DISTRIBUTIONS) >= 8


@pytest.mark.parametrize("distribution", DISTRIBUTIONS, ids=lambda path: path.name)
@pytest.mark.parametrize("namespace", NAMESPACES)
def test_shared_namespace_has_no_init(distribution, namespace):
    assert not (distribution / namespace / "__init__.py").exists()


def test_shared_modules_are_owned_by_one_distribution():
    owners: dict[str, list[str]] = {}
    for distribution in DISTRIBUTIONS:
        for module in (distribution / "envgene").rglob("*.py"):
            owners.setdefault(module.relative_to(distribution).as_posix(), []).append(distribution.name)
    assert {path: names for path, names in owners.items() if len(names) > 1} == {}
