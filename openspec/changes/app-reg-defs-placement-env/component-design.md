# Design

## Work map

| Behavior | Spec scenario | File or function in this repository | Status | Evidence |
| ----------- | ----------- | ----------------------------------- | ----------- | ----------------------------------------- |
| Placement mode selects the output locations | attribute absent and the default applies; root placement; env placement; dual placement writes both locations | `scripts/build_env/appregdef_render.py::write_app_reg_defs` | tracked | `appregdef_render.py:16-36` takes `placement_mode`, branches on `dual` at lines 28-29 and 35-36, and `run_appregdef_render` reads the value with a `dual` default at line 87 |
| Definition overrides land in the mode-selected locations | root placement; env placement | `scripts/build_env/appregdef_render.py::override_app_reg_defs` | tracked | `appregdef_render.py:50-74` copies every override to the root pair at line 70 and to the per-environment pair only under `dual` at lines 72-73 |
| Placement value is validated against the allowed set | unknown value is rejected before any folder change | `schemas/config.schema.json` | tracked | `config.schema.json` is the schema `get_envgene_config_yaml` validates `configuration/config.yml` against (`modules/envgene-yaml/envgene/yaml/config.py:18`); it does not declare `app_reg_defs_placement` today and allows unknown properties (`additionalProperties: true`, line 6) |
| Unknown value is rejected before any folder change | unknown value is rejected before any folder change | `scripts/build_env/appregdef_render.py::write_app_reg_defs` guard | tracked | `appregdef_render.py:17-18` raises `ValueError` for a value outside `root` / `dual`, locked by `scripts/tests/app_reg_defs/test_appregdef_write.py:53-55` |
| Root placement removes the per-environment directories | legacy per-environment directories are removed under root placement | `scripts/build_env/appregdef_render.py::write_app_reg_defs` | tracked | `appregdef_render.py:26-27` removes `AppDefs/` and `RegDefs/` from the environment directory in every mode today; under `root` neither directory is recreated |
| Files no definition produces are removed from the rebuilt pair | files no definition produces are removed from the rebuilt pair | `scripts/tests/app_reg_defs/test_appregdef_write.py` | tracked | `test_appregdef_write.py:88-96` asserts the per-environment pair is rebuilt, so an orphan disappears under `env` and `dual` |
| Env placement removes the root directories entirely | env placement removes the root directories entirely | `scripts/build_env/appregdef_render.py::write_app_reg_defs` | tracked | `appregdef_render.py:25` only creates the root pair and never removes anything from it, so root cleanup is new behavior added by C-7 |
| Every consumer resolves definitions by one root-first order | the order is the same in every placement mode; dual placement resolves from the root location | `scripts/sd/process_sd.py` | tracked | `process_sd.py:227-228` resolves AppDefs from `ctx.committed_regdefs_dir.parent` and RegDefs from `ctx.committed_regdefs_dir`, both root-level |
| Env placement resolves through the fallback | env placement resolves through the fallback | `scripts/regdefv2_adapter/regdefv2_adapter.py` | tracked | `regdefv2_adapter.py:197` reads `ctx.committed_regdefs_dir`, whose default is the root `regdefs/` (`scripts/pipeline/pipeline_parameters.py:44-46`) |
| The exported location is computed once | env and dual placement export the per-environment paths; root placement exports the root paths | `definition_dirs` in `modules/envgene-instance/envgene/instance/config.py` | new-in-repo | No module computed the mode-selected directory; each consumer above hard-coded one location |
| The deployment plan generator follows the same order | the order is the same in every placement mode | `modules/dpg/src/dpg/v1/utils/data_provider/local_client.py` | tracked | `local_client.py:14-20` reads `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH` with `AppDefs` and `RegDefs` defaults and never reads `app_reg_defs_placement`, so it is already mode-blind, but it does not search the root pair first |
| A definition missing from both locations fails the run | a lookup that misses both locations names both searched | `scripts/regdefv2_adapter/regdefv2_adapter.py` and `scripts/sd/process_sd.py` error paths | tracked | `regdefv2_adapter.py:197` and `process_sd.py:227-228` each look in one directory, so their not-found errors name one location today |
| Local definition path variables carry the selected location | env placement exports the per-environment paths; root placement exports the root paths | `scripts/pipeline/resolve_env_names.py::build_resolved_variables` | tracked | `resolve_env_names.py:49-53` exports `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH` as `<env_dir>/AppDefs` and `<env_dir>/RegDefs` unconditionally; the names are exported to `envgene-vars.env` through `JOB_ENV_EXPORTS` (`pipeline_parameters.py:24-25`) and consumed by `scripts/effective_set/dd_downloading.py` and the post-orchestrator CI steps |
| Dual placement publishes both locations | dual placement writes both locations and resolves from the root location | `cucumber_tests/features/app-reg-defs-placement.feature` and its `uc_ard_*` fixtures | tracked | The placement feature scenarios set `app_reg_defs_placement` to `dual` through the configuration-parameter step, so `dual` is exercised without pinning the mode in the shared fixtures |
| Root placement assumes one rendering per definition name | two environments rendering one name differently collide under root placement; the same pair of environments is served by env placement | `scripts/build_env/appregdef_render.py::write_app_reg_defs` | tracked | `appregdef_render.py:23` builds the root target as `Path(base_dir) / dir_name.lower()`, with no environment component, and line 33 writes every rendered name there, so two environments writing one name share one file |
| Every mode above is proven end-to-end | every scenario of the capability | `cucumber_tests/features/` | tracked | The directory holds 14 feature files (for example `sbom-storage-migration.feature`) wired through `cucumber_tests/shared_steps/unified_pipeline_steps.py` |
| A multi-environment run fails on a shared root-pair collision | a root collision fails a multi-environment run; a root collision is not resolved by a silent winner; dual placement fails on the root collision like root | `scripts/git_commit/git_commit.py`, `modules/envgene-git/envgene/git/repo.py::_cherry_pick_and_push`, `scripts/pipeline/multi_env_runner.py` | tracked | `repo.py:244-264` aborts the cherry-pick and raises on an unresolved `add/add`, which is the uniform failure the specs lock, but the message names only the cherry-pick, not the colliding definition and the repository-root location, so naming is the work this change adds; the cherry-pick path is skipped under `IS_LOCAL_DEV_TEST_ENVGENE` (`repo.py:238-240`) |

