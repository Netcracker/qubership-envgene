---
name: envgene-test-coverage
description: The one entry point for the test coverage of a change or a branch. Measures which changed lines no test executes - Python unit tests with pytest-cov, the Java Effective Set generator with JaCoCo across all modules (CmdbCliTest included), and the BDD suite, which runs the pipeline and the generator - and says for each gap why it is not reached and which test or fixture would reach it. When the diff changes behaviour seen in a pipeline result, it also runs the completeness axis of envgene-bdd-review and puts both answers in one report. Called by envgene-verification; also used on its own when a review asks what the tests of a diff miss. Does not judge test quality (that is envgene-code-review and the other axes of envgene-bdd-review).
---

# EnvGene test coverage

Answers two questions for a commit range: **which changed lines does no test execute, and why?** and,
when the diff changes behaviour seen in a pipeline result, **which documented variations of that behaviour
have no scenario?** The first is measured here. The second is judged by `envgene-bdd-review` (section 6).

A line counts as covered when any suite executes it: a unit test, `CmdbCliTest` or a BDD scenario. The total
percent is context. The result is the list of uncovered changed code.

The build has no coverage tooling: no JaCoCo in any `pom.xml`, no `pytest-cov` in CI. This skill adds it on
the command line for one run. It never edits `pom.xml`, `pyproject.toml`, Dockerfiles, CI files or tests.

## What other skills own

| Question | Owner |
|---|---|
| Which scenarios a behaviour needs (variation matrix, happy path, failure modes) | `envgene-bdd-scenarios` |
| Do the scenarios cover the use cases and the matrix? | `envgene-bdd-review`, axis 1; this skill calls it (section 6) |
| Is the test a real test, not a mock of the subject? | `envgene-code-review` section 4 |
| Do the suites pass against the baseline? | `envgene-verification` |
| Does every spec scenario have a test that fails without the change? | `envgene-review`, axis `tests` (`references/axes.md`) |

This skill adds the measured line coverage of the diff and brings the two answers into one report.

## 1. Range and suites

From the repository root:

```bash
BASE=$(git merge-base origin/<base> HEAD)
git diff --stat "$BASE"...HEAD
pip install pytest-cov diff-cover
OUT="$(pwd)/reports/coverage"
mkdir -p "$OUT"
```

Every report goes to `reports/coverage/`, the one folder that the BDD container sees too
(`/workspace/reports/coverage`). Never commit the folder. Keep it until the review has read the report that
the ledger rows point to.

| Changed files | Suites that can execute them |
|---|---|
| `*.py` under `modules/` | the module's pytest suite; BDD |
| `*.py` under `scripts/` | `scripts/tests/`; BDD |
| `*.java` under `build_effective_set_generator/` | Maven tests (`CmdbCliTest` included); BDD scenarios that run the production CLI |

Run the unit suites first (sections 2 and 3). Run BDD (section 4) only for the changed lines the unit suites
leave uncovered: it rebuilds the image and takes minutes.

## 2. Python unit

Install and run each affected suite as `AGENTS.md` section Commands, Tests says, with
`--cov=<package dir> --cov-report=xml:$OUT/cov-<suite>.xml` added.

## 3. Java unit and CmdbCliTest

`CmdbCliTest` runs the CLI of `effective-set-generator` on the fixtures under
`effective-set-generator/src/test/resources/environments/` and executes code of `parameters-processor` and
`commons`. A per-module report shows that code as uncovered, so collect one exec file and report it against
the classes of all modules. The generator is built for Java 25 (`maven.compiler.source` in `pom.xml`), which
needs JaCoCo 0.8.14 or later; take a newer one when `maven.compiler.source` moves. From
`build_effective_set_generator/`:

