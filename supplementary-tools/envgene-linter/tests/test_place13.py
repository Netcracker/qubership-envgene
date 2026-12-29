from pathlib import Path

from envgene_linter.connections import compute_connections
from envgene_linter.discovery import build_index
from envgene_linter.effective import compute
from envgene_linter.engine import run_check
from envgene_linter.html_report import render_html
from envgene_linter.model import Action
from envgene_linter.report import render
from envgene_linter.rules.place13 import check

ROOT = Path(__file__).resolve().parent.parent / "testdata" / "rules" / "place13"
CATALOG = ROOT / "helm-parameter-catalog"
DEMO_SD = "environments/demo-cluster/demo-env/Inventory/solution-descriptor/sd.yaml"
OTHER_SD = "environments/demo-cluster/other-env/Inventory/solution-descriptor/sd.yaml"


def _findings(repo: Path):
    return _findings_from(repo, CATALOG)


def _findings_from(repo: Path, catalog: Path):
    index = build_index(repo)
    full = {env.full_name: compute(index, env) for env in index.environments}
    return check(index, full, compute_connections(index), catalog)


def test_fixture_covers_each_place13_outcome():
    findings = _findings(ROOT / "instance")
    seen = {(item.scope, item.key, item.action, item.path.name) for item in findings}
    assert seen == {
        ("demo-cluster/demo-env", "config.message", Action.FIX, "cloud-deploy.yml"),
        ("demo-cluster/demo-env", "extra.note", Action.FIX, "cloud-deploy.yml"),
        ("demo-cluster/demo-env", "config.path", Action.FIX, "records-deploy.yml"),
        ("demo-cluster/demo-env", "config.path", Action.REVIEW, "cloud-deploy.yml"),
        ("demo-cluster/demo-env", "legacyFlag", Action.REVIEW, "cloud-deploy.yml"),
        ("demo-cluster/demo-env, demo-cluster/other-env", "role", Action.REVIEW, "shared-deploy.yml"),
        ("demo-cluster/demo-env", "missing-schema", Action.REVIEW, "gamma-deploy.yml"),
    }
    assert not any(item.key in {"replicaCount", "traceToken", "CLOUD_API_HOST"} for item in findings)


def test_shared_review_names_environments_and_the_local_owner():
    findings = _findings(ROOT / "instance")
    shared = [item for item in findings if item.path.name == "shared-deploy.yml"]
    assert len(shared) == 1
    item = shared[0]
    assert item.scope == "demo-cluster/demo-env, demo-cluster/other-env"
    assert (
        "**role** is in the schema of **sample-alpha**, described in the solution descriptors "
        f"**{DEMO_SD}** and **{OTHER_SD}**."
    ) in item.message
    assert "This file is used by **demo-cluster/demo-env** and **demo-cluster/other-env**." in item.message
    assert "Value: **shared**" in item.message
    assert "(application) does not accept" not in item.message
    assert (
        "Add **role** to a ParameterSet for **sample-alpha** in namespace **records** "
        "in each environment, and remove it from this file."
    ) in item.hint
    assert "prefix plus" not in item.hint
    assert "PLACE-13" not in item.hint
    page = render_html(shared, ROOT / "instance")
    assert "<em>role</em>" in page
    assert "<em>demo-cluster/demo-env</em>" in page
    assert "<br>" in page
    assert "**" not in page


def test_missing_schema_names_the_service_and_does_not_name_the_rule():
    findings = _findings(ROOT / "instance")
    grouped = [item for item in findings if item.key == "missing-schema"]
    assert len(grouped) == 1
    item = grouped[0]
    assert item.path.name == "gamma-deploy.yml"
    assert item.message == (
        "**sample-gamma:1.0.1** was downloaded, but **sample-notes** has no values.schema.json. "
        "The check will not produce results for this application."
    )
    assert "**note**" not in item.message
    assert "**role**" not in item.message
    assert "Value:" not in item.message
    assert "(application)" not in item.message
    assert "(service)" not in item.message
    assert "PLACE-13" not in item.message
    assert "PLACE-13" not in item.hint
    assert item.hint == (
        "No Approval Required\n"
        "\n"
        "Action: Record `sample-notes` as having no `values.schema.json`, and mark the 2 parameters "
        "reaching it (application **sample-gamma**) as not assessable. No schema is created or inferred.\n"
        "\n"
        "Outcome: Recorded. No files changed."
    )
    page = render_html([item], ROOT / "instance")
    assert "gamma-deploy.yml" in page
    assert "gamma-deploy.yml (2)" not in page
    assert "<em>sample-gamma:1.0.1</em>" in page
    assert "<em>sample-notes</em>" in page
    assert "chip-ai" in page
    assert "<code>sample-notes</code>" in page
    assert "No schema is created or inferred." in page
    assert "**" not in page


