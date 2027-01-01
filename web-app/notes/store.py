"""Where a build of the notes lives, shared by the builder and the pages.

    <rendered>/
      current -> <version>        the build the site serves
      <version>/
        index.json                every note, and what the build was made from
        html/<note path>.html     note bodies
        assets/<folder>/...       images

A build is not changed once `current` points at it, except that a note deleted on the
site leaves its index at once. Nginx serves only
`current/assets`, as /rendered-articles/, so nothing else here is public.
"""

import fcntl
import hashlib
import json
import os
import posixpath
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path

CURRENT = "current"
INDEX = "index.json"


@dataclass(frozen=True)
class Note:
    """One Markdown note from the knowledge base."""

    # Source path without ".md", e.g. "tools/git/commands". It is the note's
    # address on the site, so moving a file moves its page.
    path: str
    # The note's single `# heading`, or its file name when it has none.
    title: str
    # `RolloutDate` from front matter: when the owner says the note was written.
    rollout_date: date | None = None
    # Date of the last commit that touched the file, when git history is available.
    updated_date: date | None = None
    # The file's Git blob SHA, the one GitHub's API gives for it. It says which
    # text the page shows.
    blob_sha: str = ""

    @property
    def category(self) -> str:
        # The path is the classification: a note's category is its folder.
        return posixpath.dirname(self.path)


def git_blob_sha(data: bytes) -> str:
    """Return a file's Git blob SHA, as `git hash-object` answers."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def html_path(build: Path, note_path: str) -> Path:
    return build / "html" / f"{note_path}.html"


def assets_path(build: Path) -> Path:
    return build / "assets"


@contextmanager
def build_lock(rendered_dir: Path):
    """Let one at a time change what the site serves."""
    # The lock is on the directory itself and ends with the process that holds it.
    descriptor = os.open(rendered_dir, os.O_RDONLY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def write_index(build: Path, notes: list[Note], source: dict) -> None:
    entries = [
        {
            "path": note.path,
            "title": note.title,
            "rollout_date": note.rollout_date and note.rollout_date.isoformat(),
            "updated_date": note.updated_date and note.updated_date.isoformat(),
            "blob_sha": note.blob_sha,
        }
        for note in notes
    ]
    text = json.dumps({"source": source, "notes": entries}, ensure_ascii=False)
    # In one step, as the site may be reading it.
    unfinished = build / f"{INDEX}.new"
    unfinished.write_text(text, encoding="utf-8")
    os.replace(unfinished, build / INDEX)


def _read_index(build: Path) -> dict:
    """Return the build's index; before the first build there is an empty one."""
    try:
        return json.loads((build / INDEX).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"source": None, "notes": []}


def _as_note(entry: dict) -> Note:
    def day(value):
        return value and date.fromisoformat(value)

    return Note(
        path=entry["path"],
        title=entry["title"],
        rollout_date=day(entry["rollout_date"]),
        updated_date=day(entry["updated_date"]),
        blob_sha=entry["blob_sha"],
    )


def build_source(rendered_dir) -> dict | None:
    """What the current build was made from, as the builder recorded it."""
    return _read_index(Path(rendered_dir) / CURRENT)["source"]


def load_notes(rendered_dir) -> list[Note]:
    return [
        _as_note(entry) for entry in _read_index(Path(rendered_dir) / CURRENT)["notes"]
    ]


def drop_note(rendered_dir, note_path: str) -> list[Note]:
    """Take a note off the site before the next build does, and return the others."""
    with build_lock(Path(rendered_dir)):
        # After a build that was under way, as it may have brought the note back.
        build = (Path(rendered_dir) / CURRENT).resolve()
        index = _read_index(build)
        others = [_as_note(e) for e in index["notes"] if e["path"] != note_path]
        write_index(build, others, index["source"])
    return others


def find_note(rendered_dir, note_path: str) -> Note | None:
    return next((n for n in load_notes(rendered_dir) if n.path == note_path), None)


def load_note(rendered_dir, note_path: str) -> tuple[Note, str] | None:
    """Return a note and its HTML, or None when there is no such note."""
    # One resolved build for both reads: `current` may move between them.
    build = (Path(rendered_dir) / CURRENT).resolve()
    for entry in _read_index(build)["notes"]:
        # Only a listed path is opened, so a request cannot reach other files.
        if entry["path"] == note_path:
            html = html_path(build, note_path).read_text(encoding="utf-8")
            return _as_note(entry), html
    return None
