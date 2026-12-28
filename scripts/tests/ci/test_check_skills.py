import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
CHECKER = ROOT / ".github/scripts/check_skills.py"
REVIEW_PLAN = ROOT / ".apm/skills/envgene-review/scripts/review_plan.py"
SKILL = ".apm/skills/demo/SKILL.md"


def skill(body="", name="demo", description="Use for a demo."):
    return f"---\nname: {name}\ndescription: {description}\n---\n\n{body}\n"


def git(repository, *arguments):
    return subprocess.check_output(["git", *arguments], cwd=repository, text=True, stderr=subprocess.PIPE).strip()


@pytest.fixture
def repository(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "CI Tests")
    git(tmp_path, "config", "user.email", "ci-tests@example.invalid")
    git(tmp_path, "config", "commit.gpgsign", "false")
    return tmp_path


def write(repository, files):
    for name, content in files.items():
        path = repository / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def run_checker(repository, files):
    write(repository, files)
    result = subprocess.run([sys.executable, str(CHECKER), str(repository)], capture_output=True, text=True)
    return result.returncode, result.stdout


@pytest.mark.parametrize("text, message", [
    ("no frontmatter here\n", "no frontmatter"),
    (skill(description="Use it: never do this: or that"), "not valid YAML"),
    (skill(name="other"), "expected 'demo'"),
    (skill(description="x" * 1025), "1025 characters"),
    (skill(description='""'), "description is empty"),
    (skill("Read `src/gone.py`."), "path does not exist: src/gone.py"),
    (skill("Read [the guide](references/gone.md)."), "path does not exist: references/gone.md"),
    (skill("```bash\ncd src/gone && pytest\n```"), "path does not exist: src/gone"),
    (skill("Load `.claude/skills/gone/SKILL.md`."), "path does not exist: .claude/skills/gone/SKILL.md"),
])
def test_defect_fails(repository, text, message):
    code, output = run_checker(repository, {SKILL: text, "src/code.py": ""})

    assert code == 1
    assert message in output


@pytest.mark.parametrize("body", [
    "Read `src/code.py`, `src/code.py::run`, `src/code.py:12` and `/src/`.",
    "Load `.claude/skills/demo/SKILL.md`.",
    "Write `src/<name>.py`, `src/*.txt` and `src/$NAME`.",
    "Choose `and/or`, or see https://example.com/src/gone.py.",
    "```yaml\npath: src/gone.py\n```",
    "Never create `src/forbidden.py`.",
])
def test_valid_reference_passes(repository, body):
    code, output = run_checker(repository, {
        SKILL: skill(body), "src/code.py": "", ".github/skill-paths-allow.txt": "# reason\nsrc/forbidden.py\n",
    })

    assert code == 0, output


def test_reference_nobody_mentions_fails(repository):
    files = {SKILL: skill("Read `references/used.md`."), ".apm/skills/demo/references/used.md": "",
             ".apm/skills/demo/references/unused.md": ""}

    code, output = run_checker(repository, files)

    assert code == 1
    assert "unused.md:1: no other file of the skill mentions this reference" in output
    assert "/used.md:1" not in output


def test_moved_folder_fails_in_agents_md(repository):
    code, output = run_checker(repository, {"AGENTS.md": "Rules of `modules/old/`.", "modules/new/code.py": ""})

    assert code == 1
    assert "AGENTS.md:1: path does not exist: modules/old/" in output


@pytest.mark.parametrize("locked, code", [("a" * 40, 0), ("b" * 40, 1), (None, 1)])
def test_lock_file_follows_the_pinned_commit(repository, locked, code):
    files = {SKILL: skill(), "apm.yml": f"dependencies:\n  apm:\n    - Owner/repo/packages/demo#{'a' * 40}\n"}
    if locked:
        files["apm.lock.yaml"] = (f"dependencies:\n- repo_url: owner/repo\n  virtual_path: packages/demo\n"
                                  f"  resolved_ref: {locked}\n")

    result, output = run_checker(repository, files)

    assert result == code, output
    assert ("run apm install" in output) is bool(code)


def test_repository_without_instructions_fails(repository):
    assert run_checker(repository, {"src/code.py": ""})[0] == 1


# The unit test job checks the code out without git. The check-skills job runs this check on every pull request.
@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="needs a git checkout")
def test_instructions_of_this_repository_are_valid():
    result = subprocess.run([sys.executable, str(CHECKER), str(ROOT)], capture_output=True, text=True)

    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("path, is_main", [
    (SKILL, True), (".apm/agents/demo.md", True), ("scripts/AGENTS.md", True), ("docs/guide.md", False),
])
def test_review_plan_gives_changed_instructions_their_own_axis(repository, path, is_main):
    write(repository, {path: "old\n", "src/code.py": "pass\n"})
    git(repository, "add", "-A")
    git(repository, "commit", "-qm", "chore: base")
    write(repository, {path: "new\n", "src/code.py": "value = 1\n" * 300})
    git(repository, "commit", "-qam", "chore: change")

    output = subprocess.check_output([sys.executable, str(REVIEW_PLAN), "HEAD~1", "HEAD"], cwd=repository, text=True)
    plan = json.loads(output)

    assert ("instructions" in plan["main_axes"]) is is_main
    shards = [item["path"] for agent in plan["agents"] if agent["axes"] == ["instructions"] for item in agent["shard"]]
    assert shards == ([path] if is_main else [])
