# envgene-git - local Git repository operations

Distribution `envgene-git` (version is a setuptools formality, not published anywhere; see root `AGENTS.md` "Python
module layout"). Python 3.12+. Depends on `envgene-common`, GitPython, and pydantic. `scripts/pipeline/bootstrap.py`
uses only this distribution and `envgene-common`, so the module must not import anything heavier.

## Module reference

| Module             | Responsibility                                                                                                                                                                  |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `envgene.git.repo` | `GitContext` (CI variables of GitHub, GitLab, or local test mode), `GitRepoManager` (sparse checkout, stage, detached commit, cherry-pick and push with retry), `ConflictError` |

## Tests

```bash
cd modules/envgene-git
python -m pytest tests
```
