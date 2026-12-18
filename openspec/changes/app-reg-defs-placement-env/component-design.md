# Design

## Work map

| Behavior | Spec scenario | File or function in this repository | Status | Evidence |
| ----------- | ----------- | ----------------------------------- | ----------- | ----------------------------------------- |
| Placement mode selects the output locations | attribute absent and the default applies; root placement; env placement; dual placement writes both locations | `scripts/build_env/appregdef_render.py::write_app_reg_defs` | tracked | `appregdef_render.py:7-27` takes `placement_mode`, branches on `dual` at lines 19-20 and 26-27, and `run_appregdef_render` reads the value with a `dual` default at line 78 |
| Definition overrides land in the mode-selected locations | root placement; env placement | `scripts/build_env/appregdef_render.py::override_app_reg_defs` | tracked | `appregdef_render.py:41-65` copies every override to the root pair at line 61 and to the per-environment pair only under `dual` at lines 63-64 |
| Placement value is validated against the allowed set | unknown value is rejected before any folder change; value is matched case-sensitively | `schemas/config.schema.json` | tracked | `config.schema.json` is the schema `get_envgene_config_yaml` validates `configuration/config.yml` against (`modules/envgene-shared/envgene_shared/utils/business_utils.py:46`); it does not declare `app_reg_defs_placement` today and allows unknown properties |
| Unknown value is rejected before any folder change | unknown value is rejected before any folder change | `scripts/build_env/appregdef_render.py::write_app_reg_defs` guard | tracked | `appregdef_render.py:8-9` raises `ValueError` for a value outside `root` / `dual`, locked by `scripts/tests/app_reg_defs/test_appregdef_write.py:54` |
| Value is matched case-sensitively | value is matched case-sensitively | `scripts/build_env/appregdef_render.py::run_appregdef_render` | tracked | `appregdef_render.py:78` lower-cases the configured value, which the exact-match scenario removes |
| Root placement removes the per-environment directories | legacy per-environment directories are removed under root placement | `scripts/build_env/appregdef_render.py::write_app_reg_defs` | tracked | `appregdef_render.py:17-18` removes `AppDefs/` and `RegDefs/` from the environment directory in every mode today; under `root` neither directory is recreated |
| Files no definition produces are removed from the rebuilt pair | files no definition produces are removed from the rebuilt pair | `scripts/tests/app_reg_defs/test_appregdef_write.py` | tracked | `test_appregdef_write.py:88-96` asserts the per-environment pair is rebuilt, so an orphan disappears under `env` and `dual` |
| Env placement clears the root copies of its own definitions | env placement clears the root copies of its own definitions; clearing the root pair leaves other environments untouched | `scripts/build_env/appregdef_render.py::write_app_reg_defs` | tracked | `appregdef_render.py:16` only creates the root pair and never removes anything from it, so root cleanup is new behavior added by C-7 |
| Internal consumers read the one location the pipeline selects | the pipeline hands the selected location to its own consumers | `scripts/sd/process_sd.py` | tracked | `process_sd.py:224-225` resolves AppDefs from `ctx.committed_regdefs_dir.parent` and RegDefs from `ctx.committed_regdefs_dir`, both root-level |
| Env placement points the internal read at the per-environment location | env placement points the internal read at the per-environment location | `scripts/regdefv2_adapter/regdefv2_adapter.py` | tracked | `regdefv2_adapter.py:192` reads `ctx.committed_regdefs_dir`, whose default is the root `regdefs/` (`scripts/pipeline/pipeline_parameters.py:45-46`) |
| The selected location is computed once | the pipeline hands the selected location to its own consumers | `scripts/utils/app_reg_defs_placement.py` selected directory | new-in-repo | No module computes the mode-selected directory; each consumer above hard-codes one location |
| The external lookup order is mode-blind | the external order is the same in every placement mode | `modules/dpg/src/dpg/v1/utils/data_provider/local_client.py` | tracked | `local_client.py:15-20` reads `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH` with `AppDefs` and `RegDefs` defaults and never reads `app_reg_defs_placement`, so the consumer is already mode-blind |
| A definition missing from the selected location fails the run | a definition missing from the selected location fails the run | `scripts/regdefv2_adapter/regdefv2_adapter.py` and `scripts/sd/process_sd.py` error paths | tracked | `regdefv2_adapter.py:192` and `process_sd.py:224-225` each look in one directory, so their not-found errors name one location |
| Local definition path variables carry the selected location | env placement exports the per-environment paths; root placement exports the root paths | `scripts/pipeline/resolve_env_names.py::build_resolved_variables` | tracked | `resolve_env_names.py:50-51` exports `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH` as `<env_dir>/AppDefs` and `<env_dir>/RegDefs` unconditionally; the names are exported to `envgene-vars.env` through `JOB_ENV_EXPORTS` (`pipeline_parameters.py:25`) and consumed by `scripts/effective_set/dd_downloading.py` and the post-orchestrator CI steps |
| Dual placement publishes both locations | pinning dual keeps both locations across the default change | `schemas/config.schema.json` enum plus `cucumber_tests/test_data/e2e/*/configuration/config.yml` | tracked | The 7 fixture `config.yml` files under `cucumber_tests/test_data/e2e/` are tracked (`git ls-files`, `uc-sbom-2` to `uc-sbom-7` and `uc-sbom-mig-1`); the remaining fixtures carrying per-environment definitions hold no `configuration/config.yml` yet and are tracked when added |
| Root placement assumes one rendering per definition name | two environments rendering one name differently collide under root placement; the same pair of environments is served by env placement | `scripts/build_env/appregdef_render.py::write_app_reg_defs` | tracked | `appregdef_render.py:14` builds the root target as `Path(base_dir) / dir_name.lower()`, with no environment component, and line 25 writes every rendered name there, so two environments writing one name share one file |
| Every mode above is proven end-to-end | every scenario of the capability | `cucumber_tests/features/` | tracked | The directory holds 14 feature files (for example `sbom-storage-migration.feature`) wired through `cucumber_tests/shared_steps/unified_pipeline_steps.py` |
| A multi-environment run tolerates a shared root-pair collision without failing | a root collision does not fail a multi-environment run; a root collision is reported as a run-wide warning; dual placement tolerates the root collision | `scripts/git_commit/git_commit.py`, `modules/envgene/envgenehelper/git_helper.py::retry_cherry_pick_and_push`, `scripts/pipeline/multi_env_runner.py` | new-in-repo | `git_helper.py:244-264` aborts the cherry-pick and raises on an unresolved `add/add`, so the second environment's commit to the shared root pair fails under `root` and `dual`; no code emits the run-wide warning today, and the cherry-pick path is skipped under `IS_LOCAL_DEV_TEST_ENVGENE` (`git_helper.py:238-240`) |

