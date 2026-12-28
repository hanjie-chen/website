"""Run the sync script against local repositories, never the network."""

import fcntl
from http.server import BaseHTTPRequestHandler, HTTPServer
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "update-articles.sh"


class UpdateArticlesTest(unittest.TestCase):
    def setUp(self):
        self.environment = {}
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

    def serve_reindex(self, statuses):
        """Answer reindex requests with these statuses; return what was asked."""
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                requests.append(self.headers["X-REIMPORT-ARTICLES-TOKEN"])
                status = statuses[len(requests) - 1]
                self.send_response(status)
                self.end_headers()
                self.wfile.write(b"built" if status == 200 else b"note.md: broken")

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.environment = {
            "WEB_APP_REINDEX_URL": f"http://127.0.0.1:{server.server_port}/",
            "REIMPORT_ARTICLES_TOKEN": "secret",
        }
        return requests

    def start(self, origin=None):
        env = {
            "PATH": os.environ["PATH"],
            "SOURCE_ARTICLES_DIRECTORY": str(self.mirror),
            "GITHUB_REPO": origin or self.origin.as_uri(),
            **self.environment,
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

    def test_failed_reindex_is_tried_again_without_a_new_commit(self):
        requests = self.serve_reindex([500, 200])

        code, output = self.sync()
        self.assertEqual(code, 0, output)
        self.assertIn("Reindex failed: note.md: broken", output)

        code, output = self.sync()
        self.assertEqual(code, 0, output)
        self.assertIn("Reindex done: built", output)
        self.assertEqual(requests, ["secret", "secret"])

    def test_failed_reindex_fails_a_run_that_requires_it(self):
        self.serve_reindex([500])
        self.environment["REQUIRE_REINDEX"] = "1"

        code, output = self.sync()

        self.assertNotEqual(code, 0, output)
        self.assertIn("note.md: broken", output)


if __name__ == "__main__":
    unittest.main()
