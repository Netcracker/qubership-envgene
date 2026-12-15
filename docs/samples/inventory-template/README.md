# Inventory Template CLI: sample

End-to-end sample: a reference environment, its export schemas, the Inventory Template exported from it, the Inventory
values of a target environment, and the target environment created from the template and the Inventory values.

```text
reference/                                   Instance repository with the reference environment ref-cluster/ref-env
workspace/                                   CLI workspace of the reference environment
  schemas/                                   export schemas
  template/inventory-template.yml            Inventory Template
  values/target-cluster/new-env/             Inventory values of the target environment
target/                                      Instance repository with the target environment target-cluster/new-env
```

| Path                                        | How it was produced                                     |
| ------------------------------------------- | ------------------------------------------------------- |
| `reference/`                                | Written by hand                                         |
| `workspace/schemas/`                        | `init-schemas`, then rules and descriptions set by hand |
| `workspace/template/inventory-template.yml` | `generate-inventory-template`                           |
| `workspace/values/target-cluster/new-env/`  | `init-values`, then values set by hand                  |
| `target/`                                   | `generate-env`                                          |

Commands, run from this directory:

```text
python -m inventory_template_cli init-schemas                --env reference/environments/ref-cluster/ref-env    --workspace workspace
python -m inventory_template_cli generate-inventory-template --env reference/environments/ref-cluster/ref-env    --workspace workspace
python -m inventory_template_cli init-values                 --env target/environments/target-cluster/new-env --workspace workspace
python -m inventory_template_cli generate-env                --env target/environments/target-cluster/new-env --workspace workspace
```

## How a parameter goes from the reference to the target environment

| Object and parameter                                                  | Reference environment             | Rule in the schema | Template               | Inventory values                    | Target environment                                                                     |
| --------------------------------------------------------------------- | --------------------------------- | ------------------ | ---------------------- | ----------------------------------- | -------------------------------------------------------------------------------------- |
| `env_definition` `inventory.clusterUrl`                               | `https://api.ref-cluster...`      | `require`          | `envgeneNullValue`     | `https://api.target-cluster...`     | From Inventory values                                                                  |
| `env_definition` `envTemplate.artifact`                               | `bss-template:25.1.3`             | `require`          | `envgeneNullValue`     | `bss-template:25.2.0`               | From Inventory values                                                                  |
| `env_definition` `inventory.tenantName`                               | `Applications`                    | `exclude`          | Absent                 | `envgeneNullValue`                  | Absent                                                                                 |
| `env_definition` `envTemplate.envSpecificParamsets.bss`               | `bss-db`, `bss-tuning`            | `keep`             | `bss-db`, `bss-tuning` | `envgeneNullValue`                  | `bss-db`, `bss-tuning`                                                                 |
| `env_definition` `envTemplate.envSpecificResourceProfiles`            | `bss: bss-ref-profile`            | `exclude`          | Absent                 | `envgeneNullValue`                  | Absent: Resource Profile Overrides are not supported                                   |
| `bss-tuning` `parameters.apiUrl`                                      | `https://bss.ref.example.com/api` | `require`          | `envgeneNullValue`     | `https://bss.new-env...`            | From Inventory values                                                                  |
| `bss-tuning` `parameters.replicas`                                    | `2`                               | `keep`             | `2`                    | `5`                                 | `2`: Inventory values are not applied to `keep`                                        |
| `bss-tuning` `DEFAULT_SECRET_ENABLED` of `cloud-integration-platform` | `true`                            | `require`          | `envgeneNullValue`     | `envgeneNullValue` (not set)        | `envgeneNullValue`: the engineer sets it                                               |
| `bss-tuning` `LOG_LEVEL` of `cloud-integration-platform`              | `INFO`                            | `keep`             | `INFO`                 | `envgeneNullValue`                  | `INFO`                                                                                 |
| `bss-db` (`cluster`) `parameters.DB_HOST`                             | `db.ref-cluster.local`            | `require`          | `envgeneNullValue`     | `db.target-cluster.local`           | From Inventory values. The object did not exist, so it is created on the cluster level |
| `bss-db` (`cluster`) `parameters.DB_POOL`                             | `50`                              | `keep`             | `50`                   | `envgeneNullValue`                  | `50`                                                                                   |
| `bss-creds` `db-admin.data.password`                                  | `ref-secret`                      | `require`          | `envgeneNullValue`     | No Inventory values for credentials | `envgeneNullValue`: the engineer sets it                                               |
| `site-vars` (`site`) `SITE_DOMAIN`                                    | `ref.example.com`                 | `require`          | `envgeneNullValue`     | `target.example.com`                | From Inventory values, created in `environments/configuration/`                        |

Other things the sample shows:

- Inventory values contain all parameters of the schema with `envgeneNullValue`. Only the values the engineer set are
  applied, and only to `require` parameters.
- The `applications` list of `bss-tuning` is processed item by item by `appName`.
- Descriptions from the schemas are written as comments above the parameters in the template, in Inventory values and
  in the target environment.

`generate-env` report:

```text
generate-env | target-cluster/new-env (new)

  + environments/target-cluster/new-env/Inventory/env_definition.yml         new, 5 from values
  + environments/target-cluster/parameters/bss-db.yml                        new, 1 from values
  + environments/target-cluster/new-env/Inventory/parameters/bss-tuning.yml  new, 1 to fill, 1 from values
      from values: parameters.apiUrl
      not applied: parameters.replicas (rule keep)
      to fill: applications[cloud-integration-platform].parameters.DEFAULT_SECRET_ENABLED
  + environments/target-cluster/new-env/Inventory/credentials/bss-creds.yml  new, 2 to fill
  + environments/configuration/site-vars.yml                                 new, 1 from values

5 created, 8 from values, 3 to fill
```

The engineer sets `DEFAULT_SECRET_ENABLED` and the credential values in the target environment, then commits.
