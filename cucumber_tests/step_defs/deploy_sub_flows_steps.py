"""Feature-specific step definitions for deploy-sub-flows.feature."""
from pytest_bdd import given, parsers, then
from cucumber_tests.framework.workspace import EnvGeneWorkspace
import yaml


@given(parsers.parse(
    'the pipeline parameter "SD_DATA" is set to a Solution Descriptor with '
    'deployPostfix "{deploy_postfix}" for "{app_version}"'))
def given_sd_data_as_solution_descriptor(
    workspace: EnvGeneWorkspace, deploy_postfix: str, app_version: str
):
    # Deliberately hardcodes SD_DATA (not a generic {param} placeholder) so this step's Gherkin
    # text cannot overlap with bgd_sub_flows_steps.given_application_versions_as_solution_descriptor,
    # which matches the same "... is set to a Solution Descriptor ..." phrasing for
    # APPLICATION_VERSIONS. process_sd.py's handle_sd() accepts inline SD content via SD_DATA,
    # parsed with load_json_or_yaml() - unlike APPLICATION_VERSIONS, which dpg resolves as a file
    # path (utils.is_file_path), so SD_DATA is written as inline YAML, not a file.
    sd_content = yaml.dump({
        "version": 2.2,
        "type": "solutionDeploy",
        "applications": [{"version": app_version, "deployPostfix": deploy_postfix}],
    })
    if not hasattr(workspace, "extra_env"):
        workspace.extra_env = {}
    workspace.extra_env["SD_DATA"] = sd_content


@then(parsers.parse('the effective set folder "{folder}" contains file "{filename}"'))
def then_effective_set_folder_contains_file(
    workspace: EnvGeneWorkspace, folder: str, filename: str
):
    file_path = (
        workspace.builder.get_env_dir(workspace.cluster_name, workspace.env_name)
        / "effective-set"
        / folder
        / filename
    )
    workspace.assert_file_exists(file_path)


@then(parsers.parse(
    'the delta deploy plan contains an entry for namespace "{namespace}" with version "{version}"'))
def then_delta_deploy_plan_has_entry(workspace: EnvGeneWorkspace, namespace: str, version: str):
    env_dir = workspace.builder.get_env_dir(workspace.cluster_name, workspace.env_name)
    plan_path = env_dir / "Inventory" / "delta-deploy-plan.yml"
    workspace.assert_file_exists(plan_path)
    entries = yaml.safe_load(plan_path.read_text(encoding="utf-8")) or []
    matches = [entry for entry in entries
               if entry.get("namespace") == namespace and entry.get("version") == version]
    assert matches, (
        f"No delta-deploy-plan.yml entry for namespace='{namespace}' version='{version}'. "
        f"Entries: {entries}"
    )


@then(parsers.parse('the SBOM directory "{app}" contains the file "{filename}"'))
def then_sbom_directory_contains_file(workspace: EnvGeneWorkspace, app: str, filename: str):
    sbom_path = workspace.sboms_dir / app / filename
    workspace.assert_file_exists(sbom_path)


@then(parsers.parse('the effective set cleanup mapping contains namespace "{namespace}"'))
def then_effective_set_cleanup_mapping_contains_namespace(
    workspace: EnvGeneWorkspace, namespace: str
):
    mapping_path = (
        workspace.builder.get_env_dir(workspace.cluster_name, workspace.env_name)
        / "effective-set"
        / "cleanup"
        / "mapping.yaml"
    )
    assert mapping_path.exists(), (
        f"Expected cleanup mapping at {mapping_path}.\n"
        f"STDOUT:\n{workspace.stdout}\nSTDERR:\n{workspace.stderr}"
    )
    mapping = yaml.safe_load(mapping_path.read_text(encoding="utf-8")) or {}
    assert namespace in mapping, (
        f"Expected namespace '{namespace}' as a key in cleanup/mapping.yaml, "
        f"got keys: {list(mapping)}.\n"
        f"STDOUT:\n{workspace.stdout}\nSTDERR:\n{workspace.stderr}"
    )


def _env_dir(workspace: EnvGeneWorkspace):
    return workspace.builder.get_env_dir(workspace.cluster_name, workspace.env_name)


def _read_yaml_list(path) -> list:
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or []) if path.is_file() else []


@given(parsers.parse(
    'the committed environment instance has namespace "{namespace}" for deployPostfix "{deploy_postfix}"'))
def given_committed_namespace(workspace: EnvGeneWorkspace, namespace: str, deploy_postfix: str):
    definition = _env_dir(workspace) / "Namespaces" / deploy_postfix / "namespace.yml"
    definition.parent.mkdir(parents=True, exist_ok=True)
    definition.write_text(yaml.safe_dump({"name": namespace}), encoding="utf-8")


def _solution_descriptor_path(workspace: EnvGeneWorkspace):
    return _env_dir(workspace) / "Inventory" / "solution-descriptor" / "sd.yaml"


