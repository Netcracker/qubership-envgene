import json
import subprocess
import sys
from pathlib import Path

import pytest
from dpg.v1.internal.deployment_plan.models import DeployPlanEntity, GenerationType
from envgene.instance.deploy_plan import EnvgeneDeployPlan
from envgene.instance.effective_set import (ESGenerationContext, ES_DIR_NAME, ES_MAPPING_FILE, GenerationMode,
                                            PartialMergeMode, EXTERNAL_CREDENTIAL_DIR, EXTERNAL_CREDENTIAL_FILE)
from envgene.yaml.io import yaml_from_string as openYamlFromStr
from envgene.yaml.io import openYaml

from effective_set import effective_set_entrypoint
from envgene.crypto.cred_store import CredStore
from effective_set.effective_set_entrypoint import _run_deploy_plan_full, _run_deploy_plan_partial, _run_external_credential_provision_cli, \
    _run_reverse_merge, _resolve_generation_id, _save_es_app_dirs, _restore_saved_dirs, \
    _clear_uniq_for_version_dirs, run_gitlab_deploy_effective_set, \
    run_legacy_sd_effective_set as run_entrypoint
from envgene.yaml.io import write_yaml_file


PARAMETERS_CONTENT = '{"param": "value"}'
FULL_ENV_NAME = "cluster-01/env-01"
DP_1 = "deploy_postfix-1"
DP_2 = "deploy_postfix-2"
APP_1 = "app-1"
APP_2 = "app-2"
APP_VERSION = "1.0"
RUN_ID = "12345678-1234-5678-1234-567812345678"
OLD_RUN_ID = "11111111-1111-1111-1111-111111111111"


def entry(app: str, version: str, deploy_postfix: str, *, generation_type=GenerationType.UNIQ_FOR_APP,
          generation_id: str = "") -> DeployPlanEntity:
    return DeployPlanEntity(version=f"{app}:{version}", deployPostfix=deploy_postfix, namespace=deploy_postfix,
                             generationType=generation_type, generationId=generation_id)


def fake_plan(entries, dp_path=None):
    return EnvgeneDeployPlan(entities=entries, dp_path=dp_path)


def create_es_app_dirs(effective_set_dir: Path, deploy_postfix: str, app_name: str, generation_id: str = None):
    runtime_dir = effective_set_dir / ESGenerationContext.RUNTIME.value / deploy_postfix / app_name
    if generation_id:
        runtime_dir = runtime_dir / generation_id
    runtime_dir.mkdir(parents=True, exist_ok=True)
    (runtime_dir / "parameters.yaml").write_text(PARAMETERS_CONTENT)

    deployment_dir = effective_set_dir / ESGenerationContext.DEPLOYMENT.value / deploy_postfix / app_name
    if generation_id:
        deployment_dir = deployment_dir / generation_id
    deployment_values = deployment_dir / "values"
    deployment_values.mkdir(parents=True, exist_ok=True)
    (deployment_values / "parameters.yaml").write_text(PARAMETERS_CONTENT)


def create_es_cleanup_dir(effective_set_dir: Path, deploy_postfix: str) -> None:
    cleanup_dir = effective_set_dir / ESGenerationContext.CLEANUP.value / deploy_postfix
    cleanup_dir.mkdir(parents=True, exist_ok=True)
    (cleanup_dir / "parameters.yaml").write_text(PARAMETERS_CONTENT)


def mock_cli(monkeypatch, on_run=None):
    monkeypatch.setattr(effective_set_entrypoint, "_build_cli_cmd", lambda *a, **k: "fake_cmd")
    monkeypatch.setattr(
        effective_set_entrypoint.EnvgeneDeployPlan,
        "delta_path",
        staticmethod(lambda: Path("/tmp/delta-deploy-plan.yml")),
    )

    def fake_run(cmd):
        if on_run:
            on_run()

    monkeypatch.setattr(effective_set_entrypoint, "_run_cli", fake_run)