def _solution_descriptor(root: Path, env: str, versions: list[str]) -> None:
    directory = root / "environments" / "cluster-a" / env / "Inventory" / "solution-descriptor"
    directory.mkdir(parents=True)
    lines = ['version: "2.1"', "type: solutionDeploy", "applications:"]
    for version in versions:
        lines.append(f"  - version: {version}")
        lines.append("    deployPostfix: records")
    (directory / "sd.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _catalog(directory: Path, name: str, version: str, services: list[str]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    listed = "\n".join(
        f"  - serviceName: {service}\n    reason: values.schema.json not found" for service in services
    )
    text = (
        "schemaVersion: 1\n"
        "application:\n"
        f"  name: {name}\n"
        f'  version: "{version}"\n'
        f"  appVersion: {name}:{version}\n"
        "supportedParameters: []\n"
        "unresolvedServices:\n"
        f"{listed}\n"
    )
    (directory / f"{name}.yaml").write_text(text, encoding="utf-8")


def test_missing_schema_card_names_each_application_once(repo):
    repo.env("cluster-a", "env-notes", deploy={"cloud": ["app-deploy"]})
    repo.env("cluster-a", "env-new", deploy={"cloud": ["app-deploy"]})
    repo.env_paramset("cluster-a", "env-notes", "app-deploy", {"replicaCount": "2", "extraFlag": "yes"})
    repo.env_paramset("cluster-a", "env-new", "app-deploy", {"replicaCount": "2", "extraFlag": "yes"})
    _solution_descriptor(repo.root, "env-notes", ["sample-gamma:1.0.1"])
    _solution_descriptor(repo.root, "env-new", ["sample-gamma:1.0.1", "sample-delta:1.0.1"])
    catalog = repo.root / "catalog"
    _catalog(catalog, "sample-gamma", "1.0.1", ["sample-queue", "sample-notes"])
    _catalog(catalog, "sample-delta", "1.0.1", ["sample-invoices"])
    findings = _findings_from(repo.root, catalog)
    grouped = [item for item in findings if item.key == "missing-schema"]
    assert len(grouped) == 1
    item = grouped[0]
    assert item.scope == "cluster-a/env-new, cluster-a/env-notes"
    assert item.message == (
        "**sample-delta:1.0.1** was downloaded, but **sample-invoices** has no values.schema.json. "
        "The check will not produce results for this application.\n"
        "**sample-gamma:1.0.1** was downloaded, but **sample-notes** and **sample-queue** "
        "have no values.schema.json. The check will not produce results for this application."
    )
    assert item.hint == (
        "No Approval Required\n"
        "\n"
        "Action: Record `sample-invoices`, `sample-notes`, and `sample-queue` as having no "
        "`values.schema.json`, and mark the 4 parameters reaching them "
        "(applications **sample-delta** and **sample-gamma**) as not assessable. "
        "No schema is created or inferred.\n"
        "\n"
        "Outcome: Recorded. No files changed."
    )
    assert "replicaCount" not in item.message
    assert "extraFlag" not in item.message
    assert item.message.count("sample-gamma:1.0.1") == 1
    notes = "environments/cluster-a/env-notes/Inventory/solution-descriptor/sd.yaml"
    new = "environments/cluster-a/env-new/Inventory/solution-descriptor/sd.yaml"
    assert [loc.path.name for loc in item.file_locations()] == ["sd.yaml", "sd.yaml"]
    page = render_html([item], repo.root)
    assert notes in page
    assert new in page
    assert "app-deploy.yml" not in page
    assert "(1)" not in page
    assert "<br>" in page
    assert "**" not in page