@given(parsers.parse('the committed Solution Descriptor has "{version}" for deployPostfix "{deploy_postfix}"'))
def given_committed_sd_application(workspace: EnvGeneWorkspace, version: str, deploy_postfix: str):
    sd_path = _solution_descriptor_path(workspace)
    sd_path.parent.mkdir(parents=True, exist_ok=True)
    solution_descriptor = yaml.safe_load(sd_path.read_text(encoding="utf-8")) if sd_path.is_file() else {
        "version": "2.1", "type": "solutionDeploy", "deployMode": "composite", "applications": []}
    solution_descriptor["applications"].append({"version": version, "deployPostfix": deploy_postfix})
    sd_path.write_text(yaml.safe_dump(solution_descriptor, sort_keys=False), encoding="utf-8")


@then(parsers.parse('the committed Solution Descriptor lists only "{version}"'))
def then_committed_sd_lists_only(workspace: EnvGeneWorkspace, version: str):
    solution_descriptor = yaml.safe_load(_solution_descriptor_path(workspace).read_text(encoding="utf-8"))
    versions = [app["version"] for app in solution_descriptor["applications"]]
    assert versions == [version], f"Expected only '{version}' in sd.yaml, got {versions}"


@given(parsers.parse(
    'the saved deploy plan has "{version}" for deployPostfix "{deploy_postfix}" in namespace "{namespace}"'))
def given_saved_deploy_plan_entry(workspace: EnvGeneWorkspace, version: str, deploy_postfix: str, namespace: str):
    plan_path = _env_dir(workspace) / "Inventory" / "deploy-plan.yml"
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    entries = _read_yaml_list(plan_path)
    entries.append({"version": version, "deployPostfix": deploy_postfix, "namespace": namespace, "wave": 0,
                    "generationType": "UniqForApp", "generationId": ""})
    plan_path.write_text(yaml.safe_dump(entries, sort_keys=False), encoding="utf-8")


@given(parsers.parse('the saved deploy plan entry of "{version}" has generationType "{generation_type}"'))
def given_saved_deploy_plan_generation_type(workspace: EnvGeneWorkspace, version: str, generation_type: str):
    plan_path = _env_dir(workspace) / "Inventory" / "deploy-plan.yml"
    entries = _read_yaml_list(plan_path)
    matches = [entry for entry in entries if entry["version"] == version]
    assert matches, f"No saved deploy-plan.yml entry for '{version}', got {entries}"
    for entry in matches:
        entry["generationType"] = generation_type
    plan_path.write_text(yaml.safe_dump(entries, sort_keys=False), encoding="utf-8")


def _namespace_map(workspace: EnvGeneWorkspace) -> dict:
    map_path = _env_dir(workspace) / "Inventory" / "namespace-map.yml"
    workspace.assert_file_exists(map_path)
    return yaml.safe_load(map_path.read_text(encoding="utf-8")) or {}


@then(parsers.parse('the namespace map contains "{deploy_postfix}" as "{namespace}"'))
def then_namespace_map_has_postfix(workspace: EnvGeneWorkspace, deploy_postfix: str, namespace: str):
    namespace_map = _namespace_map(workspace)
    assert namespace_map.get(deploy_postfix) == namespace, (
        f"Expected namespace-map.yml['{deploy_postfix}'] == '{namespace}', got {namespace_map}")


@then(parsers.parse('the namespace map does not contain "{deploy_postfix}"'))
def then_namespace_map_lacks_postfix(workspace: EnvGeneWorkspace, deploy_postfix: str):
    namespace_map = _namespace_map(workspace)
    assert deploy_postfix not in namespace_map, (
        f"Expected no '{deploy_postfix}' in namespace-map.yml, got {namespace_map}")


@then(parsers.parse('the deploy plan has no entry for namespace "{namespace}"'))
def then_deploy_plan_has_no_namespace(workspace: EnvGeneWorkspace, namespace: str):
    entries = _read_yaml_list(_env_dir(workspace) / "Inventory" / "deploy-plan.yml")
    matches = [entry for entry in entries if entry.get("namespace") == namespace]
    assert not matches, f"Expected no deploy-plan.yml entry for namespace '{namespace}', found {matches}"


@then(parsers.parse('the deploy plan has exactly {count:d} entry for deployPostfix "{deploy_postfix}"'))
def then_deploy_plan_postfix_count(workspace: EnvGeneWorkspace, count: int, deploy_postfix: str):
    entries = _read_yaml_list(_env_dir(workspace) / "Inventory" / "deploy-plan.yml")
    matches = [entry for entry in entries if entry.get("deployPostfix") == deploy_postfix]
    assert len(matches) == count, f"Expected {count} entries for '{deploy_postfix}', got {matches}"


@then(parsers.parse(
    'the deploy plan lists only "{version}" with generationType "{generation_type}" for application "{app}"'))
def then_deploy_plan_lists_only(workspace: EnvGeneWorkspace, version: str, generation_type: str, app: str):
    entries = _read_yaml_list(_env_dir(workspace) / "Inventory" / "deploy-plan.yml")
    found = [(entry["version"], entry["generationType"]) for entry in entries
             if entry["version"].split(":")[0] == app]
    assert found == [(version, generation_type)], (
        f"Expected only '{version}' with '{generation_type}' for '{app}', got {found}")
