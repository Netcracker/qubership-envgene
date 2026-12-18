from pathlib import Path

from envgene_linter.helmcat.generate_helm_parameter_catalog import parse_solution_descriptors
from envgene_linter.solution_descriptor import descriptor_paths


def _write(directory: Path, name: str, body: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(body, encoding="utf-8")
    return path


def test_applications_list_without_schema_version_is_a_solution_descriptor(tmp_path):
    path = _write(
        tmp_path,
        "sd.yaml",
        "applications:\n"
        "  - version: resource-inventory:feature-unm-224581-20260413.150928-1\n"
        "    deployPostfix: ndo\n",
    )
    requests = parse_solution_descriptors([path])
    assert [(item.name, item.version, item.deploy_postfixes) for item in requests] == [
        ("resource-inventory", "feature-unm-224581-20260413.150928-1", ("ndo",)),
    ]


def test_full_and_delta_descriptors_are_read_together(tmp_path):
    folder = tmp_path / "solution-descriptor"
    full = _write(
        folder,
        "sd.yaml",
        "applications:\n"
        "  - version: resource-inventory:feature-1\n"
        "    deployPostfix: ndo\n",
    )
    delta = _write(
        folder,
        "delta_sd.yaml",
        "applications:\n"
        "  - version: oss.common.packages:release-2025.4\n"
        "    deployPostfix: ndo\n",
    )
    requests = parse_solution_descriptors([full, delta])
    assert [(item.name, item.version) for item in requests] == [
        ("oss.common.packages", "release-2025.4"),
        ("resource-inventory", "feature-1"),
    ]


def test_each_environment_keeps_its_own_application_version(tmp_path):
    folder = tmp_path / "solution-descriptor"
    older = _write(
        folder,
        "env01-sd.yaml",
        "applications:\n"
        "  - version: Cloud-Core:release-2024.4-9.8.0-20250519.175028-99-RELEASE\n"
        "    deployPostfix: core\n",
    )
    newer = _write(
        folder,
        "env02-sd.yaml",
        "applications:\n"
        "  - version: Cloud-Core:release-2024.4-9.8.0-20250826.104757-177-RELEASE\n"
        "    deployPostfix: portal\n",
    )
    requests = parse_solution_descriptors([older, newer])
    assert [(item.name, item.version, item.deploy_postfixes) for item in requests] == [
        ("Cloud-Core", "release-2024.4-9.8.0-20250519.175028-99-RELEASE", ("core",)),
        ("Cloud-Core", "release-2024.4-9.8.0-20250826.104757-177-RELEASE", ("portal",)),
    ]


def test_schema_version_is_ignored(tmp_path):
    path = _write(
        tmp_path,
        "sd.yml",
        "version: 2.0\n"
        "type: solutionDeploy\n"
        "applications:\n"
        "  - version: Cloud-Core:9.24.1\n"
        "    deployPostfix: core\n",
    )
    requests = parse_solution_descriptors([path])
    assert [(item.name, item.version, item.deploy_postfixes) for item in requests] == [
        ("Cloud-Core", "9.24.1", ("core",)),
    ]


def test_yaml_and_yml_descriptors_are_found(tmp_path):
    environment = tmp_path / "environments" / "demo-cluster" / "demo-env"
    folder = environment / "Inventory" / "solution-descriptor"
    _write(folder, "sd.yml", "applications: []\n")
    _write(folder, "delta_sd.yaml", "applications: []\n")
    _write(folder, "notes.txt", "applications: []\n")
    found = [path.name for path in descriptor_paths(environment)]
    assert found == ["delta_sd.yaml", "sd.yml"]