class TestRunDeployPlanPartial:
    @pytest.mark.unit
    def test_invokes_cli_with_delta_deploy_plan(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        delta_dp = tmp_path / "Inventory" / "delta-deploy-plan.yml"
        delta_dp.parent.mkdir(parents=True)
        delta_dp.write_text("- version: app-1:1.0\n")
        captured = {}

        def capture_build_cli(es_dir, env_name, deploy_plan_path=None):
            captured["deploy_plan_path"] = deploy_plan_path
            return "fake_cmd"

        monkeypatch.setattr(effective_set_entrypoint, "_build_cli_cmd", capture_build_cli)
        monkeypatch.setattr(effective_set_entrypoint, "_run_cli", lambda *a, **k: None)

        _run_deploy_plan_partial(es, FULL_ENV_NAME, fake_plan([entry(APP_1, APP_VERSION, DP_1)], dp_path=delta_dp))

        assert captured["deploy_plan_path"] == delta_dp

    @pytest.mark.unit
    @pytest.mark.parametrize("run", [_run_deploy_plan_partial, _run_deploy_plan_full])
    def test_invokes_cli_without_deploy_plan_when_plan_is_empty(self, tmp_path, monkeypatch, run):
        es = tmp_path / ES_DIR_NAME
        es.mkdir()
        dp = tmp_path / "Inventory" / "deploy-plan.yml"
        dp.parent.mkdir(parents=True)
        dp.write_text("[]\n")
        captured = {}

        def capture_build_cli(es_dir, env_name, deploy_plan_path=None):
            captured["deploy_plan_path"] = deploy_plan_path
            return "fake_cmd"

        monkeypatch.setattr(effective_set_entrypoint, "_build_cli_cmd", capture_build_cli)
        monkeypatch.setattr(effective_set_entrypoint, "_run_cli", lambda *a, **k: None)

        run(es, FULL_ENV_NAME, fake_plan([], dp_path=dp))

        assert captured["deploy_plan_path"] is None

    @pytest.mark.unit
    def test_topology_pipeline_deleted_before_cli(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        (es / ESGenerationContext.TOPOLOGY.value).mkdir(parents=True)
        (es / ESGenerationContext.PIPELINE.value).mkdir(parents=True)
        create_es_app_dirs(es, DP_1, APP_1)
        mock_cli(monkeypatch)

        _run_deploy_plan_partial(es, FULL_ENV_NAME, fake_plan([entry(APP_1, APP_VERSION, DP_1)]))

        assert not (es / ESGenerationContext.TOPOLOGY.value).exists()
        assert not (es / ESGenerationContext.PIPELINE.value).exists()

    @pytest.mark.unit
    def test_app_dir_deleted_before_cli(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1)
        mock_cli(monkeypatch)

        _run_deploy_plan_partial(es, FULL_ENV_NAME, fake_plan([entry(APP_1, APP_VERSION, DP_1)]))

        assert not (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1).exists()
        assert not (es / ESGenerationContext.DEPLOYMENT.value / DP_1 / APP_1).exists()

    @pytest.mark.unit
    def test_cleanup_ns_deleted_per_deploy_postfix(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        create_es_cleanup_dir(es, DP_1)
        create_es_cleanup_dir(es, DP_2)
        create_es_cleanup_dir(es, "dp-3")
        mock_cli(monkeypatch)

        _run_deploy_plan_partial(es, FULL_ENV_NAME, fake_plan([
            entry(APP_1, APP_VERSION, DP_1),
            entry(APP_2, APP_VERSION, DP_2),
        ]))

        assert not (es / ESGenerationContext.CLEANUP.value / DP_1).exists()
        assert not (es / ESGenerationContext.CLEANUP.value / DP_2).exists()
        assert (es / ESGenerationContext.CLEANUP.value / "dp-3").exists()


class TestRunDeployPlanFull:
    @pytest.mark.unit
    def test_deploy_removes_previous_cleaned_markers(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1)
        for context in (ESGenerationContext.DEPLOYMENT, ESGenerationContext.RUNTIME):
            (es / context.value / DP_1 / ".cleaned").touch()
        mock_cli(monkeypatch, on_run=lambda: create_es_app_dirs(es, DP_1, APP_1))

        _run_deploy_plan_full(es, FULL_ENV_NAME, fake_plan([entry(APP_1, APP_VERSION, DP_1)]))

        for context in (ESGenerationContext.DEPLOYMENT, ESGenerationContext.RUNTIME):
            assert not (es / context.value / DP_1 / ".cleaned").exists()
            assert (es / context.value / DP_1 / APP_1).is_dir()

    @pytest.mark.unit
    def test_wipes_effective_set_dir(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1)
        mock_cli(monkeypatch)

        _run_deploy_plan_full(es, FULL_ENV_NAME, fake_plan([entry(APP_1, APP_VERSION, DP_1)]))

        assert not (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1).exists()

    @pytest.mark.unit
    def test_uniq_for_run_survives_full_wipe(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1, generation_id=OLD_RUN_ID)
        mock_cli(monkeypatch, on_run=lambda: create_es_app_dirs(es, DP_1, APP_1, generation_id=RUN_ID))

        _run_deploy_plan_full(es, FULL_ENV_NAME, fake_plan([
            entry(APP_1, APP_VERSION, DP_1, generation_type=GenerationType.UNIQ_FOR_RUN, generation_id=RUN_ID),
        ]))

        assert (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1 / OLD_RUN_ID / "parameters.yaml").exists()
        assert (es / ESGenerationContext.DEPLOYMENT.value / DP_1 / APP_1 / OLD_RUN_ID / "values").exists()
        assert (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1 / RUN_ID / "parameters.yaml").exists()
        assert (es / ESGenerationContext.DEPLOYMENT.value / DP_1 / APP_1 / RUN_ID / "values").exists()

    @pytest.mark.unit
    def test_uniq_for_version_sibling_survives_full_wipe(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1, generation_id="1.0")
        mock_cli(monkeypatch, on_run=lambda: create_es_app_dirs(es, DP_1, APP_1, generation_id="2.0"))

        _run_deploy_plan_full(es, FULL_ENV_NAME, fake_plan([
            entry(APP_1, "2.0", DP_1, generation_type=GenerationType.UNIQ_FOR_VERSION),
        ]))

        assert (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1 / "1.0" / "parameters.yaml").exists()
        assert (es / ESGenerationContext.DEPLOYMENT.value / DP_1 / APP_1 / "1.0" / "values").exists()
        assert (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1 / "2.0" / "parameters.yaml").exists()

    @pytest.mark.unit
    def test_uniq_for_version_same_version_replaces_stale_content(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1, generation_id="1.0")
        stale_file = es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1 / "1.0" / "stale.yaml"
        stale_file.write_text(PARAMETERS_CONTENT)
        mock_cli(monkeypatch, on_run=lambda: create_es_app_dirs(es, DP_1, APP_1, generation_id="1.0"))

        _run_deploy_plan_full(es, FULL_ENV_NAME, fake_plan([
            entry(APP_1, "1.0", DP_1, generation_type=GenerationType.UNIQ_FOR_VERSION),
        ]))

        assert not stale_file.exists()
        assert (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1 / "1.0" / "parameters.yaml").exists()


class TestResolveGenerationId:
    @pytest.mark.unit
    def test_uniq_for_app_has_no_generation_id(self):
        assert _resolve_generation_id(entry(APP_1, APP_VERSION, DP_1)) is None

    @pytest.mark.unit
    def test_uniq_for_version_uses_version(self):
        e = entry(APP_1, "2.5", DP_1, generation_type=GenerationType.UNIQ_FOR_VERSION)
        assert _resolve_generation_id(e) == "2.5"

    @pytest.mark.unit
    def test_uniq_for_run_uses_generation_id(self):
        e = entry(APP_1, APP_VERSION, DP_1, generation_type=GenerationType.UNIQ_FOR_RUN, generation_id=RUN_ID)
        assert _resolve_generation_id(e) == RUN_ID


class TestClearUniqForVersionDirs:
    @pytest.mark.unit
    def test_clears_matching_version_only(self, tmp_path):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1, generation_id="1.0")
        create_es_app_dirs(es, DP_1, APP_1, generation_id="2.0")

        _clear_uniq_for_version_dirs(es, [
            entry(APP_1, "1.0", DP_1, generation_type=GenerationType.UNIQ_FOR_VERSION),
        ])

        assert not (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1 / "1.0").exists()
        assert (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1 / "2.0").exists()

    @pytest.mark.unit
    def test_uniq_for_run_not_cleared(self, tmp_path):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1, generation_id=RUN_ID)

        _clear_uniq_for_version_dirs(es, [
            entry(APP_1, APP_VERSION, DP_1, generation_type=GenerationType.UNIQ_FOR_RUN, generation_id=RUN_ID),
        ])

        assert (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1 / RUN_ID).exists()

    @pytest.mark.unit
    def test_uniq_for_app_not_cleared(self, tmp_path):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1)

        _clear_uniq_for_version_dirs(es, [entry(APP_1, APP_VERSION, DP_1)])

        assert (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1).exists()


