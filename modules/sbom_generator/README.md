# SBOM-Generator

## Table of Contents

1. [Performance environment variables](#performance-environment-variables)
2. [FAQ](#faq)
   - [Configuring Log Level](#configuring-log-level)

---

## Performance environment variables

The number of artifacts downloaded at once is set by `artifact_download.max_connections` in `config.yml` and by the
`TCP_CONNECTION_LIMIT` variable. See [Parallel downloads](/docs/features/artifact-resolution.md#parallel-downloads).

## FAQ

### Configuring Log Level

Specify environment variable **LOGURU_LEVEL**
