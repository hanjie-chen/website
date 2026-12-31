"""
Build the notes: every Markdown note in the knowledge base becomes a page.

1) Walk the tree, skipping hidden, template, resource and auxiliary files.
2) Read each note's title, `RolloutDate` and body, and its last commit's date.
3) Write their pages and copy their images into a new version beside the current one.
   Only new and changed notes are rendered; other pages are copied from the current one.
4) Point `current` at the new version.

Every version is made whole, so what left the knowledge base leaves the site.
Any failure drops the unfinished version and the site keeps serving the last one.
"""

import fcntl
import hashlib
import io
import os
import re
import shutil
import subprocess
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import quote

import frontmatter
import yaml

from notes.render import render_markdown
from notes.store import (
    CURRENT,
    Note,
    assets_path,
    build_source,
    git_blob_sha,
    html_path,
    load_notes,
    write_index,
)

# Folders that hold a note's images rather than notes, as the knowledge base
# README lays them out: `images/` for drafts, `resources/images/` otherwise.
NON_NOTE_FOLDERS = {"resources", "images"}
# Image folders copied into the build, relative to a note's folder.
ASSET_FOLDERS = ("images", os.path.join("resources", "images"))
# Repository and folder guides for people and agents, not notes.
AUXILIARY_FILES = {"README.md", "AGENTS.md", "CLAUDE.md"}
# /notes/category/ is where folders have their pages, so no top-level folder of
# notes can have this name.
RESERVED_FOLDER = "category"

APP_DIR = Path(__file__).parents[1]
# What decides how a note is rendered, besides the note itself.
RENDERER_SOURCES = (
    "notes/build.py",
    "notes/render.py",
    "notes/store.py",
    "notes/extensions/*.py",
    "requirements.txt",
)

fence_pattern = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
# Closing "#" marks stand apart from the title, so "# C#" keeps its own.
title_pattern = re.compile(r"^#\s+(.+?)(?:\s+#+)?\s*$")
# Paths that no new note may have.
unusable_pattern = re.compile(
    # Windows cannot have these, except "%", which the WAF takes for an attack.
    r'[\\:*?"<>|%\x00-\x1f\x7f]'
    # Names Windows keeps for devices, with any extension.
    r"|(?:^|/)(?:con|prn|aux|nul|com\d|lpt\d)(?:[./]|$)"
    # Folders in the way of a note or its page, or ending in a dot, as none can on
    # Windows.
    r"|\.(?:html|md)?/",
    re.IGNORECASE,
)
# A file name has at most 255 bytes, ".html" included.
LONGEST_NAME = 250


class NoteBuildError(Exception):
    """The notes could not be built; the message says which note and why."""


def _is_hidden_item(item_name: str):
    # Dotfiles and internal placeholders such as "__template__" never publish.
    return item_name.startswith(".") or (
        item_name.startswith("__") and item_name.endswith("__")
    )


def _holds_notes(folder: str) -> bool:
    return not _is_hidden_item(folder) and folder not in NON_NOTE_FOLDERS


def _is_note_file(file: str) -> bool:
    return (
        file.endswith(".md")
        and file not in AUXILIARY_FILES
        and not _is_hidden_item(file)
    )


def new_note(path: str) -> Note | None:
    """Return a note to be written at this path, or None where none may be.

    It must be one a build would publish, in a folder, and must not stand in the way of
    a build or of a checkout on Windows, where "readme.md" is README.md.
    """
    *folders, name = path.split("/")
    if (
        not folders
        or folders[0] == RESERVED_FOLDER
        or not all(_holds_notes(folder.lower()) for folder in folders)
        or not _is_note_file(f"{name.upper()}.md")
        or any(not part or part != part.strip() for part in (*folders, name))
        or any(len(part.encode()) > LONGEST_NAME for part in (*folders, name))
        or unusable_pattern.search(path)
    ):
        return None
    return Note(path=path, title=name)


def _stop(error: OSError):
    raise error


