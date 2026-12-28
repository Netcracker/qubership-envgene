import argparse
import json
import re
import subprocess
import sys
from pathlib import PurePosixPath

AXES = ["spec", "design", "correctness", "tests", "security", "compat", "perf", "rules", "docs", "instructions"]
TIE_ORDER = ["correctness", "spec", "tests", "security", "compat", "perf", "design", "rules", "docs", "instructions"]
AXIS_KINDS = {
    "spec": {"code", "tests", "contracts"},
    "design": {"code", "tests", "contracts"},
    "correctness": {"code"},
    "tests": {"code", "tests"},
    "security": {"code", "tests", "contracts"},
    "compat": {"code", "contracts"},
    "perf": {"code", "contracts"},
    "rules": {"code", "tests"},
    "docs": {"docs", "openspec"},
    "instructions": {"instructions"},
}
SECURITY_RE = re.compile(
    r"secret|passw|token|credential|crypt|sops|fernet|private.?key|shell\s*=\s*True|\beval\(|\bexec\(|yaml\.load\(|os\.system",
    re.IGNORECASE,
)
INTENT_KEYWORDS = {
    "security": r"secur|secret|vulnerab|\bcve-|credential|encrypt|decrypt|\bsops\b|inject|sanitiz|leak|permission",
    "compat": r"schema|migrat|backward|breaking|deprecat|upgrade|\bbump",
    "correctness": r"\bbug|crash|regress|incorrect|wrong",
    "tests": r"flaky|hermetic|coverage",
    "perf": r"\bperf\b|performance|latency|throughput|\bslow(er|down|ness)?\b|\bfaster\b|concurrency",
}
INTENT_PREFIXES = {
    "fix": "correctness", "feat": "spec", "test": "tests", "docs": "docs", "refactor": "rules", "perf": "perf",
}
ERROR_HANDLING_RE = re.compile(r"\bexcept\b|\bcatch\s*\(|\braise\b|\bthrow\b|sys\.exit\(|\bfinally\b")
INTERFACE_RE = re.compile(r"add_argument\(|@Option\(|@Parameter\(|getenv(?:_with_error)?\(|environ\[|environ\.get\(")
ENV_NAME_RE = re.compile(r"""(?:getenv(?:_with_error)?\(|environ\[|environ\.get\()\s*["']([A-Z][A-Z0-9_]+)["']""")
# Calls to a registry or another external system, and the sessions and clients that make them.
NETWORK_RE = re.compile(
    r"\brequests\.|\.(get|head|post|put)\(\s*(url|resource_url|f?[\"']https?)|requests\.Session\(|ClientSession\(|"
    r"aiohttp|urlopen|iter_content|\b(response|resp)\.(content|read)\b|build_provider|ArtifactFinder|"
    r"download_artifact|search_artifacts|boto3\.client"
)
CONCURRENCY_RE = re.compile(
    r"ThreadPoolExecutor|ProcessPoolExecutor|max_workers|asyncio\.gather|TaskGroup|TCPConnector|Semaphore|"
    r"\.parallel\(\)|parallelStream\(|"
    r"limit_per_host|pool_maxsize|max_connections|"
    r"\b[A-Z][A-Z0-9_]*(_WORKERS|_CONCURRENCY|_POOL_SIZE|CONNECTION_LIMIT|CONNECTIONS_LIMIT|_PARALLELISM)\b"
)
CLIENT_LIBRARY_RE = re.compile(
    r"qubership-pipelines-common-library|\brequests\b|aiohttp|urllib3|httpx|boto3|google-cloud", re.IGNORECASE
)
CODE_GLOBS = ["*.py", "*.java", "*.groovy", "*.sh"]
DOC_GLOBS = ["*.md"]
JSON_KEY_RE = re.compile(r'^\s*"([^"]+)"\s*:')
YAML_KEY_RE = re.compile(r"^\s*-?\s*([\w.$-]+)\s*:")
DEPENDENCY_FILES = {"requirements.txt", "pyproject.toml", "pom.xml", "package.json", "Dockerfile"}
SKIPPED_RE = re.compile(r"(\.lock$|lock\.ya?ml$|/gen/|^gen/)")


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def file_kind(path):
    p = PurePosixPath(path)
    name = p.name
    parts = set(p.parts)
    if path.startswith("openspec/"):
        return "openspec"
    if name in {"AGENTS.md", "CLAUDE.md"} or (path.startswith(".apm/") and name.endswith(".md")):
        return "instructions"
    if (
        parts & {"tests", "test", "cucumber_tests", "test_data"}
        or name.startswith("test_")
        or name.endswith("_test.py")
        or "/src/test/" in path
    ):
        return "tests"
    if path.startswith("schemas/") or "schemas" in parts or name in DEPENDENCY_FILES or name.startswith("requirements"):
        return "contracts"
    if name.endswith((".j2", ".jinja", ".yml", ".yaml")) or "workflows" in parts or "github_workflows" in parts:
        return "contracts"
    if name.endswith((".py", ".java", ".groovy", ".sh")):
        return "code"
    if name.endswith((".md", ".rst", ".txt")) or path.startswith("docs/"):
        return "docs"
    return "contracts"


