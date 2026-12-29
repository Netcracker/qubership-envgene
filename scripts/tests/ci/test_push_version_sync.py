import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve().parents[3] / ".github/scripts/pypi/push_version_sync.sh"


class PushVersionSyncTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.origin = self.root / "origin.git"
        self.hooks = self.root / "hooks"
        self.hooks.mkdir()
        self.git(
            self.root,
            "init",
            "-q",
            "--bare",
            "-b",
            "main",
            str(self.origin),
        )
        self.git(self.origin, "config", "core.hooksPath", str(self.hooks))
        self.seed = self.clone()
        self.commit_file(self.seed, "version.txt", "1\n", "base")
        self.git(self.seed, "push", "-q", "origin", "HEAD:main")

    def git(self, repository, *arguments):
        return subprocess.check_output(
            ["git", *arguments],
            cwd=repository,
            stderr=subprocess.PIPE,
            text=True,
        ).strip()

    def configure(self, repository):
        self.git(repository, "config", "user.name", "CI Tests")
        self.git(repository, "config", "user.email", "ci-tests@example.invalid")
        self.git(repository, "config", "commit.gpgsign", "false")
        self.git(repository, "config", "core.hooksPath", str(self.hooks))

    def clone(self, depth=None):
        destination = self.root / f"clone-{len(list(self.root.iterdir()))}"
        arguments = ["clone", "-q"]
        if depth is not None:
            arguments.extend(["--depth", str(depth)])
        arguments.extend([str(self.origin), str(destination)])
        self.git(self.root, *arguments)
        self.configure(destination)
        return destination

    def commit_file(self, repository, name, content, message):
        path = repository / name
        path.write_text(content)
        self.git(repository, "add", name)
        self.git(repository, "commit", "-qm", message)

    def run_sync(self, repository, max_attempts="3", env=None):
        return subprocess.run(
            ["bash", str(SCRIPT_PATH), "origin", "main", max_attempts],
            cwd=repository,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            env=env,
        )

    def remote_file(self, name):
        return self.git(self.origin, "show", f"main:{name}")

    def test_push_succeeds_when_the_branch_has_not_moved(self):
        worker = self.clone()
        self.commit_file(worker, "version.txt", "2\n", "chore: bump version")

        result = self.run_sync(worker)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.remote_file("version.txt"), "2")

    def test_rebases_a_shallow_clone_when_main_gains_a_merge(self):
        worker = self.clone(depth=1)
        self.git(worker, "checkout", "-q", "--detach")
        side = self.clone()
        self.git(side, "checkout", "-q", "-b", "side")
        self.commit_file(side, "other.txt", "moved\n", "fix: Move main")
        self.git(side, "push", "-q", "origin", "HEAD:side")
        self.git(self.seed, "fetch", "-q", "origin", "side")
        self.git(self.seed, "merge", "-q", "--no-ff", "origin/side", "-m", "merge side")
        self.git(self.seed, "push", "-q", "origin", "HEAD:main")
        self.commit_file(worker, "version.txt", "2\n", "chore: bump version")

        result = self.run_sync(worker)

        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("Remote main moved", result.stdout)
        self.assertEqual(self.remote_file("version.txt"), "2")
        self.assertEqual(self.remote_file("other.txt"), "moved")
        latest = self.git(self.origin, "log", "-1", "--format=%s")
        self.assertEqual(latest, "chore: bump version")

    def test_hook_rejection_is_not_retried_as_a_moved_branch(self):
        hook = self.hooks / "pre-receive"
        hook.write_text("#!/bin/sh\necho 'hook declined' >&2\nexit 1\n")
        hook.chmod(hook.stat().st_mode | stat.S_IEXEC)
        worker = self.clone()
        self.commit_file(worker, "version.txt", "2\n", "chore: bump version")

        result = self.run_sync(worker, max_attempts="3")

        self.assertEqual(result.returncode, 1)
        self.assertNotIn("Remote main moved", result.stdout)
        self.assertEqual(self.remote_file("version.txt"), "1")

    def test_stops_after_the_attempt_limit_when_the_push_stays_rejected(self):
        bin_directory = self.root / "bin"
        bin_directory.mkdir()
        real_git = shutil.which("git")
        wrapper = bin_directory / "git"
        wrapper.write_text(
            "\n".join(
                [
                    "#!/bin/sh",
                    "if [ \"$1\" = push ]; then",
                    "  echo '! [rejected] HEAD -> main (fetch first)' >&2",
                    "  echo 'error: failed to push some refs' >&2",
                    "  exit 1",
                    "fi",
                    f"exec {real_git} \"$@\"",
                    "",
                ]
            )
        )
        wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC)
        worker = self.clone()
        self.commit_file(worker, "version.txt", "2\n", "chore: bump version")
        environment = os.environ.copy()
        environment["PATH"] = f"{bin_directory}{os.pathsep}{environment['PATH']}"

        result = self.run_sync(worker, max_attempts="2", env=environment)

        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("was not pushed after 2 attempts", result.stderr)
        self.assertEqual(result.stdout.count("Remote main moved"), 1)
        self.assertEqual(self.remote_file("version.txt"), "1")


if __name__ == "__main__":
    unittest.main()
