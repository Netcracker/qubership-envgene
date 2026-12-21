# SBOM-Generator

## Table of Contents

1. [Performance environment variables](#performance-environment-variables)
2. [FAQ](#faq)
   - [Configuring Log Level](#configuring-log-level)

---

## Performance environment variables

| name                   | default | description                                                                                                             |
|------------------------|---------|-------------------------------------------------------------------------------------------------------------------------|
| `TCP_CONNECTION_LIMIT` | `100`   | Maximum number of deployment descriptors and app charts resolved at the same time, across all registries. Downloads of URLs already known, the app charts, use `10` when it is unset |

## FAQ

### Configuring Log Level

Specify environment variable **LOGURU_LEVEL**