def changed_files(base, head):
    files = []
    for line in git("diff", "--numstat", "-M", f"{base}..{head}").splitlines():
        added, deleted, path = line.split("\t", 2)
        if " => " in path:
            path = re.sub(r"\{[^}]* => ([^}]*)\}", r"\1", path)
            path = path.split(" => ")[-1].replace("//", "/")
        lines = 0 if added == "-" else int(added) + int(deleted)
        files.append({"path": path, "lines": lines, "kind": file_kind(path), "skipped": bool(SKIPPED_RE.search(path))})
    return files


def changed_lines(base, head, path):
    out = git("diff", "-U0", f"{base}..{head}", "--", path)
    return [
        (l[0], l[1:]) for l in out.splitlines() if l[:1] in "+-" and not l.startswith("+++") and not l.startswith("---")
    ]


def removed_keys(lines, key_re):
    removed = {m.group(1) for sign, text in lines if sign == "-" for m in [key_re.match(text)] if m}
    added = {m.group(1) for sign, text in lines if sign == "+" for m in [key_re.match(text)] if m}
    return sorted(removed - added)


def env_read_re(name):
    """A read of the environment variable `name`: getenv or environ in Python and Java, env.NAME in Groovy,
    $NAME or ${NAME} in shell."""
    quoted = rf"""(?:getenv(?:_with_error)?\(|environ\[|environ\.get\()\s*["']{name}["']"""
    return re.compile(rf"{quoted}|\benv\.{name}\b|\$\{{?{name}\b")


def mentioned_in(name, head, globs):
    """Files of `head` matching `globs` that name `name`, as a whole word."""
    out = subprocess.run(["git", "grep", "-l", "-w", "-e", name, head, "--", *globs],
                         capture_output=True, text=True, check=False).stdout
    return sorted({line.split(":", 1)[1] for line in out.splitlines() if ":" in line})


def read_in(name, head, globs):
    """Files of `head` matching `globs` that read the environment variable `name`. A constant, a comment or a test
    that only names it does not count: `TCP_CONNECTION_LIMIT = 100` is not a read."""
    pattern = env_read_re(name)
    return [path for path in mentioned_in(name, head, globs)
            if pattern.search(subprocess.run(["git", "show", f"{head}:{path}"], capture_output=True, text=True,
                                             check=False).stdout)]


def orphaned_env_vars(files, base, head):
    """Environment variables a removed line read that no code of `head` reads any more."""
    removed = set()
    for f in files:
        if f["kind"] == "code" and not f["skipped"]:
            removed |= {m.group(1) for sign, text in changed_lines(base, head, f["path"]) if sign == "-"
                        for m in ENV_NAME_RE.finditer(text)}
    signals = []
    for name in sorted(removed):
        if read_in(name, head, CODE_GLOBS):
            continue
        docs = mentioned_in(name, head, DOC_GLOBS)
        where = f"; still documented in: {', '.join(docs[:5])}" if docs else ""
        signals.append({"axis": "compat", "weight": 40, "force": True, "path": "-",
                        "signal": f"environment variable {name} no longer read at head{where}"})
    return signals


