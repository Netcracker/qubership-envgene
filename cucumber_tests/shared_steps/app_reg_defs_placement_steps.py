import hashlib
import os
import shlex
from pathlib import Path

from pytest_bdd import given, then, parsers

from cucumber_tests.framework.workspace import EnvGeneWorkspace


def _root_folder(workspace: EnvGeneWorkspace, folder: str) -> Path:
    return workspace.base_dir / folder


def _env_folder(workspace: EnvGeneWorkspace, cluster: str, env: str, folder: str) -> Path:
    return workspace.builder.get_env_dir(cluster, env) / folder


def _assert_exact_files(path: Path, filenames: str) -> None:
    expected = set(filenames.split(",")) if filenames else set()
    assert path.is_dir(), f"Folder {path} does not exist"
    actual = {f.name for f in path.iterdir() if f.is_file()}
    assert actual == expected, (
        f"Folder '{path}' mismatch.\n  Expected: {sorted(expected)}\n  Actual:   {sorted(actual)}"
    )


def _assert_absent(path: Path) -> None:
    assert not path.exists(), f"Folder {path} should not exist, found: {sorted(p.name for p in path.iterdir())}"


def _snapshot_definitions(workspace: EnvGeneWorkspace) -> dict[str, str]:
    root = workspace.base_dir
    snapshot: dict[str, str] = {}
    for path in root.glob("appdefs/*"):
        snapshot[str(path.relative_to(root).as_posix())] = hashlib.sha256(path.read_bytes()).hexdigest()
    for path in root.glob("regdefs/*"):
        snapshot[str(path.relative_to(root).as_posix())] = hashlib.sha256(path.read_bytes()).hexdigest()
    for path in root.glob("environments/*/*/AppDefs/*"):
        snapshot[str(path.relative_to(root).as_posix())] = hashlib.sha256(path.read_bytes()).hexdigest()
    for path in root.glob("environments/*/*/RegDefs/*"):
        snapshot[str(path.relative_to(root).as_posix())] = hashlib.sha256(path.read_bytes()).hexdigest()
    return snapshot


@then(parsers.parse('the root "{folder}" folder contains exactly the files "{filenames}"'))
def root_folder_contains_exactly(workspace: EnvGeneWorkspace, folder: str, filenames: str) -> None:
    _assert_exact_files(_root_folder(workspace, folder), filenames)


@then(parsers.parse('the root "{folder}" folder does not exist'))
def root_folder_does_not_exist(workspace: EnvGeneWorkspace, folder: str) -> None:
    _assert_absent(_root_folder(workspace, folder))


@then(parsers.parse('the environment "{cluster}/{env}" "{folder}" folder contains exactly the files "{filenames}"'))
def env_folder_contains_exactly(workspace: EnvGeneWorkspace, cluster: str, env: str, folder: str, filenames: str) -> None:
    _assert_exact_files(_env_folder(workspace, cluster, env, folder), filenames)


@then(parsers.parse('the environment "{cluster}/{env}" "{folder}" folder does not exist'))
def env_folder_does_not_exist(workspace: EnvGeneWorkspace, cluster: str, env: str, folder: str) -> None:
    _assert_absent(_env_folder(workspace, cluster, env, folder))


@then(parsers.parse('the workspace file "{path}" contains "{text}"'))
def workspace_file_contains(workspace: EnvGeneWorkspace, path: str, text: str) -> None:
    file_path = workspace.base_dir / path
    assert file_path.is_file(), f"File {file_path} does not exist"
    content = file_path.read_text(encoding="utf-8")
    assert text.replace('"', "") in content.replace('"', ""), (
        f"'{text}' not found in {path}.\nContent:\n{content}"
    )


@then(parsers.parse('the exported variable "{variable}" points to "{relative_path}"'))
def exported_variable_points_to(workspace: EnvGeneWorkspace, variable: str, relative_path: str) -> None:
    dotenv = workspace.base_dir / "envgene-vars.env"
    assert dotenv.is_file(), f"File {dotenv} does not exist"
    variables: dict[str, str] = {}
    for line in dotenv.read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        if value:
            variables[key] = shlex.split(value)[0]
    assert variable in variables, f"'{variable}' is not exported. Exported: {sorted(variables)}"
    expected = os.path.normcase(os.path.normpath(str(workspace.base_dir / relative_path)))
    actual = os.path.normcase(os.path.normpath(variables[variable]))
    assert actual == expected, f"{variable}={variables[variable]!r}, expected {expected!r}"


@given('the definition folders are recorded as a baseline')
@then('the definition folders are recorded as a baseline')
def record_definition_folders_baseline(workspace: EnvGeneWorkspace) -> None:
    workspace.definitions_baseline = _snapshot_definitions(workspace)


@then('the definition folders are unchanged from the baseline')
def definition_folders_unchanged_from_baseline(workspace: EnvGeneWorkspace) -> None:
    actual = _snapshot_definitions(workspace)
    assert actual == workspace.definitions_baseline, (
        f"Definition folders changed.\n  Expected: {workspace.definitions_baseline}\n  Actual:   {actual}"
    )