def test_missing_schema_card_keeps_an_application_absent_from_the_catalog(repo):
    repo.env("cluster-a", "env-notes", deploy={"cloud": ["env-specific-param"]})
    repo.env_paramset("cluster-a", "env-notes", "env-specific-param", {"replicaCount": "2"})
    _solution_descriptor(repo.root, "env-notes", ["sample-gamma:1.0.1", "sample-site:1.0.1"])
    catalog = repo.root / "catalog"
    _catalog(catalog, "sample-gamma", "1.0.1", ["sample-notes"])
    findings = _findings_from(repo.root, catalog)
    grouped = [item for item in findings if item.key == "missing-schema"]
    assert len(grouped) == 1
    item = grouped[0]
    assert "sample-gamma:1.0.1" in item.message
    assert (
        "**sample-site:1.0.1** is not in the Helm parameter catalog. "
        "The check will not produce results for this application."
    ) in item.message
    assert "replicaCount" not in item.message
    assert "Record `sample-notes` as having no `values.schema.json`" in item.hint
    assert "application **sample-gamma**" in item.hint
    assert "Record `sample-site:1.0.1` as absent from the Helm parameter catalog." in item.hint
    assert "No catalog entry is created." in item.hint
    assert "No schema is created or inferred." in item.hint
    assert not any(finding.key == "absent-catalog" for finding in findings)


def test_priority_conflict_names_both_places_and_values():
    findings = _findings(ROOT / "instance")
    item = next(item for item in findings if item.key == "config.path" and item.action is Action.REVIEW)
    assert (
        "**config.path** is in the schema of **sample-alpha**, described in the solution descriptor "
        f"**{DEMO_SD}**."
    ) in item.message
    assert "It is also set in two places, with different values:" in item.message
    assert "- Cloud: **cloud-deploy.yml** = **wide**" in item.message
    assert "- Namespace **records**: **records-deploy.yml** = **narrow**" in item.message
    assert [loc.path.name for loc in item.file_locations()] == ["cloud-deploy.yml", "records-deploy.yml"]
    assert (
        "Move **config.path** onto a ParameterSet for **sample-alpha** in namespace **records**, "
        "and choose which value to keep."
    ) in item.hint
    assert "prefix plus" not in item.hint


def test_rejected_key_names_the_value_and_the_choice():
    findings = _findings(ROOT / "instance")
    item = next(item for item in findings if item.key == "legacyFlag")
    assert item.action is Action.REVIEW
    assert "No application accepts **legacyFlag**." in item.message
    assert "Value: **true**" in item.message
    assert "does not accept" not in item.message
    assert item.hint == (
        "User Approval Required\n"
        "\n"
        "Proposed action: Remove `legacyFlag` (value `true`) at line 10 of cloud-deploy.yml.\n"
        "\n"
        "Outcome: Awaiting approval. No file changed."
    )
    page = render_html([item], ROOT / "instance")
    assert "chip-approval" in page
    assert "<code>legacyFlag</code>" in page
    assert "<code>true</code>" in page
    assert '<span class="file">cloud-deploy.yml</span>' in page
    assert "**" not in page
    assert "does not delete" not in item.hint


def test_move_hint_names_the_accepting_application():
    findings = _findings(ROOT / "instance")
    item = next(item for item in findings if item.key == "extra.note")
    assert (
        "**extra.note** is in the schema of **sample-beta**, described in the solution descriptor "
        f"**{DEMO_SD}**."
    ) in item.message
    assert "Value: **hello**" in item.message
    assert "(application) does not accept" not in item.message
    assert "Add **extra.note** to **sample-beta-deploy.yml**, and remove it from this file." in item.hint
    assert "prefix plus" not in item.hint


def test_equal_copies_name_both_files_and_the_existing_parameterset():
    findings = _findings(ROOT / "instance")
    item = next(item for item in findings if item.key == "config.message")
    assert (
        "**config.message** is in the schema of **sample-alpha**, described in the solution descriptor "
        f"**{DEMO_SD}**."
    ) in item.message
    assert "The same value **catalog** is set in both files." in item.message
    assert [loc.path.name for loc in item.file_locations()] == ["cloud-deploy.yml", "records-deploy.yml"]
    assert (
        "Add **config.message** to **sample-alpha-deploy.yml** for **sample-alpha** "
        "in namespace **records**, and remove it from both files."
    ) in item.hint
    assert "prefix plus" not in item.hint


