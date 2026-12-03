# Configure resource profiles

- [Configure resource profiles](#configure-resource-profiles)
  - [Description](#description)
  - [How profiles resolve](#how-profiles-resolve)
  - [Scenario 1: Do not manage performance parameters](#scenario-1-do-not-manage-performance-parameters)
  - [Scenario 2: Use a baseline for all environments](#scenario-2-use-a-baseline-for-all-environments)
  - [Scenario 3: Use a different baseline for one environment](#scenario-3-use-a-different-baseline-for-one-environment)
  - [Scenario 4: Use a baseline with custom values for one environment](#scenario-4-use-a-baseline-with-custom-values-for-one-environment)
  - [Scenario 5: Use a baseline with custom values for a cluster](#scenario-5-use-a-baseline-with-custom-values-for-a-cluster)
  - [Scenario 6: Use a baseline with custom values for all environments](#scenario-6-use-a-baseline-with-custom-values-for-all-environments)
  - [Scenario 7: Add custom values for one environment on top of a template override](#scenario-7-add-custom-values-for-one-environment-on-top-of-a-template-override)
  - [Scenario 8: Set the baseline of one application](#scenario-8-set-the-baseline-of-one-application)
  - [Scenario 9: Deploy every application of the run on one baseline](#scenario-9-deploy-every-application-of-the-run-on-one-baseline)
  - [Best practices](#best-practices)
  - [Related documentation](#related-documentation)

## Description

This guide shows how to configure resource profiles for environments in EnvGene. Resource profiles
control performance-related parameters such as CPU and memory limits, requests, and replica counts.

A service gets these parameters from two sources: a **baseline** - a named set the application provides
(for example `dev` or `prod`) - and **custom values** you set in an override on top of the baseline. Both
are performance parameters: the baseline is the application's set, custom values are yours.

This guide assumes a Template repository with Cloud and Namespace templates and an Instance repository with at
least one target environment already exist. The baseline names come from the application developer, so check the
application Helm chart if you are unsure which baselines an application defines.

Each scenario below covers a distinct intent - read its "When to use" line to confirm it matches your
situation before following the steps. This guide configures profiles on the namespace.

## How profiles resolve

An override affects a namespace through two things: whether it is associated with that namespace, and what
it carries.

**Association determines what applies.** An override applies to a namespace only when it is referenced by
name: `profile.name` on the namespace or cloud template (a template override), or an entry in
`envSpecificResourceProfiles` in `env_definition.yml` (an environment-specific override). An override file
that nothing references is ignored, wherever it sits.

**Location determines which file a name resolves to.** A referenced environment-specific name is resolved
by searching the environment's `Inventory/resource_profiles/` first, then the cluster scope
(`<cluster>/resource_profiles/`), then the global scope (`environments/resource_profiles/`). The first
match wins, so the most specific scope takes precedence. Placing one file at cluster or global scope lets
several environments reference the same name without copying it.

**What the override carries determines the result.** An override can carry custom values, a `baseline`
name, or both. The `baseline` selects the application's parameter set. Custom values apply on top of the
baseline parameters.

Baseline precedence, highest first: the baseline of an application entry in the override, then the
environment-specific override's baseline, then the template override's baseline, then the baseline set on the
namespace. An application-level baseline applies only to the services of that application.

For the full resolution rules and the outcome table, see the
[resource profile feature doc](/docs/features/resource-profile.md).

## Scenario 1: Do not manage performance parameters

**When to use:** You do not manage performance parameters for this environment.

Take no action. Omit `profile` from the namespace template and omit `envSpecificResourceProfiles` from
`env_definition.yml`. The application receives no resource profile parameters.

## Scenario 2: Use a baseline for all environments

**When to use:** Every environment of this type should use one of the application's baselines as-is, with no
custom values.

Set `profile.baseline` on the namespace template (do not create an override file and omit `profile.name`):

```yaml
# templates/env_templates/<template-name>/<namespace>.yml.j2
profile:
  baseline: "dev"
```

The baseline value is a free-form string. Use the name the application defines, not a fixed list. The Effective
Set calculator applies the `dev` baseline parameters for each service that defines that baseline. Services that
ship no baselines receive no baseline parameters.

Then release the template and generate an environment against the new template version.

**Sample:** a namespace template that sets only a baseline -
`docs/samples/template-repository/templates/env_templates/simple/billing.yml.j2`.

## Scenario 3: Use a different baseline for one environment

**When to use:** One environment needs a different baseline than the others (for example, the rest use `dev`
and this one needs `prod`).

This scenario assumes the namespace already has a template override (a Template Resource Profile Override,
see Scenario 6). Changing the baseline requires replace mode: your environment-specific override replaces
that template override entirely and sets its own baseline. If the namespace has no template override, use
Scenario 4 (a standalone override) instead.

> [!WARNING]
> Merging a different baseline on top of a template override that sets custom values is the wrong path.
> When the template override sets custom values and its baseline differs from the environment-specific override's
> baseline, environment build warns. Use replace mode.

Create the environment-specific override in the Instance repository, setting only the `baseline`:

```yaml
# environments/cluster-01/env-01/Inventory/resource_profiles/core-prod-override.yml
name: "core-prod-override"
baseline: "prod"
```

The override carries no `applications`, so it sets no custom values. Replace mode drops the template override,
so the environment uses the `prod` baseline with no custom values. Set `baseline` to a baseline the application
defines.

If the new baseline also needs custom values, add an `applications` block to this override, the same shape as
in Scenario 4. Replace mode still applies, so these values are the environment's complete override and nothing
from the template override is kept.

Reference the override in `env_definition.yml` and set replace mode:

```yaml
# environments/cluster-01/env-01/Inventory/env_definition.yml
inventory:
  config:
    mergeEnvSpecificResourceProfiles: false
envTemplate:
  envSpecificResourceProfiles:
    core: "core-prod-override"
```

The key under `envSpecificResourceProfiles` is the namespace folder name under `Namespaces/` in the generated
environment instance. Then commit to the Instance repository and trigger environment generation.

**Sample:** a baseline-only override and its replace-mode `env_definition.yml` -
`docs/samples/instance-repository/environments/cluster-01/env-01/`.

## Scenario 4: Use a baseline with custom values for one environment

**When to use:** You need to set custom values for one environment that has no template override yet.

When the namespace template has no `profile.name`, EnvGene attaches this override to the namespace
automatically.

Create the override in the environment's `Inventory/resource_profiles/` folder:

```yaml
# environments/cluster-01/env-01/Inventory/resource_profiles/core-prod-override.yml
name: "core-prod-override"
baseline: "prod"
applications:
  - name: "Core"
    services:
      - name: "core-service"
        parameters:
          - name: "CPU_LIMIT"
            value: "2000m"
          - name: "MEMORY_LIMIT"
            value: "2Gi"
```

Set `baseline` to a baseline the application defines. Reference the override in `env_definition.yml`:

```yaml
# environments/cluster-01/env-01/Inventory/env_definition.yml
envTemplate:
  envSpecificResourceProfiles:
    core: "core-prod-override"
```

No `mergeEnvSpecificResourceProfiles` setting is needed. The default (`true`) is fine because there is no
template override to merge with. Then commit to the Instance repository and trigger environment generation.

## Scenario 5: Use a baseline with custom values for a cluster

**When to use:** Every environment in a cluster needs the same custom values.

Place the override at cluster scope. EnvGene searches the most specific location first, so any
environment that has its own override in `Inventory/resource_profiles/` still uses that one instead.

Create the override at cluster scope:

```yaml
# environments/cluster-01/resource_profiles/core-cluster-override.yml
name: "core-cluster-override"
baseline: "prod"
applications:
  - name: "Core"
    services:
      - name: "core-service"
        parameters:
          - name: "CPU_LIMIT"
            value: "1500m"
          - name: "MEMORY_LIMIT"
            value: "1536Mi"
```

In each environment's `env_definition.yml`, reference the override by name:

```yaml
envTemplate:
  envSpecificResourceProfiles:
    core: "core-cluster-override"
```

The file does not need to exist in each environment's folder. EnvGene finds it at cluster scope.
All environments that reference the same name share the same file. Then commit to the Instance repository and
trigger environment generation.

**Sample:** a cluster-scope override -
`docs/samples/instance-repository/environments/cluster-01/resource_profiles/cloud-specific-profile.yml`.

## Scenario 6: Use a baseline with custom values for all environments

**When to use:** Every environment of this type needs the same baseline and the same custom values.

Create a Template Resource Profile Override in the Template repository and reference it via `profile.name`
on the namespace template.

Create the override in the Template repository:

```yaml
# templates/resource_profiles/dev-core-override.yml
name: "dev-core-override"
baseline: "dev"
description: "Dev profile for core namespace"
applications:
  - name: "Core"
    services:
      - name: "core-service"
        parameters:
          - name: "CPU_LIMIT"
            value: "500m"
          - name: "MEMORY_LIMIT"
            value: "512Mi"
          - name: "REPLICAS"
            value: "1"
```

Reference the override via `profile.name` on the namespace template:

```yaml
# templates/env_templates/<template-name>/<namespace>.yml.j2
profile:
  name: "dev-core-override"
  baseline: "dev"
```

Both `profile.name` and `profile.baseline` are optional. Setting `profile.baseline` here makes the namespace
baseline available as the lowest-priority fallback when no override sets one. Then release the template and
generate an environment against the new template version.

**Sample:** template overrides -
`docs/samples/template-repository/templates/resource_profiles/`.

## Scenario 7: Add custom values for one environment on top of a template override

**When to use:** A template override already exists and one environment needs extra custom values on top of it,
keeping the same baseline.

Use MERGE mode (the default). Both overrides must carry the same `baseline`. If you need a
different baseline, use Scenario 3 instead.

This scenario assumes the namespace already has a template override (see Scenario 6).

Create the environment-specific override in the Instance repository:

```yaml
# environments/cluster-01/env-01/Inventory/resource_profiles/core-prod-extra.yml
---
name: "core-prod-extra"
baseline: "prod"
applications:
  - name: "Core"
    services:
      - name: "tenant-manager"
        parameters:
          - name: "REPLICAS"
            value: "3"
```

Set `baseline` to the same value the template override carries. When both overrides set custom values and their
baselines differ, environment build warns. Reference the override in `env_definition.yml` and do not set
`mergeEnvSpecificResourceProfiles` (or set it to `true` explicitly):

```yaml
# environments/cluster-01/env-01/Inventory/env_definition.yml
envTemplate:
  # ...
  envSpecificResourceProfiles:
    core: "core-prod-extra"
```

Then commit to the Instance repository and trigger environment generation.

In the generated environment instance, the result file takes the name of the template override.
The environment-specific entries are merged in: entries the template does not have are added, and
conflicting values use the environment-specific value.

**Sample:** an environment-specific override merged onto a template override -
`docs/samples/instance-repository/environments/cluster-01/env-02/`.

## Scenario 8: Set the baseline of one application

**When to use:** One application of the namespace has to use another baseline than the rest of the namespace.

An entry of `applications` carries its own `baseline`. It is the baseline of that application, instead of the
`baseline` of the whole override, and it takes the same free-form baseline name the application defines. An
application that sets no custom values still needs an empty `services` list.

```yaml
# environments/cluster-01/env-01/Inventory/resource_profiles/core-app-baseline.yml
name: "core-app-baseline"
baseline: "prod"
applications:
  - name: "Core"
    baseline: "prod-nonha"
    services: []
  - name: "Billing"
    services:
      - name: "billing-api"
        parameters:
          - name: "REPLICAS"
            value: "3"
```

`Core` uses the `prod-nonha` baseline, `Billing` and every other application of the namespace use `prod`.
Reference the override in `env_definition.yml` as in Scenario 4, then commit to the Instance repository and
trigger environment generation.

**Sample:** an application-level baseline and its `env_definition.yml` -
`docs/samples/instance-repository/environments/cluster-01/env-05/`.

## Scenario 9: Deploy every application of the run on one baseline

**When to use:** The applications a run deploys have to use the baseline named by the run, and keep it for later
deployments, without editing the Instance repository beforehand.

Run the deployment with [`PROFILE`](/docs/instance-pipeline-parameters.md#profile):

```text
ENV_NAMES=cluster-01/env-01
PIPELINE_TYPE=GITLAB_DEPLOY
OPERATION_TYPE=DEPLOY
APPLICATION_VERSIONS=Core:1.0.0
PROFILE=prod
```

At `PIPELINE_TYPE: LEGACY`, the run also needs `ENV_BUILDER: true`. A run that does not deploy, or that does not run
`env_build`, ignores `PROFILE` with a warning.

The `env_build` step writes `baseline: prod` for every application of the run to
`Inventory/resource_profiles/<deploy-postfix>-profile-override.yml` and records this file for the Namespace in
`env_definition.yml`:

```yaml
# environments/cluster-01/env-01/Inventory/env_definition.yml
envTemplate:
  envSpecificResourceProfiles:
    core: "core-app-baseline"
  generatedProfileDefaults:
    # Generated by EnvGene from the PROFILE pipeline parameter, do not edit.
    core: "core-profile-override"
```

What to expect:

- The generated override is the last layer of the Namespace. For an application the run deploys, the baseline of the
  run wins over the baseline your own override sets. Your custom values stay.
- A later run changes only the applications it deploys. The other applications in the generated file keep their
  baseline. A run without `PROFILE` changes nothing in the file.
- An application that does not define the named baseline uses the baseline of the profile, and the Effective Set
  generation warns about it.
- In a Blue-Green environment, the origin and the peer Namespace share one generated file. Each side gets its own
  entry in `generatedProfileDefaults` when it is deployed.
- Do not write `generatedProfileDefaults` by hand, and do not name an override of your own with the
  `-profile-override` ending. The environment build ignores such a name in `envSpecificResourceProfiles` with a warning.

To return an application to the baseline of the Namespace, delete its entry from the generated file. To remove the
generated override completely, delete the file and its entries in `generatedProfileDefaults` together: an entry that
names a missing file fails the environment build. Then commit to the Instance repository and trigger environment
generation.

**Sample:** a generated override and its `env_definition.yml` -
`docs/samples/instance-repository/environments/cluster-01/env-06/`.

## Best practices

**Set a baseline on every override that sets custom values.** An override that sets custom values but no
`baseline` generates a warning. The `baseline` field is optional in the schema for backward compatibility, but
setting it is mandated by configuration best practice.

**Give every override file a distinct filename.** The environment build copies every referenced override into the
`Profiles/` directory of the Environment Instance under its filename, so two files of one name collide there even when
they sit in different scopes, and only the one copied last reaches the environment. The build warns about the
collision, see [Resource profiles](/docs/features/resource-profile.md#naming-rules-for-resource-profile-override).

**Do not set `baseline: ""`** (empty string). An empty string is treated as absent in the resolution
logic. Omit the field instead if you want no baseline selection.

**Use REPLACE to change the baseline.** Merge mode is the right tool for adding custom values within the
same baseline. Replace mode is the right tool for switching to a different baseline in one environment.

**Prefer namespace scope.** Cloud-level profiles exist for rare cases where no namespace is appropriate.
Use namespace scope for all standard configurations.

**Use an application-level baseline for exceptions only.** Set the namespace baseline for what most applications need,
and set an application-level baseline only for the applications that differ. Many application-level baselines in one
namespace make the effective baseline harder to trace.

## Related documentation

- [Resource profiles](/docs/features/resource-profile.md) - full resolution rules, baseline precedence, and the
  outcome table
- [`env_build` step](/docs/technical-design/instance-pipeline/steps/env-build.md) - how the template and
  environment-specific overrides are combined
- [Calculator CLI](/docs/features/calculator-cli.md) - how the baseline and override are resolved
- [Template Resource Profile Override](/docs/envgene-objects.md#template-resource-profile-override) -
  schema reference
- [Environment Specific Resource Profile Override](/docs/envgene-objects.md#environment-specific-resource-profile-override) -
  schema reference
- [Environment Inventory](/docs/envgene-configs.md#env_definitionyml) - `env_definition.yml`
  structure and parameters including `mergeEnvSpecificResourceProfiles`
- [ADR-0006](/docs/adr/0006-resource-profile-baseline-override-resolution.md) - design decisions
  behind the resolution model
- [ADR-0013](/docs/adr/0013-select-resource-profile-baseline-per-application-at-deployment.md) - the
  application-level baseline and profile selection at deployment
- [`PROFILE`](/docs/instance-pipeline-parameters.md#profile) - pipeline parameter reference
