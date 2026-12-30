# Inventory Template CLI: sample

End-to-end sample: a reference environment, the folder of the Inventory Template `bss-business` in the template
repository (export schemas, the template and the Inventory values of a target environment), and the target
environment created from the template and the Inventory values.

```text
reference/                                          Instance repository with the reference environment ref-cluster/ref-env
template-repo/templates/inventory_templates/
  bss-business/                                     folder of the Inventory Template bss-business
    bss-business.yml                                Inventory Template                     goes to the artifact
    values/new-env.yml                              Inventory values of new-env            goes to the artifact
    schemas/                                        export schemas                         stays in the repository
target/                                             Instance repository with the target environment target-cluster/new-env
```

| Path                                     | How it was produced                                     |
| ---------------------------------------- | ------------------------------------------------------- |
| `reference/`                             | Written by hand                                         |
| `bss-business/schemas/`                  | `init-schemas`, then rules and descriptions set by hand |
| `bss-business/bss-business.yml`          | `generate-inventory-template`                           |
| `bss-business/values/new-env.yml`        | `init-values`, then values set by hand                  |
| `target/`                                | `generate-env`                                          |

Commands, run from this directory:

```text
python -m inventory_template init-schemas                --env reference/environments/ref-cluster/ref-env --template-repo template-repo --name bss-business
python -m inventory_template generate-inventory-template --env reference/environments/ref-cluster/ref-env --template-repo template-repo --name bss-business
python -m inventory_template init-values                 --template-repo template-repo --name bss-business --target-env new-env
python -m inventory_template generate-env                --env target/environments/target-cluster/new-env --template-repo template-repo --name bss-business
```

In the Instance pipeline, `generate-env` takes the template file from the artifact instead of the template repository:

```text
python -m inventory_template generate-env --env target/environments/target-cluster/new-env --template <artifact>/templates/inventory_templates/bss-business/bss-business.yml
```

It does not read the export schemas: a parameter with `envgeneNullValue` in the template is `require`, a parameter
with a value is `keep`. The Inventory values are taken from `values/new-env.yml` next to the template.

## How a parameter goes from the reference to the target environment

| Object and parameter                                                  | Reference environment             | Rule in the schema | Template               | Inventory values                     | Target environment                                                                     |
| --------------------------------------------------------------------- | --------------------------------- | ------------------ | ---------------------- | ------------------------------------ | -------------------------------------------------------------------------------------- |
| `env_definition` `inventory.clusterUrl`                               | `https://api.ref-cluster...`      | `require`          | `envgeneNullValue`     | `https://api.target-cluster...`      | From Inventory values                                                                  |
| `env_definition` `envTemplate.artifact`                               | `bss-template:25.1.3`             | `require`          | `envgeneNullValue`     | `bss-template:25.2.0`                | From Inventory values                                                                  |
| `env_definition` `inventory.tenantName`                               | `Applications`                    | `exclude`          | Absent                 | Absent                               | Absent                                                                                 |
| `env_definition` `envTemplate.envSpecificParamsets.bss`               | `bss-db`, `bss-tuning`            | `keep`             | `bss-db`, `bss-tuning` | Absent                               | `bss-db`, `bss-tuning`                                                                 |
| `env_definition` `envTemplate.envSpecificResourceProfiles`            | `bss: bss-ref-profile`            | `exclude`          | Absent                 | Absent                               | Absent: Resource Profile Overrides are not supported                                   |
| `bss-tuning` `parameters.apiUrl`                                      | `https://bss.ref.example.com/api` | `require`          | `envgeneNullValue`     | `https://bss.new-env...`             | From Inventory values                                                                  |
| `bss-tuning` `parameters.replicas`                                    | `2`                               | `keep`             | `2`                    | Absent: only `require` parameters    | `2`                                                                                    |
| `bss-tuning` `DEFAULT_SECRET_ENABLED` of `cloud-integration-platform` | `true`                            | `require`          | `envgeneNullValue`     | `envgeneNullValue` (not set)         | `envgeneNullValue`: the engineer sets it                                               |
| `bss-tuning` `LOG_LEVEL` of `cloud-integration-platform`              | `INFO`                            | `keep`             | `INFO`                 | Absent                               | `INFO`                                                                                 |
| `bss-db` (`cluster`) `parameters.DB_HOST`                             | `db.ref-cluster.local`            | `require`          | `envgeneNullValue`     | `db.target-cluster.local`            | From Inventory values. The object did not exist, so it is created on the cluster level |
| `bss-db` (`cluster`) `parameters.DB_POOL`                             | `50`                              | `keep`             | `50`                   | Absent                               | `50`                                                                                   |
| `bss-creds` `db-admin.data.password`                                  | `ref-secret`                      | `require`          | `envgeneNullValue`     | Absent: no values for credentials    | `envgeneNullValue`: the engineer sets it                                               |
| `site-vars` (`site`) `SITE_DOMAIN`                                    | `ref.example.com`                 | `require`          | `envgeneNullValue`     | `target.example.com`                 | From Inventory values, created in `environments/configuration/`                        |

Other things the sample shows:

- Inventory values contain only the `require` parameters of the template, with `envgeneNullValue` until the engineer
  sets a value. A value that stays `envgeneNullValue` is not applied.
- The `applications` list of `bss-tuning` is processed item by item by `appName`.
- Descriptions from the schemas are written as comments above the parameters in the template. From the template
  they go to the Inventory values and to the target environment.

`generate-env` report:

```text
generate-env | target-cluster/new-env (new) | template folder: template-repo/templates/inventory_templates/bss-business | values: template-repo/templates/inventory_templates/bss-business/values/new-env.yml

  + environments/target-cluster/new-env/Inventory/env_definition.yml         new, 5 from values
  + environments/target-cluster/parameters/bss-db.yml                        new, 1 from values
  + environments/target-cluster/new-env/Inventory/parameters/bss-tuning.yml  new, 1 to fill, 1 from values
      from values: parameters.apiUrl
      to fill: applications[cloud-integration-platform].parameters.DEFAULT_SECRET_ENABLED
  + environments/target-cluster/new-env/Inventory/credentials/bss-creds.yml  new, 2 to fill
  + environments/configuration/site-vars.yml                                 new, 1 from values

5 created, 8 from values, 3 to fill
```

The engineer sets `DEFAULT_SECRET_ENABLED` and the credential values in the target environment, then commits.
