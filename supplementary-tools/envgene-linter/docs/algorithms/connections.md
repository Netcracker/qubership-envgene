# Connected entities

Design: [connected-only scope](../superpowers/specs/2026-09-11-connected-only-design.md).

## Eligibility

Most instance rules check only entities selected by visible local references or known
generator usage. TPL-1 checks repository syntax independently of connections. NAME-3 also checks used environment definitions and their
cluster/environment directories; see [name3.md](name3.md) for namespace selection.
An unselected file normally contributes neither findings nor values, locations, categories,
or passport keys to another file's finding. INT-3 includes hidden definitions reached by a used reference.
This exception does not change other rules' input sets. Discovery may still index files and emit
read-error skip notes. A zero-match explicit Cloud Passport is not also written as an unlabeled resolver skip.
[INT-2](int2.md) reports that miss, and it reports a ParameterSet binding absent from the completed local lookup.

| Entity | Evidence of use |
| --- | --- |
| ParameterSet | a surviving physical file from `resolve_reference(index, env, reference)` for a local deploy/e2e/technical binding |
| Cloud Passport | existing explicit `inventory.cloudPassport` resolution or documented automatic cluster passport selection |
| Resource Profile Override | `envSpecificResourceProfiles` with the existing level/directory priority |
| Shared credentials | `sharedMasterCredentialFiles` with the existing level/directory priority |
| Inventory generation credentials | exact `Inventory/credentials/inventory_generation_creds.yml` of a discovered environment |
| Shared Template Variables | `envTemplate.sharedTemplateVariables`, resolved by the local generator search described in [PLACE-10](place10.md) |
| Artifact Definition | `envTemplate.artifact`, `envTemplate.bgNsArtifacts.origin`, or `.peer` selects `configuration/artifact_definitions/<application>.yml` (then `.yaml`) |
| Application / Registry Definition | skipped by the legacy graph; SEC-5 separately follows active legacy registry consumers and registry Credential references in selected Artifact Definitions |

Names are not globally unique identities. Deduplicate resolved physical paths and
retain the environment, target, reference and category of each actual use. A
same-named file in an unrelated cluster is not selected. A malformed selected file
still occupies its resolution slot, but content checks skip unreadable documents.
Jinja and external/template/runtime-only references are not rendered or inferred.

## ParameterSet projections and naming

