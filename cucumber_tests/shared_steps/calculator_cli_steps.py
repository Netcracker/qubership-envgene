"""Step definitions for Calculator CLI BDD scenarios (UC-CC-DP-*, UC-CC-MR-*, UC-CC-HR-*, UC-CC-CR-*,
UC-CC-PM-*, UC-CC-GI-*, UC-CC-CP-*, UC-CC-DD-*).

All generic Given/When/Then steps come from shared_steps and are imported in test_calculator_cli.py.
"""
import json
from pathlib import Path
import re
import yaml

from pytest_bdd import given, then, parsers

from cucumber_tests.framework.workspace import EnvGeneWorkspace

# Production CLI entry point — present in the envgene Docker image under /module/
_PRODUCTION_CLI = "/module/scripts/utils/run_effective_set_cli.sh"

# mock-reg registry definition matching the purl in test SBOM files
_MOCK_REGISTRY = {
    "mock-reg": {
        "name": "mock-reg",
        "mavenConfig": {
            "targetSnapshot": "snapshot",
            "targetStaging": "staging",
            "targetRelease": "release",
            "repositoryDomainName": "http://localhost:8000/",
        },
    }
}


@given("the Calculator CLI prints text to standard output before and after the Effective Set")
def calculator_cli_prints_to_stdout(workspace: EnvGeneWorkspace) -> None:
    cli_wrapper = workspace.base_dir / "noisy_effective_set_cli.sh"
    cli_wrapper.write_text(
        "#!/bin/sh\n"
        "echo 'text before the Effective Set'\n"
        f"{_PRODUCTION_CLI} \"$@\"\n"
        "status=$?\n"
        "echo 'text after the Effective Set'\n"
        "exit $status\n",
        encoding="utf-8",
    )
    cli_wrapper.chmod(0o755)
    workspace.extra_env["EFFECTIVE_SET_CLI_PATH"] = str(cli_wrapper)


def _get_effective_set_dir(workspace):
    es_dir = (
        workspace.base_dir
        / "environments" / workspace.cluster_name / workspace.env_name
        / "effective-set" / "deployment"
    )
    assert es_dir.exists(), f"effective-set/deployment directory does not exist at {es_dir}"
    return es_dir


@then(parsers.parse('the effective set deployment parameters contain "{key_value}"'))
def effective_set_deployment_params_contain(workspace: EnvGeneWorkspace, key_value: str) -> None:
    es_dir = _get_effective_set_dir(workspace)
    found = False
    for params_file in es_dir.rglob("*.yaml"):
        if key_value in params_file.read_text(encoding="utf-8"):
            found = True
            break
    assert found, (
        f"'{key_value}' not found in any *.yaml under {es_dir}.\n"
        f"YAML files: {[str(p) for p in es_dir.rglob('*.yaml')]}"
    )


@then(parsers.parse('the effective set contains a generation id subdirectory for "{app_name}"'))
def effective_set_contains_generation_id_subdir(workspace: EnvGeneWorkspace, app_name: str) -> None:
    es_dir = _get_effective_set_dir(workspace)
    uuid_pattern = re.compile(
        r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.IGNORECASE
    )
    found = any(
        child.is_dir() and uuid_pattern.match(child.name)
        for app_dir in es_dir.rglob(app_name)
        if app_dir.is_dir()
        for child in app_dir.iterdir()
    )
    assert found, f"No UUID-named generation subdirectory found for app '{app_name}' under {es_dir}"


@then(parsers.parse('the effective set deployment parameters for "{app_name}" exist under version "{version}"'))
def effective_set_params_exist_under_version(workspace: EnvGeneWorkspace, app_name: str, version: str) -> None:
    es_dir = _get_effective_set_dir(workspace)
    found = any(
        (app_dir / version / "values").exists()
        for app_dir in es_dir.rglob(app_name)
        if app_dir.is_dir()
    )
    assert found, f"No version directory '{version}/values' found for app '{app_name}' under {es_dir}"