Every row is `tracked` or `new-in-repo`. No `not-in-repo` row, so the design is not blocked.

## Approaches

- **A. One shared placement resolver (recommended).** Add the resolver to `modules/envgene-instance/envgene/instance/config.py`
  exposing the effective mode (`get_app_reg_defs_placement`), the write targets (`definition_write_dirs`), the exported
  directory (`definition_dirs`) and the definition lookup order (`appregdef_lookup_dirs`), with the mode as the
  `AppRegDefsPlacement` enum in `modules/envgene-common/envgene/core/enums.py`. `write_app_reg_defs`,
  `override_app_reg_defs`, the `LOCAL_*` exports and the SD definition paths each call it. One place owns the default,
  the enum, the mode-selected directory and the lookup order, and every consumer follows the same rule. Cost: a few
  helpers in the existing config module and a call at five sites.
- **B. Resolve in `PipelineParametersHandler` only.** Add `appdefs_dir` and `regdefs_dir` fields derived from the
  configuration and let consumers read them off the context. Trade-off: it covers the in-pipeline consumers, but
  `regdefv2_adapter` resolves paths through a field default factory, and `argocd-dpg` and `es-pusher` run after the
  orchestrator from `envgene-vars.env`, so both still need the rule outside the handler. Two ways to compute one path
  is the failure mode this change is meant to remove. Rejected.
- **C. Inline branch per consumer.** Each of the five sites reads `app_reg_defs_placement` itself with its own
  `root` default. Trade-off: the default and the fallback order are duplicated five times, a future mode means five
  edits, and each copy needs its own test. Rejected.
- Shapes the design conversation dropped: keep the write side dual and teach only the readers (rejected, it cannot
  express `env` at all); move the mode into a pipeline parameter instead of `configuration/config.yml` (rejected, the
  placement is a property of the committed repository layout, not of one run); hand internal consumers a single
  mode-selected directory and give external consumers an env-first order (accepted at the D2 review, withdrawn later in
  favor of one root-first order for every consumer, C-3a).

## Decision

Approach A, accepted by toma0422 in chat at the design gate. The write side, the readers and the exported `LOCAL_*`
paths all take their locations from the resolver, so no consumer computes a definition path on its own. The behavior
the specs settle is not reopened here: `root` is the default. The durable record of
this decision, with the options weighed and the cost accepted, is
[ADR-0017](/docs/adr/0017-resolve-definitions-from-the-placement-mode.md).

Reopened by reviewer comment D2, and later settled by the developer in line with the implementation in PR #2055:
resolution is one mode-blind order for every consumer, the root pair first and the environment pair as fallback (C-3a),
and cleanup removes whole folders. `env` placement removes the root `appdefs/` and `regdefs/` directories entirely
(C-7), so under `env` the root lookup misses and the fallback reads the environment's own rendering. The split by
consumer kind, the env-first external order and the by-filename root cleanup are all withdrawn.

