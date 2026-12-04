"""Build the PLACE-13 catalog from Solution Descriptors found in the instance."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from .diagnostics import record_execution_error
from .model import RepoIndex
from .solution_descriptor import descriptor_paths


CATALOG_REPORT_DIRNAME = "envgene-linter-helm-parameter-catalog"
_CATALOG_SUFFIXES = {".yaml", ".yml"}


def solution_descriptor_paths(index: RepoIndex) -> list[Path]:
    paths: list[Path] = []
    for env in index.environments:
        paths.extend(descriptor_paths(env.path))
    return paths


def catalog_from_instance(index: RepoIndex) -> Path | None:
    """Download Helm charts for the found descriptors and return their catalog directory."""
    descriptors = solution_descriptor_paths(index)
    if not descriptors:
        return None
    output: Path | None = None
    cache: Path | None = None
    try:
        output = Path(tempfile.mkdtemp(prefix="envgene-linter-catalog-"))
        cache = Path(tempfile.mkdtemp(prefix="envgene-linter-charts-"))
        _generate_catalogs(
            descriptors,
            output,
            cache,
            _definition_directory(index.root, "AppDefs"),
            _definition_directory(index.root, "RegDefs"),
        )
    except KeyboardInterrupt:
        _discard(output)
        _discard(cache)
        raise
    except (Exception, SystemExit) as exc:
        record_execution_error(index, "PLACE-13", exc)
        _discard(output)
        _discard(cache)
        return None
    _discard(cache)
    return output


def publish_catalog(source: Path | None, root: Path) -> Path | None:
    """Copy catalog YAML files next to the check reports. Remove a stale copy when this run has none."""
    destination = (root / CATALOG_REPORT_DIRNAME).resolve()
    if source is None or not source.is_dir():
        _discard(destination)
        return None
    source = source.resolve()
    if source == destination:
        return destination
    files = sorted(
        path for path in source.iterdir() if path.is_file() and path.suffix in _CATALOG_SUFFIXES
    )
    if not files:
        _discard(destination)
        return None
    staging = destination.with_name(f".{destination.name}.tmp")
    _discard(staging)
    staging.mkdir(parents=True)
    try:
        for path in files:
            shutil.copy2(path, staging / path.name)
        _discard(destination)
        staging.rename(destination)
    except Exception:
        _discard(staging)
        raise
    return destination


def release_temporary_catalog(path: Path | None) -> None:
    _discard(path)


def _discard(path: Path | None) -> None:
    if path is not None:
        shutil.rmtree(path, ignore_errors=True)


def _generator_module():
    from .helmcat import generate_helm_parameter_catalog as generator

    return generator


def _generate_catalogs(
    descriptors: list[Path],
    output: Path,
    cache: Path,
    appdefs: Path | None,
    regdefs: Path | None,
) -> list[Path]:
    return _generator_module().generate_catalogs(descriptors, output, cache, appdefs, regdefs)


def _definition_directory(root: Path, name: str) -> Path | None:
    found = [
        path
        for path in root.rglob(name)
        if path.is_dir() and not any(part.startswith(".") for part in path.relative_to(root).parts)
    ]
    if not found:
        return None

    def weight(path: Path) -> int:
        return len(list(path.glob("*.yaml"))) + len(list(path.glob("*.yml")))

    return max(found, key=weight)