def _find_app_file(
    workspace: EnvGeneWorkspace,
    filename: str,
    app_name: str,
    namespace: str | None = None,
) -> Path:
    base = _get_effective_set_dir(workspace)
    if namespace is not None:
        base = base / namespace
    candidates = [
        path for path in base.rglob(filename)
        if app_name in path.parts
    ]
    assert candidates, (
        f"'{filename}' not found under application '{app_name}' in {base}.\n"
        f"Files present: {[str(p) for p in base.rglob('*.yaml')]}\n"
        f"STDOUT: {workspace.stdout}\nSTDERR: {workspace.stderr}"
    )
    return candidates[0]


@then(parsers.parse('the custom-params.yaml for application "{app_name}" has "{key_value}" at root, under global, and per-service'))
def custom_params_yaml_for_app_has_key_at_root_global_per_service(workspace: EnvGeneWorkspace, app_name: str, key_value: str):
    path = _find_app_file(workspace, "custom-params.yaml", app_name)
    content = path.read_text(encoding="utf-8")
    data = yaml.safe_load(content) or {}
    key, _, value = key_value.partition(":")
    expected = value.strip()
    key = key.strip()

    assert key in data, (f"Key '{key}' not found at root of {path}")
    assert data.get(key) == expected, (f"Expected '{key}: {expected}' at root, got {data.get(key)!r}")

    global_data = data.get("global")
    assert isinstance(global_data, dict), (f"'global' is missing or not a mapping in {path}")
    assert global_data.get(key) == expected, (
        f"Expected '{key}: {expected}' under global, got {global_data.get(key)!r}"
    )

    # Services = mappings appearing after global
    items = list(data.items())
    global_index = next(i for i, (name, _) in enumerate(items) if name == "global")
    services = {
        name: params for name, params in items[global_index + 1:]
        if isinstance(params, dict)
    }
    assert services, f"No per-service blocks found after 'global' in {path}"
    missing = [
        name for name, params in services.items()
        if params.get(key) != expected
    ]
    assert not missing, (
        f"Expected '{key}: {expected}' in every per-service block, but missing/wrong in: {missing}"
    )


@then(parsers.parse('the custom-params.yaml for application "{app_name}" has "{key_value}" under global'))
def custom_params_yaml_for_app_has_key_value_under_global(workspace: EnvGeneWorkspace, app_name: str, key_value: str):
    path = _find_app_file(workspace, "custom-params.yaml", app_name)
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    key, _, value = key_value.partition(":")
    global_data = data.get("global")
    assert isinstance(global_data, dict), f"'global' is missing or not a mapping in {path}"
    assert global_data.get(key.strip()) == value.strip(), (
        f"Expected '{key_value}' under global, got {global_data.get(key.strip())!r}"
    )


@then(parsers.parse('the custom-params.yaml for application "{app_name}" does not have "{key_value}" at root'))
def custom_params_yaml_for_app_does_not_have_key_value_at_root(workspace: EnvGeneWorkspace, app_name: str, key_value: str):
    path = _find_app_file(workspace, "custom-params.yaml", app_name)
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    key, _, value = key_value.partition(":")
    assert data.get(key.strip()) != value.strip(), (
        f"'{key_value}' unexpectedly found at root of {path}"
    )


@then(parsers.parse('the custom-params.yaml for application "{app_name}" has root key "{key}" aliasing global'))
def custom_params_yaml_for_app_has_root_key_aliasing_global(workspace: EnvGeneWorkspace, app_name: str, key: str):
    path = _find_app_file(workspace, "custom-params.yaml", app_name)
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    global_data = data.get("global")
    assert isinstance(global_data, dict), f"'global' is missing or not a mapping in {path}"
    assert key in data, f"Root key '{key}' not found in {path}"
    assert data[key] is global_data, (
        f"Root key '{key}' does not alias the global mapping in {path}"
    )


@then(parsers.parse('the custom-params.yaml for application "{app_name}" contains "{key_value}"'))
def custom_params_yaml_for_app_contains(workspace: EnvGeneWorkspace, app_name: str, key_value: str):
    path = _find_app_file(workspace, "custom-params.yaml", app_name)
    assert key_value in path.read_text(encoding="utf-8"), (
        f"'{key_value}' not found in {path}"
    )


