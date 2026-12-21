# SBOM-Generator

## Table of Contents

1. [Performance environment variables](#performance-environment-variables)
2. [FAQ](#faq)
   - [Configuring Log Level](#configuring-log-level)

---

## Performance environment variables

| name                   | default | description                                                                                      |
|------------------------|---------|--------------------------------------------------------------------------------------------------|
| `TCP_CONNECTION_LIMIT` | `3`     | Number of artifacts resolved or downloaded at once, and so the registry connections held at once |

## FAQ

### Configuring Log Level

Specify environment variable **LOGURU_LEVEL**
