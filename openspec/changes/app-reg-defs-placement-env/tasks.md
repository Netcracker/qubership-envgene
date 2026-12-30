# Tasks

Test steps are listed here because the plan stage is test-first. Their expected behavior is defined only by
`specs/app-reg-defs-placement/spec.md`, which is the source a tester works from, and the implementation ticket #2007
does not decide placement behavior through them.

## 1. Placement resolver

- [ ] 1.1 Write failing unit tests for the resolver in `modules/envgene-instance/envgene/instance/config.py` covering
  the effective mode for an absent attribute and for each of `root`, `env`, `dual`, and the rejection of an unknown
  value. Verify: the tests fail with the helpers missing, and every case of C-1 is named.
- [ ] 1.2 Add the resolver: the `AppRegDefsPlacement` enum in `modules/envgene-common/envgene/core/enums.py`, the
  effective mode per C-1, the write targets per C-2, the exported directory per C-3, and the lookup order per C-3a in
  `modules/envgene-instance/envgene/instance/config.py`. Verify against the scenarios "root placement", "env
  placement", "dual placement writes both locations", "root placement exports the root paths" and "the order is the
  same in every placement mode".
- [ ] 1.3 Add a resolver test for the failure case: a definition absent from both directories reports the definition
  name and both directories. Verify against the scenario "a lookup that misses both locations names both searched"
  (C-9).

## 2. Configuration schema and default

- [ ] 2.1 Add a failing schema test asserting `configuration/config.yml` with `app_reg_defs_placement: root`, `env`
  and `dual` validates, and that an unknown value fails validation through `get_envgene_config_yaml`.
  Verify: the tests fail against the current schema, which does not declare the property.
- [ ] 2.2 Declare `app_reg_defs_placement` in `schemas/config.schema.json` as case-insensitive `root`, `env`, `dual`
  with a `root` default. Verify against the scenario "unknown value is rejected before any folder change" (C-5).
- [ ] 2.3 Confirm `scripts/tests/test_schema_distribution.py` still passes unchanged, since it stages the whole
  `config.schema.json` into `git_hooks/`. Verify: no new entry is needed for the property.

## 3. Write side

- [ ] 3.1 Write failing tests in `scripts/tests/app_reg_defs/test_appregdef_write.py` for the three modes: `root`
  writes the root pair only and removes the environment pair, `env` writes and rebuilds the environment pair and
  removes the root directories entirely, `dual` writes both. Verify against the scenarios "attribute is
  absent and the default applies", "root placement", "env placement", "dual placement writes both locations" and
  "legacy per-environment directories are removed under root placement".
- [ ] 3.2 Drive `write_app_reg_defs` from the write targets (C-2) and apply the whole-folder cleanup of C-7: rebuild the
  environment pair under `env` and `dual`, remove it under `root`, and under `env` remove the root `appdefs/` and
  `regdefs/` directories entirely. Update the out-of-enum guard message to name all three values.
- [ ] 3.3 Read the mode through the resolver in `run_appregdef_render` with the `root` default. Verify against the
  scenario "a repeated run is idempotent in every mode" and "files no definition
  produces are removed from the rebuilt pair".
- [ ] 3.4 Apply the definition overrides to every write target of the mode in `override_app_reg_defs`. Verify against
  the root and env placement scenarios, where the overrides must reach the same directories as the rendered
  definitions.
- [ ] 3.5 Re-anchor `scripts/tests/app_reg_defs/test_appregdef_write.py:88-96` and the out-of-enum test at line 54 to
  the three-mode behavior and the `root` default. Verify: the orphan-removal assertion holds for the rebuilt pair, and
  the root directories are absent after an `env` run (C-7).
- [ ] 3.6 Write a failing test that an `env` run removes the root directories entirely, including files it did not
  produce. Verify against the scenario "env placement removes the root directories entirely".

## 4. Read side

- [ ] 4.1 Write failing tests that the regdef v2 adapter reads the root pair first and falls back to the environment
  pair, replacing `test_committed_regdefs_dir_ignores_placement_mode`
  (`scripts/tests/regdefv2_adapter/test_regdefv2_adapter.py:369`). Verify against the scenarios "the order is the same
  in every placement mode" and "env placement resolves through the fallback" (C-3a, C-6).
- [ ] 4.2 Remove `committed_regdefs_dir` from `scripts/pipeline/pipeline_parameters.py` and resolve the Registry
  Definition in `scripts/regdefv2_adapter/regdefv2_adapter.py` through the C-3a order. Verify: no consumer reads
  `app_reg_defs_placement` to choose the order.