@then(parsers.parse('the custom-params.yaml for application "{app_name}" in namespace "{namespace}" contains "{key_value}"'))
def custom_params_yaml_for_app_in_namespace_contains(workspace: EnvGeneWorkspace, app_name: str, namespace: str, key_value: str):
    path = _find_app_file(workspace, "custom-params.yaml", app_name, namespace)
    assert key_value in path.read_text(encoding="utf-8"), (
        f"'{key_value}' not found in {path}"
    )


@then(parsers.parse('the custom-params.yaml for application "{app_name}" in namespace "{namespace}" does not contain "{key_value}"'))
def custom_params_yaml_for_app_in_namespace_does_not_contain(workspace: EnvGeneWorkspace, app_name: str, namespace: str, key_value: str):
    path = _find_app_file(workspace, "custom-params.yaml", app_name, namespace)
    assert key_value not in path.read_text(encoding="utf-8"), (
        f"'{key_value}' unexpectedly found in {path}"
    )


@then(parsers.parse('the collision-credentials.yaml for application "{app_name}" contains key "{key}"'))
def collision_credentials_yaml_for_app_contains_key(workspace: EnvGeneWorkspace, app_name: str, key: str):
    path = _find_app_file(workspace, "collision-credentials.yaml", app_name)
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    assert key in data, (
        f"Key '{key}' not found in {path}. Available keys: {list(data.keys())}"
    )


@then(parsers.parse('the custom-params.yaml for application "{app_name}" keeps the per-service entry for "{service}"'))
def custom_params_yaml_for_app_keeps_per_service_entry(workspace: EnvGeneWorkspace, app_name: str, service: str) -> None:
    custom_params_path = _find_app_file(workspace, "custom-params.yaml", app_name)
    data = yaml.safe_load(custom_params_path.read_text(encoding="utf-8")) or {}
    assert service in data and isinstance(data[service], dict), (
        f"Per-service key '{service}' missing or not a mapping in {custom_params_path}.\n"
        f"Top-level keys: {list(data.keys())}"
    )


def _es_root(workspace: EnvGeneWorkspace):
    return workspace.base_dir / "environments" / workspace.cluster_name / workspace.env_name / "effective-set"


@then(parsers.parse('the effective set deployment parameters do not contain "{key_value}"'))
def effective_set_deployment_params_do_not_contain(workspace: EnvGeneWorkspace, key_value: str) -> None:
    es_dir = _es_root(workspace) / "deployment"
    assert es_dir.exists(), f"effective-set/deployment directory does not exist at {es_dir}"
    # credentials.yaml/collision-credentials.yaml are excluded: a sensitive value split out of
    # deployment-parameters.yaml is expected to land there, so an absence claim must not trip on it.
    offending = [
        p for p in es_dir.rglob("*.yaml")
        if "credentials" not in p.name and key_value in p.read_text(encoding="utf-8")
    ]
    assert not offending, f"'{key_value}' unexpectedly found in: {[str(p) for p in offending]}"


@then(parsers.parse('the effective set context "{context}" exists'))
def effective_set_context_exists(workspace: EnvGeneWorkspace, context: str) -> None:
    ctx_dir = _es_root(workspace) / context
    assert ctx_dir.is_dir(), f"effective-set/{context} directory does not exist at {ctx_dir}"


@then(parsers.parse('the effective set context "{context}" does not exist'))
def effective_set_context_does_not_exist(workspace: EnvGeneWorkspace, context: str) -> None:
    ctx_dir = _es_root(workspace) / context
    assert not ctx_dir.exists(), f"effective-set/{context} unexpectedly exists at {ctx_dir}"


@then(parsers.parse('the effective set deployment credentials contain "{key_value}"'))
def effective_set_deployment_credentials_contain(workspace: EnvGeneWorkspace, key_value: str) -> None:
    es_dir = _es_root(workspace) / "deployment"
    assert es_dir.exists(), f"effective-set/deployment directory does not exist at {es_dir}"
    cred_files = [p for p in es_dir.rglob("credentials.yaml")]
    found = any(key_value in workspace.get_decrypted_text(p) for p in cred_files)
    assert found, (
        f"'{key_value}' not found in any credentials.yaml under {es_dir}.\n"
        f"credentials.yaml files: {[str(p) for p in cred_files]}"
    )


