# envgene-yaml - YAML files, JSON schemas, and the EnvGene config

Distribution `envgene-yaml` (version is a setuptools formality, not published anywhere; see root `AGENTS.md` "Python
module layout"). Python 3.12+. Depends on `envgene-common`, ruyaml, ruamel.yaml, PyYAML, jschon, jschon-sort, and
jsonschema. The GSF pre-commit hook copies this distribution, so it must not import anything heavier.

## Module reference

| Module                  | Responsibility                                                                                                                                                                                                                                                                                                                                                                |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `envgene.yaml.comments` | `remove_all_comments`, `remove_empty_list_comments`, `normalize_comments`, `alignYamlComments`, `deleteCommentByKey`, `copy_comment_by_key`                                                                                                                                                                                                                                   |
| `envgene.yaml.io`       | `openYaml`, `readYaml`, `write_yaml_file`, `dumpYamlToStr`, thread-local `yaml` and `safe_yaml` processors, string quoting, nested attributes, `merge_yaml_into_target`, YAML file search, `dump_as_yaml_format`; `set_nested_yaml_attribute`, `store_value_to_yaml`, `merge_dict_key_with_comment` (a model with `store_value`, such as `YamlBacked`, is updated through it) |
| `envgene.yaml.schema`   | `get_schema`, `validate_yaml_by_scheme_or_fail`, `validate_yaml_data_by_schema`, `sortYaml` (schema name or path), `sort_yaml_by_schema_file` (schema file path), `beautifyYaml`; `jschon.create_catalog('2020-12')` at import                                                                                                                                                |
| `envgene.yaml.config`   | `get_envgene_config_yaml`: `configuration/config.yml` read as raw YAML and checked against `config.schema.json`                                                                                                                                                                                                                                                               |

`envgene.yaml.schema` imports `envgene.yaml.io`, never the other way. `write_yaml_file` does not validate: call
`validate_yaml_by_scheme_or_fail` before it when the content must match a schema. It removes only the comments of
emptied lists. A credential file is written by the cred store, which removes all comments with `remove_all_comments`.

## Tests

```bash
cd modules/envgene-yaml
python -m pytest tests
```