def risk_signals(files, base, head):
    signals = orphaned_env_vars(files, base, head)
    for f in files:
        if f["kind"] == "instructions":
            signals.append(
                {
                    "axis": "instructions",
                    "weight": 0,
                    "force": True,
                    "path": f["path"],
                    "signal": "agent instructions changed",
                }
            )
        if f["skipped"] or f["kind"] not in {"code", "contracts"}:
            continue
        lines = changed_lines(base, head, f["path"])
        path = f["path"]
        name = PurePosixPath(path).name
        if f["kind"] == "contracts" and name.endswith(".json"):
            keys = removed_keys(lines, JSON_KEY_RE)
            if keys:
                signals.append(
                    {
                        "axis": "compat",
                        "weight": 40,
                        "force": True,
                        "path": path,
                        "signal": f"JSON keys removed: {keys}",
                    }
                )
            if any(sign == "+" and '"required"' in text for sign, text in lines):
                signals.append(
                    {"axis": "compat", "weight": 40, "force": True, "path": path, "signal": "required changed"}
                )
        if f["kind"] == "contracts" and name.endswith((".yml", ".yaml", ".j2")):
            keys = removed_keys(lines, YAML_KEY_RE)
            if keys:
                signals.append(
                    {
                        "axis": "compat",
                        "weight": 40,
                        "force": True,
                        "path": path,
                        "signal": f"YAML keys removed: {keys}",
                    }
                )
        if f["kind"] == "contracts" and (name in DEPENDENCY_FILES or name.startswith("requirements")):
            libraries = sorted({m.group(0).lower() for _, text in lines for m in [CLIENT_LIBRARY_RE.search(text)] if m})
            if libraries:
                signals.append(
                    {
                        "axis": "perf",
                        "weight": 40,
                        "force": True,
                        "path": path,
                        "signal": f"client library changed: {libraries}",
                    }
                )
        if f["kind"] == "code":
            concurrency = sum(1 for _, text in lines if CONCURRENCY_RE.search(text))
            if concurrency:
                signals.append(
                    {
                        "axis": "perf",
                        "weight": 40,
                        "force": True,
                        "path": path,
                        "signal": f"concurrency changed: {concurrency} lines",
                    }
                )
            interface = sum(1 for _, text in lines if INTERFACE_RE.search(text))
            if interface:
                signals.append(
                    {
                        "axis": "compat",
                        "weight": 40,
                        "force": True,
                        "path": path,
                        "signal": f"CLI or env interface: {interface} lines",
                    }
                )
            errors = sum(1 for _, text in lines if ERROR_HANDLING_RE.search(text))
            if errors:
                signals.append(
                    {
                        "axis": "correctness",
                        "weight": 10 * errors,
                        "force": False,
                        "path": path,
                        "signal": f"error handling: {errors} lines",
                    }
                )
    return signals