Every row is `tracked` or `new-in-repo`. No `not-in-repo` row, so the design is not blocked.

## Approaches

- **A. One shared placement resolver (recommended).** Add `scripts/utils/app_reg_defs_placement.py` exposing the
  effective mode, the write targets and the definition lookup order. `write_app_reg_defs`, `override_app_reg_defs`,
  `build_resolved_variables`, the `committed_regdefs_dir` default and the SD definition paths each call it. One place
  owns the default, the enum, the mode-selected directory and the by-name root cleanup, and a consumer cannot disagree
  with the write side. Cost: one new module and a call at five sites.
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
  placement is a property of the committed repository layout, not of one run); have the consumers glob both layouts
  without consulting the mode for internal consumers (rejected at the D2 review, the pipeline passes the one directory
   through `LOCAL_*`, and an internal read of a second location would mask a write-side bug. The mode-blind order is
   kept only for external consumers, which cannot read the mode and are protected by the C-7 cleanup).

## Decision

Approach A, accepted by toma0422 in chat at the design gate. The write side, the readers and the exported `LOCAL_*`
paths all take their locations from the resolver, so no consumer computes a definition path on its own. The behavior
the specs settle is not reopened here: `root` is the default and the value is matched exactly. The durable record of
this decision, with the options weighed and the cost accepted, is
[ADR-0013](/docs/adr/0013-resolve-definitions-from-the-placement-mode.md).

Reopened by reviewer comment D2, after the propose gate, and agreed with the reviewer: resolution is split by consumer
kind rather than being one mode-dependent rule, and cleanup becomes symmetric. Internal consumers run in the pipeline,
which computes the one mode-selected directory and hands it over through `LOCAL_*` (C-3, C-4), so `dpg` never learns
the mode. External consumers cannot read `app_reg_defs_placement`, so they follow one mode-blind order, the
environment pair first and the root pair as fallback (C-3a). That fallback is only safe when no location holds a stale
copy, so `env` placement clears the root entries the way `root` placement clears the environment pair (C-7). The
earlier `dual` root-first order and the never-cleaned root are both withdrawn.

Reopened again by reviewer comment D4, and agreed: the per-environment pair is a specialization layer, not a
backward-compatibility copy. `docs/analysis/regdef-v2-extensions.md:55-57` already settles the multi-site case as one
separate RegDef set per site, so two environments legitimately render different content for one definition name, and
`env` mode is what produces that. This changes which directory `dual` selects internally: the environment pair, not the
root pair, because `appdefs/` and `regdefs/` are one repository-level location (`appregdef_render.py:14`) where the two
renderings collide and the last write wins. `root` therefore assumes one rendering per name across the repository.

