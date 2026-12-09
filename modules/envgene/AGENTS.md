# envgenehelper — Core Python Library

Pip-installable package (`envgenehelper`, v0.0.1 — version is a setuptools formality, not published anywhere; see root `AGENTS.md` "Python module layout"). Python 3.12+. All public symbols are re-exported lazily (PEP 562) from `__init__.py`: a name is imported on first access, and `import envgenehelper` installs the `sys.excepthook` of `envgene.common.logging`. Imported by every other Python module in the repository. Depends on `envgene-shared` (`envgene_shared` package) for logger, YAML/file utilities, collections utilities, and credential crypto — see `modules/envgene-shared/AGENTS.md`.

## Module Reference

| File | Responsibility |
| ------ | --------------- |
| `yaml_helper.py` | Facade: re-exports `envgene.yaml.io`, `envgene.yaml.comments`, `envgene.yaml.schema`; still holds `store_value_to_yaml`, `set_nested_yaml_attribute`, `merge_dict_key_with_comment` (they need `models.YamlBacked`) |
| `business_helper.py` | Env directory navigation (`find_env_instances_dir`, `get_current_env_dir_from_env_vars`), `env_definition.yml` read/write, `NamespaceFile` / `NamespaceRole`, cloud passport lookup, BG domain helpers |
| `creds_helper.py` | Credential macro detection (`check_is_cred`), macro expansion (`expand_cred_macro_and_return_value`), credential YAML merging, `validate_creds` |
| `sd_helper.py` | SD merge algorithms: `basic_merge`, `basic_exclusion_merge`; `MergeType` enum; `calculate_merge_mode` |
| `effective_set_helper.py` | `GenerationMode` (FULL/PARTIAL), `PartialMergeMode` (FORWARD/REVERSE), `resolve_es_generation_mode`, `get_es_generation_mode` |
| `config_helper.py` | Reads `configuration/config.yml`, loads regdef V1/V2 JSON schemas, auto-detects schema version |
| `env_helper.py` | `Environment` dataclass — loads inventory + credentials together |
| `errors.py` | Facade: re-exports `envgene.common.errors` (`EnvGeneError` hierarchy). Codes format: `ENVGENE-XXXX` |
| `collections_helper.py` | Facade: re-exports `envgene.common.collections`, `envgene.common.params`, `dump_as_yaml_format` from `envgene.yaml.io` |
| `file_helper.py` | Facade: re-exports `envgene.files.ops` |
| `params_helper.py` | `validate_parameters` — checks for `envgeneNullValue` in deployParameters, e2eParameters, technicalConfigurationParameters |
| `deployer.py` | CMDB deployer config resolution, credential macro resolution in deployer files |
| `http_helper.py` | Facade: re-exports `envgene.http.client` |
| `git_helper.py` | Facade: re-exports `envgene.git.repo` and `envgene.gitlab.client` |
| `repo_paths.py` | Facade: re-exports `envgene.core.paths` |
| `retry/` | Facade: re-exports `envgene.common.retry` |
| `plugin_engine/` | Facade: re-exports `envgene.plugins.engine` and `envgene.plugins.contract` |
| `models.py` | `TemplateVersionUpdateMode(StrEnum)`, `SbomRetentionConfig(BaseModel)` |
| `constants.py` | Facade: re-exports `envgene.core.constants` |

## Important Conventions

- `envgeneNullValue` (case-insensitive) is the sentinel for mandatory-but-unset values; `is_envgenenullvalue()` checks it.
- `ruyaml` is used everywhere (not PyYAML) — it preserves comments and round-trips safely.
- YAML null is rendered as `"null"` string (processor configured that way).
- The thread-local processor and `jschon.create_catalog('2020-12')` call are defined in `envgene_shared.utils.yaml_utils`  is called at module import time.

## Tests

```bash
pip install -e modules/envgene
cd modules/envgene
python -m pytest envgenehelper/
```

Test files: `test_creds_helper.py`, `test_deploy_plan_adapter.py`, `test_effective_set_helper.py`, and others. Tests of the moved file, Git, and path code live in `modules/envgene-common` and `modules/envgene-git`. (Tests for collections, crypt, and YAML utilities moved to `modules/envgene-shared`.)
