# SBOM-Generator

## Table of Contents

1. [Performance environment variables](#performance-environment-variables)
2. [FAQ](#faq)
   - [Configuring Log Level](#configuring-log-level)

---

## Performance environment variables

| name                   | default | description                                                                                                                                              |
|------------------------|---------|----------------------------------------------------------------------------------------------------------------------------------------------------------|
| `TCP_CONNECTION_LIMIT` | `100`   | Maximum number of deployment descriptors and app charts resolved and downloaded at the same time from one registry. Registries are processed in parallel |

## FAQ

### Configuring Log Level

Specify environment variable **LOGURU_LEVEL**
