from __future__ import annotations

import shutil
from pathlib import Path

import yaml

from inventory_template.__main__ import main
from inventory_template.models import ENVGENE_NULL_VALUE as N
from inventory_template.template_rules import template_descriptions

FIXTURES = Path(__file__).parent / "fixtures"
NAME = "bss-business"
TARGET_ENV = Path("environments") / "target-cluster" / "new-env"
FOLDER = Path("templates") / "inventory_templates" / NAME
VALUES_FILE = FOLDER / "values" / "new-env.yml"


def read_tree(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def prepare(tmp_path: Path) -> tuple[Path, Path, Path]:
    reference_env = tmp_path / "reference" / "environments" / "ref-cluster" / "ref-env"
    template_repo = tmp_path / "template-repo"
    target_repo = tmp_path / "target"
    shutil.copytree(FIXTURES / "reference", tmp_path / "reference")
    shutil.copytree(FIXTURES / "template-repo", template_repo)
    (target_repo / "environments" / "target-cluster").mkdir(parents=True)
    assert main(["generate-inventory-template", "--env", str(reference_env), "--template-repo", str(template_repo),
                 "--name", NAME]) == 0
    return reference_env, template_repo, target_repo


def generate_env(target_repo: Path, template_repo: Path) -> int:
    return main(["generate-env", "--env", str(target_repo / TARGET_ENV), "--template-repo", str(template_repo),
                 "--name", NAME])


def test_generate_env_creates_new_environment_with_inventory_values(tmp_path: Path) -> None:
    _, template_repo, target_repo = prepare(tmp_path)

    assert generate_env(target_repo, template_repo) == 0

    assert read_tree(target_repo) == read_tree(FIXTURES / "expected-target")


def test_generate_env_does_not_apply_inventory_values_to_keep_parameters(tmp_path: Path) -> None:
    _, template_repo, target_repo = prepare(tmp_path)
    values_file = template_repo / VALUES_FILE
    values_file.write_text(values_file.read_text(encoding="utf-8").replace(
        "        apiUrl:", "        replicas: 5\n        apiUrl:"), encoding="utf-8")

    assert generate_env(target_repo, template_repo) == 0

    paramset = (target_repo / TARGET_ENV / "Inventory" / "parameters" / "bss-tuning.yml").read_text(encoding="utf-8")
    assert "replicas: 2" in paramset
    assert "apiUrl: \"https://bss.new-env.target.example.com/api\"" in paramset


def test_generate_env_rerun_changes_nothing(tmp_path: Path) -> None:
    _, template_repo, target_repo = prepare(tmp_path)
    assert generate_env(target_repo, template_repo) == 0
    first_run = read_tree(target_repo)

    assert generate_env(target_repo, template_repo) == 0

    assert read_tree(target_repo) == first_run


def test_generate_env_keeps_value_set_in_environment(tmp_path: Path) -> None:
    _, template_repo, target_repo = prepare(tmp_path)
    assert generate_env(target_repo, template_repo) == 0
    paramset_path = target_repo / TARGET_ENV / "Inventory" / "parameters" / "bss-tuning.yml"
    paramset_path.write_text(
        paramset_path.read_text(encoding="utf-8").replace(
            "https://bss.new-env.target.example.com/api", "https://manual.example.com/api"
        ),
        encoding="utf-8",
    )

    assert generate_env(target_repo, template_repo) == 0

    assert "https://manual.example.com/api" in paramset_path.read_text(encoding="utf-8")


def test_init_values_rerun_keeps_values_set_by_hand(tmp_path: Path) -> None:
    _, template_repo, _ = prepare(tmp_path)
    before = (template_repo / VALUES_FILE).read_text(encoding="utf-8")

    assert main(["init-values", "--template-repo", str(template_repo), "--name", NAME, "--target-env", "new-env"]) == 0

    assert (template_repo / VALUES_FILE).read_text(encoding="utf-8") == before


def test_init_values_writes_only_require_parameters_with_descriptions(tmp_path: Path) -> None:
    _, template_repo, _ = prepare(tmp_path)

    assert main(["init-values", "--template-repo", str(template_repo), "--name", NAME, "--target-env", "qa-env"]) == 0

    text = (template_repo / FOLDER / "values" / "qa-env.yml").read_text(encoding="utf-8")
    values = yaml.safe_load(text)
    assert values["metadata"] == {"template": NAME, "env": "qa-env"}
    assert values["spec"]["paramSets"]["bss-tuning"] == {
        "parameters": {"apiUrl": N},
        "applications": [{"appName": "cloud-integration-platform", "parameters": {"DEFAULT_SECRET_ENABLED": N}}]}
    assert "credentials" not in values["spec"]
    assert "replicas" not in text
    assert "# Public API URL of the environment" in text


def test_init_values_adds_new_require_parameters_and_keeps_set_values(tmp_path: Path) -> None:
    _, template_repo, _ = prepare(tmp_path)
    template_file = template_repo / FOLDER / f"{NAME}.yml"
    template_file.write_text(template_file.read_text(encoding="utf-8").replace(
        '          replicas: 2', '          replicas: 2\n          newFlag: "envgeneNullValue"'), encoding="utf-8")

    assert main(["init-values", "--template-repo", str(template_repo), "--name", NAME, "--target-env", "new-env"]) == 0

    values = yaml.safe_load((template_repo / VALUES_FILE).read_text(encoding="utf-8"))
    assert values["spec"]["paramSets"]["bss-tuning"]["parameters"] == {
        "apiUrl": "https://bss.new-env.target.example.com/api", "newFlag": N}


def test_generate_env_fails_on_credentials_in_inventory_values(tmp_path: Path) -> None:
    _, template_repo, target_repo = prepare(tmp_path)
    values_file = template_repo / VALUES_FILE
    values_file.write_text(values_file.read_text(encoding="utf-8")
                           + "  credentials:\n    bss-creds:\n      db-admin:\n        data:\n"
                             "          password: secret\n", encoding="utf-8")

    assert generate_env(target_repo, template_repo) != 0

    assert read_tree(target_repo) == {}


def test_comment_inside_a_block_scalar_is_not_a_description():
    text = """spec:
  paramSets:
    - name: bss-tuning
      content:
        parameters:
          # Start script of the application
          SCRIPT: |
            echo start
            # not a description
          TIMEOUT: 30
"""

    descriptions = template_descriptions(text)

    assert descriptions == {("paramSets", "bss-tuning"): {("parameters", "SCRIPT"): "Start script of the application"}}