Reopened again by reviewer comment D4, and agreed: the per-environment pair is a specialization layer, not a
backward-compatibility copy. `docs/analysis/regdef-v2-extensions.md:55-57` already settles the multi-site case as one
separate RegDef set per site, so two environments legitimately render different content for one definition name, and
`env` mode is what serves that. `root` and `dual` both assume one rendering per name across the repository, because
`appdefs/` and `regdefs/` are one repository-level location (`appregdef_render.py:23`) that holds one rendering per
name. Under `dual` the root pair is read first, and it equals the environment pair as long as every environment renders
the name identically.

Detection of a divergent rendering relies on git conflicts alone. The developer accepted the gap as a known limitation
instead of adding a comparison of renderings: a difference that git merges without a conflict passes unnoticed. The spec
requirement "Divergent root renderings without a git conflict are not detected" lists the cases.

The design stage rows are in `ledger.md`. The gate row carries the commit sha once `component-design.md` is committed.

## Contracts

- C-1 | provides | the effective placement mode | `get_app_reg_defs_placement()` in
  `modules/envgene-instance/envgene/instance/config.py`, with the `AppRegDefsPlacement` enum and its `parse` in
  `modules/envgene-common/envgene/core/enums.py`. Returns `ROOT` when `app_reg_defs_placement` is absent, the configured
  value when it is one of `root`, `env`, `dual` in any letter case.
- C-2 | provides | the write targets of one run | `definition_write_dirs(base_dir, full_env_name, placement) ->
  dict[str, list[Path]]` keyed by `AppDefs` and `RegDefs`, ordered. The root pair for `root`, the environment pair for
  `env`, the root pair followed by the environment pair for `dual`. `write_app_reg_defs` and `override_app_reg_defs`
  write to every entry, first entry last for cleanup purposes.
- C-3 | provides | the exported location | `definition_dirs(base_dir, full_env_name, placement) -> dict[str, Path]`. The
  root pair for `root`, the environment pair for `env` and `dual`. It feeds only the `LOCAL_*` exports of C-4 and is not
  a lookup rule.
- C-3a | provides | the lookup order | `appregdef_lookup_dirs(base_dir, full_env_name) -> dict[str, list[Path]]` in
  `modules/envgene-instance/envgene/instance/config.py`. The
  root pair first, the environment pair as fallback, identical in every mode and for every consumer, inside and outside
  the pipeline.
- C-4 | provides | the exported file-system contract | `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH` carry the C-3
  directory for the mode: the root directories under `root`, the environment pair under `env` and `dual`. Under `dual`
  this keeps the value the pipeline exports today, so only the `root` default changes the exported path.
  `modules/dpg/src/dpg/v1/utils/data_provider/local_client.py` stays unaware of the mode: it searches the root pair
  first and the `LOCAL_*` directory second. The variable names, `JOB_ENV_EXPORTS` membership and the `envgene-vars.env`
  write are unchanged.
- C-5 | consumes | `configuration/config.yml` schema validation | `get_envgene_config_yaml` validates against
  `schemas/config.schema.json`, so the enum and the `root` default are declared there and an invalid value fails
  before `app_reg_def_process` runs. The same schema file is staged into `git_hooks/`, a distribution already covered
  by `scripts/tests/test_schema_distribution.py`, which needs no change.
- C-6 | removes | `committed_regdefs_dir` in `PipelineParametersHandler` |
  `scripts/regdefv2_adapter/regdefv2_adapter.py` and `scripts/sd/process_sd.py` search the C-3a directories instead of
  the fixed `<CI_PROJECT_DIR>/regdefs` default. `test_committed_regdefs_dir_ignores_placement_mode` is replaced with
  root-first and fallback tests.
- C-7 | provides | whole-folder cleanup | each mode removes the folders it does not own. `root` removes the environment
  pair, `env` removes the root `appdefs/` and `regdefs/` directories with `rmtree`, including files the run did not
  produce, and `env` and `dual` rebuild the environment pair.
- C-8 | preserves | the pipeline parameter surface | no new pipeline parameter, no new exported variable, no change
  to `ENV_NAMES`, `FULL_ENV_NAME`, `CLUSTER_NAME` or `ENVIRONMENT_NAME` handling.
- C-9 | provides | the failure message | a definition neither C-3a directory provides fails with the definition name and
  both directories, in the order searched.

## Order and Dependencies

