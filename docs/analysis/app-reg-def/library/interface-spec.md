# appregdef-client - interface specification

- [appregdef-client - interface specification](#appregdef-client---interface-specification)
  - [Overview and scope](#overview-and-scope)
  - [Concepts and data contracts](#concepts-and-data-contracts)
  - [Operations](#operations)
    - [Opening a client](#opening-a-client)
      - [open\_local, open\_remote](#open_local-open_remote)
    - [Reading and resolving](#reading-and-resolving)
      - [resolve](#resolve)
      - [get\_appdef, get\_regdef](#get_appdef-get_regdef)
      - [validate\_all](#validate_all)
    - [Writing defs](#writing-defs)
      - [create, update, delete](#create-update-delete)
    - [Downloading artifacts](#downloading-artifacts)
      - [download\_artifact, download\_artifacts](#download_artifact-download_artifacts)
      - [create\_provider](#create_provider)
    - [Repository-order strategy, open](#repository-order-strategy-open)

This specifies the `appregdef-client` library at the contract level, as the first version
(`qubership_pipelines_common_library.v2.appregdef_client`) implements it, kept high-level. The object shapes
are in [data-model-and-layout.md](../model.md). The API is a preview, so it may change.

## Overview and scope

The library turns an `application:version` into a resolved `Application` and a downloaded DD or SD artifact,
over a defs store it reads from a local directory or a Git checkout. It is the defs-specific layer on top of
the artifacts_finder common library (`qubership_pipelines_common_library.v2.artifacts_finder`). It resolves
and validates the definitions, maps a registry to an artifacts_finder provider, and drives the download,
while artifacts_finder does the tier probing, snapshot resolution, auth, and transfer.

```mermaid
flowchart LR
  store[("appregdef storage<br/>AppDefs/ + RegDefs/")]
  creds[["REGISTRY_CREDENTIALS"]]
  subgraph client["appregdef-client"]
    cr["resolve(app:ver)"]
    rw["get / create / update / delete<br/>validate_all"]
    dl["download_artifact(s)"]
    pv["create_provider"]
  end
  af["artifacts_finder"]
  out[("target dir<br/>dd.json / sd.yaml")]
  store -->|"open_local / open_remote"| client
  cr --> dl
  cr --> pv
  creds -. auth .-> dl
  creds -. auth .-> pv
  dl --> af
  pv --> af
  af --> out
```

It does:

- read the defs from a local directory (`open_local`) or a fresh Git clone (`open_remote`), the v1 and the
  v2 forms alike.
- resolve an application to its `Application`, the AppDef joined with the RegDef it names.
- validate the defs against the schemas it ships, each def and the references between them.
- create, update, and delete defs, committing and pushing over a Git-backed store.
- download the DD or SD artifact for an `app:version`, one or many, through artifacts_finder.
- build an artifacts_finder provider for a registry.

It does not:

- probe tiers, resolve snapshots, execute the registry auth, or transfer bytes. That is artifacts_finder,
  which the library drives.
- run as a long-lived service or need high availability. The HTTP appregdef service is a separate design,
  not in this version, so there is no service-backed client here.
- hold secrets. Registry credentials come from the consumer's `REGISTRY_CREDENTIALS` variable, resolved at
  download time, never stored in the defs.

Two scope notes. The schemas ship inside the library, as `schemas/<kind>/<major>.schema.json`, not in the
defs store. The credentials variable `REGISTRY_CREDENTIALS` is keyed by registry name then auth-config name,
its values vals references or literals, see [data-model-and-layout.md](../model.md).

## Concepts and data contracts

TBD

## Operations

The consumer opens a client over a store, then calls its methods. There is one client object, and no
standalone functions. Each operation below is one line on what it is, then a list of the behavior that
matters.

### Opening a client

#### open_local, open_remote

`open_local(local_dir) -> client`, or with explicit `appdefs_dir` and `regdefs_dir`

`open_remote(git_url, ref="main", git_auth=..., author=...) -> client`

Open a client over the defs store.

- `open_local` works over a directory that holds `AppDefs/` and `RegDefs/`, with no Git. It reads and
  writes the files, but it does not commit or push.
- `open_remote` clones the repository at `ref` and returns a client over the fresh checkout. Its writes
  commit and push, with `git_auth` for a private repository and `author` for the commit identity.
- the client is a context manager, and `close()` releases the clone.
- a service-backed open, the earlier `connect`, is not in this version.

### Reading and resolving

#### resolve

`resolve(name, registry_cache=...) -> Application`

Join an application with the registry it names.

- it reads the AppDef `name`, follows its `registryName` to the RegDef, validates both, and returns the
  `Application`.
- `registry_cache`, when passed, reuses an already-resolved RegDef across calls, for bulk work.
- it fails if the AppDef is absent, or if the RegDef it names does not exist.

#### get_appdef, get_regdef

`get_appdef(name) -> ApplicationDefinition`

`get_regdef(name) -> RegistryDefinition`

Return one stored def by name, as stored, without the join.

- each is validated against the shipped schema, in the v1 or the v2 form.
- a missing name is an error, not an empty result.
- to get the RegDef an application uses, call `resolve`, not `get_regdef`.

#### validate_all

`validate_all() -> ValidationReport`

Validate every def and the references between them.

- the report carries the per-kind counts and the issues, and `raise_on_errors()` turns any error into a
  raised exception.

### Writing defs

#### create, update, delete

`create_appdef(data) -> def`, `create_regdef(data) -> def`

`update_appdef(data) -> def`, `update_regdef(data) -> def`

`delete_appdef(name)`, `delete_regdef(name)`

Write one def, one pair of methods per collection.

- `create_*` adds a new def and fails if that name already exists. `update_*` replaces the whole def and
  fails if it does not exist. It does not merge, the read-modify-write is the caller's.
- each validates the def before writing, so a malformed def is rejected with no write, and returns the
  stored def.
- over `open_remote` a write commits and pushes. Over `open_local` it writes the file only.
- the filename without the extension is the def `name`.

### Downloading artifacts

#### download_artifact, download_artifacts

`download_artifact(appver, target, access_role="read", strategy=...) -> Path`

`download_artifacts(appvers, target, access_role="read", strategy=..., failfast=True) -> BulkDownloadReport`

Resolve an `app:version` and download its DD or SD artifact through artifacts_finder.

- a directory target receives `<target>/<app>/<version>/dd.json` or `sd.yaml`, a file target is used as the
  path.
- `access_role`, one of read, publish, or manage, picks the `accessRoles` entry that supplies the v2
  registry credentials.
- the bulk form downloads many, downloads a duplicate once, and with `failfast` stops new work on the first
  failure, lets the in-flight ones finish, and reports the rest.
- the call blocks and cannot run inside an active event loop.
- `strategy` selects which repositories a download probes and in what order. Its design is open, see below.

#### create_provider

`create_provider(registry_name, artifact_type="mavenDD", access_role="read") -> provider`

Build an artifacts_finder provider for a registry.

- it is a client method over a registry name, and returns a configured provider the consumer hands to
  artifacts_finder directly.
- `access_role` picks the credentials, as it does for a download.

### Repository-order strategy, open

The library exposes a `RepositoryOrderStrategy` that chooses which repositories a download probes and in
what order. Which strategies to offer, and which is the default, is still to be designed, so this spec does
not fix it. The download and bulk-download calls take it as an optional `strategy` argument.