class TestSaveNestedGenerationDirs:
    @pytest.mark.unit
    def test_uniq_for_run_saved_and_restored(self, tmp_path):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1)

        tmp_root, saved = _save_es_app_dirs(es, [
            entry(APP_1, APP_VERSION, DP_1, generation_type=GenerationType.UNIQ_FOR_RUN, generation_id=RUN_ID),
        ])
        assert not (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1).exists()

        _restore_saved_dirs(tmp_root, saved)
        assert (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1 / "parameters.yaml").exists()

    @pytest.mark.unit
    def test_uniq_for_version_also_saved(self, tmp_path):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1)

        tmp_root, saved = _save_es_app_dirs(es, [
            entry(APP_1, "1.0", DP_1, generation_type=GenerationType.UNIQ_FOR_VERSION),
        ])

        assert not (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1).exists()
        assert tmp_root is not None

    @pytest.mark.unit
    def test_uniq_for_app_not_saved(self, tmp_path):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1)

        tmp_root, saved = _save_es_app_dirs(es, [entry(APP_1, APP_VERSION, DP_1)])

        assert tmp_root is None
        assert saved == []


class TestRunReverseMerge:
    @pytest.mark.unit
    def test_removed_app_deleted_namespace_survives(self, tmp_path):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1)
        create_es_app_dirs(es, DP_1, APP_2)

        _run_reverse_merge(es, fake_plan([entry(APP_2, APP_VERSION, DP_1)]), fake_plan([entry(APP_1, APP_VERSION, DP_1)]))

        assert not (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_1).exists()
        assert not (es / ESGenerationContext.DEPLOYMENT.value / DP_1 / APP_1).exists()
        assert (es / ESGenerationContext.RUNTIME.value / DP_1 / APP_2).exists()
        assert (es / ESGenerationContext.RUNTIME.value / DP_1).exists()

    @pytest.mark.unit
    def test_namespace_emptied_deletes_whole_namespace(self, tmp_path):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1)
        create_es_cleanup_dir(es, DP_1)

        _run_reverse_merge(es, fake_plan([]), fake_plan([entry(APP_1, APP_VERSION, DP_1)]))

        assert not (es / ESGenerationContext.RUNTIME.value / DP_1).exists()
        assert not (es / ESGenerationContext.DEPLOYMENT.value / DP_1).exists()
        assert (es / ESGenerationContext.CLEANUP.value / DP_1).exists()

    @pytest.mark.unit
    def test_removes_emptied_namespace_from_mapping_files(self, tmp_path):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1)
        runtime_mapping_path = es / ESGenerationContext.RUNTIME.value / ES_MAPPING_FILE
        runtime_mapping_path.parent.mkdir(parents=True, exist_ok=True)
        write_yaml_file(runtime_mapping_path, {f"{DP_1}/{APP_1}": {"some": "mapping"}, "dp-3/app-3": {}})

        _run_reverse_merge(es, fake_plan([]), fake_plan([entry(APP_1, APP_VERSION, DP_1)]))

        mapping = openYaml(runtime_mapping_path, allow_default=True)
        assert f"{DP_1}/{APP_1}" not in mapping
        assert "dp-3/app-3" in mapping

    @pytest.mark.unit
    def test_removes_empty_namespace_from_deployment_runtime_mappings_only(self, tmp_path):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1)
        create_es_cleanup_dir(es, DP_1)
        cleanup_mapping_path = es / ESGenerationContext.CLEANUP.value / ES_MAPPING_FILE
        write_yaml_file(cleanup_mapping_path, {DP_1: "/cleanup/path"})

        _run_reverse_merge(es, fake_plan([]), fake_plan([entry(APP_1, APP_VERSION, DP_1)]))

        assert openYaml(cleanup_mapping_path, allow_default=True) == {DP_1: "/cleanup/path"}


