import argparse
import collections
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ElementTree
from pathlib import Path

GENERATOR = "build_effective_set_generator"
# Modules whose pom.xml has no parent: the mutation profile of the root pom does not reach them.
OUTSIDE_PROFILE = ("gstring-to-jinjava-translator",)


def changed_java_lines(base):
    diff = subprocess.run(["git", "-c", "core.quotePath=false", "diff", "-U0", "--ignore-cr-at-eol", f"{base}...HEAD", "--diff-filter=AM",
                           "--", f":(glob){GENERATOR}/*/src/main/java/**"],
                          check=True, capture_output=True, encoding="utf-8").stdout
    files, current = {}, None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") and line.endswith(".java") else None
            if current:
                files[current] = set()
        elif line.startswith("@@") and current:
            hunk = re.search(r"\+(\d+)(?:,(\d+))?", line)
            start, count = int(hunk.group(1)), int(hunk.group(2) or 1)
            files[current].update(range(start, start + count))
    return files


def outside_profile(path):
    return path.split("/")[1] in OUTSIDE_PROFILE


def class_name(path):
    return path.split("/src/main/java/", 1)[1][:-len(".java")].replace("/", ".")


def target_classes(changed):
    return ",".join(f"{class_name(path)}*" for path in sorted(changed))


def source_lines_by_class(changed):
    return {class_name(path): (path, lines) for path, lines in changed.items()}


def mutations_on_changed_lines(changed):
    by_class = source_lines_by_class(changed)
    found = []
    for report in Path(GENERATOR).glob("*/target/pit-reports/mutations.xml"):
        for mutation in ElementTree.parse(report).getroot().iter("mutation"):
            outer = mutation.findtext("mutatedClass", "").split("$", 1)[0]
            line = int(mutation.findtext("lineNumber", "0"))
            if outer not in by_class or line not in by_class[outer][1]:
                continue
            found.append({"status": mutation.get("status"), "where": f"{by_class[outer][0]}:{line}",
                          "mutator": mutation.findtext("mutator", "").rsplit(".", 1)[-1],
                          "description": mutation.findtext("description", ""),
                          "killedBy": mutation.findtext("killingTest", "")})
    return found


def main():
    parser = argparse.ArgumentParser(description="PIT mutations of the Effective Set generator on the changed lines.")
    parser.add_argument("--base", required=True)
    parser.add_argument("--targets", action="store_true", help="print -DtargetClasses for the changed classes")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    changed = changed_java_lines(args.base)
    skipped = sorted(path for path in changed if outside_profile(path))
    for path in skipped:
        print(f"not run: {path}: module outside the mutation profile (its pom.xml has no parent)", file=sys.stderr)
    changed = {path: lines for path, lines in changed.items() if not outside_profile(path)}
    if args.targets:
        print(target_classes(changed))
        return
    found = mutations_on_changed_lines(changed)
    if args.json:
        json.dump(found, sys.stdout, indent=2)
        print()
        return
    counts = collections.Counter(item["status"] for item in found)
    print(f"mutations on changed lines: {len(found)} " + ", ".join(f"{k.lower()} {v}" for k, v in sorted(counts.items())))
    for item in found:
        if item["status"] in ("SURVIVED", "NO_COVERAGE"):
            print(f"  {item['status'].lower()}: {item['where']} {item['mutator']}: {item['description']}")


if __name__ == "__main__":
    main()
