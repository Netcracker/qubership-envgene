# scripts — Single-Job Pipeline

This branch runs every pipeline job (build, passport, cred rotation, effective set generation, etc.) as **one process**, orchestrated by `pipeline/orchestrator.py::dispatch()`. For a single `ENV_NAMES` value, `dispatch()` calls `run_single_env_pipeline()`, which builds a `PipelineParametersHandler` from env vars and runs an ordered list of `PipelineStep` objects, each with `should_run(ctx)` / `execute(ctx)`; a step is skipped (logged) if `should_run` returns `False`. For multiple `ENV_NAMES` values, `dispatch()` writes parent dotenv and delegates to `multi_env_runner.fan_out()`, which runs one child `python -m pipeline.orchestrator` subprocess per environment in a Git worktree.

Job preparation runs before the orchestrator, in a separate process: `pipeline/bootstrap.py` (GitLab `before_script`,
GitHub Actions **EnvGene Execution** step). It calls `resolve_env_names()`,
`utils/handle_certs.py::configure_git_server_trust()`, `utils/sparse_checkout.py::run_sparse_checkout()` (skipped with
`IS_LOCAL_DEV_TEST_ENVGENE=true`, BDD), and in `finally` `utils/handle_certs.py::install_certificates()` - certificates
come after the checkout, because with GitLab `GIT_CHECKOUT: false` `configuration/certs/` exists only after it, and they
are installed even when an earlier step failed, so the Metrics Collector `job-start` can reach the collector.
`handle_certs` writes `GIT_SSL_CAINFO` and `REQUESTS_CA_BUNDLE` to `~/.bashrc`; the job sources it again before `job-start`
and the orchestrator. `bootstrap.py` imports only `envgene.*` from the `envgene-common` and `envgene-git` distributions,
so it starts in about 200 ms (`tests/pipeline/test_bootstrap.py` checks importing it pulls neither the heavy
`envgene.yaml`/`envgene.crypto`/`envgene.instance` layers nor `requests`, `ruyaml`, `jschon`). Then, in the main process (not in fan-out children), `dispatch()` calls `prepare_job()`:
`resolve_env_names()` (also derives `ENV_NAMES` from `CLUSTER_NAME` + `ENVIRONMENT_NAME`) and
`build_resolved_variables()` into `os.environ`. `PipelineParametersHandler` writes `REQUESTS_CA_BUNDLE` and the
`LOCAL_*` paths (`JOB_ENV_EXPORTS`) to `envgene-vars.env`, because `argocd-dpg` and `es-pusher` run after the
orchestrator in the same CI job and read them from the shell.

Steps, in order: `PassportStep` → `CredentialRotationStep` → `WarmupStep` (`GITLAB_DEPLOY` + `OPERATION_TYPE: BGD` + `BGD_OPERATION: warmup`) → `InventoryGenerationStep` → `SetTemplateVersionStep` → `AppregdefRenderStep` (`ENV_BUILDER` or `GITLAB_DEPLOY`) → `DeployPostfixNamespaceMapStep` (`OPERATION_TYPE: DEPLOY` — computes `ctx.namespace_by_deploy_postfix`) → `ProcessSdStep` → `ReconcileDeployPlanStep` (`OPERATION_TYPE: DEPLOY` — drops the entries of removed and renamed namespaces from `deploy-plan.yml`, and in `LEGACY` the applications of a removed namespace from `sd.yaml`) → `ProcessDeploymentPlanStep` (`GITLAB_DEPLOY`) → `EnvBuildStep` → `GenerateEffectiveSetStep` → `GitCommitStep` (`git_commit()` lives in `scripts/git_commit/git_commit.py`, always runs — `git_commit()` itself no-ops when there's nothing to stage).

Both the old (SD-driven) and new (`GITLAB_DEPLOY`) flows converge on the same `dpg`-based `DeployPlanEntity` model: `ProcessSdStep` adapts `sd.yaml`/`delta_sd.yaml` into a `deploy-plan.yml` via `envgene.instance.deploy_plan.adapt_sd_to_deploy_plan()` (using the namespace map already computed by `DeployPostfixNamespaceMapStep`), while `ProcessDeploymentPlanStep` produces one directly via `dpg`. `deploy-plan.yml` (the full plan) is always written to `Inventory/deploy-plan.yml`, but what feeds the Java Effective Set CLI's `--deploy-plan-path` differs by flow/operation: the legacy SD flow feeds full or delta content per `GenerationMode`/`PartialMergeMode`; `GITLAB_DEPLOY` DEPLOY and BGD warmup always feed `delta-deploy-plan.yml` (the operation's delta — computed by `merge_deployment_plan`/`create_dp_for_warmup`, never the full plan); `GITLAB_DEPLOY` CLEAN invokes the CLI with no deploy plan (`dp_path=None`).

