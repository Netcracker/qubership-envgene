"""Tests of the risk and intent signals of review_plan.py, on a throwaway git repository per test."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import review_plan  # noqa: E402


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "test@example.com")
    git(tmp_path, "config", "user.name", "test")
    monkeypatch.chdir(tmp_path)
    return tmp_path


def commit(repo, files, message="change"):
    """Write `files` (path -> text, None deletes) and commit them; return the sha."""
    for path, text in files.items():
        target = repo / path
        if text is None:
            target.unlink()
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def signals(base, head):
    return review_plan.risk_signals(review_plan.changed_files(base, head), base, head)


# Intent


@pytest.mark.parametrize("message", [
    "feat: replace the artifact resolver",
    "docs: rewrite the cleanup guide",
    "feat: run e2e tests in parallel",
    "fix: bulk update of the templates",
])
def test_everyday_words_do_not_name_perf(message):
    by_keyword, _ = review_plan.intent_axes(message)
    assert "perf" not in by_keyword


@pytest.mark.parametrize("message", [
    "fix: the artifact step got slower",
    "fix: slowdown of the Effective Set step",
    "chore: lower the latency of the download",
    "fix: restore the download concurrency",
])
def test_speed_words_name_perf(message):
    by_keyword, _ = review_plan.intent_axes(message)
    assert "perf" in by_keyword


def test_perf_commit_type_names_perf():
    # The type `perf:` is also the keyword `perf`, so the axis is forced, not only lifted.
    by_keyword, by_prefix = review_plan.intent_axes("perf: reuse one session per registry")
    assert "perf" in by_keyword and "perf" not in by_prefix


# Concurrency and network patterns


@pytest.mark.parametrize("line", [
    "TCP_CONNECTION_LIMIT = 100",
    "MAX_WORKERS = 8",
    "DOWNLOAD_CONCURRENCY = 10",
    "connector = aiohttp.TCPConnector(limit=limit)",
    "with ThreadPoolExecutor() as pool:",
    "session.mount('https://', HTTPAdapter(pool_maxsize=20))",
])
def test_concurrency_lines_match(line):
    assert review_plan.CONCURRENCY_RE.search(line)


@pytest.mark.parametrize("line", [
    "RATE_LIMIT = 5",
    "OUTPUT_LIMIT = 1000",
    "MAX_FILE_SIZE_LIMIT = 10",
])
def test_other_limits_do_not_match(line):
    assert not review_plan.CONCURRENCY_RE.search(line)


@pytest.mark.parametrize("line, expected", [
    ("data = response.content", True),
    ("session = requests.Session()", True),
    ("async with aiohttp.ClientSession() as session:", True),
    ("text = template.content", False),
    ("session = TestSession()", False),
])
def test_network_lines(line, expected):
    assert bool(review_plan.NETWORK_RE.search(line)) == expected


def test_concurrency_change_forces_perf(repo):
    base = commit(repo, {"app/download.py": "def run():\n    pass\n"})
    head = commit(repo, {"app/download.py": "MAX_WORKERS = 8\n\ndef run():\n    pass\n"})
    assert any(s["axis"] == "perf" and s["force"] for s in signals(base, head))


def test_dropped_java_parallel_stream_forces_perf(repo):
    base = commit(repo, {"app/Calc.java": "class Calc { void r() { apps.stream().parallel().forEach(this::c); } }\n"})
    head = commit(repo, {"app/Calc.java": "class Calc { void r() { apps.stream().forEach(this::c); } }\n"})
    assert any(s["axis"] == "perf" and s["force"] for s in signals(base, head))


def test_unrelated_limit_does_not_force_perf(repo):
    base = commit(repo, {"app/report.py": "def run():\n    pass\n"})
    head = commit(repo, {"app/report.py": "OUTPUT_LIMIT = 1000\n\ndef run():\n    pass\n"})
    assert not any(s["axis"] == "perf" for s in signals(base, head))


def test_client_library_change_forces_perf(repo):
    base = commit(repo, {"requirements.txt": "aiohttp==3.9.0\n"})
    head = commit(repo, {"requirements.txt": "aiohttp==3.10.0\n"})
    assert any(s["axis"] == "perf" and s["force"] for s in signals(base, head))


# Environment variables the head no longer reads


def orphan_signals(base, head):
    return [s for s in signals(base, head) if "no longer read" in s["signal"]]


def test_deleted_reader_is_named_with_its_docs(repo):
    base = commit(repo, {
        "lib/constants.py": 'from os import getenv\nTCP_CONNECTION_LIMIT = int(getenv("TCP_CONNECTION_LIMIT", 100))\n',
        "lib/README.md": "| `TCP_CONNECTION_LIMIT` | `100` | connections |\n",
    })
    head = commit(repo, {"lib/constants.py": None, "lib/resolver.py": "def resolve():\n    pass\n"})
    found = orphan_signals(base, head)
    assert len(found) == 1
    assert found[0]["axis"] == "compat" and found[0]["force"]
    assert "TCP_CONNECTION_LIMIT" in found[0]["signal"]
    assert "lib/README.md" in found[0]["signal"]


def test_constant_with_the_same_name_is_not_a_read(repo):
    base = commit(repo, {
        "lib/constants.py": 'from os import getenv\nTCP_CONNECTION_LIMIT = int(getenv("TCP_CONNECTION_LIMIT", 100))\n',
    })
    head = commit(repo, {
        "lib/constants.py": None,
        "lib/resolver.py": "# TCP_CONNECTION_LIMIT is gone\nTCP_CONNECTION_LIMIT = 100\n",
    })
    assert [s["signal"] for s in orphan_signals(base, head)] == [
        "environment variable TCP_CONNECTION_LIMIT no longer read at head"
    ]


@pytest.mark.parametrize("path, reader", [
    ("lib/resolver.py", 'import os\nLIMIT = int(os.environ.get("TCP_CONNECTION_LIMIT", "100"))\n'),
    ("lib/Resolver.java", 'class Resolver { String l = System.getenv("TCP_CONNECTION_LIMIT"); }\n'),
    ("lib/env.py", 'LIMIT = getenv_with_error("TCP_CONNECTION_LIMIT")\n'),
    ("ci/download.sh", 'curl --parallel-max "${TCP_CONNECTION_LIMIT}" "$URL"\n'),
    ("ci/Jenkinsfile.groovy", "def limit = env.TCP_CONNECTION_LIMIT\n"),
])
def test_variable_read_elsewhere_is_not_named(repo, path, reader):
    base = commit(repo, {
        "lib/constants.py": 'from os import getenv\nTCP_CONNECTION_LIMIT = int(getenv("TCP_CONNECTION_LIMIT", 100))\n',
    })
    head = commit(repo, {"lib/constants.py": None, path: reader})
    assert orphan_signals(base, head) == []


def test_removed_getenv_with_error_is_named(repo):
    base = commit(repo, {"lib/env.py": 'LIMIT = getenv_with_error("TCP_CONNECTION_LIMIT")\n'})
    head = commit(repo, {"lib/env.py": "LIMIT = 100\n"})
    assert len(orphan_signals(base, head)) == 1
