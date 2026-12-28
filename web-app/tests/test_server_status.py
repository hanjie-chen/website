"""The server's numbers, read from fixtures instead of the machine running the tests."""

import io
import json
from datetime import UTC, datetime, timedelta

import pytest

import server_status

NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
NEVER = "0001-01-01T00:00:00Z"
MB = 2**20


def container(name, **changes):
    return {
        "id": f"{name}-id",
        "name": name,
        "state": "running",
        "health": "healthy",
        "startedAt": "2026-12-28T03:30:56.114943066Z",
        "finishedAt": NEVER,
    } | changes


@pytest.fixture()
def machine(tmp_path, monkeypatch):
    proc, cgroups = tmp_path / "proc", tmp_path / "cgroup"
    proc.mkdir()
    (proc / "meminfo").write_text(
        "MemTotal: 1000 kB\nMemFree: 100 kB\nMemAvailable: 400 kB\n"
        "SwapTotal: 2000 kB\nSwapFree: 1500 kB\nHugePages_Total: 0\n"
    )
    # Guest time (the last two) is already part of user time.
    (proc / "stat").write_text("cpu  10 1 5 80 4 0 2 3 9 9\ncpu0 1 1 1 1 1 1 1 1 1 1\n")
    for name, anon in (("web-app", 118 * MB), ("dozzle", 7 * MB)):
        scope = cgroups / f"docker-{name}-id0123456789.scope"
        scope.mkdir(parents=True)
        (scope / "memory.stat").write_text(f"anon {anon}\nfile {900 * MB}\n")
    monkeypatch.setattr(server_status, "PROC", proc)
    monkeypatch.setattr(server_status, "CGROUPS", cgroups)
    return monkeypatch


def listed(machine, containers):
    machine.setattr(server_status, "_dozzle_containers", lambda: containers)
    return {c["name"]: c for c in server_status.read_server_status()["containers"]}


def test_machine_numbers(machine):
    machine.setattr(server_status, "_dozzle_containers", list)
    status = server_status.read_server_status()
    assert status["memory"] == {
        "total": 1000 * 1024,
        "available": 400 * 1024,
        "swap_total": 2000 * 1024,
        "swap_used": 500 * 1024,
    }
    assert status["cpu"] == {"busy": 21, "total": 105}
    assert 0 < status["disk"]["used"] < status["disk"]["total"]


def test_containers_keep_their_order_and_leave_out_file_cache(machine):
    everything = [container(name) for name in reversed(server_status.CONTAINERS)]
    view = listed(machine, [container("someone-else"), *everything])
    assert tuple(view) == server_status.CONTAINERS
    assert view["web-app"]["memory"] == 118 * MB
    assert view["articles-sync"]["memory"] is None
    assert all(c["problem"] is None for c in view.values())


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"state": "exited"}, "down"),
        ({"state": "restarting"}, "down"),
        ({"health": "unhealthy"}, "unhealthy"),
        ({"health": "starting"}, None),
        ({"health": ""}, None),
    ],
)
def test_container_problems(machine, changes, problem):
    view = listed(machine, [container("web-app", **changes)])
    assert view["web-app"]["problem"] == problem
    # Dozzle does not list a removed container at all.
    assert view["dozzle"] == {
        "name": "dozzle",
        "id": None,
        "memory": None,
        "problem": "down",
    }


@pytest.mark.parametrize(
    ("hours", "finished", "problem"),
    [
        (2, "2026-12-28T09:59:00Z", "restarted"),
        (25, "2026-12-27T10:59:00Z", None),
        # A deployment creates a new container, which has never stopped.
        (2, NEVER, None),
    ],
)
def test_only_a_recent_restart_is_reported(hours, finished, problem):
    started = (NOW - timedelta(hours=hours)).isoformat()
    entry = container("web-app", startedAt=started, finishedAt=finished)
    view = server_status._container_view("web-app", entry, NOW)
    assert view["problem"] == problem
    assert view.get("restarted_ago") == (hours * 3600 if problem else None)


def test_machine_numbers_survive_without_dozzle(machine):
    def unreachable(*args, **kwargs):
        raise OSError

    machine.setattr(server_status, "urlopen", unreachable)
    status = server_status.read_server_status()
    assert status["containers"] is None
    assert status["memory"]["available"] == 400 * 1024


def test_reads_the_list_that_opens_dozzles_stream(monkeypatch):
    stream = (
        'retry: 3000\n\nevent: server-version\ndata: {"version":"v1"}\n\n'
        f"event: containers-changed\ndata: {json.dumps([container('web-app')])}\n\n"
        "event: container-stat\ndata: {}\n\n"
    )
    monkeypatch.setattr(
        server_status, "urlopen", lambda *a, **k: io.BytesIO(stream.encode())
    )
    assert server_status._dozzle_containers() == [container("web-app")]
    monkeypatch.setattr(server_status, "urlopen", lambda *a, **k: io.BytesIO(b""))
    with pytest.raises(ValueError):
        server_status._dozzle_containers()
