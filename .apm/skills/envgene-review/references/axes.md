# Review axes

An axis is one question a reviewer asks about the diff. One `envgene-reviewer` agent checks one axis (or the rest
group) on one shard. `scripts/review_plan.py` picks the minimum set of main axes from the volume of the diff, its risk
signals and its intent (section Intent); `envgene-review-planner` adds the axes the script missed. The other axes go to
one `rest` agent per shard.

| id | question | scope (files the agent is responsible for) | score from the diff |
|---|---|---|---|
| `spec` | Is what the specs ask for built? | code, tests, contracts | scenarios in the delta specs x 30 |
| `design` | Is it built the way `component-design.md` decided? | code, tests, contracts | contracts `C-n` in `component-design.md` x 30 |
| `correctness` | Does the changed code do the right thing on every input? | code | changed lines of code |
| `tests` | Do the tests check the real thing and fail without the change? | code, tests | changed lines of tests, plus code lines without a changed test |
| `security` | Can the change leak, inject or weaken anything? | code, tests, contracts | added lines with a security keyword (code and contracts only) x 5, plus dependency files |
| `compat` | Do existing inputs, outputs and interfaces still work? | code, contracts | changed lines of contracts |
| `perf` | Is the step as fast as before, within the budget of the `perf` gate? | code, contracts | changed lines of code with a network, concurrency or session keyword x 10 |
| `rules` | Does the diff follow the team rules? | code, tests | a quarter of the changed lines of code and tests |
| `docs` | Are docs, glossary, tasks and ledger true for the change? | docs, openspec | changed lines of docs |
| `instructions` | Does the changed text direct an agent correctly in every situation it applies to? | instructions | changed lines of instructions |

File kinds, by path: **code** (`*.py`, `*.java` outside tests), **tests** (`tests/`, `test_*.py`, `*_test.py`,
`src/test/`, `cucumber_tests/`, `test_data/`), **contracts** (`schemas/`, pipeline and workflow YAML, `Dockerfile`,
`pom.xml`, `pyproject.toml`, `requirements*.txt`, Jinja templates), **instructions** (`AGENTS.md`, `CLAUDE.md`,
`*.md` under `.apm/`), **docs** (`docs/`, other `*.md`), **openspec** (`openspec/`). Lock files and generated code (`gen/`) are listed for context and not counted.

## Risk signals

Volume says how much changed, not how dangerous it is. The script also looks for patterns that break things with few
lines:

| signal | axis | effect |
|---|---|---|
| JSON or YAML keys removed or renamed in a contract file (schemas, pipeline YAML, templates) | `compat` | forces the axis |
| `"required"` added in a JSON file | `compat` | forces the axis |
| CLI arguments or environment variables changed (`add_argument`, `@Option`, `@Parameter`, `getenv`, `environ`) | `compat` | forces the axis |
| an environment variable whose `getenv`, `getenv_with_error` or `environ` read is removed, also with its file, and that no code of the head reads (the same calls, Groovy `env.NAME`, shell `$NAME`); a constant or a comment with the same name is not a read; the signal names it and the docs that still mention it | `compat` | forces the axis |
| concurrency changed or removed (`ThreadPoolExecutor`, `max_workers`, `asyncio.gather`, `TaskGroup`, `TCPConnector`, `Semaphore`, Java `.parallel()` and `parallelStream()`, `limit_per_host`, `pool_maxsize`, `max_connections`, a `*_WORKERS`, `*_CONCURRENCY`, `*_POOL_SIZE`, `*_PARALLELISM` or `*CONNECTION_LIMIT` name; not any `*_LIMIT`) | `perf` | forces the axis |
| a dependency file changes the version of `qubership-pipelines-common-library` or another client library | `perf` | forces the axis |
| error handling changed (`except`, `catch`, `raise`, `throw`, `finally`, `sys.exit`) | `correctness` | +10 per line |
| a file of kind instructions changed | `instructions` | forces the axis |