def test_environment_without_solution_descriptor_is_left_unchecked(tmp_path):
    inventory = tmp_path / "environments" / "demo-cluster" / "demo-env" / "Inventory"
    inventory.mkdir(parents=True)
    (inventory / "env_definition.yml").write_text(
        "inventory:\n  environmentName: demo-env\nenvTemplate:\n  name: composite\n",
        encoding="utf-8",
    )
    catalog = tmp_path / "catalog"
    catalog.mkdir()
    result = run_check(tmp_path, helm_parameter_catalog=catalog)
    assert "PLACE-13" not in result.not_applicable_rules
    assert not any(item.rule == "PLACE-13" for item in result.findings)
    assert not any(item.rule == "PLACE-13" for item in result.skipped_checks)


def test_solution_descriptor_yml_is_checked(tmp_path):
    inventory = tmp_path / "environments" / "demo-cluster" / "demo-env" / "Inventory"
    descriptor = inventory / "solution-descriptor"
    descriptor.mkdir(parents=True)
    (inventory / "env_definition.yml").write_text(
        "inventory:\n  environmentName: demo-env\nenvTemplate:\n  name: composite\n",
        encoding="utf-8",
    )
    (descriptor / "sd.yml").write_text("version: '2.1'\n", encoding="utf-8")
    catalog = tmp_path / "catalog"
    catalog.mkdir()
    result = run_check(tmp_path, helm_parameter_catalog=catalog)
    assert any(
        item.rule == "PLACE-13" and item.reason == "solution descriptor has no applications list"
        for item in result.skipped_checks
    )


def test_each_environment_uses_its_own_application_version(tmp_path):
    catalog = tmp_path / "catalog"
    catalog.mkdir()
    (catalog / "cloud-core-old.yaml").write_text(
        "application:\n  name: Cloud-Core\n  version: old\nsupportedParameters:\n  - RETENTION\n",
        encoding="utf-8",
    )
    (catalog / "cloud-core-new.yaml").write_text(
        "application:\n  name: Cloud-Core\n  version: new\nsupportedParameters: []\n",
        encoding="utf-8",
    )
    for name, version in (("old-env", "old"), ("new-env", "new")):
        inventory = tmp_path / "environments" / "demo-cluster" / name / "Inventory"
        descriptor = inventory / "solution-descriptor"
        parameters = inventory / "parameters"
        descriptor.mkdir(parents=True)
        parameters.mkdir()
        (inventory / "env_definition.yml").write_text(
            f"inventory:\n  environmentName: {name}\n"
            "envTemplate:\n  name: composite\n"
            "  envSpecificParamsets:\n    cloud:\n      - cloud-deploy\n",
            encoding="utf-8",
        )
        (descriptor / "sd.yaml").write_text(
            f"applications:\n  - version: Cloud-Core:{version}\n    deployPostfix: core\n",
            encoding="utf-8",
        )
        (parameters / "cloud-deploy.yml").write_text(
            "name: cloud-deploy\nparameters:\n  RETENTION: 7\n",
            encoding="utf-8",
        )
    result = run_check(tmp_path, helm_parameter_catalog=catalog)
    found = {(item.scope, item.key) for item in result.findings if item.rule == "PLACE-13"}
    assert ("demo-cluster/new-env", "RETENTION") in found
    assert ("demo-cluster/old-env", "RETENTION") not in found


def test_headerless_descriptor_and_delta_are_passed_to_the_catalog(tmp_path, monkeypatch):
    inventory = tmp_path / "environments" / "demo-cluster" / "demo-env" / "Inventory"
    descriptor = inventory / "solution-descriptor"
    descriptor.mkdir(parents=True)
    (inventory / "env_definition.yml").write_text(
        "inventory:\n  environmentName: demo-env\nenvTemplate:\n  name: composite\n",
        encoding="utf-8",
    )
    (descriptor / "sd.yaml").write_text(
        "applications:\n  - version: sample-alpha:1.0.2\n    deployPostfix: records\n",
        encoding="utf-8",
    )
    (descriptor / "delta_sd.yaml").write_text(
        "applications:\n  - version: sample-beta:1.0.2\n    deployPostfix: records\n",
        encoding="utf-8",
    )
    seen = {}

    def fake_generate(descriptors, output, cache, appdefs, regdefs):
        seen["descriptors"] = [path.name for path in descriptors]
        (output / "sample-alpha.yaml").write_text(
            "application:\n  name: sample-alpha\nsupportedParameters: []\n",
            encoding="utf-8",
        )
        return [output / "sample-alpha.yaml"]

    monkeypatch.setattr("envgene_linter.helm_catalog._generate_catalogs", fake_generate)
    result = run_check(tmp_path)
    assert seen["descriptors"] == ["delta_sd.yaml", "sd.yaml"]
    assert "PLACE-13" not in result.not_applicable_rules
    assert not any(item.rule == "PLACE-13" for item in result.skipped_checks)