The [shared ParameterSet source design](/supplementary-tools/envgene-linter/docs/superpowers/specs/2026-10-16-paramset-sources-design.md)
defines recursive `.yml`, `.yaml`, and `.json` discovery at the three instance layers.
Sources retain paths relative to their `parameters/` directory. A single staged tree models repository copies,
cluster replacements, and Inventory copies under `from_instance/`. Matching relative paths replace entire files.
Distinct subdirectories and extensions remain separate fragments, sorted in generator application order.
See [Effective Set staging](/supplementary-tools/envgene-linter/docs/algorithms/effective-set.md#3-staging) for the algorithm.

Resolve full-layer inputs first. Replacement by the same staged path
removes a lower-layer file from that environment's selected inputs. For `full`,
`lower`, and `site`, filter those actual inputs to the requested layers before
merging. A projection never brings back a shadowed file.

Unavailable files retain logical replacement slots. An incomplete directory scan suppresses connected
ParameterSet selection for the affected environment because the staged winners are unknown.
File/directory staging collisions, including unsupported ancestor blockers, also prevent complete selection.
INT-2 reports Review for this uncertainty. Role-specific template paths also require unavailable rendering context.
Neither incomplete selection nor unrendered sources can establish a PLACE-2 removal proof.
Known bindings with incomplete selection remain potential consumers of shared files for that proof.

NAME-1 and NAME-2 inspect selected files only. NAME-4 groups categories by physical
file and uses cluster/environment identifiers only from that file's actual users.
Different physical files with equal stems do not share naming requirements.
PLACE-6 ignores a target without any resolved ParameterSet. PLACE-7 ignores
unresolved references and preserves original list positions for resolved conflicts.
Both keep their existing messages for actual connected inputs.

Passport catalogs retain the static contract table and keys from selected
passports only. An unused cluster passport cannot suppress PLACE-1 through its keys.
PLACE-3 checks the placement of selected passports; PLACE-4 checks selected
ParameterSets, without reparsing unrendered Jinja as plain YAML.

## Artifact lookup and limits

Artifact selectors must be literal strings with nonempty first two colon-separated
components (`application:version`). As in the generator, later components do not
change the application component. Placeholder-looking values, malformed containers,
legacy `templateArtifact` GAV input, and unavailable runtime overrides are skipped.
Lookup is by filename, not the document's `name`; NAME-2 then compares `name` with
the selected filename. A malformed `.yml` still takes priority over `.yaml`.
The artifact's embedded `registry` object is not a reference to a RegDef.

AppDefs/RegDefs require a proven consumer. Their directory presence, generated root
copies, or internal names do not establish usage. The legacy connection graph skips
those records. SEC-5 separately follows an active legacy registry consumer and a
`registry.credentialsId` in a selected Artifact Definition; this does not select
other definitions or change eligibility for existing rules.

## SEC-5 security sources

SEC-5 builds distinct source records alongside `Connections`; it does not add them
to legacy credential sets. Records retain source kind, physical path and environment.
Whole-file sources and entry-level consumers remain distinct so that a system
reference does not make every entry in a root Credential catalog eligible.

In addition to selected shared Credentials and the exact Inventory-generation file,
SEC-5 selects each discovered environment's existing generated
`Credentials/credentials.yml`, the first known companion of a uniquely selected
Cloud Passport, and ordinary connected ParameterSet and Cloud/Namespace parameter
maps. It also follows the bound deployer entry and its selected companion, documented
system integration/root-credentials references, active legacy registry consumers,
and `registry.credentialsId` from selected Artifact Definitions.

Passport companion priority is `credentials/<passport-stem>.yml`, then the adjacent
`<passport-stem>-creds.yml`. Deployer resolution requires `inventory.deployer` and
uses the generator's cluster-before-environment, app-before-cloud and basename order;
the fallback `configuration/deployer.yml` applies only when the selected definition
lacks the requested entry. An unsafe or unreadable first-priority candidate blocks
fallback. References resolve only within their selected catalog. Runtime parameters
use the generated environment catalog when it exists; SEC-5 does not guess a merge
across shared catalogs when it does not.

An absent integration `self_token` is the documented automatic CI lookup and is
silent. An explicit value is inspected. Inactive registries, unused deployer
definitions, arbitrary CI workflow files, unrelated passport companions, historical
copies and Effective Set outputs remain outside SEC-5's source records.

## SEC-4 pair consumers

SEC-4 reuses connected security bags to find sibling user/password parameters with matching prefixes and supported suffixes. It compares literal Credential IDs in both references without reading or resolving Credential catalogs. Different IDs produce Information / Review; absent definitions and incomplete blocks are outside SEC-4. Pairs never cross environments, applications, mappings or list elements.

## INT-2 reference consumers

INT-2 reuses connected security bags and selected Cloud/Namespace objects. Explicit ParameterSet or Resource Profile binding targets also select an existing namespace consumer even when its bound target is unavailable. This scope is local to INT-2. It checks Credential object existence, ParameterSet bindings/lists and Resource Profile references using their applicable catalogs, staging and directory priorities. Definite missing/ambiguous targets produce Warning / Fix; dynamic, unreadable or unavailable template context produces Information / Review. See [INT-2](int2.md) for generated-catalog authority, ordered shared overrides and generated Profiles lookup.

## INT-3 candidates at multiple scopes

[INT-3](/supplementary-tools/envgene-linter/docs/algorithms/int3.md) starts with used literal bindings in each environment.
It compares definitions across that environment's Inventory, cluster, and repository scopes.
Hidden definitions participate in INT-3 locations without becoming selected content inputs for other rules.
Credential references here are shared filenames, not Credential IDs. ParameterSet conflicts describe the naming standard
even when generation merges the files. Physical aliases are deduplicated before scopes are counted.

## INT-4 usage analysis

[INT-4](/supplementary-tools/envgene-linter/docs/algorithms/int4.md) catalogs recognized unconnected authored entities separately.
It uses scoped local reference evidence and reports remaining candidates as Information / Review with uncertainty reasons.
This exception to connected-only analysis does not mutate Connections or expand inputs to other rules.

## VAL-4 structured values

[VAL-4](/supplementary-tools/envgene-linter/docs/algorithms/val4.md) inspects selected ParameterSets before effective-value merging.
It walks parameter bags and application parameter bags, including nested values, once per physical file.
Other entity types and metadata are outside its scope. Serialized collections produce Warning / Review.

## TPL-1 repository syntax

[TPL-1](/supplementary-tools/envgene-linter/docs/algorithms/tpl1.md) operates independently of Connections.
It scans YAML and template placement under `templates/`, `environments/`, and `configuration/`, including unused files.
Generator-rendered descriptor fields are exempt. Ambiguous template expressions receive Review.
Template-only repositories run TPL-1, TPL-4, TPL-6, and TPL-11 without instance discovery.
TPL-4 and TPL-6 inspect template sources and generator-rendered descriptor fields.
TPL-11 reads literal `current_env` scalars in `templates/` and `configuration/`.
When environments are present, it compares those literals with the `current_env` values generation would produce.
The match uses the value on any key.
When the template folder matches an `envTemplate.artifact` name, only those environments supply the compared values.
Inside `deployParameters`, it also compares a calculator macro on any key.
Pass `-i` for the instance and `-t` for the template when they are separate repositories.
Other enabled rules show Not applicable.
This scope does not change Connections or the inputs of other rules.

## PLACE-8 and reporting

PLACE-8 keeps Information / Review for known empty selected or used files.
Unselected, nonempty, unreadable, and unknown-structure files are silent.
Known fixed-path credentials may be absent without a finding; the generator uses
a default then. Alias matching and ambiguous first buckets retain PLACE-8's existing
behavior. PLACE-4, PLACE-13, PLACE-12, PLACE-6, PLACE-8, and PLACE-10 run before the remaining rules.
SEC-1 follows PLACE-9; SEC-3 follows SEC-1;
SEC-4 follows SEC-3, SEC-5 follows SEC-4, and INT-2 follows SEC-5.
INT-3 follows INT-2. INT-4 follows INT-3 and precedes NAME-1. NAME-8 follows NAME-4. VAL-4 follows NAME-8.
TPL-1 follows VAL-4, followed by TPL-4, TPL-6, and TPL-11. The catalog contains 28 rules.
PLACE-13 downloads Helm charts when a solution descriptor is present and `--helm-parameter-catalog` is omitted.

## Examples

An unreferenced `parameters/unused.yml` remains silent for NAME-1/2 and PLACE-4.
INT-4 can report it independently as a candidate for review. Adding a binding to its exact stem
makes the physical file eligible for the appropriate checks.

In two clusters, `service-deploy.yml` used as deploy in the first cluster and end-to-end
in the second produces a NAME-4 category-tail finding only for the second file.
A dangling end-to-end reference in the second cluster cannot change the first file's category.

Run the synthetic fixtures with `.venv/bin/envgene-linter check testdata/place8/not-ok`
and `testdata/place8/ok`: three bound empty entities produce three PLACE-8 findings;
three unbound empty entities produce none.

## Passport resolution conflicts

[PLACE-9](place9.md) also checks ambiguous candidates reached by a used passport reference or automatic lookup. Such candidates are not selected for other content rules. It also checks the first existing known passport-credentials companion without inspecting its contents. Missing and unused files remain silent.

## Shared Template Variables

Explicit `envTemplate.sharedTemplateVariables` bindings now select Shared Template Variable files using the local generator lookup. These physical paths participate in global and per-environment selection. [PLACE-10](place10.md) checks their type directory along with ParameterSets, profiles, shared credentials and passports. Selection does not infer types from arbitrary YAML.

## NAME-8 filename checks

[NAME-8](/supplementary-tools/envgene-linter/docs/algorithms/name8.md) checks selected default Cloud Passport filenames and
their selected companion Credential filenames. It excludes `passport-infra`, preserves companion lookup priority,
and does not add unused files to Connections. Naming checks run only for cluster contexts containing one ordinary
YAML passport. Cardinality includes safe repository-level and cluster candidates, including unselected files.
Multiple passports suppress both passport and companion naming findings in that cluster context.
