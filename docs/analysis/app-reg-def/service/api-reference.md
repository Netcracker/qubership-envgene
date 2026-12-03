# API reference

- [API reference](#api-reference)
  - [Conventions](#conventions)
  - [Applications](#applications)
    - [Resolve an application](#resolve-an-application)
    - [Resolve applications in bulk](#resolve-applications-in-bulk)
  - [Registry definitions](#registry-definitions)
    - [Get a registry definition](#get-a-registry-definition)
    - [Create a registry definition](#create-a-registry-definition)
    - [Update a registry definition](#update-a-registry-definition)
    - [Delete a registry definition](#delete-a-registry-definition)
  - [Application definitions](#application-definitions)
    - [Get an application definition](#get-an-application-definition)
    - [Create an application definition](#create-an-application-definition)
    - [Update an application definition](#update-an-application-definition)
    - [Delete an application definition](#delete-an-application-definition)
  - [Error model](#error-model)

The appregdef service is a forward design, not in the delivered first version, which is the library. This
page specifies the planned HTTP API. Each operation is a titled section, with its method and path in the
body. Resolving an application returns the joined defs as an `Application`, and the consumer adds the
version and the credentials and downloads through the library and artifacts_finder. The write operations
create, update, and delete defs in Git. This page is the human-readable companion to `openapi.yaml`. The
objects in the payloads are in [model.md](../model.md).

## Conventions

- base path `/api/v1`, media type `application/json`.
- the service is an OIDC resource server over the platform Keycloak, see
  [architecture.md](architecture.md#authentication-and-authorization). Writes require a token whose
  `groups` include one of the def's `owners`, or the `admin` role. Reads are public in the offsite profile and
  require a token in the onsite profile.
- the service returns defs with their `credId` references, not the secret values, and it never contacts a
  registry. Building the provider and downloading are the consumer's, through the library and
  artifacts_finder.
- errors share one shape and one status-code catalog, in [Error model](#error-model). Each operation notes
  the codes it returns.
- `listRegDefs` and `listAppDefs` (open, O3) are not specified here yet. The write operations are the
  parked target shape (P1), their semantics are settled but not built.

## Applications

The resolved join of an AppDef and the RegDef it names. The raw defs are under
[Application definitions](#application-definitions) and [Registry definitions](#registry-definitions).

### Resolve an application

`GET /api/v1/applications/{app}`

**Authorization:** public in the offsite profile, a token in the onsite profile.

Returns the resolved `Application`, the AppDef attributes with the RegDef joined in as `registry`.
Version-independent. The pair to `GET /api/v1/application-definitions/{name}`, which returns the raw AppDef.

**Parameters:**

- `app` (path, required): the application name.

**Request:**

```text
GET /api/v1/applications/billing
```

**Response:** `200 OK`

```yaml
# the Application: the AppDef attributes with the RegDef joined in as registry
name: billing
registryName: shared-platform
groupId: com.example.billing
artifactId: billing-dd
solutionDescriptor: false
supportParallelDeploy: false
deployParameters:
  BILLING_DB_HOST: billing-db.example.local
technicalConfigurationParameters:
  LOG_LEVEL: INFO
metadata:
  releaseName: billing
# the resolved RegDef, v1 or v2, see ../model.md
registry:
  name: shared-platform
  version: v2
  # authConfig and the registry sections
```

**Logic:**

1. Look up the AppDef by `app` in the cache. If it is absent, `404`.
2. Look up the RegDef named by the AppDef `registryName`. If it is absent, `422`, the def points at a
   registry that does not exist.
3. Return the Application, the AppDef attributes with the RegDef joined in as `registry`, as stored, v1 or
   v2.

The service does not select DD or SD, build a provider, mint auth, or touch a registry. The consumer does
that work with the version and the credentials, through the library and artifacts_finder.

### Resolve applications in bulk

`POST /api/v1/applications`

**Authorization:** public in the offsite profile, a token in the onsite profile.

Resolves a list of applications in one call. This is a read, `POST` carries the list in the body. There is
no create on this collection, an `Application` is derived from the defs and never stored, so `POST` is free
to mean the batch resolve.

**Parameters:**

- body (required): a list of application names.

**Request:**

```yaml
- billing
- payments
```

**Response:** `200 OK`, one entry per request item, in request order, so one bad entry does not fail the
batch:

```yaml
- name: billing
  # the Application, as in the single form
- error:
    code: not_found
    message: application payments is not known
```

**Logic:**

1. Validate the body, a non-empty list of application names.
2. Run the single-resolve logic for each against the cache.
3. Return an Application or a per-entry error for each, in request order.

## Registry definitions

CRUD over the stored RegDefs.

### Get a registry definition

`GET /api/v1/registry-definitions/{name}`

**Authorization:** public in the offsite profile, a token in the onsite profile.

Returns a RegDef by name, with no application. The way to reach a registry directly, for publish and
promote flows.

**Parameters:**

- `name` (path, required): the RegDef name.

**Request:**

```text
GET /api/v1/registry-definitions/shared-platform
```

**Response:** `200 OK`

```yaml
# the RegDef as stored, v1 or v2, see ../model.md
name: shared-platform
version: v2
authConfig:
  nexus-up:
    provider: nexus
    authMethod: userPass
    accessRoles:
      read: nexus-read
registries:
  - artifactType: maven
    authConfig: nexus-up
    repositories:
      - type: release
        url: https://nexus.example.com/repository/maven-releases
        repoName: maven-releases
  # ... other artifact types
```

**Logic:**

1. Look up the RegDef by `name` in the cache. If it is absent, `404`.
2. Return the RegDef as stored.

### Create a registry definition

`POST /api/v1/registry-definitions`

**Authorization:** a token in one of the def's `owners`, or `admin`. `create` stamps the caller's group.

Creates a RegDef. Parked (P1), the shape is settled. The write is eventually consistent. The response
carries the written object, and the cache catches up on the next resync.

**Parameters:**

- body (required): the RegDef object.

**Request:**

```yaml
name: shared-platform
version: v2
authConfig:
  nexus-up:
    provider: nexus
    authMethod: userPass
    accessRoles:
      read: nexus-read
registries:
  - artifactType: maven
    authConfig: nexus-up
    repositories:
      - type: release
        url: https://nexus.example.com/repository/maven-releases
        repoName: maven-releases
```

**Response:** `201 Created` with the written object. `409` if a def with that name already exists.

**Logic:**

1. Validate the body against the schema, and validate or normalize the name to the kebab DNS-safe
   convention.
2. If a def with that name already exists, `409`.
3. Commit and push the new file to the defs repository, with a fetch-rebase retry on a non-fast-forward.
4. Return the written object. A following resolve sees it once the push-triggered resync lands.

### Update a registry definition

`PUT /api/v1/registry-definitions/{name}`

**Authorization:** a token in one of the def's `owners`, or `admin`.

Updates an existing RegDef. Parked (P1), the shape is settled.

**Parameters:**

- `name` (path, required): the RegDef name.
- body (required): the full RegDef object.

**Response:** `200 OK` with the written object. `404` if the def is absent.

**Logic:**

1. Validate the body against the schema and the name.
2. If no def with that name exists, `404`.
3. Commit and push the change, with a fetch-rebase retry on a non-fast-forward. A real overlap, two commits
   changing the same def, surfaces as `409`.
4. Return the written object. The cache catches up on the next resync.

### Delete a registry definition

`DELETE /api/v1/registry-definitions/{name}`

**Authorization:** a token in one of the def's `owners`, or `admin`.

Deletes a RegDef. Parked (P1).

**Parameters:**

- `name` (path, required): the RegDef name.

**Response:** `204 No Content`. `404` if the def is absent.

**Logic:**

1. If no def with that name exists, `404`.
2. Commit and push the removal, with a fetch-rebase retry on a non-fast-forward.
3. The cache catches up on the next resync. A dangling `registryName` on an AppDef that pointed at it
   surfaces as a `422` on the next resolve, not here.

## Application definitions

CRUD over the stored AppDefs.

### Get an application definition

`GET /api/v1/application-definitions/{name}`

**Authorization:** public in the offsite profile, a token in the onsite profile.

Returns an AppDef by name, without resolving its registry. The raw stored definition.

**Parameters:**

- `name` (path, required): the AppDef name.

**Request:**

```text
GET /api/v1/application-definitions/billing
```

**Response:** `200 OK`

```yaml
# the AppDef as stored, see ../model.md
name: billing
registryName: shared-platform
groupId: com.example.billing
artifactId: billing-dd
solutionDescriptor: false
supportParallelDeploy: false
deployParameters:
  BILLING_DB_HOST: billing-db.example.local
technicalConfigurationParameters:
  LOG_LEVEL: INFO
```

**Logic:**

1. Look up the AppDef by `name` in the cache. If it is absent, `404`.
2. Return the AppDef as stored.

### Create an application definition

`POST /api/v1/application-definitions`

**Authorization:** a token in one of the def's `owners`, or `admin`. `create` stamps the caller's group.

Creates an AppDef. The application-definitions write operations mirror the registry-definitions ones, over
the AppDef object. Parked (P1).

**Response:** `201 Created` with the written object. `409` if an AppDef with that name already exists.

**Logic:**

As the create-a-registry-definition operation, validating the AppDef schema and writing to the
`application-definitions/` folder.

### Update an application definition

`PUT /api/v1/application-definitions/{name}`

**Authorization:** a token in one of the def's `owners`, or `admin`.

Updates an existing AppDef. Parked (P1).

**Response:** `200 OK` with the written object. `404` if the AppDef is absent.

**Logic:**

As the update-a-registry-definition operation, over the AppDef object.

### Delete an application definition

`DELETE /api/v1/application-definitions/{name}`

**Authorization:** a token in one of the def's `owners`, or `admin`.

Deletes an AppDef. Parked (P1).

**Response:** `204 No Content`. `404` if the AppDef is absent.

**Logic:**

As the delete-a-registry-definition operation, over the AppDef object.

## Error model

Every error shares one body:

```yaml
# a stable machine-readable code
code: not_found
# a human-readable summary
message: application payments is not known
# optional, the offending field or name and other context
details:
  app: payments
```

The status codes across the operations:

| Code  | Meaning                                                                          |
|-------|----------------------------------------------------------------------------------|
| `400` | the request is malformed, a required parameter or body field is missing or wrong |
| `401` | the request is unauthenticated                                                   |
| `403` | the caller lacks permission for the verb                                         |
| `404` | the app, the def, or the addressed object is not found                           |
| `409` | a create on an existing def, or a write overlap on the same def                  |
| `422` | the def fails schema or name validation, or has a broken reference               |
| `503` | Git is unreachable on a write, reads keep serving the cache and do not 503       |
| `500` | an unexpected internal error                                                     |

> [!NOTE]
> Reads stay available when Git is unreachable. They serve the last cache and never return `503`. Only
> writes, which must reach Git, can.