@then(parsers.parse('the effective set runtime parameters file contains "{key_value}"'))
def effective_set_runtime_parameters_file_contains(workspace: EnvGeneWorkspace, key_value: str) -> None:
    es_dir = _es_root(workspace) / "runtime"
    assert es_dir.exists(), f"effective-set/runtime directory does not exist at {es_dir}"
    param_files = list(es_dir.rglob("parameters.yaml"))
    found = any(key_value in p.read_text(encoding="utf-8") for p in param_files)
    assert found, (
        f"'{key_value}' not found in any parameters.yaml under {es_dir}.\n"
        f"parameters.yaml files: {[str(p) for p in param_files]}"
    )


@then('the effective set runtime context has no credentials file')
def effective_set_runtime_has_no_credentials(workspace: EnvGeneWorkspace) -> None:
    es_dir = _es_root(workspace) / "runtime"
    cred_files = list(es_dir.rglob("credentials.yaml"))
    assert not cred_files, f"runtime credentials.yaml files exist: {[str(p) for p in cred_files]}"


@then(parsers.parse('the effective set pipeline credentials contain "{key_value}"'))
def effective_set_pipeline_credentials_contain(workspace: EnvGeneWorkspace, key_value: str) -> None:
    path = _es_root(workspace) / "pipeline" / "credentials.yaml"
    assert key_value in workspace.get_decrypted_text(path), (
        f"'{key_value}' not found in {path}.\n"
        f"STDOUT: {workspace.stdout}\nSTDERR: {workspace.stderr}"
    )


@then(parsers.parse('the effective set pipeline parameters contain "{key_value}"'))
def effective_set_pipeline_params_contain(workspace: EnvGeneWorkspace, key_value: str) -> None:
    path = _es_root(workspace) / "pipeline" / "parameters.yaml"
    assert path.exists(), f"effective-set/pipeline/parameters.yaml does not exist at {path}"
    content = path.read_text(encoding="utf-8")
    assert key_value in content, f"'{key_value}' not found in {path}.\nContents: {content}"


@then(parsers.parse('the effective set pipeline parameters do not contain "{key_value}"'))
def effective_set_pipeline_params_do_not_contain(workspace: EnvGeneWorkspace, key_value: str) -> None:
    path = _es_root(workspace) / "pipeline" / "parameters.yaml"
    workspace.assert_file_exists(path)
    assert key_value not in path.read_text(encoding="utf-8"), (
        f"'{key_value}' unexpectedly found in {path}"
    )


@then(parsers.parse('the effective set runtime parameters contain "{key_value}"'))
def effective_set_runtime_params_contain(workspace: EnvGeneWorkspace, key_value: str) -> None:
    es_dir = _es_root(workspace) / "runtime"
    assert es_dir.exists(), f"effective-set/runtime directory does not exist at {es_dir}"
    yaml_files = list(es_dir.rglob("*.yaml"))
    found = any(key_value in p.read_text(encoding="utf-8") for p in yaml_files)
    assert found, (
        f"'{key_value}' not found in any *.yaml under {es_dir}.\n"
        f"YAML files: {[str(p) for p in yaml_files]}\n"
        f"Contents: {[(str(p), p.read_text(encoding='utf-8')) for p in yaml_files]}"
    )


@then(parsers.parse(
    '"{key}" is present in "{collision_file}" and absent from the root of "{source_file}"'))