def iter_note_folders(root_dir: str):
    """Yield (folder, note file names) for every folder that may hold notes."""
    # os.walk skips a folder it cannot read unless told otherwise, and its notes
    # would be missing from a build that looks complete.
    for current_dir, folders, files in os.walk(root_dir, onerror=_stop):
        folders[:] = sorted(filter(_holds_notes, folders))
        note_files = sorted(filter(_is_note_file, files))
        yield current_dir, note_files


def split_title(body: str):
    """Return the first `# heading` outside code blocks and the body without it."""
    lines = body.splitlines(keepends=True)
    open_fence = None  # (character, length) of the code fence being read
    for index, line in enumerate(lines):
        fence = fence_pattern.match(line)
        if open_fence is None and fence:
            open_fence = (fence.group(1)[0], len(fence.group(1)))
            continue
        if open_fence is not None:
            # As in CommonMark, only a bare fence of the same character, at
            # least as long, closes the block, so shorter fences inside stay code.
            if (
                fence
                and fence.group(1)[0] == open_fence[0]
                and len(fence.group(1)) >= open_fence[1]
                and not fence.group(2).strip()
            ):
                open_fence = None
            continue
        match = title_pattern.match(line)
        if match:
            # Titles show as plain text, so inline code marks are dropped.
            title = " ".join(match.group(1).replace("`", "").split())
            return title, "".join(lines[:index] + lines[index + 1 :])
    return None, body


def _as_date(value) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def read_note(md_path: str) -> tuple[str, str]:
    """Return a note's text and its Git blob SHA, both from one read of the file."""
    data = Path(md_path).read_bytes()
    return io.TextIOWrapper(io.BytesIO(data), encoding="utf-8").read(), git_blob_sha(
        data
    )


def parse_note(content: str, source_path: str):
    """Return a note's (title, rollout_date, body)."""
    try:
        post = frontmatter.loads(content)
        metadata, body = post.metadata, post.content
    except (ValueError, yaml.YAMLError) as e:
        # Broken front matter must not hide the note: show it as written.
        print(f"Front matter of {source_path} could not be parsed: {e}")
        metadata, body = {}, content

    title, body = split_title(body)
    if not title:
        title = os.path.splitext(os.path.basename(source_path))[0]
    return title, _as_date(metadata.get("RolloutDate")), body


def render_body(body: str, folder: str) -> str:
    """Return the HTML of a note's body, for a note in this folder."""
    return render_markdown(body, quote(f"/rendered-articles/{folder}"), folder)


def _git(root_dir, *args) -> str:
    return subprocess.run(
        ["git", "-c", "safe.directory=*", "-C", str(root_dir), *args],
        capture_output=True,
        text=True,
        check=True,
        timeout=300,
    ).stdout


def git_updated_dates(root_dir) -> dict[str, date]:
    """Map each path to the date of the last commit that touched it.

    The log lists commits newest first, so the first date seen for a path is its
    latest. Without a repository no note has an updated date.
    """
    if not (Path(root_dir) / ".git").exists():
        return {}
    log = _git(
        root_dir,
        "-c",
        "core.quotePath=false",
        "log",
        "--format=%x00%cs",
        "--name-only",
        "HEAD",
    )
    dates = {}
    current = None
    for line in log.splitlines():
        if line.startswith("\x00"):
            current = date.fromisoformat(line[1:])
        elif line and current and line not in dates:
            dates[line] = current
    return dates


def describe_source(root_dir) -> dict | None:
    """What a build made now would be made from, or None without a repository."""
    if not (Path(root_dir) / ".git").exists():
        return None
    renderer = hashlib.sha256()
    for pattern in RENDERER_SOURCES:
        for path in sorted(APP_DIR.glob(pattern)):
            renderer.update(path.read_bytes())
    return {
        "commit": _git(root_dir, "rev-parse", "HEAD").strip(),
        "renderer": renderer.hexdigest(),
    }


def notes_are_current(root_dir, rendered_dir) -> bool:
    source = describe_source(root_dir)
    return source is not None and source == build_source(rendered_dir)