The design stage rows are in `ledger.md`. The gate row carries the commit sha once `component-design.md` is committed.

## Contracts

- C-1 | provides | the effective placement mode | `resolve_placement_mode(config) -> str` in
  `scripts/utils/app_reg_defs_placement.py`. Returns `root` when `app_reg_defs_placement` is absent, the configured
  value when it is one of `root`, `env`, `dual`. No case folding.
- C-2 | provides | the write targets of one run | `definition_write_dirs(base_dir, env_dir, mode) -> list[Path]`,
  ordered. `[<base>/appdefs, <base>/regdefs]` for `root`, the environment `AppDefs` and `RegDefs` pair for `env`, the
  root pair followed by the environment pair for `dual`. `write_app_reg_defs` and `override_app_reg_defs` write to
  every entry, first entry last for cleanup purposes.
- C-3 | provides | the internal location for a named definition | `definition_dir(base_dir, env_dir, mode) -> Path`.
  The root pair for `root`, the environment pair for `env` and `dual`. One directory, not an order: the pipeline
  computes it once and hands it to its consumers, which never read the mode themselves. `dual` selects the environment
  pair because it is the only location that holds this environment's own rendering when another environment has since
  overwritten the shared root file.
- C-3a | provides | the external lookup order | the mode-blind order an out-of-pipeline consumer follows: the
  environment pair first, the root pair as fallback, identical in every mode. Sound only because of C-7's symmetric
  cleanup, which guarantees the unowned location holds no stale copy.
- C-4 | provides | the exported file-system contract | `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH` carry the C-3
  directory for the mode: the root directories under `root`, the environment pair under `env` and `dual`. Under `dual`
  this keeps the value the pipeline exports today, so only the `root` default changes the exported path. This is the
  mechanism by which `modules/dpg/src/dpg/v1/utils/data_provider/local_client.py:15-20` stays unaware of the mode. The
  variable names, `JOB_ENV_EXPORTS` membership and the `envgene-vars.env` write are unchanged.
- C-5 | consumes | `configuration/config.yml` schema validation | `get_envgene_config_yaml` validates against
  `schemas/config.schema.json`, so the enum and the `root` default are declared there and an invalid value fails
  before `app_reg_def_process` runs. The same schema file is staged into `git_hooks/`, a distribution already covered
  by `scripts/tests/test_schema_distribution.py`, which needs no change.
- C-6 | changes | `committed_regdefs_dir` in `PipelineParametersHandler` | resolves through C-3 instead of the fixed
  `<CI_PROJECT_DIR>/regdefs` default, so `scripts/regdefv2_adapter/regdefv2_adapter.py:192` reads the one
  mode-selected directory. This reverses `test_committed_regdefs_dir_ignores_placement_mode`, which is replaced, not
  kept.
- C-7 | provides | symmetric cleanup | each mode clears the location it does not own, so the C-3a fallback cannot
  return a stale copy. `root` removes the environment pair, `env` removes the definitions the run produced from the
  root pair by filename, and `env` and `dual` rebuild the environment pair. Root removal is by filename, never
  `rmtree`, because the root pair is shared by every environment of the repository and `multi_env_runner.fan_out()`
  processes environments in parallel.
- C-8 | preserves | the pipeline parameter surface | no new pipeline parameter, no new exported variable, no change
  to `ENV_NAMES`, `FULL_ENV_NAME`, `CLUSTER_NAME` or `ENVIRONMENT_NAME` handling.
- C-9 | provides | the failure message | a definition the C-3 directory does not provide fails with the definition name
  and that directory. An external consumer that misses both C-3a locations reports the definition name and both
  directories, in the order searched.

## Order and Dependencies

Single component. The documentation half is committed at a19c8c58 on this branch and describes the behavior this
design adds, so the implementation commit must ride in the same merge request: the documentation is not to be merged
to `main` alone, or `main` briefly documents an `env` mode that does not exist. The BDD fixture pins and the placement
feature file depend on the resolver and the write side landing first, and they are a sibling stage of the
implementation ticket #2007 rather than a follow-up, because the plan stage is test-first.

## Constraints

- The production default is `root` in code and in `schemas/config.schema.json`. The string `dual` stays out of every
  production default and appears only in BDD fixture `configuration/config.yml` files.
- Exact match: drop the `.lower()` at `appregdef_render.py:78` and the case-insensitive path it implies, so the code
  and the schema enum agree.
- The out-of-enum guard in `write_app_reg_defs` is updated to name all three allowed values rather than only
  `root` or `dual`.
- Schema enum is `["root", "env", "dual"]` with `"default": "root"`. `dual` is documented as the mode that publishes
  both the specialization layer and the repository-level set, not deprecated in the schema, since the schema has no
  deprecation marker in use here.