def collision_key_moved(workspace: EnvGeneWorkspace, key: str, collision_file: str, source_file: str) -> None:
    es_dir = _es_root(workspace) / "deployment"
    assert es_dir.exists(), f"effective-set/deployment directory does not exist at {es_dir}"
    collision_paths = list(es_dir.rglob(collision_file))
    assert collision_paths, f"No {collision_file} found under {es_dir}"
    found_in_collision = False
    for cpath in collision_paths:
        collision_data = yaml.safe_load(cpath.read_text(encoding="utf-8")) or {}
        if key in collision_data:
            found_in_collision = True
            spath = cpath.parent / source_file
            source_data = (yaml.safe_load(spath.read_text(encoding="utf-8")) or {}) if spath.exists() else {}
            # NOTE: the root of deployment-parameters.yaml legitimately has a top-level key
            # named after every service (its own parameter section, see calculator-cli.md),
            # so "test-app" as a bare *key* is always present there when a service is named
            # "test-app" - that's unrelated to collision handling. What must actually be
            # absent from the root is the *scalar* colliding value itself.
            assert source_data.get(key) != collision_data[key], (
                f"'{key}' expected removed from the root of {spath} after moving to the "
                f"collision file, but the same scalar value {collision_data[key]!r} is still there"
            )
            break
    assert found_in_collision, f"'{key}' not found in any {collision_file} under {es_dir}"


@then(parsers.parse('the value of "{key}" is identical across all effective set files'))
def value_identical_across_all_files(workspace: EnvGeneWorkspace, key: str) -> None:
    es_dir = _es_root(workspace)
    assert es_dir.exists(), f"effective-set directory does not exist at {es_dir}"
    pattern = re.compile(rf'^\s*{re.escape(key)}\s*:\s*(.+?)\s*(?:#.*)?$')
    values_by_file = {}
    for yaml_path in es_dir.rglob("*.yaml"):
        for line in yaml_path.read_text(encoding="utf-8").splitlines():
            m = pattern.match(line)
            if m:
                values_by_file[str(yaml_path)] = m.group(1).strip().strip('"\'')
                break
    assert values_by_file, f"'{key}' not found in any file under {es_dir}"
    assert len(values_by_file) >= 2, (
        f"'{key}' was found in only one file, so 'identical across all files' is trivially true "
        f"and proves nothing: {values_by_file}"
    )
    distinct = set(values_by_file.values())
    assert len(distinct) == 1, f"'{key}' has differing values across files: {values_by_file}"


@then('the effective set deployment parameters are sorted alphabetically')
def effective_set_deployment_params_sorted(workspace: EnvGeneWorkspace) -> None:
    es_dir = _es_root(workspace) / "deployment"
    assert es_dir.exists(), f"effective-set/deployment directory does not exist at {es_dir}"
    checked = 0
    for params_path in es_dir.rglob("deployment-parameters.yaml"):
        data = yaml.safe_load(params_path.read_text(encoding="utf-8")) or {}
        if not isinstance(data, dict) or not data:
            continue
        checked += 1
        # "global" is a reserved aggregate section (collision-avoidance home for image params
        # that collide with a service name), not an ordinary parameter - it is excluded from the
        # ordering check the same way per-service-parameters (a separate directory) would be.
        keys = [k for k in data.keys() if k != "global"]
        assert keys == sorted(keys), f"Top-level keys not sorted alphabetically in {params_path}: {keys}"
    assert checked, f"No non-empty deployment-parameters.yaml found under {es_dir}"



@then(parsers.parse('the effective set deployment parameters for namespace "{namespace}" contain "{key_value}"'))
def effective_set_ns_params_contain(workspace: EnvGeneWorkspace, namespace: str, key_value: str) -> None:
    ns_dir = _es_root(workspace) / "deployment" / namespace
    assert ns_dir.exists(), f"effective-set/deployment/{namespace} directory does not exist at {ns_dir}"
    found = any(key_value in p.read_text(encoding="utf-8") for p in ns_dir.rglob("*.yaml"))
    assert found, f"'{key_value}' not found in any *.yaml under {ns_dir}"


@then(parsers.parse('the effective set deployment parameters for namespace "{namespace}" do not contain "{key}"'))
def effective_set_ns_params_do_not_contain(workspace: EnvGeneWorkspace, namespace: str, key: str) -> None:
    ns_dir = _es_root(workspace) / "deployment" / namespace
    assert ns_dir.exists(), f"effective-set/deployment/{namespace} directory does not exist at {ns_dir}"
    offending = [
        p for p in ns_dir.rglob("*.yaml")
        if "credentials" not in p.name and key in p.read_text(encoding="utf-8")
    ]
    assert not offending, f"'{key}' unexpectedly found in: {[str(p) for p in offending]}"


