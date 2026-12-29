# System certificate configuration

- [System certificate configuration](#system-certificate-configuration)
  - [Problem statement](#problem-statement)
  - [Approach](#approach)
    - [Certificate sources](#certificate-sources)
    - [Certificate management process](#certificate-management-process)
    - [Supported certificate types](#supported-certificate-types)
  - [Technical implementation](#technical-implementation)

For step-by-step instructions on setting `SSL_CERTIFICATES_BUNDLE`, obtaining certificates, and verifying them, see
[Configure system certificates](/docs/how-to/configure-system-certificates.md).

## Problem statement

When deploying environments in enterprise settings, teams face certificate-related challenges.
Internal services and artifact repositories are often exposed over TLS with self-signed certificates
or private certificate authorities that the runner does not trust by default. Installing these
certificates on build agents by hand is error-prone, updates require manual intervention, and
different environments can require different certificates.

The system certificate mechanism has these goals:

1. Provide a consistent way to manage certificates across all environments.
2. Install certificates automatically during pipeline execution.
3. Remove the need to manage certificates on build agents by hand.

## Approach

EnvGene provides a built-in mechanism for managing system certificates during pipeline execution.
EnvGene reads certificates once, at the start of the `env-prepare` job, from a CI/CD variable and from
two directories in the environment instance repository, then adds them to the trust store before the
other pipeline steps run.

### Certificate sources

EnvGene reads certificates from the sources below, in this order.

| Source                    | Kind              | Value format                                | Location                                               |
|---------------------------|-------------------|---------------------------------------------|--------------------------------------------------------|
| `SSL_CERTIFICATES_BUNDLE` | CI/CD variable    | base64-encoded PEM certificate or bundle    | Pipeline CI/CD variable                                |
| `ca_bundle`               | Repository folder | One or more PEM certificate files           | `/ca_bundle` at the instance repository root           |
| `configuration/certs/`    | Repository folder | One or more PEM certificate files           | `configuration/certs/` at the instance repository root |
| Default certificate       | Runner image file | PEM certificate                             | `/default_cert.pem`, built into the runner image       |

EnvGene applies `SSL_CERTIFICATES_BUNDLE`, `/ca_bundle`, and `configuration/certs/` independently and
adds every certificate they hold to the trust store. It reads only files directly in each directory.
If `SSL_CERTIFICATES_BUNDLE` is not set and neither directory contains an entry, EnvGene falls back to
the default certificate built into the runner image, when one is present. An empty directory does not
block the default certificate. When no source provides a certificate, EnvGene installs nothing and
the pipeline continues.

### Certificate management process

During pipeline execution, EnvGene reads the configured sources, installs the certificates it finds,
and rebuilds the trust store so that the other pipeline steps use it.

```mermaid
flowchart TD
    A[Job starts] --> B{SSL_CERTIFICATES_BUNDLE set?}
    B -->|Yes| C[Decode base64 and install the bundle]
    B -->|No| D[Skip the CI/CD variable]
    C -->|Installed| E{ca_bundle has an entry?}
    C -->|Failed| X[Job fails. Later sources are not checked]
    D --> E
    E -->|Yes| F[Install each file in ca_bundle]
    E -->|No| G{configuration/certs/ has an entry?}
    F -->|Installed| G
    F -->|Failed| X
    G -->|Yes| H[Install each file in configuration/certs]
    G -->|No| I{Any source found?}
    H -->|Installed| I
    H -->|Failed| X
    I -->|No| J[Install the default certificate, if present]
    I -->|Yes| K[The other pipeline steps use the trust store]
    J -->|Installed or not present| K
    J -->|Failed| X
```

> [!IMPORTANT]
> `SSL_CERTIFICATES_BUNDLE` must hold base64-encoded PEM content. If the value is not valid base64,
> or if it contains raw PEM text, the job fails with an explicit error.

A decoded bundle or a folder file must contain at least one `-----BEGIN CERTIFICATE-----` block. Each
block must parse as an X.509 certificate and must not be expired at the time of the run. A failed check
stops the job. EnvGene does not check the remaining sources after that failure.

### Supported certificate types

EnvGene processes CA certificates in PEM format: root or intermediate certificates (`.crt`, `.pem`)
used to validate server certificates. The filename does not select certificates. A single file may
contain a full chain of concatenated PEM certificates.

## Technical implementation

The certificates are installed before the orchestrator, by `scripts/pipeline/bootstrap.py` in a separate process.
The Metrics Collector client sends the `start` event between the two processes, so it already trusts the
certificates.

`bootstrap.py` resolves the environment names, configures Git trust for the CI server, runs the sparse checkout,
and then installs the certificates. It installs them after the checkout, because `configuration/certs/` exists
only after the checkout. If an earlier step fails, it still installs the certificates it finds and then exits with
an error. To install the certificates, `bootstrap.py`:

1. Copies each certificate to `/usr/local/share/ca-certificates/` under a `<basename>.crt` filename,
   so multiple certificate files do not overwrite each other.
2. Rebuilds the trust store once with `update-ca-certificates`.
3. Sets `REQUESTS_CA_BUNDLE` to `/etc/ssl/certs/ca-certificates.crt` and writes it, together with
   `GIT_SSL_CAINFO`, to `~/.bashrc`.

A child process cannot change the environment of the shell that started it. So the job sources `~/.bashrc` again
after `bootstrap.py`. The orchestrator then writes `REQUESTS_CA_BUNDLE` to `envgene-vars.env`. Commands that run
after the orchestrator in the same job load this file and use the rebuilt trust store.

The GitLab instance pipeline runs the steps in `before_script`. The GitLab CI template is not in this repository:
the excerpt below shows the order of the steps and must change together with the template.

```yaml
before_script:
  - if [ -f ~/.bashrc ]; then source ~/.bashrc; fi
  - python3 /module/scripts/pipeline/bootstrap.py && BOOTSTRAP_RC=0 || BOOTSTRAP_RC=$?
  - if [ -f ~/.bashrc ]; then source ~/.bashrc; fi
  - python3 -m pipeline.metrics_collector_cli job-start --job env-prepare || true
  - test "$BOOTSTRAP_RC" -eq 0
script:
  - python3 /module/scripts/pipeline/orchestrator.py
after_script:
  - if [ -f ~/.bashrc ]; then source ~/.bashrc; fi
  - python3 -m pipeline.metrics_collector_cli job-end --job env-prepare || true
```

`job-start` always runs, even when `bootstrap.py` fails. A Metrics Collector error does not fail the job. The job
fails only when `bootstrap.py` returns a non-zero exit code. `job-end` always runs from `after_script`. See
[Metrics Collector activity](/docs/technical-design/metrics-collector-activity.md) for the events.

| Situation                                      | `job-start`               | `script`     | `job-end`          |
| ---------------------------------------------- | ------------------------- | ------------ | ------------------ |
| `bootstrap.py` succeeds                        | Runs                      | Runs         | Runs               |
| `bootstrap.py` fails                           | Runs, an error is ignored | Does not run | Runs, job `FAILED` |
| `source ~/.bashrc` before `bootstrap.py` fails | Not run                   | Does not run | Runs alone         |

The GitHub Actions instance pipeline runs `bootstrap.py`, sources `~/.bashrc`, and then runs the orchestrator in
the **EnvGene Execution** step. That step does not call the Metrics Collector client.