class TestCleanupContextFlag:
    @pytest.mark.unit
    def test_legacy_sd_run_adds_cleanup_context_flag(self, tmp_path, monkeypatch):
        sd_dir = tmp_path / "solution-descriptor"
        sd_dir.mkdir()
        (sd_dir / "sd.yaml").write_text("applications: []\n")
        monkeypatch.setenv("PIPELINE_TYPE", "LEGACY")
        monkeypatch.setattr(effective_set_entrypoint, "get_sd_dir", lambda: sd_dir)

        command = effective_set_entrypoint._build_cli_cmd(tmp_path, FULL_ENV_NAME, None)

        assert "--generate-cleanup-context" in command

    @pytest.mark.unit
    def test_gitlab_run_does_not_add_cleanup_context_flag(self, tmp_path, monkeypatch):
        sd_dir = tmp_path / "solution-descriptor"
        sd_dir.mkdir()
        (sd_dir / "sd.yaml").write_text("applications: []\n")
        monkeypatch.setenv("PIPELINE_TYPE", "GITLAB_DEPLOY")
        monkeypatch.setattr(effective_set_entrypoint, "get_sd_dir", lambda: sd_dir)

        command = effective_set_entrypoint._build_cli_cmd(tmp_path, FULL_ENV_NAME, None)

        assert "--generate-cleanup-context" not in command

    @pytest.mark.unit
    def test_legacy_run_without_sd_does_not_add_cleanup_context_flag(self, tmp_path, monkeypatch):
        monkeypatch.setenv("PIPELINE_TYPE", "LEGACY")
        monkeypatch.setattr(effective_set_entrypoint, "get_sd_dir", lambda: tmp_path / "missing")

        command = effective_set_entrypoint._build_cli_cmd(tmp_path, FULL_ENV_NAME, None)

        assert "--generate-cleanup-context" not in command