```bash
J=0.8.14
./mvnw -B org.jacoco:jacoco-maven-plugin:$J:prepare-agent test -Djacoco.destFile="$OUT/jacoco-unit.exec" -Djacoco.append=true
./mvnw -B -q -N dependency:copy -Dartifact=org.jacoco:org.jacoco.cli:$J:jar:nodeps -DoutputDirectory="$OUT"
./mvnw -B -q -N dependency:copy -Dartifact=org.jacoco:org.jacoco.agent:$J:jar:runtime -DoutputDirectory="$OUT"
CLASSES=$(for m in */target/classes; do printf -- '--classfiles %s ' "$m"; done)
SOURCES=$(for m in */src/main/java; do printf -- '--sourcefiles %s ' "$m"; done)
java -jar "$OUT/org.jacoco.cli-$J-nodeps.jar" report "$OUT/jacoco-unit.exec" $CLASSES $SOURCES --xml "$OUT/cov-java-unit.xml"
```

An empty or missing exec file means the agent did not attach (a pom that sets its own surefire `argLine`
drops it): report `not run: jacoco agent not attached`, never a number. The agent jar copied here is used in
section 4.

## 4. BDD

The BDD suite runs in the `cucumber` container (`cucumber_tests/run_bdd_tests.sh`, `AGENTS.md` section BDD
End-to-End Tests), with the checkout mounted at `/workspace`. Two facts make it measurable, each with a
condition:

- the pipeline runs as `python -m <module>` in a subprocess that inherits the environment. `pytest-cov` 7 does
  not follow subprocesses by itself any more: coverage 7.10 or later does, with `patch = subprocess` in its
  configuration file;
- scenarios that set `EFFECTIVE_SET_CLI_PATH` to the production CLI (`/module/scripts/utils/run_effective_set_cli.sh`)
  run the generator on a JVM from `/deployments/app.jar`, so a JaCoCo agent can attach through
  `JAVA_TOOL_OPTIONS`. Scenarios that keep the default mock CLI execute no generator code. The JRE of the
  image is cut by `jlink` to the modules `jdeps` finds in `app.jar` (`build_envgene/build/Dockerfile`), and an
  agent needs `java.instrument`. Without that module the JVM does not start with the agent, and every
  scenario on the production CLI fails: check it before you set `JAVA_TOOL_OPTIONS`.

Do steps 1 to 3 of `run_bdd_tests.sh` (image, container, packages). Then, from the repository root:

```bash
DC="docker compose -f devtools/docker-compose.yml"
$DC exec -T cucumber /opt/jre/bin/java --list-modules | grep -q '^java.instrument@' && echo agent-ok
$DC exec -T cucumber bash -c "uv pip install --python /module/venv 'pytest-cov>=7' 'coverage>=7.10' && \
  printf '[run]\npatch = subprocess\nparallel = true\nrelative_files = true\n' > /workspace/reports/coverage/bdd.coveragerc"
```

Run the suite with coverage, narrowed with `-k` to the scenarios that reach the changed code when that set is
known. Add the `-e JAVA_TOOL_OPTIONS=...` line only when the check printed `agent-ok`; otherwise Java in BDD is
`not run: image JRE has no java.instrument`.

```bash
$DC exec -T \
  -e JAVA_TOOL_OPTIONS="-javaagent:/workspace/reports/coverage/org.jacoco.agent-$J-runtime.jar=destfile=/workspace/reports/coverage/jacoco-bdd.exec,append=true" \
  cucumber bash -c "export PYTHONPATH=/workspace:/workspace/scripts:/envgene-src && cd /workspace && \
    pytest cucumber_tests/step_defs/ -c cucumber_tests/pytest.ini -k '<scenarios>' --cov=scripts --cov=modules \
    --cov-config=reports/coverage/bdd.coveragerc --cov-report=xml:reports/coverage/cov-bdd-python.xml"
```

`relative_files` writes paths relative to `/workspace`, the repository root, so diff-cover on the host matches
them. Report the Java exec file against the classes of `/deployments/app.jar`, the classes that actually ran:
the image compiles its own, and classes in `target/classes` can differ and match nothing. `app.jar` is an
uber-jar, so take only the generator's own classes out of it, then report on the host from
`build_effective_set_generator/` with `SOURCES` of section 3:

```bash
$DC exec -T cucumber python -c "import zipfile; z = zipfile.ZipFile('/deployments/app.jar'); \
  [z.extract(n, '/workspace/reports/coverage/app-classes') for n in z.namelist() \
   if n.startswith('org/qubership/') and n.endswith('.class')]"
java -jar "$OUT/org.jacoco.cli-$J-nodeps.jar" report "$OUT/jacoco-bdd.exec" --classfiles "$OUT/app-classes" \
  $SOURCES --xml "$OUT/cov-java-bdd.xml"
$DC down --rmi local
```

This is a run of its own. The `verify` rows of the BDD suite come from the run of `envgene-verification`
without these options, because the coverage hooks and the agent change the run that verification records. A
scenario that fails only in the coverage run goes into the report, not into the `verify` rows.

Without Docker, BDD is `not run: no docker`. Then a changed line the unit suites leave uncovered, in code the
pipeline or the production CLI reaches, is `unknown, BDD not run`, not a gap.

## 5. Merge and find why

From the repository root:

```bash
diff-cover "$OUT"/cov-*.xml --compare-branch="$BASE" \
  --src-roots $(ls -d build_effective_set_generator/*/src/main/java) --html-report "$OUT/diff-cov.html"
```

diff-cover counts a line as covered when any report covers it. `--src-roots` applies to the JaCoCo reports
only: the Python reports carry their own paths. Read each report on its own as well, to fill in which suite
covers each changed location.

For every changed location no suite executes, read the condition that guards it and find the input that would
reach it. In the generator that input is almost always fixture data, not a missing test method:

- the field that drives the branch, for example `vaultConfig.enable`, `consulConfig.tokenSecret`,
  `credentialsId` of `namespace.yml`, `controllerNamespace` of `bg_domain.yml`, `deployerInputs`;
- whether a fixture under `environments/` of `CmdbCliTest`, or the test data of a BDD scenario that runs the
  production CLI, sets it to a value that enters the branch;
- the credential type the branch needs: `secret`, `usernamePassword`, external `credRef`.

## 6. Use cases and scenarios

Skip this section inside the flow: `envgene-implementation` already runs `envgene-bdd-review` on the BDD tests of
the change.

Outside the flow, when the diff changes behaviour seen in a pipeline result or the Effective Set, run
`envgene-bdd-review` on the use cases of that behaviour with its scope narrowed to axis 1, scenario
completeness, and without publishing a PR comment. Take its `missing` rows into the report as they are.

## 7. Output

Count changed code locations, the branches or statements a reader would name, not raw lines. Separate
changed code that no test executes from behaviour of the feature that no test checks: only the first is about
this diff.

```markdown
Diff coverage @ <sha>: <covered>/<changed> changed locations executed by tests.
Suites: python unit <ran|not run: reason>, java unit <...>, BDD <...>.
Use cases: <n> documented variations without a scenario (envgene-bdd-review, axis 1) | not checked: <reason>.

| Location | What it does | Covered by | Why not reached | Test that would reach it |
|---|---|---|---|---|
| CloudMap.java:195-196 | Consul token marked secured | CmdbCliTest | - | - |
| NamespaceMap.java:131-138 | BG controller credentials marked secured | none | no BG controller namespace in pl-01 fixtures or BDD test data | CmdbCliTest, Namespaces/<controller ns> with credentials |
```

`Covered by` holds the suites that execute the location, `none`, or `unknown: <suite> not run`.

List first the uncovered locations that handle credentials, delete data or decide where output is written.

Save the whole report, the table included, as `reports/coverage/diff-coverage.md`. The reasons and the tests that
would reach each location exist only in it: `diff-cov.html` lists the uncovered lines without them, and the review
agents start in a fresh context, so they read this file, not the conversation.

In the flow, the ledger gets one row per suite (format: `envgene-orchestration/references/ledger.md`), stage
`verify`, result `diff-coverage <suite>: <covered>/<changed> locations @ <sha>, report reports/coverage/diff-coverage.md`, or
`diff-coverage <suite>: not run: <reason>`. The rows are evidence for review, not a gate: uncovered code does
not fail verification.