- `test_committed_regdefs_dir_ignores_placement_mode` (`scripts/tests/regdefv2_adapter/test_regdefv2_adapter.py:369`)
  is an approved reversal: replace it with a test that the directory follows the mode. Do not leave the old assertion
  behind as a skipped test.
- Tests that pin the current `dual` default or the unconditional per-environment `LOCAL_*` paths are re-anchored, not
  widened: `scripts/tests/pipeline/test_resolve_env_names.py:104-112`, `scripts/tests/pipeline/test_dispatch.py:104-105`
  and `:139`, and `scripts/tests/app_reg_defs/test_appregdef_write.py`.
- Under `dual` the internal read moves from the root pair to the per-environment pair. Today `process_sd.py:224-225`
  reads the root pair while `LOCAL_*` and `dpg` read the per-environment pair, so the two internal readers already
  disagree whenever environments specialize a name. The single selected location settles that in favor of the
  specialized content, and for a repository where all environments render identically the two locations hold the same
  content, so the move changes nothing there.
- BDD fixtures follow decision F1: pin `app_reg_defs_placement: dual` in the 58 fixtures that carry per-environment
  definitions, 7 amended and 51 created. Excluded: `uc_cr_common`, `uc_cr_common_sops`, `uc_cr_lch_3`,
  `uc_cr_lch_4`, and `uc_ec_d_8_mixed_at_es`, which already holds definitions at the root level. A
  `configuration/config.yml` carrying only the placement key is behavior-neutral, because `get_crypt()` reads
  `config.get('crypt', True)`.
- BDD scenarios reuse the existing steps (`the generated definitions match the reference "<x>"`,
  `the environment instance "<cluster>/<env>" matches the reference "<x>"`, `the pipeline fails`, and the
  configuration-parameter step in `cucumber_tests/shared_steps/unified_pipeline_steps.py:31-40`) rather than adding
  placement-specific steps.
- The commit is `feat!` with a `BREAKING CHANGE` footer naming the default flip and the pin, so the post-merge build
  workflow rebuilds the images.
- The documentation describes the per-environment pair as the specialization layer it is, never as a
  backward-compatibility copy, and states the root collision limit: `root` is correct where every environment renders
  identical content for each definition name, and a multi-site repository uses `env` or `dual`. `root` stays the
  default because #1971 settles it, so the limit is documented rather than designed around.
- Root cleanup under `env` deletes definition files by name. `shutil.rmtree` on `appdefs/` or `regdefs/` is forbidden,
  because those directories are shared by every environment of the repository and the fan-out children of
  `multi_env_runner.fan_out()` run in parallel worktrees.
- A `root`-to-`env` migration has a transient window: an environment not yet rebuilt has no per-environment directory,
  and the root copy of a shared definition name disappears once the first environment is rebuilt. Mitigation, to be
  stated in the documentation: rebuild every environment in one run, or delete the root entries by name after the
  rebuild.

## Out of Scope

- Removing `dual` and the per-environment directories. This change makes `root` the default. The per-environment pair
  carries per-environment specialization, so removing it is a behavior change for multi-site repositories and not part
  of this change.
- Removing from the repository root a definition the current run does not produce. `env` placement clears the entries
  of its own run by name (C-7), while a root file left by a definition no longer rendered at all is a separate cleanup.
- The CMDB export of definitions and the `sboms/` layout, both unchanged by placement.
- The mechanism that stages `config.schema.json` into `git_hooks/`, and the schema-validation call site in
  `envgene_shared`.
- Any change to `configuration/appregdef_config.yaml`, which selects which definitions render, not where they are
  written.

## Open Questions

- Where the out-of-enum guard lives once the schema rejects bad values: kept in `write_app_reg_defs` as defense in
  depth for callers that pass a mode directly, or dropped in favor of the schema alone. Either answer satisfies the
  specs and changes no task, so the implementation step can settle it with the resolver's own test.
- Where the multi-environment root-collision tolerance and its warning live. The collision fails today in
  `retry_cherry_pick_and_push` as an `add/add` conflict on the shared root pair. The options the implementation
  weighs: resolve the conflict in favor of the incoming commit for the root pair only, or exclude the generated root
  pair from each child's commit the way `delta-deploy-plan.yml` and `namespace-map.yml` are excluded
  (`git_helper.py:124-131`) and reconcile the root pair once after the fan-out. The warning cannot come from a single
  fan-out child, which sees only its own rendering, so its emitter is the parent or a post-fan-out step. The spec
  fixes the observable behavior. The mechanism, the emitter of the warning and the test home (a git-layer test, since
  the cherry-pick path is skipped under `IS_LOCAL_DEV_TEST_ENVGENE`) are for the implementation.
