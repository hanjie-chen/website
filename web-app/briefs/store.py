"""The published briefs on disk: one file per day and two files about them.

    <directory>/
      YYYY-MM-DD.json       a brief, as checked by schema.py
      current.json          the date of the latest brief
      archive-index.json    date and item counts of every brief, newest first

Only the latest 14 days exist for readers. Publishing deletes older files, and
every read checks the date again.
"""

import fcntl
import json
import logging
import os
import tempfile
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

from briefs.schema import (
    BRIEF_TIMEZONE,
    SECTION_LIMITS,
    BriefValidationError,
    validate_brief_payload,
    validate_count,
    validate_date,
    validate_generated_at,
)

LOGGER = logging.getLogger(__name__)
CURRENT_POINTER_NAME = "current.json"
ARCHIVE_INDEX_NAME = "archive-index.json"
ARCHIVE_INDEX_VERSION = 1
RETENTION_DAYS = 14
ARCHIVE_INDEX_KEYS = {"index_version", "briefs"}
ARCHIVE_ENTRY_KEYS = {
    "date",
    "generated_at",
    "ai_items",
    "non_ai_hot_items",
}


def store_brief(directory, payload) -> tuple[str, dict]:
    normalized = validate_brief_payload(payload)
    target_directory = Path(directory)
    target_directory.mkdir(parents=True, exist_ok=True)
    content = (
        json.dumps(normalized, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")

    with _store_lock(target_directory):
        today = _brief_today()
        if not _within_retention(normalized["date"], today):
            raise BriefValidationError(
                "date must be within the latest 14 calendar days (Asia/Singapore)"
            )
        archive_entries = _load_archive_entries(target_directory)
        target = target_directory / f"{normalized['date']}.json"
        try:
            existing = target.read_bytes()
        except FileNotFoundError:
            status = "created"
        else:
            status = "unchanged" if existing == content else "updated"

        if status != "unchanged":
            _atomic_write(target, content)

        archive_entries = _update_archive_entries(archive_entries, normalized)
        _prune_locked(target_directory, archive_entries, today)
    return status, normalized


def load_current_brief(directory) -> dict | None:
    root = Path(directory)
    current_date = _load_current_date(root)
    if current_date is None or not _within_retention(current_date, _brief_today()):
        return None
    return _load_valid_file(root / f"{current_date}.json")


def load_brief(directory, date_label: str) -> dict | None:
    try:
        canonical_date = validate_date(date_label)
    except BriefValidationError:
        return None
    if not _within_retention(canonical_date, _brief_today()):
        return None
    return _load_valid_file(Path(directory) / f"{canonical_date}.json")


def load_brief_archive(directory) -> list[dict]:
    root = Path(directory)
    try:
        today = _brief_today()
        return [
            entry
            for entry in _load_archive_entries(root)
            if _within_retention(entry["date"], today)
        ]
    except BriefValidationError as exc:
        LOGGER.error(
            "component=daily_brief_store status=invalid_archive_index file=%s error=%s",
            root / ARCHIVE_INDEX_NAME,
            exc,
        )
        return []


def retention_window() -> list[date]:
    """Return the calendar dates currently retained, oldest first."""
    today = _brief_today()
    return [
        today - timedelta(days=offset) for offset in reversed(range(RETENTION_DAYS))
    ]


def _brief_today() -> date:
    return datetime.now(BRIEF_TIMEZONE).date()


def _within_retention(date_label: str, today: date) -> bool:
    return (
        today - timedelta(days=RETENTION_DAYS - 1)
        <= date.fromisoformat(date_label)
        <= today
    )


def _prune_locked(directory: Path, entries: list[dict], today: date) -> None:
    """Remove expired dated files and refresh metadata under the publishing lock.

    The brief just published is among the entries, so one is always retained.
    """
    retained = [entry for entry in entries if _within_retention(entry["date"], today)]
    # Publish metadata before deleting payloads. Readers also enforce retention,
    # so a delayed or interrupted cleanup cannot expose expired briefs.
    _write_archive_index(directory, retained)
    pointer_path = directory / CURRENT_POINTER_NAME
    pointer = (json.dumps({"date": retained[0]["date"]}, sort_keys=True) + "\n").encode(
        "utf-8"
    )
    if _load_current_date(directory) != retained[0]["date"]:
        _atomic_write(pointer_path, pointer)

    # Scan dated filenames here to remove out-of-window orphan files as well.
    # Legacy future-dated payloads also fall outside the retention window. Public
    # reads continue to use the index/pointer without a directory scan.
    for path in directory.glob("*.json"):
        try:
            date_label = validate_date(path.stem)
        except BriefValidationError:
            continue
        if not _within_retention(date_label, today) and path.is_file():
            path.unlink(missing_ok=True)


def _load_current_date(directory: Path) -> str | None:
    pointer_path = directory / CURRENT_POINTER_NAME
    try:
        pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
        if not isinstance(pointer, dict) or set(pointer) != {"date"}:
            raise BriefValidationError("current pointer must contain only date")
        return validate_date(pointer["date"])
    except (OSError, json.JSONDecodeError, BriefValidationError) as exc:
        if not isinstance(exc, FileNotFoundError):
            LOGGER.error(
                "component=daily_brief_store status=invalid_current file=%s error=%s",
                pointer_path,
                exc,
            )
        return None


def _load_archive_entries(directory: Path) -> list[dict]:
    index_path = directory / ARCHIVE_INDEX_NAME
    try:
        payload = json.loads(index_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, json.JSONDecodeError) as exc:
        raise BriefValidationError("archive index must contain valid JSON") from exc

    if not isinstance(payload, dict) or set(payload) != ARCHIVE_INDEX_KEYS:
        raise BriefValidationError("archive index must contain the exact fields")
    if payload["index_version"] != ARCHIVE_INDEX_VERSION:
        raise BriefValidationError("unsupported archive index version")
    raw_entries = payload["briefs"]
    if not isinstance(raw_entries, list):
        raise BriefValidationError("archive index briefs must be a list")

    entries = [_validate_archive_entry(entry) for entry in raw_entries]
    dates = [entry["date"] for entry in entries]
    if len(dates) != len(set(dates)):
        raise BriefValidationError("archive index dates must be unique")
    if dates != sorted(dates, reverse=True):
        raise BriefValidationError("archive index must be sorted newest first")
    return entries


def _validate_archive_entry(entry) -> dict:
    if not isinstance(entry, dict) or set(entry) != ARCHIVE_ENTRY_KEYS:
        raise BriefValidationError("archive entry must contain the exact fields")

    ai_items = validate_count(entry["ai_items"], "archive ai_items")
    non_ai_hot_items = validate_count(
        entry["non_ai_hot_items"], "archive non_ai_hot_items"
    )
    if ai_items > SECTION_LIMITS["ai"]:
        raise BriefValidationError("archive ai_items exceeds the section limit")
    if non_ai_hot_items > SECTION_LIMITS["non_ai_hot"]:
        raise BriefValidationError("archive non_ai_hot_items exceeds the section limit")

    return {
        "date": validate_date(entry["date"]),
        "generated_at": validate_generated_at(entry["generated_at"]),
        "ai_items": ai_items,
        "non_ai_hot_items": non_ai_hot_items,
    }


def _update_archive_entries(entries: list[dict], brief: dict) -> list[dict]:
    entry = {
        "date": brief["date"],
        "generated_at": brief["generated_at"],
        "ai_items": len(brief["sections"]["ai"]["items"]),
        "non_ai_hot_items": len(brief["sections"]["non_ai_hot"]["items"]),
    }
    by_date = {existing["date"]: existing for existing in entries}
    by_date[entry["date"]] = entry
    return [by_date[date_label] for date_label in sorted(by_date, reverse=True)]


def _write_archive_index(directory: Path, entries: list[dict]) -> None:
    content = (
        json.dumps(
            {"index_version": ARCHIVE_INDEX_VERSION, "briefs": entries},
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")
    target = directory / ARCHIVE_INDEX_NAME
    try:
        if target.read_bytes() == content:
            return
    except FileNotFoundError:
        pass
    _atomic_write(target, content)


@contextmanager
def _store_lock(directory: Path):
    lock_path = directory / ".store.lock"
    with lock_path.open("a", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _atomic_write(target: Path, content: bytes) -> None:
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=target.parent,
            prefix=f".{target.name}.",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = Path(temporary.name)
        os.replace(temporary_path, target)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def _load_valid_file(path: Path) -> dict | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        normalized = validate_brief_payload(payload)
    except (OSError, json.JSONDecodeError, BriefValidationError) as exc:
        LOGGER.error(
            "component=daily_brief_store status=invalid file=%s error=%s", path, exc
        )
        return None
    if normalized["date"] != path.stem:
        LOGGER.error(
            "component=daily_brief_store status=date_mismatch file=%s payload_date=%s",
            path,
            normalized["date"],
        )
        return None
    return normalized
