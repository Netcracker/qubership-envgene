import argparse
import ast
import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

TEST_PATTERNS = ["*/tests/*", "tests/*", "*/test_*.py", "test_*.py", "*_test.py", "*/src/test/*",
                 "cucumber_tests/*", "*/test_data/*", "test_data/*"]
GOLDEN_PATTERNS = ["cucumber_tests/test_data/golden/*", "cucumber_tests/test_data/goldens/*",
                   "test_data/*/expected/*", "test_data/*/*/expected/*",
                   "supplementary-tools/envgene-linter/testdata/golden/*",
                   "build_effective_set_generator/*/src/test/resources/environments/*/effective-set/*"]
PRODUCT_ROOTS = ["scripts/", "modules/", "build_effective_set_generator/", "schemas/", "build_envgene/"]
CHECK_CALL = re.compile(r"^_*(assert|compare|check|verify|expect)", re.IGNORECASE)
# A call in an assert is a truthiness check unless its name says it returns a verdict.
PREDICATE_CALL = re.compile(r"^(is|has|exists|starts|ends|issub|issuper|match|search|fullmatch|all|any|equals|contains)")
JAVA_CHECK = re.compile(r"\b(assert\w*|verify\w*|compareFolders|fail)\s*\(")


def git(*args):
    return subprocess.run(["git", "-c", "core.quotePath=false", *args], check=True, capture_output=True,
                          encoding="utf-8").stdout


def changed_lines(base):
    files = {}
    current = None
    for line in git("diff", "-U0", "--ignore-cr-at-eol", f"{base}...HEAD", "--diff-filter=AM").splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
            if current:
                files[current] = set()
        elif line.startswith("@@") and current:
            hunk = re.search(r"\+(\d+)(?:,(\d+))?", line)
            start, count = int(hunk.group(1)), int(hunk.group(2) or 1)
            files[current].update(range(start, start + count))
    return files


def product_changes(base):
    added, modified = [], []
    for line in git("diff", "--name-status", "--no-renames", f"{base}...HEAD").splitlines():
        status, path = line.split("\t", 1)
        if not path.startswith(tuple(PRODUCT_ROOTS)) or matches(path, TEST_PATTERNS + GOLDEN_PATTERNS):
            continue
        if status == "A":
            added.append(path)
        elif status in ("M", "D"):
            modified.append(path)
    return added, modified


def matches(path, patterns):
    return any(fnmatch.fnmatch(path, pattern) for pattern in patterns)


def call_name(node):
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Attribute):
            return func.attr
        if isinstance(func, ast.Name):
            return func.id
    return ""


def weak_assert(node):
    test = node.test
    if isinstance(test, ast.Constant):
        return True
    if isinstance(test, (ast.Name, ast.Attribute)):
        return True
    if isinstance(test, ast.Call):
        name = call_name(test)
        return name in {"isinstance", "bool", "hasattr", "callable"} or not PREDICATE_CALL.match(name)
    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        op, right = test.ops[0], test.comparators[0]
        if isinstance(op, ast.IsNot) and isinstance(right, ast.Constant) and right.value is None:
            return True
        if call_name(test.left) == "len" and isinstance(right, ast.Constant) and right.value in (0, 1):
            return isinstance(op, (ast.Gt, ast.GtE, ast.NotEq))
    return False


def is_test_function(node):
    if node.name.startswith("test"):
        return True
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
        if name == "then":
            return True
    return False


def python_smells(path, lines):
    tree = ast.parse(Path(path).read_text(encoding="utf-8"), filename=path)
    found, tests = [], []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not is_test_function(node):
            continue
        if not lines.intersection(range(node.lineno, (node.end_lineno or node.lineno) + 1)):
            continue
        tests.append(f"{path}::{node.name}")
        asserts = [n for n in ast.walk(node) if isinstance(n, ast.Assert)]
        checks = [n for n in ast.walk(node) if CHECK_CALL.match(call_name(n)) or call_name(n) == "raises"]
        where = f"{path}:{node.lineno} {node.name}"
        if not asserts and not checks:
            found.append({"smell": "no-check", "where": where})
        elif asserts and not checks and all(weak_assert(a) for a in asserts):
            found.append({"smell": "weak-check-only", "where": where})
        for handler in (h for t in ast.walk(node) if isinstance(t, ast.Try) for h in t.handlers):
            if all(isinstance(stmt, (ast.Pass, ast.Continue)) or
                   (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant)) for stmt in handler.body):
                found.append({"smell": "swallowed-exception", "where": f"{path}:{handler.lineno} {node.name}"})
    return found, tests


def java_smells(path, lines):
    source = Path(path).read_text(encoding="utf-8")
    found, tests = [], []
    for match in re.finditer(r"@Test\b[^{;]*?\b(\w+)\s*\([^)]*\)[^{;]*\{", source):
        start = match.end()
        depth, index = 1, start
        while depth and index < len(source):
            depth += {"{": 1, "}": -1}.get(source[index], 0)
            index += 1
        first = source.count("\n", 0, match.start()) + 1
        last = source.count("\n", 0, index) + 1
        if not lines.intersection(range(first, last + 1)):
            continue
        tests.append(f"{path}#{match.group(1)}")
        if not JAVA_CHECK.search(source[start:index]):
            found.append({"smell": "no-check", "where": f"{path}:{first} {match.group(1)}"})
    return found, tests


def main():
    parser = argparse.ArgumentParser(description="Changed tests, their smells and changed golden files of a diff.")
    parser.add_argument("--base", required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    smells, tests, goldens = [], [], []
    for path, lines in sorted(changed_lines(args.base).items()):
        if matches(path, GOLDEN_PATTERNS):
            goldens.append(path)
            continue
        if not matches(path, TEST_PATTERNS) or not Path(path).exists():
            continue
        if path.endswith(".py"):
            found, names = python_smells(path, lines)
        elif path.endswith(".java"):
            found, names = java_smells(path, lines)
        else:
            continue
        smells += found
        tests += names

    added, modified = product_changes(args.base)
    result = {"changed_tests": tests, "smells": smells, "changed_goldens": goldens,
              "product_added": added, "product_modified": modified}
    if args.json:
        json.dump(result, sys.stdout, indent=2)
        print()
        return
    print(f"changed tests: {len(tests)}, smells: {len(smells)}, changed golden files: {len(goldens)}, "
          f"product files: {len(added)} added, {len(modified)} modified or deleted")
    for smell in smells:
        print(f"  {smell['smell']}: {smell['where']}")
    for golden in goldens:
        print(f"  golden: {golden}")


if __name__ == "__main__":
    main()