What these patterns cannot see (a default or a meaning changed under the same name, a step moved to another job), the
planner adds.

## Intent

The lines of the diff say how much changed, not why. The script also reads the commit messages of the range, the
branch name and the Why section of `proposal.md`:

| signal | axis |
|---|---|
| secur, secret, vulnerab, CVE-, credential, encrypt, decrypt, sops, inject, sanitiz, leak, permission | `security` |
| schema, migrat, backward, breaking, deprecat, upgrade, bump | `compat` |
| bug, crash, regress, incorrect, wrong | `correctness` |
| flaky, hermetic, coverage | `tests` |
| perf, performance, latency, throughput, slow, slower, slowdown, faster, concurrency | `perf` |
| commit type `fix:` / `feat:` / `test:` / `docs:` / `refactor:` / `perf:` | `correctness` / `spec` / `tests` / `docs` / `rules` / `perf` |

An axis named by a keyword is forced and gets the top score plus 2; an axis named only by the commit type, the top score plus 1.
So the axis the change is about is always main and comes first: a security fix is reviewed first of all for security.

Every agent may read any file of the repository for context. It answers for every hunk of its shard.

## spec: WHAT against the specs

- Every scenario of the delta specs is implemented and has a test that would fail without the change. Name the
  scenarios without a test.
- Every contract `C-n` of `component-design.md` is met by the diff. A contract not met, or met in another shape,
  is a finding.
- The CR acceptance conditions are met.
- Where the specs are silent, judge by what a reasonable user of EnvGene expects.

## design: HOW against `component-design.md`

- When the ledger has `design: skipped, no contract change` (a bug fix), check only that the diff touches no
  contract: a schema, a pipeline parameter, a CLI argument, an output format. A touched contract is an important
  finding: the change needs the design stage.
- When the ledger has `mode: harness`, there is no Decision: check the diff against the `approach:` row of
  implement and the constitution (`AGENTS.md`, section 5 of `envgene-code-review`, the ADRs `proposal.md` names).
  A second way to do what the code already does, a new module boundary or a configuration key that no spec asks for
  is an important finding. Each `C-n` of a contracts-only `component-design.md` is still checked under `spec`.
- The code follows the approach in Decision. A deviation is flagged so the author confirms or fixes it.
- The Constraints hold.
- Nothing listed in Out of Scope was built.

## correctness: bugs

- For each changed function: read it whole, read its callers and its callees. Do not infer from names.
- Empty and missing input, `None`, unknown values, a rerun on the same environment, partial failure halfway.
- Error handling: an exception swallowed, a wrong exit code, a pipeline step that passes on failure.
- Order, merge and override of parameters; types of YAML values (string vs number vs bool).

## tests: real tests

- `envgene-code-review` section 4: no mock of the system under test.
- Each behaviour change has a test that fails without it. Say which test, and why it would fail.
- The coverage of the diff: the `diff-coverage` rows that `envgene-verification` wrote to the ledger for `head`, and
  the table in `reports/coverage/diff-coverage.md` (each location, the suite that covers it, why not reached, the
  test that would reach it). A `none` location is an important finding; `unknown` is not a finding, name the
  suite. Without rows for `head`, say so.
- BDD scenarios or test data changed: the ledger has the `envgene-bdd-review` rows of implement with no open finding.
- The test-validity rows of `envgene-verification` for `head` (`references/test-validity.md` of that skill): a
  changed test that passes on base without a regression guard row, a smell answered with a case that does not hold,
  or a changed golden file that no scenario of the delta specs explains is an important finding.
- The `mutation` rows of `envgene-verification` for `head`: a surviving mutant without its killed, equivalent or
  accepted row is an important finding. An `equivalent` row whose mutant does change behaviour is a finding too.
- With a `tests locked @ <sha>` row: `git diff <sha> head -- <locked test files>`. A change to a locked test with
  no decision row is an important finding: the implementer bent the test to the code.
