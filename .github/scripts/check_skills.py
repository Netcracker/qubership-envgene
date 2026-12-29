"""Checks the agent instructions of the repository: .apm/skills, .apm/agents and every AGENTS.md.

Fails on what can be decided without judgement: broken frontmatter, a path that does not exist, a reference file
no instruction routes to, and a skill dependency whose commit in apm.yml is not the one in apm.lock.yaml. The meaning of the text is reviewed on the `instructions` axis of envgene-review.
"""
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath

import yaml

MAX_DESCRIPTION = 1024
ALLOW_FILE = ".github/skill-paths-allow.txt"
FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
INLINE_CODE = re.compile(r"`([^`\n]+)`")
LINK = re.compile(r"\]\(([^)\s]+)\)")
SHELL_FENCES = {"bash", "sh", "shell", "powershell"}
SHELL_TOKEN = re.compile(r"[^\s\"'`;()=,]+")
PLACEHOLDER = re.compile(r"[<>*{}$|\[\]…\\]|\.\.\.|NNNN")
DEPLOYED = re.compile(r"^\.(?:claude|agents|cursor|opencode)/(skills|agents)(?:/|$)")


def tracked_paths(root):
    output = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root, encoding="utf-8"
    )
    files = {name for name in output.split("\0") if name and (root / name).is_file()}
    folders = {str(parent) for name in files for parent in PurePosixPath(name).parents} - {"."}
    return files, folders


def is_instruction(name):
    return PurePosixPath(name).name == "AGENTS.md" or (name.startswith(".apm/") and name.endswith(".md"))


def check_frontmatter(name, text):
    path = PurePosixPath(name)
    if path.name == "SKILL.md":
        expected = path.parent.name
    elif name.startswith(".apm/agents/"):
        expected = path.stem
    else:
        return []
    match = FRONTMATTER.match(text)
    if not match:
        return [(name, 1, "no frontmatter")]
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError as error:
        return [(name, 1, f"frontmatter is not valid YAML: {str(error).splitlines()[0]}")]
    if not isinstance(data, dict):
        return [(name, 1, "frontmatter is not a mapping")]
    errors = []
    if data.get("name") != expected:
        errors.append((name, 1, f"name is {data.get('name')!r}, expected {expected!r}"))
    description = data.get("description")
    if not isinstance(description, str) or not description.strip():
        errors.append((name, 1, "description is empty"))
    elif len(description) > MAX_DESCRIPTION:
        errors.append((name, 1, f"description has {len(description)} characters, the limit is {MAX_DESCRIPTION}"))
    return errors


def references(text):
    """Yields (line number, reference, is a Markdown link) for inline code, links and shell blocks."""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            fence = None if fence is not None else stripped[3:].strip().lower()
            continue
        if fence is None:
            for token in INLINE_CODE.findall(line):
                for word in token.split():
                    yield number, word, False
            for target in LINK.findall(INLINE_CODE.sub("", line)):
                yield number, target, True
        elif fence in SHELL_FENCES:
            for token in SHELL_TOKEN.findall(line):
                yield number, re.sub(r"\[[\w,]+\]$", "", token), False


def candidates(name, reference, top_folders, is_link):
    """Returns the repository paths a reference may mean, or nothing when it is not a repository path."""
    path = re.split(r"::|#|:\d", reference, maxsplit=1)[0]
    if "://" in reference or path.startswith("mailto:") or PLACEHOLDER.search(path):
        return []
    path = path.removeprefix("./").strip("/").rstrip(".,")
    if not path:
        return []
    deployed = DEPLOYED.match(path)
    if deployed:
        return [f".apm/{deployed.group(1)}/{path[deployed.end():]}".rstrip("/")]
    if path.startswith("references/") and name.startswith(".apm/skills/"):
        return ["/".join(name.split("/")[:3]) + "/" + path, "*/" + path]
    if is_link and not reference.startswith("/"):
        joined = Path(name).parent.joinpath(path)
        return [PurePosixPath(*_normalize(joined.parts)).as_posix()]
    if "/" in path and path.split("/")[0] in top_folders:
        paths = [path, (PurePosixPath(name).parent / path).as_posix()]
        if name.startswith(".apm/skills/"):
            paths.append("/".join(name.split("/")[:3]) + "/" + path)
        return paths
    return []


def _normalize(parts):
    result = []
    for part in parts:
        if part == ".." and result:
            result.pop()
        elif part != ".":
            result.append(part)
    return result


def exists(path, files, folders):
    if path.startswith("*/"):
        return any(name.startswith(".apm/skills/") and name.endswith(path[1:]) for name in files)
    return path in files or path in folders


def read_allowed(root):
    path = root / ALLOW_FILE
    if not path.is_file():
        return set()
    lines = (line.split("#", 1)[0].strip() for line in path.read_text(encoding="utf-8").splitlines())
    return {line.strip("/") for line in lines if line}


def check_paths(name, text, files, folders, allowed):
    top_folders = {folder for folder in folders if "/" not in folder}
    errors = []
    for number, reference, is_link in references(text):
        paths = candidates(name, reference, top_folders, is_link)
        if not paths or any(exists(path, files, folders) for path in paths):
            continue
        if any(path in allowed for path in paths):
            continue
        errors.append((name, number, f"path does not exist: {reference}"))
    return errors


def check_orphans(texts, files):
    errors = []
    for name in sorted(files):
        match = re.match(r"(\.apm/skills/[^/]+)/references/(.+)", name)
        if not match:
            continue
        others = (text for other, text in texts.items() if other.startswith(match.group(1) + "/") and other != name)
        if not any(PurePosixPath(name).name in text for text in others):
            errors.append((name, 1, "no other file of the skill mentions this reference"))
    return errors


def check_lock(root):
    manifest = root / "apm.yml"
    if not manifest.is_file():
        return []
    data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
    lock = root / "apm.lock.yaml"
    locked = (yaml.safe_load(lock.read_text(encoding="utf-8")) or {}) if lock.is_file() else {}
    refs = {
        f"{item.get('repo_url')}/{item.get('virtual_path')}".lower(): item.get("resolved_ref")
        for item in locked.get("dependencies") or []
    }
    errors = []
    for dependency in (data.get("dependencies") or {}).get("apm") or []:
        path, _, ref = str(dependency).partition("#")
        if ref and refs.get(path.lower()) != ref:
            errors.append(("apm.yml", 1, f"apm.lock.yaml does not lock {path} at {ref}: run apm install"))
    return errors


def check(root):
    files, folders = tracked_paths(root)
    allowed = read_allowed(root)
    texts = {name: (root / name).read_text(encoding="utf-8") for name in sorted(files) if is_instruction(name)}
    errors = []
    for name, text in texts.items():
        errors += check_frontmatter(name, text)
        errors += check_paths(name, text, files, folders, allowed)
    return errors + check_orphans(texts, files) + check_lock(root), len(texts)


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    errors, count = check(root)
    for name, number, message in errors:
        print(f"{name}:{number}: {message}")
    print(f"{count} instruction files checked, {len(errors)} errors")
    return 1 if errors or not count else 0


if __name__ == "__main__":
    sys.exit(main())
