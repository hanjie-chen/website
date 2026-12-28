"""What the owner's homepage shows about the server the site runs on.

The web app holds no control over Docker. A container sees its host's memory, CPU
and disk by itself, Dozzle already lists the containers, and their memory comes
from a read-only mount of the host's cgroup files.
"""

import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import urlopen

logger = logging.getLogger(__name__)

# In the order the homepage shows them; one that Dozzle does not list is down.
CONTAINERS = ("web-app", "nginx-modsecurity", "dozzle", "articles-sync")
DOZZLE_EVENTS = "http://dozzle:8080/web-log/api/events/stream"
CGROUPS = Path("/host/cgroup")
PROC = Path("/proc")
# A restarted container has to prove itself before it stops being a problem. One that
# keeps crashing never gets there, so nobody has to count its restarts.
SETTLED_SECONDS = 600
# After that the restart is only worth a quiet note, for a day.
RESTART_NOTE_SECONDS = 86400


def _memory() -> dict:
    fields = {}
    for line in (PROC / "meminfo").read_text().splitlines():
        name, value = line.split(":")
        fields[name] = int(value.split()[0]) * 1024
    return {
        "total": fields["MemTotal"],
        "available": fields["MemAvailable"],
        "swap_total": fields["SwapTotal"],
        "swap_used": fields["SwapTotal"] - fields["SwapFree"],
    }


def _cpu() -> dict:
    """Return counters since boot; the page compares two readings for a percentage."""
    # user nice system idle iowait irq softirq steal; guest time is part of user.
    ticks = [int(n) for n in (PROC / "stat").read_text().split("\n")[0].split()[1:9]]
    return {"busy": sum(ticks) - ticks[3] - ticks[4], "total": sum(ticks)}


def _disk() -> dict:
    disk = os.statvfs("/")
    used = (disk.f_blocks - disk.f_bfree) * disk.f_frsize
    # Like df, leave out the blocks reserved for root.
    return {"used": used, "total": used + disk.f_bavail * disk.f_frsize}


def _dozzle_containers() -> list[dict]:
    """Read the container list that opens Dozzle's event stream."""
    with urlopen(DOZZLE_EVENTS, timeout=3) as stream:
        event = ""
        for raw in stream:
            field, _, value = raw.decode().strip().partition(":")
            if field == "event":
                event = value.strip()
            elif field == "data" and event == "containers-changed":
                return json.loads(value)
    raise ValueError("Dozzle closed its stream without a container list")


def _container_memory(container_id: str) -> int | None:
    """Return memory the container's processes hold.

    Docker's own figure adds file cache that the system takes back when needed.
    """
    for stat in CGROUPS.glob(f"docker-{container_id}*.scope/memory.stat"):
        for line in stat.read_text().splitlines():
            name, value = line.split()
            if name == "anon":
                return int(value)
    return None


def _restarted_ago(container: dict, now: datetime) -> int | None:
    """Return seconds since a recent restart.

    A deployment replaces the container, so only one that stopped and came back,
    on its own or with the whole server, has a finish time.
    """
    if container["finishedAt"].startswith("0001-"):
        return None
    started = datetime.fromisoformat(container["startedAt"])
    ago = int((now - started).total_seconds())
    return max(ago, 0) if ago < RESTART_NOTE_SECONDS else None


def _container_view(name: str, container: dict | None, now: datetime) -> dict:
    view = {
        "name": name,
        "id": None,
        "memory": None,
        "problem": None,
        "restarted_ago": None,
    }
    if container is None:
        return view | {"problem": "down"}
    view["id"] = container["id"]
    if container["state"] != "running":
        return view | {"problem": "down"}
    view["memory"] = _container_memory(container["id"])
    ago = view["restarted_ago"] = _restarted_ago(container, now)
    if container.get("health") == "unhealthy":
        view["problem"] = "unhealthy"
    elif ago is not None and ago < SETTLED_SECONDS:
        view["problem"] = "restarted"
    return view


def read_server_status() -> dict:
    try:
        listed = {c["name"]: c for c in _dozzle_containers()}
        now = datetime.now(UTC)
        containers = [_container_view(n, listed.get(n), now) for n in CONTAINERS]
    except (OSError, ValueError, KeyError):
        # The machine's own numbers are still worth showing.
        logger.warning("Could not read container status", exc_info=True)
        containers = None
    return {
        "memory": _memory(),
        "cpu": _cpu(),
        "disk": _disk(),
        "containers": containers,
    }