- After a rename, search the whole repository for the old name; untracked tests break silently.

## security

- Input validation on everything that comes from a template, an inventory, a pipeline parameter or a CLI argument.
- Secrets in code, logs, test data or error messages. Credential files left unencrypted.
- `subprocess` with `shell=True`, `eval`, `exec`, unsafe YAML load, path joins with user input.
- New dependencies and their versions.

## compat: interfaces

- `AGENTS.md`, section Architecture: boundaries and invariants. A diff that breaks an invariant `I-n` is a
  **critical** finding, named by its id, even when the specs ask for it: the specs cannot override an invariant
  without an ADR and a change of that list in the same change. A diff that moves a boundary without updating the
  section is an important finding. A diff that breaks an invariant of a module (`S-n` in `scripts/AGENTS.md`, the
  invariant of `build_effective_set_generator/AGENTS.md`) is an important finding.

- Schemas: a field removed, renamed or made required breaks existing inventories.
- Pipeline parameters, CLI arguments, environment variables: names, defaults, meaning.
- Output of the Effective Set and of the generated environment: paths, file names, key order where it matters.
- Docker images and build files: base image, entry point, paths the pipeline relies on.
- An environment variable that the base reads and the head no longer reads; the signal names only those of Python and
  Java. One documented at the base (a README, `docs/`) is a critical finding under I-3, unless `proposal.md` marks it
  **BREAKING**.

## perf: performance

- The `perf` rows of `envgene-verification` for `head` (`references/ledger.md` of `envgene-orchestration`, Gate rows).
  A change on a performance-sensitive path (`AGENTS.md`, section Commands, Performance) whose `perf` row does not
  pass that gate, or says `not on a performance-sensitive path` while the diff is on one, is an important finding.
- The Performance section of `component-design.md`, when the change has one (`harness` mode does not write it): the
  code matches its Decision line, and it does not say `Not on a performance-sensitive path.` while the diff is on one.
  More parallelism or fewer requests claimed there than the code has is an important finding.
- External calls in a loop, one after another, where the base made them at the same time or the calls are
  independent: name the loop and the calls.
- Slow work (`AGENTS.md`, same section) inside a loop over environments, namespaces, applications or files, where its
  result is the same for every item or one call could take them all: name the loop and the work.
- A new client, session, provider or connection pool per item, where one per registry or per run would do: the item
  pays a new connection and, over TLS, a handshake each time.
- A concurrency limit lower than the base that the Decision line does not name, or a limit fixed in code where the
  base read it from a setting.
- A response read whole into memory where it could be streamed to its file.
- A library or client swapped for another: its default concurrency, retries, timeouts and pool size against the
  ones of the base, read in the code of the library.
- What a `perf` row cannot show: the scenario covers the changed path with the inputs of the change (several
  registries, large files, many applications). A path the scenario does not reach is named.

## rules: team rules

- `envgene-code-review` sections 2 to 5: simplicity, surgical changes, code rules.
- `docs/glossary.md` terms in names and messages.

## docs: docs and process

- Customer-visible behaviour changed: the docs change in the same change.
- `tasks.md` ticks are true; the ledger has the `verify` rows for `head`.

## instructions: text that directs an agent

- Load the `agent-instruction-authoring` skill and check the diff against its rules. Its rule 9 describes this review:
  judge the text without the reason it was changed, so do not read the commit messages or `proposal.md` first.
- Every fact the text states about the repository is true at `head`: open the file, the option or the function it
  names, and run a command that only reads. `.github/scripts/check_skills.py` has checked only that paths exist.
- Search `AGENTS.md` and the other skills for the key words of each changed rule. A rule stated twice, or two rules
  that disagree, is an important finding that names both places.
- A step, stage or section that was renumbered or renamed: every citation of it moved too.

## rest

The agent of the `rest` group checks every axis not picked as a main axis, each with the list above, on the union
of their scopes. It reports findings per axis.