- [ ] 4.3 Resolve the AppDefs and RegDefs paths in `scripts/sd/process_sd.py` through the same order. Verify against the
  "root placement resolves from the root location" and "dual placement resolves from the root location" scenarios.
- [ ] 4.4 Add a not-found test for a definition absent from both directories, asserting the message names the definition
  and both directories in the order searched. Verify against the failure scenario (C-9).
- [ ] 4.5 Make `modules/dpg/src/dpg/v1/utils/data_provider/local_client.py` search the root pair first and the
  `LOCAL_APPDEFS_PATH` and `LOCAL_REGDEFS_PATH` directories second. Verify: a root definition wins over an environment
  one, and the environment one is used when the root has none.

## 5. Pipeline exports

- [ ] 5.1 Write a failing test that `PipelineParametersHandler.from_env` exports `LOCAL_APPDEFS_PATH` and
  `LOCAL_REGDEFS_PATH` at the root directories under `root` and at the environment pair under `env` and `dual`. Verify
  against the "env and dual placement export the per-environment paths" and "root placement exports the root paths"
  scenarios (C-4).
- [ ] 5.2 Drive the export in `scripts/pipeline/pipeline_parameters.py` from the C-3 exported directory, keeping the
  variable names, `JOB_ENV_EXPORTS` membership and the `envgene-vars.env` write unchanged (C-8).
- [ ] 5.3 Re-anchor `scripts/tests/pipeline/test_resolve_env_names.py:104-112` and
  `scripts/tests/pipeline/test_dispatch.py:104-105` and `:139` to the mode-selected default. Verify: the assertions
  state the mode they exercise rather than assuming the old unconditional value, and the `dual` cases keep asserting
  the per-environment pair.

## 6. BDD coverage and fixtures

- [ ] 6.1 Add the placement feature file under `cucumber_tests/features/` with one scenario per spec scenario, reusing
  the existing definition-match, instance-match, pipeline-failure and configuration-parameter steps. Verify: the
  feature covers all three modes, the default, the invalid value, the whole-folder root cleanup under `env`, and two
  environments that render one definition name differently under `env` and under `root`.
- [ ] 6.2 Confirm the existing BDD fixtures need no mode pin: the mode-blind root-first lookup resolves their
  definitions under the `root` default, and the placement scenarios set the configuration parameter inside the
  scenario. Verify: no `configuration/config.yml` under `cucumber_tests/test_data/` gains an `app_reg_defs_placement`
  key, and the withdrawn F1 58-fixture pin is not applied anywhere.
- [ ] 6.3 Run the BDD suite on the untouched baseline and on the change and record both results. Verify: the baseline
  fixtures produce the same instances as before the change.

## 7. Multi-environment root-collision failure

- [ ] 7.1 Write a failing git-layer test on `scripts/git_commit/git_commit.py` with
  `modules/envgene-git/envgene/git/repo.py` against a temporary local remote, where two detached commits add the
  same root definition file with different content and are cherry-picked onto the one branch in sequence. Verify
  against the scenarios "a root collision fails a multi-environment run" and "dual placement fails on the shared
  write like root": the second cherry-pick fails and the failure message names the colliding definition and the
  repository-root location. This path is skipped under `IS_LOCAL_DEV_TEST_ENVGENE` (`repo.py:238-240`), so it cannot
  be a cucumber scenario.
- [ ] 7.2 Write a failing test that identical renderings of one name committed by two environments do not fail the
  run: the second cherry-pick resolves empty and the push is skipped, per "identical renderings do not collide".
  Extend the 7.1 harness with a same-content pair instead of a divergent pair.
- [ ] 7.3 Surface the colliding paths in the cherry-pick failure: the existing abort already fails the run, so the
  change is only to include the unmerged paths in the `RuntimeError` message, satisfying the naming the 7.1 test
  asserts. Do not add any collision-specific resolution: the run fails with the uniform conflict, and non-colliding
  fan-out children complete because only the colliding child fails.

## 8. Verification and hand-off

- [ ] 8.1 Run the scripts suite, `PYTHONPATH=".:./scripts" python -m pytest scripts/tests/`, on the baseline and on the
  change, and record the counts and exit codes in the ledger verification row.
- [ ] 8.2 Check the three documents this change updates against the implemented behavior, with the discrepancy audit,
  and correct whichever side is wrong. Files: `docs/envgene-configs.md`, `docs/features/app-reg-defs.md`,
  `docs/technical-design/instance-pipeline/steps/appregdef-render.md`.
- [ ] 8.3 Commit the implementation as `feat!` naming the default flip, and state the merge order relative to the
  documentation commit in the merge request description.