Single component. The documentation half is committed as a separate `docs:` commit in the same merge request and
describes the behavior this design adds, so the implementation commit must ride in the same merge request: the
documentation is not to be merged to `main` alone, or `main` briefly documents an `env` mode that does not exist. The
placement feature file and its `uc_ard_*` fixtures depend on the resolver and the write side landing first, and they
are a sibling stage of the implementation ticket #2007 rather than a follow-up, because the plan stage is test-first.

## Constraints

- The production default is `root` in code and in `schemas/config.schema.json`. The string `dual` stays out of every
  production default and out of the shared BDD fixtures; it appears only in the placement feature scenarios, which set
  the mode themselves, and in unit tests.
- The out-of-enum guard in `write_app_reg_defs` is updated to name all three allowed values rather than only
  `root` or `dual`.
- The schema allows `root`, `env` and `dual` in any letter case through the pattern `(?i)^(root|env|dual)$`, with
  `"default": "root"`. `dual` is documented as the mode that publishes both the specialization layer and the
  repository-level set, not deprecated in the schema, since the schema has no deprecation marker in use here.
- `test_committed_regdefs_dir_ignores_placement_mode` (`scripts/tests/regdefv2_adapter/test_regdefv2_adapter.py:369`)
  is replaced with tests that the root pair wins and the environment pair is the fallback. Do not leave the old
  assertion behind as a skipped test.
- Tests that pin the current `dual` default or the unconditional per-environment `LOCAL_*` paths are re-anchored, not
  widened: `scripts/tests/pipeline/test_resolve_env_names.py:104-112`, `scripts/tests/pipeline/test_dispatch.py:104-105`
  and `:139`, and `scripts/tests/app_reg_defs/test_appregdef_write.py`.
- Under `dual` every consumer reads the root pair first. The deployment plan generator therefore moves from the
  per-environment pair to the root pair, which changes nothing where all environments render identically. A repository
  that specializes a name uses `env`.
- BDD fixtures stay unchanged. The earlier F1 decision to pin `app_reg_defs_placement: dual` in the 58 fixtures that
  carry per-environment definitions is withdrawn: the mode-blind root-first lookup keeps the existing fixtures
  resolving under the `root` default, so no fixture needs a mode pin. The placement behavior is covered by the new
  `uc_ard_*` fixtures and the placement feature scenarios, which set the configuration parameter inside the scenario.
- BDD scenarios reuse the existing steps (`the generated definitions match the reference "<x>"`,
  `the environment instance "<cluster>/<env>" matches the reference "<x>"`, `the pipeline fails`, and the
  configuration-parameter step in `cucumber_tests/shared_steps/unified_pipeline_steps.py:31-40`) and add only the
  folder-content assertions the placement needs (`contains exactly the files`, `does not exist`, exported-variable
  checks) in `cucumber_tests/shared_steps/app_reg_defs_placement_steps.py`.
- The commit is `feat!` naming the default flip, so the post-merge build workflow rebuilds the images.
- The documentation describes the per-environment pair as the specialization layer it is, never as a
  backward-compatibility copy, and states the root collision limit: `root` is correct where every environment renders
  identical content for each definition name, and a repository whose environments specialize a name uses `env`. `root`
  stays the default because #1971 settles it, so the limit is documented rather than designed around.
- Root cleanup under `env` removes the whole `appdefs/` and `regdefs/` directories. The fan-out children of
  `multi_env_runner.fan_out()` run in separate worktrees, so each child removes its own copy.
- A `root`-to-`env` migration has a transient window: an environment not yet rebuilt has no per-environment directory,
  and the root directories disappear once the first environment is rebuilt. Mitigation, stated in the documentation:
  rebuild every environment in one run.

## Out of Scope

- Removing `dual` and the per-environment directories. This change makes `root` the default. The per-environment pair
  carries per-environment specialization, so removing it is a behavior change for multi-site repositories and not part
  of this change.
- Removing from the repository root, under `root` or `dual`, a definition no longer rendered at all. `env` removes the
  root directories entirely (C-7).
- The CMDB export of definitions and the `sboms/` layout, both unchanged by placement.
- The mechanism that stages `config.schema.json` into `git_hooks/`, and the schema-validation call site in
  `envgene_shared`.
- Any change to `configuration/appregdef_config.yaml`, which selects which definitions render, not where they are
  written.

## Open Questions

- Where the out-of-enum guard lives once the schema rejects bad values: kept in `write_app_reg_defs` as defense in
  depth for callers that pass a mode directly, or dropped in favor of the schema alone. Either answer satisfies the
  specs and changes no task, so the implementation step can settle it with the resolver's own test.
