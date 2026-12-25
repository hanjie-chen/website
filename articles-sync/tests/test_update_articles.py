"""Run the sync script against local repositories, never the network."""

import fcntl
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "update-articles.sh"


class UpdateArticlesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.origin = root / "origin"
        self.parent = root / "articles"
        self.mirror = self.parent / "src"
        self.git("init", "-q", "-b", "main", str(self.origin))
        self.commit("one.md")
        self.parent.mkdir()
        self.git("clone", "-q", self.origin.as_uri(), str(self.mirror))
        # Like a volume mount, the mirror itself cannot be removed or replaced.
        self.parent.chmod(0o555)
        self.addCleanup(self.parent.chmod, 0o755)

    def git(self, *args):
        identity = ["-c", "user.name=test", "-c", "user.email=test@example.com"]
        subprocess.run(["git", *identity, *args], check=True, capture_output=True)

    def commit(self, name):
        (self.origin / name).write_text(name)
        self.git("-C", str(self.origin), "add", ".")
        self.git("-C", str(self.origin), "commit", "-q", "-m", name)

    def start(self, origin=None):
        env = {
            "PATH": os.environ["PATH"],
            "SOURCE_ARTICLES_DIRECTORY": str(self.mirror),
            "GITHUB_REPO": origin or self.origin.as_uri(),
        }
        return subprocess.Popen(
            ["sh", str(SCRIPT)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    def sync(self, origin=None):
        process = self.start(origin)
        output, _ = process.communicate(timeout=60)
        return process.returncode, output

    def notes(self):
        return sorted(path.name for path in self.mirror.glob("*.md"))

    def test_leftover_git_lock_is_repaired_in_place(self):
        (self.mirror / ".git/index.lock").touch()
        self.commit("two.md")

        code, output = self.sync()

        self.assertEqual(code, 0, output)
        self.assertEqual(self.notes(), ["one.md", "two.md"])
        self.assertFalse((self.mirror / ".reclone").exists())
        self.assertEqual(self.sync()[0], 0)

    def test_unreachable_origin_keeps_the_notes(self):
        code, output = self.sync((self.origin / "missing").as_uri())

        self.assertNotEqual(code, 0, output)
        self.assertEqual(self.notes(), ["one.md"])
        self.assertTrue((self.mirror / ".git").is_dir())

    def test_overlapping_sync_waits_for_the_running_one(self):
        self.commit("two.md")
        lock = os.open(self.mirror, os.O_RDONLY)
        fcntl.flock(lock, fcntl.LOCK_EX)
        process = self.start()
        try:
            for line in process.stdout:
                if "Another sync is running" in line:
                    break
            self.assertIsNone(process.poll())
            self.assertEqual(self.notes(), ["one.md"])
        finally:
            os.close(lock)
        output, _ = process.communicate(timeout=60)

        self.assertEqual(process.returncode, 0, output)
        self.assertEqual(self.notes(), ["one.md", "two.md"])


if __name__ == "__main__":
    unittest.main()