## Directory Map

| Directory | Responsibility |
| --------- | --------------- |
| `pipeline/` | `bootstrap.py` (job preparation before the orchestrator, see above), `orchestrator.py` (`dispatch()`, `run_single_env_pipeline()`, steps above), `multi_env_runner.py` (`fan_out()` — worktrees + parallel child subprocesses), `pipeline_parameters.py` (`resolve_env_names()`, `PipelineParametersHandler.from_env()` — writes `envgene-vars.env`), `resolve_env_names.py` (`resolve_env_names()` + `build_resolved_variables()` used by `prepare_job()`), `pipeline_manager.py` |
| `build_env/` | Environment rendering: `main.py` (`run_build_environment`, `build_environment`, template-override handling), `render_config_env.py` (`EnvGenerator` — Jinja rendering of Cloud/Namespace/composite-structure/Credential Template (external mode only, mode comes from `/configuration/secret-stores.yml` via the store's `credential_mode`); `generate_namespace_files_and_map()` builds real `namespace.yml` files and `namespace_by_deploy_postfix` map in the same render pass), `appregdef_render.py` (`run_appregdef_render` — AppDefs/RegDefs only; `write_app_reg_defs`, `override_app_reg_defs`), `namespace_render.py` (`render_namespace_map()` — writes `Inventory/namespace-map.yml`, returns the map used to seed `ctx.namespace_by_deploy_postfix`), `create_credentials.py` (single-pass `credId` collection, external-mode reference rewriting, credential merging, and gap filling), `env_template/` (template resolution, version), `jinja/`,`resource_profiles.py`,`templates/env_config.yml.j2` |
| `cloud_passport/` | `main.py` (`run_cloud_passport` — discovery download via `GitLabClient`; `get_integration_config` reads `configuration/integration.yml`), `cloud_passport.py` (`process_cloud_definition`, `read_cloud_passport_creds`, `mergeDeployParametersFromPassport`), `cmdb.py` |
| `creds_rotation/` | Credential rotation step — see `creds_rotation/AGENTS.md` |
| `effective_set/` | `effective_set_entrypoint.py` — two entrypoints, selected by `GenerateEffectiveSetStep` in `orchestrator.py` off `ctx.is_gitlab_deploy()`: `run_gitlab_deploy_effective_set` (CLEAN → CLI with no deploy plan, `dp_path=None`; DEPLOY/warmup → `_run_deploy_plan_full` off `ctx.deploy_plan_delta`) and `run_legacy_sd_effective_set` (old `GenerationMode`/`PartialMergeMode`-driven full/forward/reverse dispatch off `ctx.deploy_plan`, unchanged). Both invoke the Java CLI via `utils/run_effective_set_cli.sh` where applicable, then nest `UniqForVersion`/`UniqForRun` output under `<generationId>`; `handle_effective_set_config.py`, `sboms_retention_policy.py` |
| `bg_manage/` | `bg_manage.py` (`run_warmup` — copies active namespace content to candidate and syncs `envTemplate.bgNsArtifacts`; BG state-file transitions are out of scope here, owned by a separate branch) |
| `inventory/` | `env_inventory_generation.py` (`run_inventory_generation` — generates `Inventory/env_definition.yml` + objects from `ENV_INVENTORY_CONTENT`/`ENV_SPECIFIC_PARAMS`) |
| `sd/` | `process_sd.py` (`handle_sd` — Solution Descriptor download/merge: `basic-merge`/`basic-exclusion-merge`/`replace`) |
| `deployment_plan/` | `process_deployment_plan.py`: `merge_deployment_plan` on `DEPLOY` (DPG calculate/map/filter; merges the filtered delta into the committed full plan, persists `ctx.deploy_plan` (full) to `Inventory/deploy-plan.yml` *and* `ctx.deploy_plan_delta` (the pre-merge delta) to `delta-deploy-plan.yml`); `reduce_deployment_plan` on `CLEAN` (exclusion-filters `NAMESPACE_NAMES` out of `ctx.deploy_plan`, persists the reduced full plan, and separately persists `ctx.deploy_plan_delta` = the removed entries). `ProcessDeploymentPlanStep.execute()` in `orchestrator.py` dispatches between the two directly — no wrapper function. The `DeployPlanEntity`/`EnvgeneDeployPlan` model and `adapt_sd_to_deploy_plan()` (SD→deploy-plan conversion for the old flow) live in `modules/envgene-instance/envgene/instance/deploy_plan.py`, shared by both flows |
| `build_template/` | Static scaffold resources (`template/artifact_definition.yml`, `build.sh`, `description.yaml`) for new template-repository artifacts — not orchestrator code |
| `utils/` | `handle_certs.py` (Git server trust and CA certificates, used by `pipeline/bootstrap.py`), `sparse_checkout.py` (reads `ENV_NAMES` — single-env full paths, multi-env `[]` — via `GitRepoManager.sparse_checkout`), `run_effective_set_cli.sh` (invokes the Java Calculator CLI — see `build_effective_set_generator/AGENTS.md`), `handle_certs.sh`, `update_ca_cert.sh` |
| `tests/` | Pytest suites, one subdir per area: `app_reg_defs/`, `bg_manage/`, `creds_rotation/`, `deployment_plan/`, `effective_set/`, `env-build/`, `env-template/`, `env_inventory_generation/`, `git_commit/`, `pipeline/`, `sd/` |

## Imports

Code under `scripts/` uses **bare, top-level-relative imports** (`from build_env.appregdef_render import ...`, `from creds_rotation.creds_rotation_handler import run_cred_rotation`), not `scripts.build_env...`. This only resolves correctly when `scripts/` itself is on `PYTHONPATH` (alongside the repository root, for `envgenehelper`) — see the Dockerfile's `PYTHONPATH='/module/scripts'` and CI's `PYTHONPATH=$GITHUB_WORKSPACE:$GITHUB_WORKSPACE/scripts`.

## Tests

```bash
PYTHONPATH=".:./scripts" python -m pytest scripts/tests/
```

`scripts/tests/conftest.py` overrides `envgene.common.env.get_schema_dir` to point at the repository's `schemas/` directory.

## Key: `utils/run_effective_set_cli.sh`

Bridge between the Python orchestration layer and the Java Calculator CLI. Its arguments are assembled by `effective_set/effective_set_entrypoint.py::_build_cli_cmd()`. Notable flags:

- `--env-id` — `FULL_ENV_NAME` (`<cluster>/<env>`)
- `--envs-path` — `$CI_PROJECT_DIR/environments`
- `--output` — path to write the ES
- `--deploy-plan-path` — for the legacy SD flow, `Inventory/deploy-plan.yml` (full) or `delta-deploy-plan.yml` depending on `GenerationMode`/`PartialMergeMode`; for `GITLAB_DEPLOY`, always `delta-deploy-plan.yml` for DEPLOY and BGD warmup (never the full plan), and not passed for CLEAN, where the CLI runs with no deploy plan (see `effective_set/` above) (`--sd-path` was removed — the Java CLI no longer reads `sd.yaml` directly)
- `--registries` — path to `configuration/registry.yml`
- `--sboms-path` — path to `sboms/` directory
- `--effective-set-version` — from `EFFECTIVE_SET_CONFIG`
- `--custom-params` — from `CUSTOM_PARAMS` pipeline variable

## Invariants of the pipeline

A diff that breaks one of these is an important finding in review. The external invariants are in the root
`AGENTS.md`, section Architecture: boundaries and invariants.

- **S-1 One calculator.** The values of the Effective Set (macro resolution and the priority merge of the layers)
  are computed only by the Java Calculator CLI. Python builds the environment instance (rendering templates, merging
  ParameterSets into its objects), prepares the CLI inputs and publishes the CLI output; it never computes an
  Effective Set value a second way.
- **S-2 Deploy plan per flow.** In `GITLAB_DEPLOY`, DEPLOY and BGD warmup pass `delta-deploy-plan.yml` to the CLI,
  never the full plan; CLEAN passes none.
- **S-3 Steps of one job.** The `env-prepare` job runs its steps as `PipelineStep`s through
  `scripts/pipeline/orchestrator.py::dispatch`, each behind its `should_run` gate as
  `docs/technical-design/instance-pipeline/flow.md` defines it. A new step is a `PipelineStep` there, not a new image
  or job. The `sync` job runs in the deployer image and is not part of this rule.
