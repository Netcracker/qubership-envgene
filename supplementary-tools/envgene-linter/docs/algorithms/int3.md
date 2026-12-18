# INT-3

- [Description](#description)
- [Inputs](#inputs)
- [Processing flow](#processing-flow)
- [Result](#result)
- [Boundaries](#boundaries)
- [Examples](#examples)
- [Related documentation](#related-documentation)

## Description

INT-3 reports a used reference name defined at multiple scopes with **Warning / Fix**.
It implements the naming requirement in
[the configuration standard](/docs/configuration-standard.md#int-3---no-shadowed-same-name-overrides-should).
Scopes are environment Inventory, the environment's cluster, and repository `environments`.

ParameterSets are excluded because their same-named fragments can merge across scopes during generation. See
[Effective Set computation](/supplementary-tools/envgene-linter/docs/algorithms/effective-set.md) for merging and staging.

## Inputs

Each discovered environment supplies these bindings from `envTemplate`:

| Entity                    | Binding                       |
|---------------------------|-------------------------------|
| Shared Credential file    | `sharedMasterCredentialFiles` |
| Resource Profile Override | `envSpecificResourceProfiles` |
| Shared Template Variables | `sharedTemplateVariables`     |

A reference must be a nonempty literal filename stem with a connected local target in that environment.
INT-3 excludes expressions, path references, and Jinja files. It supports `.yml` and `.yaml`.
An internal `name` field or a Credential ID does not define a filename reference.

## Processing flow

1. Collect used names separately for each environment and entity type. Repeated bindings share one check.
2. Collect profile and shared Credential candidates from indexed records and their logical aliases.
   Search environment, cluster, and repository scopes. Retain the first matching directory at each scope.
   Profile directories are `resource_profiles`, `rp_override`, `Profiles`, and `parameters` in that order.
   Credential directories are `credentials`, `Credentials`, and `shared-credentials` in that order.
3. Enumerate Shared Template Variables recursively under `configuration` and `configurations` at each scope,
   followed by the environment Inventory fallback. Reuse the existing resolver to identify the selected alias.
   Its lookup order remains authoritative even when sorted enumeration produces a different order of candidates.
4. Reject paths outside the repository, paths within `.git`, directory symlinks, and unavailable file targets.
   Deduplicate physical paths, preferring the selected logical alias when aliases cross scopes.
5. Report when the remaining physical definitions occupy at least two scopes.
   Include the participating files in environment, cluster, and repository order, then by path within each scope.
6. Sort findings by environment, entity type, and participating paths.

INT-3 inspects additional definitions hidden by a used reference's lookup.
Those candidates remain outside other rules' connected input sets.

## Result

Each environment, entity type, and reference name produces at most one finding.
Findings include all participating file locations at `1:1`, because the conflict concerns filenames.
Messages identify the environment and entity type. They omit reference expressions, Credential IDs, and document values.
File paths remain visible.

The suggested action is to use distinct names and update bindings, or retain the definition at one scope.

The rule runs after INT-2 and before NAME-1. Disable it through `RULE_ENABLED["INT-3"]` before building.
The CLI retains exit code `0` for findings and does not modify configuration files to fix them.

## Boundaries

- Files used only by another environment or cluster cannot establish this environment's conflict.
- Multiple candidates at only one scope do not trigger INT-3. INT-2 owns applicable ambiguous-target checks.
- Empty and malformed YAML can still occupy filenames. INT-3 does not parse candidate contents to compare names.
- Missing targets and dynamic references alone do not produce INT-3 findings.
- Repeated Credential IDs in differently named files are not filename conflicts.
- Generated Cloud/Namespace references alone, generated Credential catalogs, passport companions,
   and fixed inventory-generation credentials do not establish INT-3 bindings.
- Shared Template Variable lookup follows the generator's legacy directories and Inventory fallback.
   Repository and cluster `shared-template-variables` directories alone do not establish candidates.
- Failed INT-3 directory enumeration produces a generic skip note, without exception contents.
   Existing discovery runs before INT-3 and retains its own error behavior, including failures on some cyclic symlinks.

## Examples

A bound `service-deploy` has files at these two locations:

```text
environments/demo-cluster/parameters/service-deploy.yml
environments/demo-cluster/demo-env/Inventory/parameters/service-deploy.yml
```

INT-3 produces no finding for these ParameterSet fragments, whether their keys are disjoint or overlap.
The equivalent cross-scope duplicate of a used Resource Profile Override in `resource_profiles/` remains Warning / Fix.
Review its bindings and intended values before choosing distinct names or retaining one definition.

The runnable [positive example](/supplementary-tools/envgene-linter/testdata/rules/int3/ok) defines each reference at one scope.
The [negative example](/supplementary-tools/envgene-linter/testdata/rules/int3/not-ok) duplicates the three checked entity types
and includes allowed ParameterSet fragments across environment and cluster scopes.
Expectations apply to INT-3. Other rules can report independent findings.

## Related documentation

- [Specification and design](/supplementary-tools/envgene-linter/docs/superpowers/specs/2026-09-24-int3-design.md)
- [Implementation plan](/supplementary-tools/envgene-linter/docs/superpowers/plans/2026-09-24-int3.md)
- [Connected entities](/supplementary-tools/envgene-linter/docs/algorithms/connections.md)
- [Implementation](/supplementary-tools/envgene-linter/src/envgene_linter/rules/int3.py)
- [Tests](/supplementary-tools/envgene-linter/tests/test_int3.py)
