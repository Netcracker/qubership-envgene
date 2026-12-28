# Performance scenarios

These scripts measure a pipeline step on the base and on the head of a change, so a change cannot make a step slower
without the ledger saying so. The `envgene-verification` skill runs them for a change on a performance-sensitive
path, and writes the `perf` row they print.

## Scenarios

| Scenario              | Script                   | What runs                                                                        |
| --------------------- | ------------------------ | -------------------------------------------------------------------------------- |
| `artifact-resolution` | `artifact_resolution.py` | `download_dd_and_chart_artifacts`: resolve and download every DD, then its chart |

The `artifact-resolution` scenario serves a Nexus-like registry from the script itself. Every request waits a fixed
latency, and each DD is in two of the five repositories of its registry, as in a typical Nexus. The default is 50
applications in 5 registries, 50 ms per request and 1 MB charts.

## Compare the base and the head

Run from the repository root, with the Python packages of the image installed (`build_envgene/build/requirements.txt`):

```bash
python devtools/perf/compare.py --base origin/main
```

The script checks out the base in a temporary worktree and runs the scenario of the head on both trees, five times
each, alternating. Each tree is put on `PYTHONPATH`, so the scenario imports the code of that tree. Installed
packages, such as `qubership-pipelines-common-library`, are shared by both runs.

The last line of the output is the ledger row:

```text
perf artifact-resolution: base <t> s, <n> requests @ <base-sha>, head <t> s (<+x>%), <n> requests (<+y>%), budget 10% (50 apps in 5 registries, 50 ms, 1024 KB charts) @ <head-sha>
```

The exit code is 1 when the head is slower than the base by more than the budget, or sends more requests to the
registry than the base by more than the budget. The time varies from run to run; the number of requests does not, so a
change that multiplies the requests fails even when its time is within the noise.

Each run removes the charts it downloaded and its TLS certificate when it ends.

## Options

| Option       | Default               | Meaning                                               |
| ------------ | --------------------- | ----------------------------------------------------- |
| `--base`     | `origin/main`         | Git ref of the base                                   |
| `--scenario` | `artifact-resolution` | The scenario to run, see Scenarios                    |
| `--runs`     | `5`                   | Runs of each tree. The median counts                  |
| `--budget`   | `10`                  | Percent the head may be slower, or send more requests |
| `--`         | -                     | The arguments after it go to the scenario script      |

Scenario arguments of `artifact_resolution.py`:

| Option         | Default       | Meaning                                            |
| -------------- | ------------- | -------------------------------------------------- |
| `--registries` | `13,4,6,23,4` | Applications per registry                          |
| `--latency`    | `0.05`        | Seconds every registry request waits               |
| `--chart-kb`   | `1024`        | Size of each chart archive, in KB                  |
| `--tls`        | off           | Serve HTTPS with a self-signed certificate         |

For example, larger charts over HTTPS:

```bash
python devtools/perf/compare.py --base origin/main -- --tls --chart-kb 4096
```

## Add a scenario

A scenario is a script that runs one pipeline step through an entry point that exists on both sides of a change,
against local stand-ins for the systems the step calls. It prints one JSON object as its last line, with `seconds`,
`requests`, `connections` and `setup`, a short text that names the inputs of the run. Register it in `SCENARIOS` of
`compare.py`.
