# Tasks

These tasks record the implementation delivered out of flow in PR #1987 and adopted after the conformance
validation recorded in `ledger.md`. Every box reflects work already present on the change branch, not work
still to do.

## 1. Configuration and schema

- [x] 1.1 Add the `sbom_cache` object with a boolean `enabled` property to `config.schema.json`, with
  `additionalProperties: false`, consistent with `sbom_retention`.
- [x] 1.2 Add `get_sbom_cache_enabled()` to `config_helper.py`, reading `sbom_cache.enabled` from the
  instance-global config and defaulting to `true` when the key or object is absent.

## 2. Caching behavior

- [x] 2.1 When caching is disabled, remove the on-disk `/sboms/` directory in `generate_sboms.py` before the
  empty-deploy-plan early return, so every application is regenerated and the "nothing to generate" case still
  clears the cache.
- [x] 2.2 When caching is disabled, exclude `sboms` from staging and `git rm --cached` it in `git_helper.py`,
  so the Instance Repository commit records the absence of `/sboms/`.
- [x] 2.3 When caching is disabled, early-return from `sboms_retention_policy()` so retention is a no-op.

## 3. Tests

- [x] 3.1 `test_config_helper.py`: default-on, explicit true, and non-boolean rejection of `sbom_cache.enabled`.
- [x] 3.2 `test_git_helper.py`: `sboms` excluded and `git rm --cached` invoked only when caching is disabled.
- [x] 3.3 `test_generate_sboms.py`: regenerate every run when disabled, and remove `/sboms/` with no deploy plan.
- [x] 3.4 `test_sboms_retention_policy.py`: retention does nothing when caching is disabled.

## 4. Documentation

- [x] 4.1 Document `sbom_cache.enabled` in the EnvGene configuration reference.
- [x] 4.2 Document the no-cache behavior and its interaction with SBOM retention in the SBOM feature docs.
