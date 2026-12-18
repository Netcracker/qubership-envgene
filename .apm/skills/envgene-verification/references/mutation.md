# Mutations on the changed lines

Line coverage says a changed line ran. A mutation says whether a test notices when that line is wrong: the tool
changes the line (`>` to `>=`, a constant, a returned value), runs the tests, and a mutant no test fails on
survives. A survivor on a changed line is a place where the tests of the change check nothing.

Only the lines of the diff are mutated, and only with the tests of the affected module: a full run takes hours.

## Python

`mutmut` 2 mutates only the lines of a patch. It rewrites the source file while it runs, so it always runs in a
separate worktree, never in the working tree of the change.

```bash
BASE=$(git merge-base origin/<base> HEAD)
OUT="$(pwd)/reports/mutation"; mkdir -p "$OUT"
git worktree add --detach /tmp/envgene-mutation HEAD
cd /tmp/envgene-mutation
pip install "mutmut[patch]<3"
git diff --no-prefix "$BASE"...HEAD -- '*.py' ':!*/tests/*' ':!cucumber_tests/*' > "$OUT/changed.diff"
```

Then per affected module, from the directory where `AGENTS.md` section Commands runs its tests, with paths in the
patch relative to that directory and without the `a/` and `b/` prefixes
(`git diff --no-prefix --relative=<dir> "$BASE"...HEAD -- '*.py' ':!*/tests/*' > "$OUT/changed-<module>.diff"`).
mutmut takes the path of the patch as it is: with the prefixes no file matches, and the run ends with 0 and no
mutant.

```bash
mutmut run --paths-to-mutate <package dir> --tests-dir <tests dir> \
  --runner "python -m pytest -x -q <tests dir>" --use-patch-file "$OUT/changed-<module>.diff" --no-progress --CI
for status in killed survived timeout suspicious; do echo "$status: $(mutmut result-ids $status)"; done > "$OUT/mutmut-<module>.txt"
mutmut show <id>      # one per survivor, for the report
```

With `--CI` the exit is 0 when the run itself worked. `mutmut results` lists only the mutants that were not killed, so
the counts come from `mutmut result-ids`. A run with no id under any status mutated nothing: check the patch paths
before reporting it. On Windows set `PYTHONIOENCODING=utf-8`: mutmut prints emoji and stops on a cp1251 console. A run that
fails before the first mutant (the tests are red without mutations, an import error) is `not run: <reason>`, never a
number. Remove the worktree when the report is read: `git worktree remove /tmp/envgene-mutation`.

## Java

PIT runs from the `mutation` profile of `build_effective_set_generator/pom.xml` (`pitest-maven` with
`pitest-junit5-plugin`). The profile is never active in a normal build. It mutates only the classes the change
touched, runs the unit tests of each module, and a script keeps the mutants on the changed lines. From the
repository root:

```bash
SCRIPT="$(pwd)/.claude/skills/envgene-verification/scripts/pit_diff.py"
TARGETS=$(python -I "$SCRIPT" --base "$BASE" --targets)
git worktree add --detach /tmp/envgene-pit HEAD
cd /tmp/envgene-pit/build_effective_set_generator
./mvnw -B -P mutation -pl '!gstring-to-jinjava-translator' test-compile \
  org.pitest:pitest-maven:mutationCoverage -DtargetClasses="$TARGETS"
cd /tmp/envgene-pit
python -I "$SCRIPT" --base "$BASE" > "$OUT/pit-java.txt"
```

The script path is absolute because the worktree has no `.claude/` folder: it is generated, not committed. An empty
`TARGETS` means the change touches no Java product code: no Java row. A build that fails before the first mutant is
`not run: <reason>`, never a number.

`gstring-to-jinjava-translator` is left out of the run: its `pom.xml` has no parent, so the profile does not reach it,
and PIT would run there in its newest version without the JUnit 5 plugin and fail. `pit_diff.py` prints each changed
file of that module as `not run: <file>: module outside the mutation profile`; it becomes a `not run` row.

The profile sets `targetTests` to `org.qubership.*`. Without it PIT runs only the tests in the packages of the mutated
classes, and a class tested from another package reports every mutant as `NO_COVERAGE`. The profile also passes the
`java.util.logging.manager` property that surefire sets, without which `BomCommonUtilsProfileTest` fails under PIT.
In a module without JBoss LogManager the minion logs a `ClassNotFoundException` for it and goes on.

On Windows the worktree path must be ASCII. With other characters in the path the PIT minion cannot load the classes
(`ClassNotFoundException` in the log) and runs 0 tests.

Measured on JDK 25 with PIT 1.30.2: all of `org.qubership.cloud.devops.commons.*` (281 mutants, 193 tests) takes 57 s
for the whole command, the PIT step of one class with one changed line (18 mutants) 7 s.

`CmdbCliTest` and `ValsReferenceCliTest` are excluded: they are `@QuarkusTest` and start the whole application,
which PIT cannot mutate in place and which would run once per mutant. A mutant they alone would reach is reported
`NO_COVERAGE`. Handle it like a survivor: a unit test that reaches the line, or an `accepted` row that names
`CmdbCliTest` as its only test.

## Each survivor

For every survivor on a changed line, one of:

- **killed**: a test is added or sharpened so the mutant fails, in a new commit (implement, then verify again). With
  a separate test author in `harness` mode, the locked scenario tests are sharpened by `envgene-test-author`, not by
  the implementer;
- **equivalent**: the mutant does not change behaviour (for example `x * 1` on a logging value). Row with the mutant
  and the reason;
- **accepted**: the developer accepts the gap. Decision row naming the developer and the reason.

## Rows

```text
| <time> | verify | `mutmut run ... --use-patch-file changed-<module>.diff` | 0 | mutation <module>: <k> killed, <s> survived, <t> timeout of <n> on changed lines @ <sha> |
| <time> | verify | - | - | mutant <module>#<id> <file>:<line> <mutation>: killed by <test> @ <sha> |
| <time> | verify | - | - | mutant <module>#<id> <file>:<line>: equivalent, <reason> |
| <time> | verify | - | - | mutant <module>#<id> <file>:<line>: accepted by <developer>, <reason> (chat) |
| <time> | verify | `mvn -P mutation ... mutationCoverage` | 0 | mutation java: <k> killed, <s> survived, <n> no coverage of <m> on changed lines @ <sha> |
```