@contextmanager
def _build_lock(rendered_dir: Path):
    # The lock is on the directory itself and ends with the process that holds it.
    descriptor = os.open(rendered_dir, os.O_RDONLY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def _remove_old_versions(rendered_dir: Path) -> None:
    """Leave only the current version: earlier ones, unfinished ones, stray files.

    This runs before a build, not after it, so requests that were reading the
    replaced version have long finished. Without a published version,
    what is there may be all an earlier release has to serve, so it stays.
    """
    current = rendered_dir / CURRENT
    if not current.is_symlink():
        return
    kept = {current, current.resolve()}
    for entry in rendered_dir.iterdir():
        if entry in kept:
            continue
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry)
        else:
            entry.unlink()


def _reusable_pages(rendered_dir: Path, source: dict | None) -> dict[str, str]:
    """Map the current version's notes to the blob SHA their pages were made from.

    A page depends only on the note's text, its folder and the renderer, so it
    holds while the path, the SHA and the renderer stay the same.
    """
    built_from = build_source(rendered_dir)
    if not source or not built_from or built_from["renderer"] != source["renderer"]:
        return {}
    return {note.path: note.blob_sha for note in load_notes(rendered_dir)}


def _write_version(
    root_dir: str, version: Path, *, from_scratch: bool
) -> tuple[int, int]:
    """Fill the version and return how many notes it has and how many were rendered."""
    source = describe_source(root_dir)
    rendered_dir = version.parent
    reusable = {} if from_scratch else _reusable_pages(rendered_dir, source)
    rendered_count = 0
    updated_dates = git_updated_dates(root_dir)
    notes = []
    for current_dir, note_files in iter_note_folders(root_dir):
        if not note_files:
            continue
        folder = Path(current_dir).relative_to(root_dir).as_posix()
        folder = "" if folder == "." else folder
        if folder.split("/")[0] == RESERVED_FOLDER:
            raise NoteBuildError(
                f"{folder}: a top-level folder cannot be named {RESERVED_FOLDER!r}, "
                "the address of the folder pages"
            )
        for assets_folder in ASSET_FOLDERS:
            images = os.path.join(current_dir, assets_folder)
            if os.path.isdir(images):
                shutil.copytree(images, assets_path(version) / folder / assets_folder)
        for file in note_files:
            source_path = f"{folder}/{file}" if folder else file
            try:
                content, sha = read_note(os.path.join(current_dir, file))
                title, rollout_date, body = parse_note(content, source_path)
                note = Note(
                    path=source_path.removesuffix(".md"),
                    title=title,
                    rollout_date=rollout_date,
                    updated_date=updated_dates.get(source_path),
                    blob_sha=sha,
                )
                target = html_path(version, note.path)
                target.parent.mkdir(parents=True, exist_ok=True)
                page = html_path(rendered_dir / CURRENT, note.path)
                if reusable.get(note.path) == sha and page.is_file():
                    shutil.copyfile(page, target)
                else:
                    target.write_text(render_body(body, folder), encoding="utf-8")
                    rendered_count += 1
            except Exception as error:
                raise NoteBuildError(f"{source_path}: {error}") from error
            notes.append(note)

    if not notes:
        # More likely a source that is missing than a knowledge base with no notes.
        raise NoteBuildError(f"no notes found in {root_dir}")
    write_index(version, notes, source)
    return len(notes), rendered_count


def build_notes(root_dir: str, rendered_dir: str, *, from_scratch: bool = False) -> int:
    """Build every note under root_dir, publish the result and count the notes.

    From scratch, every note is rendered, even where the current page still holds.
    """
    rendered = Path(rendered_dir).resolve()
    rendered.mkdir(parents=True, exist_ok=True)
    with _build_lock(rendered):
        _remove_old_versions(rendered)
        version = rendered / datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%f")
        version.mkdir()
        try:
            count, rendered_count = _write_version(
                root_dir, version, from_scratch=from_scratch
            )
            # On disk before it is published, so a power cut cannot leave the
            # site pointing at empty files.
            os.sync()
            link = rendered / f"{CURRENT}.new"
            # Left behind when an earlier build failed right here.
            link.unlink(missing_ok=True)
            link.symlink_to(version.name)
            os.replace(link, rendered / CURRENT)
        except BaseException:
            shutil.rmtree(version, ignore_errors=True)
            raise
    print(f"Built {count} notes from {root_dir}, {rendered_count} of them rendered")
    return count