def test_found_solution_descriptor_builds_a_catalog_without_the_flag(tmp_path, monkeypatch):
    inventory = tmp_path / "environments" / "demo-cluster" / "demo-env" / "Inventory"
    descriptor = inventory / "solution-descriptor"
    descriptor.mkdir(parents=True)
    (inventory / "env_definition.yml").write_text(
        "inventory:\n  environmentName: demo-env\nenvTemplate:\n  name: composite\n",
        encoding="utf-8",
    )
    (descriptor / "sd.yml").write_text(
        "version: '2.1'\ntype: solutionDeploy\napplications:\n  - version: sample-alpha:1.0.2\n",
        encoding="utf-8",
    )
    seen = {}

    def fake_generate(descriptors, output, cache, appdefs, regdefs):
        seen["descriptors"] = [path.name for path in descriptors]
        (output / "sample-alpha.yaml").write_text(
            "application:\n  name: sample-alpha\nsupportedParameters: []\n",
            encoding="utf-8",
        )
        return [output / "sample-alpha.yaml"]

    monkeypatch.setattr("envgene_linter.helm_catalog._generate_catalogs", fake_generate)
    result = run_check(tmp_path)
    assert seen["descriptors"] == ["sd.yml"]
    assert "PLACE-13" not in result.not_applicable_rules
    assert not any(item.rule == "PLACE-13" for item in result.skipped_checks)


def test_solution_descriptor_runs_place13():
    result = run_check(ROOT / "instance", helm_parameter_catalog=CATALOG)
    assert "PLACE-13" not in result.not_applicable_rules
    assert any(item.rule == "PLACE-13" for item in result.findings)


def test_early_rules_run_and_report_in_priority_order(tmp_path, monkeypatch):
    inventory = tmp_path / "environments" / "demo-cluster" / "demo-env" / "Inventory"
    inventory.mkdir(parents=True)
    (inventory / "env_definition.yml").write_text(
        "inventory:\n  environmentName: demo-env\nenvTemplate:\n  name: composite\n",
        encoding="utf-8",
    )
    catalog = tmp_path / "catalog"
    catalog.mkdir()
    order = []

    def record(rule):
        def run(*_args, **_kwargs):
            order.append(rule)
            return []

        return run

    for rule in ("PLACE-4", "PLACE-13", "PLACE-12", "PLACE-6", "PLACE-8", "PLACE-10"):
        monkeypatch.setattr(
            "envgene_linter.engine.check_" + rule.lower().replace("-", ""),
            record(rule),
        )
    result = run_check(tmp_path, helm_parameter_catalog=catalog)
    assert order[:6] == ["PLACE-4", "PLACE-13", "PLACE-12", "PLACE-6", "PLACE-8", "PLACE-10"]
    text = render(result.findings, not_applicable_rules=result.not_applicable_rules)
    positions = [text.index(f"\n{rule}\n") for rule in order[:6][1:]]
    assert positions == sorted(positions)
    assert text.index("PLACE-4\n") < positions[0]


def test_missing_catalog_marks_place13_not_applicable(tmp_path):
    (tmp_path / "environments" / "demo-cluster" / "demo-env" / "Inventory").mkdir(parents=True)
    (tmp_path / "environments" / "demo-cluster" / "demo-env" / "Inventory" / "env_definition.yml").write_text(
        "inventory:\n  environmentName: demo-env\nenvTemplate:\n  name: composite\n",
        encoding="utf-8",
    )
    result = run_check(tmp_path)
    assert result.not_applicable_rules == ("PLACE-13",)
    assert not any(item.rule == "PLACE-13" for item in result.findings)
