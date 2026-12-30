# Proposal

## Why

`app_reg_def_process` always writes rendered Application and Registry Definitions to two places: the root-level
`appdefs/` and `regdefs/`, and a per-environment pair under `environments/<cluster>/<env>/AppDefs/` and `RegDefs/`.
The two pairs carry different content by design. Definitions are rendered with the environment context, and a
multi-site repository holds a different Registry Definition set per site (see
`docs/analysis/regdef-v2-extensions.md`), so the per-environment pair is where an environment's own specialization
lives while the root pair is one repository-level set. Today a repository cannot choose between them: both are always
written, the root pair is treated as canonical, and internal consumers are split between the two.

Holding both costs every repository the doubled committed surface, and a team that wants only the root set cannot stop
the per-environment pair from being rewritten. A team whose definitions are specialized per environment, or whose
consumers read only the per-environment layout, has no way to keep that layout authoritative either. The always-dual
default is the worst middle ground, because it keeps both alive without making either one authoritative.

## What Changes

- `app_reg_defs_placement` in `configuration/config.yml` gains a third value, `env`, and the default changes from
  `dual` to `root`. `env` writes the per-environment specialization only, `root` writes the repository-level root pair
  only, `dual` keeps writing both.
- The documentation stops describing the per-environment pair as a backward-compatibility copy. It carries
  per-environment specialization, which is why `env` mode exists: it is the mode that publishes that specialization as
  the only definition set for the environment.
- The repository-level limit of `root` is stated. `appdefs/` and `regdefs/` have no environment dimension, so two
  environments that render different content for one definition name cannot both be served there. `root` is
  correct where every environment renders identical content for each name, and a repository that specializes a name
  across environments uses `env`.
- The value is declared in `schemas/config.schema.json` with the case-insensitive values `root`, `env` and `dual` and a
  `root` default, so an invalid value fails configuration validation before any definition folder is changed.
- Resolution follows one mode-blind order for every consumer, inside and outside the pipeline: the root pair first, the
  per-environment pair as fallback. No consumer reads `app_reg_defs_placement` to choose the order. The pipeline still
  exports the mode-selected location through `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH`: the root pair under `root`,
  the per-environment pair under `env` and `dual`. The deployment plan generator searches the root pair first and the
  exported location second.
- Cleanup removes whole folders. `root` removes the per-environment pair, as before, and `env` now removes the root
  `appdefs/` and `regdefs/` folders entirely, so under `env` the root lookup misses and the fallback reads the
  environment's own rendering.
- Today every consumer reads the root pair while the deployment plan generator reads the per-environment pair through
  `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH`. That split is inconsistent and would break `env` at first use, and the
  shared order removes it.
- A definition neither location provides fails the pipeline, and the error names both locations searched.
- A multi-environment run fails when divergent content in the shared root pair raises a git conflict.
  `multi_env_runner.fan_out()` builds the environments in parallel and each commits to one branch. The failure is the
  uniform cherry-pick conflict behavior the code already has: the run names the colliding definition and the
  repository-root location and does not resolve the conflict by a silent winner. Identical renderings do not collide.
- The limit of that detection is documented as a known limitation. The pipeline does not compare renderings, so a
  difference that git merges without a conflict passes: one environment overwrites the committed file, two environments
  change non-adjacent lines of it, or the environments run in separate pipelines.

## Capabilities

### New Capabilities

- `app-reg-defs-placement`: where `app_reg_def_process` publishes rendered Application and Registry Definitions, which
  location each mode clears, and the one order every consumer follows to resolve a definition, for each value of
  `app_reg_defs_placement`.

### Modified Capabilities

<!-- openspec/specs/ is empty, so no existing capability has a requirement that changes. -->

## Impact

- Configuration: `configuration/config.yml` gains `app_reg_defs_placement` semantics, declared in
  `schemas/config.schema.json`. The schema is also staged into `git_hooks/`, which `scripts/tests/test_schema_distribution.py`
  already covers.
- Pipeline step: `app_reg_def_process` write side in `scripts/build_env/appregdef_render.py`.
- Read side: `scripts/sd/process_sd.py`, `scripts/pipeline/resolve_env_names.py` with
  `scripts/pipeline/pipeline_parameters.py`, `scripts/regdefv2_adapter/regdefv2_adapter.py`, and the
  `LOCAL_APPDEFS_PATH` / `LOCAL_REGDEFS_PATH` values set for `scripts/effective_set/dd_downloading.py`.
- Persist layer: the multi-environment collision surfaces at the branch commit, in
  `scripts/git_commit/git_commit.py` and `modules/envgene-git/envgene/git/repo.py`
  (`retry_cherry_pick_and_push`), driven by the parallel children of `scripts/pipeline/multi_env_runner.py`. The run
  fails there with the uniform cherry-pick conflict, which is the behavior the specs now lock, and the failure message
  must name the colliding definition and the repository-root location. The write side in `appregdef_render.py` is not
  where the run fails.
- Test reach: the cherry-pick and push path is skipped under `IS_LOCAL_DEV_TEST_ENVGENE` (`repo.py:238-240`), so
  the cucumber suite cannot reproduce the multi-environment persist failure. The failure and its message are grounded
  as a git-layer test on `repo.py` and `git_commit`, not as a `.feature` scenario. The per-environment rendering and
  the write side stay in the BDD suite.
- Existing behavior locked by a test: `test_committed_regdefs_dir_ignores_placement_mode` in
  `scripts/tests/regdefv2_adapter/test_regdefv2_adapter.py` pins the fixed root `committed_regdefs_dir`. The field is
  removed by this change, and the test is replaced with root-first and fallback tests.
- Breaking change: repositories that rely on the current `dual` default lose the per-environment copies after the
  upgrade unless they pin `app_reg_defs_placement: dual` explicitly.
- Tests: the existing BDD fixtures stay unchanged. The mode-blind root-first order keeps them resolving under the
  `root` default, so no fixture pins a mode; `dual` is exercised inside the placement feature scenarios, which set the
  configuration parameter themselves. The new placement fixtures live under `cucumber_tests/test_data/e2e/uc_ard_*`.
- Docs: updated in this change, `docs/envgene-configs.md`, `docs/features/app-reg-defs.md`, and
  `docs/technical-design/instance-pipeline/steps/appregdef-render.md`. Added in this change,
  `docs/adr/0017-resolve-definitions-from-the-placement-mode.md`, the durable record of the resolution decision the
  specs state as behavior. The use-case docs are not updated: the
  placement scenarios are owned by the `app-reg-defs-placement` spec, and use cases are no longer a maintained
  document type, so extending them would create a second home for the same behavior. A later cleanup retires that
  content, and until then parts of `docs/use-cases/app-reg-defs.md` still describe `dual` as the default.
