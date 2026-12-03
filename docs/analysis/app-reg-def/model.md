# Data model and repository layout

The objects the App Reg Def capability works with, in brief. The full field definitions live in the schemas
and the RegDef v2 analysis linked below, not restated here. The behavior that uses these objects is in
[library/interface-spec.md](library/interface-spec.md).

## Objects

- **AppDef** - the stored application definition.
  - [description](/docs/envgene-objects.md#application-definition)
  - [appdef.schema.json](/schemas/appdef.schema.json)
- **RegDef** - the stored registry definition.
  - [description](/docs/envgene-objects.md#registry-definition)
  - [regdef.schema.json](/schemas/regdef.schema.json)
  - [regdef-v2-extensions.md](/docs/analysis/regdef-v2-extensions.md)
  - [regdef-v2-extended.schema.json](/docs/analysis/regdef-v2-extensions/regdef-v2-extended.schema.json)
- **REGISTRY_CREDENTIALS** - the consumer CI/CD variable holding the registry secrets, keyed by registry
  name then the `credId` an `accessRoles` entry names. Its values are vals references or literals, resolved
  at download time, never stored in the defs.
  - [description](/docs/analysis/regdef-v2-extensions.md#ext2--the-registry_credentials-variable)

## Repository layout

A dedicated defs repository, separate from the instance repositories, is the source of truth. The defs are
flat, one file per def.

```text
AppDefs/
  <app-name>.yaml           # one AppDef per file
RegDefs/
  <registry-name>.yaml      # one RegDef per file
```

- the def folders are `AppDefs/` and `RegDefs/`, matching the existing central registry repository, so the
  migration needs no folder move. This is a deliberate exception to the kebab-case path convention, kept
  for these two fixed folders.
- one branch is the source of truth. Changes may optionally go through a manual merge-request workflow.
- zero secrets in the repository, `credId` references only, no encryption.
- zone folders are deferred. There is one default zone today, and the layout stays flat until multizone
  lands.

## Naming conventions

Casing by role, so the same identity reads consistently across the file system and the object.

<!-- - path identifiers, the def filenames and the def `name`, are kebab-case and DNS-safe. The two container
  folders `AppDefs/` and `RegDefs/` are the inherited exception (see Repository layout). -->
- object fields are camelCase.
- a `kind`, where an object carries one, is PascalCase, for example `RegistryDefinition`.
- the filename without the extension equals the def `name`, so `RegDefs/shared-platform.yaml` holds the
  RegDef named `shared-platform`.
