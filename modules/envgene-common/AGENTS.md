# envgene-common - infrastructure and core paths of the `envgene` package

Distribution `envgene-common` (version is a setuptools formality, not published anywhere; see root `AGENTS.md` "Python
module layout"). Python 3.12+. No external dependencies. It is the bottom layer of the `envgene` package: every other
`envgene-*` distribution depends on it.

`envgene/` and `envgene/core/` have no `__init__.py` (PEP 420 namespace packages, shared with the other `envgene-*`
distributions). Every other package directory has an `__init__.py` with a docstring only.

## Module reference

| Module                   | Responsibility                                                                                                                                        |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| `envgene.common.logging` | Logger `envgene` (level from `ENVGENE_LOG_LEVEL`), `CustomFormatter`, `log_section`, `banner`, `colorize`, `colorize_segment`, `install_excepthook()` |
| `envgene.common.env`     | `getenv_with_error`, `to_bool`, `get_schema_dir`, `get_project_root`                                                                                  |
| `envgene.common.errors`  | `EnvGeneError` and its subclasses                                                                                                                     |
| `envgene.common.retry`   | `RetryPolicy`, `retry_call`, `parse_duration`, `Duration`, `GIT_RETRY_POLICY`                                                                         |
| `envgene.common.params`  | `split_multi_value_param`                                                                                                                             |
| `envgene.core.enums`     | `CaseInsensitiveEnum` and the enums derived from it (`PipelineType`, `OperationType` and others)                                                      |
| `envgene.core.paths`     | Instance repository paths built from strings: `get_sparse_checkout_paths`, `pubreg_transient_dir`                                                     |
| `envgene.files.ops`      | File system operations: find, copy, move, delete, unpack, clean up                                                                                    |
| `envgene.files.json`     | `openJson`, `findAllJsonsInDir`, `writeJsonToFile`                                                                                                    |

Importing a module has no side effects except the setup of the `envgene` logger. `sys.excepthook` is set only by a call
to `install_excepthook()`.

## Tests

```bash
cd modules/envgene-common
python -m pytest tests
```