def write_stale_runtime_credentials(effective_set_dir: Path, deploy_postfix: str, app_name: str,
                                    generation_id: str = None) -> Path:
    runtime_dir = effective_set_dir / ESGenerationContext.RUNTIME.value / deploy_postfix / app_name
    if generation_id:
        runtime_dir = runtime_dir / generation_id
    runtime_dir.mkdir(parents=True, exist_ok=True)
    stale = runtime_dir / "credentials.yaml"
    stale.write_text("password: stale-secret\n")
    return stale


class TestRemoveStaleRuntimeCredentials:
    @pytest.fixture(autouse=True)
    def env(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FULL_ENV_NAME", FULL_ENV_NAME)
        monkeypatch.setattr(effective_set_entrypoint, "get_current_env_dir_from_env_vars", lambda: tmp_path)
        monkeypatch.setattr(effective_set_entrypoint, "get_sd_dir", lambda: tmp_path)
        monkeypatch.setattr(effective_set_entrypoint, "_run_external_credential_provision_cli", lambda *a: None)

    @pytest.mark.unit
    def test_partial_generation_removes_stale_file_outside_delta(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_2, APP_2)
        stale = write_stale_runtime_credentials(es, DP_2, APP_2)
        deployment_creds = es / ESGenerationContext.DEPLOYMENT.value / DP_2 / APP_2 / "values" / "credentials.yaml"
        deployment_creds.write_text("password: deploy-secret\n")
        mock_cli(monkeypatch, on_run=lambda: create_es_app_dirs(es, DP_1, APP_1))

        class Ctx:
            es_generation_mode = GenerationMode.PARTIAL
            partial_merge_mode = PartialMergeMode.FORWARD
            deploy_plan = fake_plan([])
            deploy_plan_delta = fake_plan([entry(APP_1, APP_VERSION, DP_1)])

            def is_gitlab_deploy(self):
                return False

        run_entrypoint(Ctx())

        assert not stale.exists()
        assert (es / ESGenerationContext.RUNTIME.value / DP_2 / APP_2 / "parameters.yaml").exists()
        assert deployment_creds.exists()

    @pytest.mark.unit
    def test_gitlab_deploy_removes_stale_file(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1, generation_id=OLD_RUN_ID)
        stale = write_stale_runtime_credentials(es, DP_1, APP_1, generation_id=OLD_RUN_ID)
        mock_cli(monkeypatch, on_run=lambda: create_es_app_dirs(es, DP_1, APP_1, generation_id=RUN_ID))

        class Ctx:
            deploy_plan_delta = fake_plan([
                entry(APP_1, APP_VERSION, DP_1, generation_type=GenerationType.UNIQ_FOR_RUN, generation_id=RUN_ID),
            ])

        run_gitlab_deploy_effective_set(Ctx())

        assert not stale.exists()


class TestEffectiveSetEntrypointDispatch:
    @pytest.mark.unit
    def test_reverse_mode_calls_cleanup_not_generation(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        create_es_app_dirs(es, DP_1, APP_1)
        monkeypatch.setenv("FULL_ENV_NAME", FULL_ENV_NAME)
        monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
        monkeypatch.setattr(effective_set_entrypoint, "get_current_env_dir_from_env_vars", lambda: tmp_path)
        monkeypatch.setattr(effective_set_entrypoint, "get_sd_dir", lambda: tmp_path)

        called = {}
        monkeypatch.setattr(effective_set_entrypoint, "_run_reverse_merge",
                             lambda *a: called.setdefault("cleanup", True))
        monkeypatch.setattr(effective_set_entrypoint, "_run_deploy_plan_partial",
                             lambda *a: called.setdefault("partial", True))
        monkeypatch.setattr(effective_set_entrypoint, "_run_deploy_plan_full",
                             lambda *a: called.setdefault("full", True))

        class Ctx:
            deploy_plan = type("DP", (), {"entities": [entry(APP_1, APP_VERSION, DP_1)]})()
            deploy_plan_delta = type("DP", (), {"entities": []})()
            es_generation_mode = GenerationMode.PARTIAL
            partial_merge_mode = PartialMergeMode.REVERSE

            def is_gitlab_deploy(self):
                return False

        run_entrypoint(Ctx())

        assert called == {"cleanup": True}


class TestRunGitlabDeployEffectiveSet:
    @pytest.mark.unit
    def test_deploy_regenerates_from_delta_plan(self, tmp_path, monkeypatch):
        monkeypatch.setenv("FULL_ENV_NAME", FULL_ENV_NAME)
        monkeypatch.setenv("CI_PROJECT_DIR", str(tmp_path))
        monkeypatch.setattr(effective_set_entrypoint, "get_current_env_dir_from_env_vars", lambda: tmp_path)
        monkeypatch.setattr(effective_set_entrypoint, "get_sd_dir", lambda: tmp_path)

        called = {}
        monkeypatch.setattr(effective_set_entrypoint, "_run_deploy_plan_full",
                             lambda es_dir, env_name, deploy_plan: called.setdefault("deploy_plan", deploy_plan))

        delta_plan = fake_plan([entry(APP_1, APP_VERSION, DP_1)])

        class Ctx:
            deploy_plan_delta = delta_plan

            def is_clean(self):
                return False

        run_gitlab_deploy_effective_set(Ctx())

        assert called["deploy_plan"] is delta_plan


class TestExternalCredentialProvisioning:
    @pytest.mark.unit
    def test_skips_when_file_missing(self, tmp_path, monkeypatch):
        es = tmp_path
        called = {"run": False}
        monkeypatch.setattr(effective_set_entrypoint.ExternalCredProvisioner, "run", lambda *a, **k: called.__setitem__("run", True))

        _run_external_credential_provision_cli(es)

        assert called["run"] is False

    @pytest.mark.unit
    def test_skips_when_gate_is_set_to_skip(self, tmp_path, monkeypatch):
        es = tmp_path
        called = {"run": False}
        monkeypatch.setattr(effective_set_entrypoint.ExternalCredProvisioner, "run", lambda *a, **k: called.__setitem__("run", True))
        monkeypatch.setenv("EXTERNAL_CREDENTIAL_PROVISIONING", "skip")

        _run_external_credential_provision_cli(es)

        assert called["run"] is False

    @pytest.mark.unit
    def test_runs_provisioner_in_process(self, tmp_path, monkeypatch):
        es = tmp_path / ES_DIR_NAME
        context_file = es / EXTERNAL_CREDENTIAL_DIR / EXTERNAL_CREDENTIAL_FILE
        context_file.parent.mkdir(parents=True, exist_ok=True)
        context_file.write_text("{}")

        captured = {}
        original_init = effective_set_entrypoint.ExternalCredProvisioner.__init__

        def fake_init(self, context_path, dry_run=False):
            captured["context_path"] = context_path
            captured["dry_run"] = dry_run
            original_init(self, context_path=context_path, dry_run=dry_run)

        monkeypatch.setattr(effective_set_entrypoint.ExternalCredProvisioner, "__init__", fake_init)
        monkeypatch.setattr(effective_set_entrypoint.ExternalCredProvisioner, "run", lambda self: 0)

        _run_external_credential_provision_cli(es)

        assert captured["context_path"] == str(context_file)
        assert captured["dry_run"] is False


class TestRunCli:
    @pytest.fixture
    def env_creds_path(self, tmp_path, monkeypatch):
        monkeypatch.setattr(effective_set_entrypoint, "get_current_env_dir_from_env_vars", lambda: tmp_path)
        return tmp_path / "Credentials" / "credentials.yml"

    @pytest.fixture
    def store(self, env_creds_path, monkeypatch):
        store = CredStore([])
        store.put(env_creds_path, {"cred": {"type": "usernamePassword", "data": {"username": "u"}}})
        monkeypatch.setattr("envgene.crypto.cred_store._open_store", store)
        return store

    @pytest.fixture
    def fake_cli(self, tmp_path):
        def make(body):
            script = tmp_path / "fake_cli.py"
            script.write_text(
                "import json, sys\n"
                "creds_output = next(a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--creds-output='))\n"
                "stdin = sys.stdin.read()\n"
                "print('exec java -jar app.jar')\n"
                + body
            )
            return f"{sys.executable} {script}"
        return make

    @pytest.mark.unit
    @pytest.mark.skipif(sys.platform == "win32", reason="pass_fds and /dev/fd need POSIX")
    def test_passes_env_creds_as_stdin_and_stores_returned_files(self, store, env_creds_path, fake_cli):
        cmd = fake_cli(
            "with open(creds_output, 'w') as f:\n"
            "    json.dump({'es/cred.yml': {'stdin': stdin, 'big': 'x' * 200000}}, f)\n"
            "print('noise after json')\n"
        )

        effective_set_entrypoint._run_cli(cmd)

        returned = store.load_decrypted("es/cred.yml")
        assert openYamlFromStr(returned["stdin"]) == store.load_decrypted(env_creds_path)
        assert len(returned["big"]) == 200000

    @pytest.mark.unit
    @pytest.mark.skipif(sys.platform == "win32", reason="pass_fds and /dev/fd need POSIX")
    def test_env_without_creds_file_passes_empty_creds(self, env_creds_path, fake_cli, monkeypatch):
        store = CredStore([])
        monkeypatch.setattr("envgene.crypto.cred_store._open_store", store)
        cmd = fake_cli(
            "with open(creds_output, 'w') as f:\n"
            "    json.dump({'es/cred.yml': {'stdin': stdin}}, f)\n"
        )

        effective_set_entrypoint._run_cli(cmd)

        assert openYamlFromStr(store.load_decrypted("es/cred.yml")["stdin"]) == {}

    @pytest.mark.unit
    @pytest.mark.skipif(sys.platform == "win32", reason="pass_fds and /dev/fd need POSIX")
    def test_failed_cli_raises_and_puts_nothing(self, store, fake_cli):
        cmd = fake_cli("sys.exit(1)\n")

        with pytest.raises(subprocess.CalledProcessError):
            effective_set_entrypoint._run_cli(cmd)

        assert not store.exists("es/cred.yml")