def _sbom_dd_component(workspace: EnvGeneWorkspace, app_name: str) -> dict:
    app_dir = workspace.sboms_dir / app_name
    sboms = sorted(app_dir.glob("*.sbom.json"))
    assert sboms, (
        f"No SBOM was generated for '{app_name}' under {app_dir}. SBOM generation was skipped, so the "
        f"deploy descriptor was never downloaded and this scenario would assert on nothing."
    )
    bom = json.loads(sboms[0].read_text(encoding="utf-8"))
    return bom["metadata"]["component"]["components"][0]


@then(parsers.parse(
    'the SBOM for application "{app_name}" has deploy_context_layout property "{value}"'))
def sbom_has_deploy_context_layout(workspace: EnvGeneWorkspace, app_name: str, value: str) -> None:
    dd_component = _sbom_dd_component(workspace, app_name)
    properties = {p["name"]: p["value"] for p in dd_component.get("properties", [])}
    assert "deploy_context_layout" in properties, (
        f"SBOM of '{app_name}' has no deploy_context_layout property; found {sorted(properties)}"
    )
    assert properties["deploy_context_layout"] == value, (
        f"SBOM of '{app_name}' records deploy_context_layout={properties['deploy_context_layout']!r}, "
        f"expected {value!r}"
    )


def _deploy_descriptor(workspace: EnvGeneWorkspace, namespace: str, app_name: str) -> dict:
    path = _es_root(workspace) / "deployment" / namespace / app_name / "values" / "deploy-descriptor.yaml"
    assert path.exists(), f"deploy-descriptor.yaml does not exist for '{app_name}' at {path}"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@then(parsers.parse(
    'the deploy descriptor for application "{app_name}" in namespace "{namespace}" uses the compact layout'))
def deploy_descriptor_uses_compact_layout(workspace: EnvGeneWorkspace, app_name: str, namespace: str) -> None:
    descriptor = _deploy_descriptor(workspace, namespace, app_name)
    assert "deployDescriptor" not in descriptor, (
        f"compact layout must not repeat deployDescriptor at root; found {sorted(descriptor)}"
    )
    assert "deployDescriptor" in descriptor.get("global", {}), (
        f"compact layout must carry deployDescriptor under global; found {sorted(descriptor.get('global', {}))}"
    )
    for service_name in descriptor["global"]["deployDescriptor"]:
        service_block = descriptor.get(service_name)
        assert isinstance(service_block, dict), f"service '{service_name}' has no block in {sorted(descriptor)}"
        assert "deployDescriptor" not in service_block, (
            f"compact layout must not repeat deployDescriptor in service '{service_name}'"
        )
        assert "global" not in service_block, (
            f"compact layout must not repeat global in service '{service_name}'"
        )


@then(parsers.parse(
    'the deploy descriptor for application "{app_name}" in namespace "{namespace}" uses the full layout'))
def deploy_descriptor_uses_full_layout(workspace: EnvGeneWorkspace, app_name: str, namespace: str) -> None:
    descriptor = _deploy_descriptor(workspace, namespace, app_name)
    assert "deployDescriptor" in descriptor, (
        f"full layout must repeat deployDescriptor at root; found {sorted(descriptor)}"
    )
    assert "deployDescriptor" in descriptor.get("global", {}), (
        f"full layout must carry deployDescriptor under global; found {sorted(descriptor.get('global', {}))}"
    )
    for service_name in descriptor["global"]["deployDescriptor"]:
        service_block = descriptor.get(service_name)
        assert isinstance(service_block, dict), f"service '{service_name}' has no block in {sorted(descriptor)}"
        assert "deployDescriptor" in service_block, (
            f"full layout must repeat deployDescriptor in service '{service_name}'"
        )
        assert "global" in service_block, (
            f"full layout must repeat global in service '{service_name}'"
        )

