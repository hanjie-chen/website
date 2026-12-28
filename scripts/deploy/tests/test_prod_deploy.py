"""Run a whole deployment against a Docker CLI fixture, never the host daemon."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "prod_deploy.sh"
CONFIG_FILES = ("conf.d/default.conf", "REQUEST-900-EXCLUSION-RULES-BEFORE-CRS.conf")
HELPERS = (
    "ensure_db_ready.sh",
    "wait_services_healthy.sh",
    "smoke_check.sh",
    "verify_image_refs.sh",
)

DOCKER_FIXTURE = r'''#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys

path = Path(os.environ["DOCKER_FIXTURE_STATE"])
state = json.loads(path.read_text())
args = sys.argv[1:]
line = " ".join(args)
state["calls"].append(line)
status = 0
if line == "compose ps -q nginx-modsecurity":
    print(state["nginx"])
elif line == "compose ps -q dozzle":
    print("dozzle-1")
elif args[0] == "inspect":
    print("image:" + args[1])
elif line == "compose up -d --remove-orphans":
    if state["replaces_nginx"]:
        state["nginx"] = "nginx-2"
elif line.startswith("compose exec -T nginx-modsecurity cat "):
    print(state["mounted"], end="")
elif line == "compose exec -T nginx-modsecurity nginx -s reload":
    status = state["reload_status"]
path.write_text(json.dumps(state))
sys.exit(status)
'''

RELOAD = "compose exec -T nginx-modsecurity nginx -s reload"
RESTART = "compose restart nginx-modsecurity"
RECREATE = "compose up -d --no-deps --force-recreate nginx-modsecurity"


class ProdDeployNginxTest(unittest.TestCase):
    def deploy(self, *, replaces_nginx=False, mounted="current\n", reload_status=0):
        """Return which commands touched Nginx after Compose was applied."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / "scripts/deploy"
            scripts.mkdir(parents=True)
            shutil.copy(SCRIPT, scripts)
            for name in HELPERS:
                (scripts / name).write_text("#!/bin/sh\n")
                (scripts / name).chmod(0o755)
            for name in CONFIG_FILES:
                config = root / "nginx-modsecurity" / name
                config.parent.mkdir(parents=True, exist_ok=True)
                config.write_text("current\n")
            binaries = root / "bin"
            binaries.mkdir()
            (binaries / "docker").write_text(DOCKER_FIXTURE)
            (binaries / "docker").chmod(0o755)
            state = root / "state.json"
            state.write_text(
                json.dumps(
                    {
                        "nginx": "nginx-1",
                        "replaces_nginx": replaces_nginx,
                        "mounted": mounted,
                        "reload_status": reload_status,
                        "calls": [],
                    }
                )
            )
            result = subprocess.run(
                ["bash", "scripts/deploy/prod_deploy.sh", "a" * 40],
                cwd=root,
                env=os.environ
                | {
                    "PATH": f"{binaries}:{os.environ['PATH']}",
                    "DOCKER_FIXTURE_STATE": str(state),
                },
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            calls = json.loads(state.read_text())["calls"]
            return [call for call in calls if call in (RELOAD, RESTART, RECREATE)]

    def test_running_nginx_is_reloaded(self):
        self.assertEqual(self.deploy(), [RELOAD])

    def test_failed_reload_falls_back_to_a_restart(self):
        self.assertEqual(self.deploy(reload_status=1), [RELOAD, RESTART])

    def test_changed_configuration_recreates_nginx(self):
        self.assertEqual(self.deploy(mounted="old\n"), [RECREATE])

    def test_nginx_that_compose_just_replaced_is_left_alone(self):
        # Its first moments would fail a reload and end in a needless restart.
        self.assertEqual(self.deploy(replaces_nginx=True, reload_status=1), [])


if __name__ == "__main__":
    unittest.main()
