# Are the tests of the change real

Coverage says a changed line ran. Three checks say whether the tests of the change would notice it was wrong: the
tests fail on the old code, they hold real checks, and the golden files they compare with were not regenerated to
match whatever the code now prints. Mutations ([mutation.md](mutation.md)) then check each changed line.

All three start from one run of the audit script, from the repository root:

```bash
BASE=$(git merge-base origin/<base> HEAD)
OUT="$(pwd)/reports/test-validity"; mkdir -p "$OUT"
python -I .claude/skills/envgene-verification/scripts/test_audit.py --base "$BASE" --json > "$OUT/audit.json"
```

`audit.json` holds the changed tests (`changed_tests`), their smells (`smells`), the changed golden files
(`changed_goldens`) and the product files the change added (`product_added`) or modified or deleted
(`product_modified`).

## 1. Fail on base

Every new or changed test must fail on the code before the change. A test that passes there does not check the
change, whatever its name says.

Run it in a separate worktree: the product files go back to `BASE`, the tests stay at HEAD.

```bash
git worktree add --detach /tmp/envgene-fob HEAD
cd /tmp/envgene-fob
git checkout "$BASE" -- <every path of product_modified>
git rm -q -- <every path of product_added>
```

Then run each changed test with the commands of `AGENTS.md` section Commands, narrowed to it: a pytest node id
(`<file>::<test>`), a Maven `-Dtest=<Class>#<method>`, or the BDD scenarios of the changed feature files and step
definitions (`-k '<scenarios>'`). Remove the worktree when done: `git worktree remove --force /tmp/envgene-fob`.

Each test ends one of three ways:

- **fails for the reason its scenario names** (an assertion, the expected error): the check holds;
- **fails because a module of `product_added` does not import**: it holds only as far as the mutations of that
  module are killed; name it so;
- **passes**: a regression guard or a finding. A guard protects behaviour the change must keep: name the scenario it
  guards. Anything else checks nothing about the change: sharpen the test (implement, then verify again). With a
  separate test author in `harness` mode, `envgene-test-author` sharpens its locked tests.

## 2. Test smells

`smells` lists the changed tests that hold no real check. The script is a heuristic: each smell is a question to
answer, not a verdict.

| Smell | What the script saw | A legitimate case to answer with |
|---|---|---|
| `no-check` | no `assert`, no `pytest.raises`, no call of an `assert*`, `compare*`, `check*`, `verify*` helper; in Java no `assert*`, `verify*`, `compareFolders`, `fail` | the scenario's THEN is that no error is raised, and the test calls exactly the code that would raise |
| `weak-check-only` | every assert is a truthiness, `is not None`, `isinstance` or `len(x) > 0` check | the asserted value is already filtered by the expected outcome, such as `[e for e in entries if e == expected]` |
| `swallowed-exception` | an `except` whose body is only `pass` or `continue` | the exception is the setup of the test, not its subject, and a later assert checks the outcome |

Each smell gets a sharper test or a row with its legitimate case.

## 3. Golden files

A golden file regenerated from the current output makes its test pass on any behaviour, so mutations cannot judge
it. For every path of `changed_goldens`, name the scenario of the delta specs whose THEN the change of that file
expresses. A changed golden file that no scenario explains is a finding for review: either a scenario is missing
from the specs, or the file was regenerated to hide a change nobody asked for.

## Rows

```text
| <time> | verify | `test_audit.py --base <base>` | 0 | test audit: <t> changed tests, <s> smells, <g> golden files @ <sha> |
| <time> | verify | `<narrowed test command>` on base | 1 | fail-on-base: <f> of <t> fail as expected, <i> on a new module, <p> pass @ <sha> |
| <time> | verify | - | - | regression guard <test>: guards <scenario>, passes on base because <reason> |
| <time> | verify | - | - | smell <smell> <file>:<line>: sharpened in <sha> |
| <time> | verify | - | - | smell <smell> <file>:<line>: legitimate, <case> |
| <time> | verify | - | - | golden <path>: scenario <capability>/<scenario> |
```