def hunks(base, head, path, max_lines):
    result = []
    for line in git("diff", "-U0", f"{base}..{head}", "--", path).splitlines():
        m = re.match(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
        if m:
            old_len = int(m.group(1) or 1)
            start = int(m.group(2))
            new_len = int(m.group(3) or 1)
            total = old_len + new_len
            pieces = -(-total // max_lines)
            step = -(-max(new_len, 1) // pieces)
            for piece_start in range(start, start + max(new_len, 1), step):
                piece_end = min(piece_start + step, start + max(new_len, 1)) - 1
                result.append({"start": piece_start, "end": piece_end, "lines": -(-total // pieces)})
    return result


def change_counts(change_dir):
    scenarios = contracts = 0
    if not change_dir:
        return scenarios, contracts
    for path in git("ls-files", change_dir).splitlines():
        if "/specs/" in path and path.endswith(".md"):
            scenarios += len(re.findall(r"^#{3,4} Scenario", git("show", f"HEAD:{path}"), re.MULTILINE))
        if path.endswith("design.md"):
            contracts += len(set(re.findall(r"\bC-\d+\b", git("show", f"HEAD:{path}"))))
    return scenarios, contracts


def intent_text(base, head, change_dir):
    parts = [git("log", "--format=%B", f"{base}..{head}")]
    if git("rev-parse", head).strip() == git("rev-parse", "HEAD").strip():
        parts.append(git("rev-parse", "--abbrev-ref", "HEAD").replace("-", " ").replace("/", " "))
    if change_dir:
        proposal = subprocess.run(
            ["git", "show", f"{head}:{change_dir.rstrip('/')}/proposal.md"], capture_output=True, text=True, check=False
        ).stdout
        why = re.search(r"^## Why\n(.*?)(?=^## |\Z)", proposal, re.MULTILINE | re.DOTALL)
        if why:
            parts.append(why.group(1))
    return "\n".join(parts)


def intent_axes(text):
    by_keyword = [axis for axis, pattern in INTENT_KEYWORDS.items() if re.search(pattern, text, re.IGNORECASE)]
    by_prefix = []
    for line in text.splitlines():
        m = re.match(r"\s*(\w+)(\([^)]*\))?!?:", line)
        if m and m.group(1).lower() in INTENT_PREFIXES:
            axis = INTENT_PREFIXES[m.group(1).lower()]
            if axis not in by_keyword and axis not in by_prefix:
                by_prefix.append(axis)
    return by_keyword, by_prefix


def score_axes(files, base, head, change_dir):
    lines_by_kind = {}
    for f in files:
        if not f["skipped"]:
            lines_by_kind[f["kind"]] = lines_by_kind.get(f["kind"], 0) + f["lines"]
    code = lines_by_kind.get("code", 0)
    tests = lines_by_kind.get("tests", 0)
    security_hits = sum(
        1
        for f in files
        if not f["skipped"] and f["kind"] in {"code", "contracts"}
        for sign, text in changed_lines(base, head, f["path"])
        if sign == "+" and SECURITY_RE.search(text)
    )
    network_hits = sum(
        1
        for f in files
        if not f["skipped"] and f["kind"] == "code"
        for _, text in changed_lines(base, head, f["path"])
        if NETWORK_RE.search(text) or CONCURRENCY_RE.search(text)
    )
    dependency_lines = sum(
        f["lines"] for f in files if PurePosixPath(f["path"]).name in DEPENDENCY_FILES or "requirements" in f["path"]
    )
    scenarios, contracts = change_counts(change_dir)
    return {
        "spec": scenarios * 30,
        "design": contracts * 30,
        "correctness": code,
        "tests": tests + (code if tests == 0 else 0),
        "security": security_hits * 5 + dependency_lines,
        "compat": lines_by_kind.get("contracts", 0),
        "perf": network_hits * 10,
        "rules": (code + tests) // 4,
        "docs": lines_by_kind.get("docs", 0),
        "instructions": lines_by_kind.get("instructions", 0),
    }


def shard(items, max_lines):
    shards = []
    current = []
    size = 0
    for item in sorted(items, key=lambda i: i["path"]):
        if size + item["lines"] > max_lines and current:
            shards.append(current)
            current = []
            size = 0
        current.append(item)
        size += item["lines"]
    if current:
        shards.append(current)
    return shards


def scope_items(files, kinds, base, head, max_lines):
    items = []
    for f in files:
        if f["skipped"] or f["kind"] not in kinds or f["lines"] == 0:
            continue
        if f["lines"] <= max_lines:
            items.append({"path": f["path"], "lines": f["lines"], "range": "all"})
            continue
        group = []
        size = 0
        for h in hunks(base, head, f["path"], max_lines) + [None]:
            if h is None or (size + h["lines"] > max_lines and group):
                if group:
                    items.append({"path": f["path"], "lines": size, "range": f"{group[0]['start']}-{group[-1]['end']}"})
                group = []
                size = 0
            if h is not None:
                group.append(h)
                size += h["lines"]
    return items


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("base")
    parser.add_argument("head")
    parser.add_argument("--change", default="")
    parser.add_argument("--max-lines", type=int, default=400)
    parser.add_argument("--max-agents", type=int, default=24)
    parser.add_argument("--min-score", type=int, default=40)
    parser.add_argument("--relative", type=float, default=0.25)
    parser.add_argument("--add", default="", help="comma-separated axes to add to the minimum set")
    parser.add_argument("--main", default="", help="comma-separated main axes that replace the minimum set")
    args = parser.parse_args()

    files = changed_files(args.base, args.head)
    scores = score_axes(files, args.base, args.head, args.change)
    signals = risk_signals(files, args.base, args.head)
    for s in signals:
        scores[s["axis"]] += s["weight"]
    by_keyword, by_prefix = intent_axes(intent_text(args.base, args.head, args.change))
    top = max(scores.values())
    for axis in by_prefix:
        scores[axis] = max(scores[axis], top + 1, args.min_score)
    for axis in by_keyword:
        scores[axis] = max(scores[axis], top + 2, args.min_score)
    ranked = sorted(AXES, key=lambda a: (-scores[a], TIE_ORDER.index(a)))
    threshold = max(args.min_score, scores[ranked[0]] * args.relative)
    forced = {s["axis"] for s in signals if s["force"]} | set(by_keyword)
    minimum_axes = [a for a in ranked if (scores[a] > 0 and scores[a] >= threshold) or a in forced] or ranked[:1]
    requested = [a for a in (args.main or args.add).split(",") if a]
    unknown = [a for a in requested if a not in AXES]
    if unknown:
        sys.exit(f"unknown axes: {unknown}")
    if args.main:
        main_axes = requested
    else:
        main_axes = minimum_axes + [a for a in requested if a not in minimum_axes]
    rest_axes = [a for a in TIE_ORDER if a not in main_axes]

    groups = [(a, [a], AXIS_KINDS[a]) for a in main_axes]
    if rest_axes:
        groups.append(("rest", rest_axes, set().union(*(AXIS_KINDS[a] for a in rest_axes))))
    agents = []
    for name, axes, kinds in groups:
        items = scope_items(files, kinds, args.base, args.head, args.max_lines)
        shards = shard(items, args.max_lines)
        for n, items_of_shard in enumerate(shards, 1):
            agents.append(
                {
                    "id": f"{name}-{n}of{len(shards)}",
                    "axes": axes,
                    "lines": sum(i["lines"] for i in items_of_shard),
                    "shard": [{"path": i["path"], "range": i["range"]} for i in items_of_shard],
                }
            )

    plan = {
        "base": args.base,
        "head": args.head,
        "max_lines": args.max_lines,
        "total_lines": sum(f["lines"] for f in files if not f["skipped"]),
        "scores": scores,
        "intent": {"keywords": by_keyword, "prefixes": by_prefix},
        "risk_signals": signals,
        "minimum_axes": minimum_axes,
        "main_axes": main_axes,
        "rest_axes": rest_axes,
        "files": files,
        "agents": agents,
        "over_limit": len(agents) > args.max_agents,
    }
    json.dump(plan, sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
