from __future__ import annotations

import shutil
from pathlib import Path

from inventory_template_cli.__main__ import main

FIXTURES = Path(__file__).parent / "fixtures"
TARGET_ENV = Path("environments") / "target-cluster" / "new-env"
VALUES_DIR = Path("values") / "target-cluster" / "new-env"


def read_tree(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def prepare(tmp_path: Path) -> tuple[Path, Path, Path]:
    reference_env = tmp_path / "reference" / "environments" / "ref-cluster" / "ref-env"
    workspace = tmp_path / "workspace"
    target_repo = tmp_path / "target"
    shutil.copytree(FIXTURES / "reference", tmp_path / "reference")
    shutil.copytree(FIXTURES / "workspace", workspace)
    (target_repo / "environments" / "target-cluster").mkdir(parents=True)
    assert main(["generate-inventory-template", "--env", str(reference_env), "--workspace", str(workspace)]) == 0
    return reference_env, workspace, target_repo


def generate_env(target_repo: Path, workspace: Path) -> int:
    return main(["generate-env", "--env", str(target_repo / TARGET_ENV), "--workspace", str(workspace)])


def test_generate_env_creates_new_environment_with_inventory_values(tmp_path: Path) -> None:
    _, workspace, target_repo = prepare(tmp_path)

    assert generate_env(target_repo, workspace) == 0

    assert read_tree(target_repo) == read_tree(FIXTURES / "expected-target")


def test_generate_env_does_not_apply_inventory_values_to_keep_parameters(tmp_path: Path) -> None:
    _, workspace, target_repo = prepare(tmp_path)

    assert generate_env(target_repo, workspace) == 0

    paramset = (target_repo / TARGET_ENV / "Inventory" / "parameters" / "bss-tuning.yml").read_text(encoding="utf-8")
    assert "replicas: 2" in paramset
    assert "apiUrl: \"https://bss.new-env.target.example.com/api\"" in paramset


def test_generate_env_rerun_changes_nothing(tmp_path: Path) -> None:
    _, workspace, target_repo = prepare(tmp_path)
    assert generate_env(target_repo, workspace) == 0
    first_run = read_tree(target_repo)

    assert generate_env(target_repo, workspace) == 0

    assert read_tree(target_repo) == first_run


def test_generate_env_keeps_value_set_in_environment(tmp_path: Path) -> None:
    _, workspace, target_repo = prepare(tmp_path)
    assert generate_env(target_repo, workspace) == 0
    paramset_path = target_repo / TARGET_ENV / "Inventory" / "parameters" / "bss-tuning.yml"
    paramset_path.write_text(
        paramset_path.read_text(encoding="utf-8").replace(
            "https://bss.new-env.target.example.com/api", "https://manual.example.com/api"
        ),
        encoding="utf-8",
    )

    assert generate_env(target_repo, workspace) == 0

    assert "https://manual.example.com/api" in paramset_path.read_text(encoding="utf-8")


def test_init_values_rerun_keeps_values_set_by_hand(tmp_path: Path) -> None:
    _, workspace, target_repo = prepare(tmp_path)
    before = read_tree(workspace / VALUES_DIR)

    assert main(["init-values", "--env", str(target_repo / TARGET_ENV), "--workspace", str(workspace)]) == 0

    assert read_tree(workspace / VALUES_DIR) == before


def test_generate_env_fails_on_credentials_in_inventory_values(tmp_path: Path) -> None:
    _, workspace, target_repo = prepare(tmp_path)
    credentials_values = workspace / VALUES_DIR / "credentials" / "bss-creds.yml"
    credentials_values.parent.mkdir()
    credentials_values.write_text("apiVersion: v1\n", encoding="utf-8")

    assert generate_env(target_repo, workspace) != 0

    assert read_tree(target_repo) == {}
