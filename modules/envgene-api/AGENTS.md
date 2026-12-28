# envgene-api - HTTP and GitLab API clients

Distribution `envgene-api` (version is a setuptools formality, not published anywhere; see root `AGENTS.md` "Python
module layout"). Python 3.12+. Depends on `envgene-common` and requests.

## Module reference

| Module                  | Responsibility                                                                      |
| ----------------------- | ----------------------------------------------------------------------------------- |
| `envgene.http.client`   | `ApiClient` (GET as JSON, file download; raises `IntegrationError`), `with_headers` |
| `envgene.gitlab.client` | `GitLabClient`: pipeline jobs, job artifacts, project variables, pipeline trigger   |

The distribution has no tests yet: the code moved here had none.
