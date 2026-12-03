# Architecture

The service's components and its read, resync, and write flows. For the rest, see
[api-reference.md](api-reference.md) for the API contract,
[data-model-and-layout.md](../model.md) for the data model and repository layout,
[consistency-and-sync.md](consistency-and-sync.md) for the consistency rules, and
[deployment-and-operations.md](deployment-and-operations.md) for the operational detail.

## Limitations

- Multizone is deferred, with one zone today.

## Open questions

1. Is this service worth building at all?
2. A separate service, or part of Colly?
3. Are webhooks needed?
4. Can the DNS layer health-check for failover?

## Overview

The service is a runtime resolver and cache over a Git source of truth, the dedicated defs repository.
The service is stateless over an external Git source of truth, with a rebuildable in-memory cache.
It resolves an application to its `Application`, the AppDef attributes with its RegDef joined in as
`registry`.

It returns the RegDef with its `credId` references, not the secret values, and it never contacts a
registry. The consumer adds the version and the credentials and downloads through the library and
artifacts_finder.

## Components

Each replica runs the same set of components, so the diagram shows one replica. The calls between
components are in-process.

```mermaid
flowchart TB
  subgraph svc["appregdef service"]
    api["Consumer API"]
    wh["Webhook receiver"]
    reader["Reader"]
    writer["Writer"]
    indexer["Indexer"]
    cache[("In-memory cache")]
    gitad["Git client"]
  end
  api -->|read| reader
  reader -->|lookup| cache
  api -->|write| writer
  wh -->|resync| indexer
  indexer -->|rebuild| cache
  indexer -->|fetch| gitad
  writer -->|commit, push| gitad
```

| Component        | Responsibility                                                                                          |
|------------------|---------------------------------------------------------------------------------------------------------|
| Consumer API     | exposes the API, validates the request and its token, enforces the read profile, calls Reader or Writer |
| Webhook receiver | receives the Git push notification and triggers a resync                                                |
| Reader           | returns a RegDef or AppDef by name, and for resolve joins them into the Application                     |
| Cache            | holds the def objects by name, an in-memory map now, swappable to a shared store later                  |
| Indexer          | cache writer, resyncs the whole repository to HEAD on a webhook or a timer and rebuilds the cache       |
| Writer           | create, update, and delete, checks the owners, validates, then commits and pushes the def               |
| Git client       | clone, fetch, commit, and push on the read and the write                                                |

## Topology

```mermaid
flowchart LR
  c["consumer"]
  kc["Keycloak<br/>IdP"]
  subgraph cA["cluster A"]
    subgraph sa["appregdef service"]
      ca[("in-memory cache")]
    end
  end
  subgraph cB["cluster B"]
    subgraph sb["appregdef service"]
      cb[("in-memory cache")]
    end
  end
  git[("appregdef git repo<br/>SOT")]
  c -->|"get token"| kc
  c --> sa
  kc -.->|"validate JWT"| sa
  kc -.->|"validate JWT"| sb
  c -.->|"failover"| sb
  sa <-->|"fetch, push"| git
  sb <-->|"fetch, push"| git
  classDef cache font-size:10px;
  class ca,cb cache;
```

The replicas run in more than one cluster over the one shared Git. Each replica is independent, with its
own **in-memory cache** and nothing shared:

- a replica loss leaves the others serving.
- Git unreachable keeps reads serving from the in-memory cache, only writes block.
- any replica can write, and Git serializes concurrent writers, so the replicas need no coordinator.

Freshness is a periodic Git poll per replica. A Git push webhook is a best-effort speed-up, it reaches one
replica and freshens only that one, so the poll is what brings the rest up to date. Replicas can briefly
sit at different commits, within one poll interval, an eventual consistency the deploy tolerates.

A consumer the reaches it through a stable internal name whose redundancy and failover are handled on the
network and DNS side, not by the consumer.

## Authentication and authorization

The service is an OIDC resource server. The Consumer API validates a bearer JWT from the platform Keycloak,
and enforces the authorization in process.

Writes are gated the same way everywhere, reads differ by deployment profile.

- **writes** (`create`, `update`, `delete`) always require a token. Each def carries `owners`, a list of
  Keycloak groups stored on the def. A write is allowed when any of the def's `owners` is one of the
  caller's `groups`, or the caller holds the `admin` role, otherwise `403`. `create` stamps the caller's
  group as the single `owners` entry. The write is then committed with the service's own Git identity, not
  the caller's.

- **reads** (`resolve`, `get`) are gated by the profile. The **offsite** profile serves them public, with
  no token. The **onsite** profile requires a valid token, any group, the owners are not checked.

Each def names its `owners`, the groups that may update or delete it:

```yaml
# an ApplicationDefinition
kind: ApplicationDefinition
name: billing
registryName: shared-platform
owners:                      # the Keycloak groups that may update or delete this def
  - team-billing
# the rest of the AppDef
```

```yaml
# a RegistryDefinition
kind: RegistryDefinition
version: v2
name: shared-platform
owners:                      # one or more groups
  - team-platform
  - team-billing
# authConfig and registries
```

## Data flows

### Read

```mermaid
sequenceDiagram
  participant C as Consumer
  participant API as Consumer API
  participant R as Reader
  participant Cache
  C->>API: resolve(app)
  API->>R: resolve
  R->>Cache: look up appdef and regdef by name
  Cache-->>R: the def objects
  R->>R: join the appdef and its regdef into the Application, as stored
  R-->>API: the Application, the appdef attributes with the resolved registry
  API-->>C: response
```

`getRegDef` and `getAppDef` are the same cache read without the join: the Reader returns the stored RegDef
or AppDef by name.

In the onsite profile the Consumer API requires a valid token before the read, see
[Authentication and authorization](#authentication-and-authorization). The offsite profile serves reads
public.

### Resync

```mermaid
sequenceDiagram
  participant GS as git server
  participant WR as Webhook receiver
  participant IX as Indexer
  participant GA as Git client
  participant Cache
  Note over GS,Cache: each replica resyncs on a periodic poll or a best-effort webhook
  GS->>WR: webhook on push
  WR->>IX: resync
  IX->>GA: fetch to HEAD and read the whole repo
  GA-->>IX: all def files
  IX->>IX: parse, malformed entries skipped
  IX->>Cache: rebuild the cache to HEAD
```

### Write

```mermaid
sequenceDiagram
  participant C as Consumer
  participant API as Consumer API
  participant W as Writer
  participant GA as Git client
  C->>API: create, update, or delete a def, with a bearer token
  API->>API: validate the JWT, read the groups
  API->>W: write request with the caller's groups
  W->>W: create stamps owners, update and delete check them, else 403
  W->>W: validate the schema and the name
  W->>GA: commit and push on the write worktree, fetch-rebase retry on a non-fast-forward
  GA-->>W: pushed
  W-->>API: the written object
  API-->>C: object
```

A write returns once the commit is pushed. The cache catches up through the resync the push triggers, so
reads are eventually consistent with a write.
