"""What a brief may contain: the strict checks each payload has to pass.

Nothing here touches files. The generator's payloads are checked before they are
stored, and stored ones again when they are read.
"""

import re
from datetime import date, datetime
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

SCHEMA_VERSION = 2
# A brief's day starts at midnight here.
BRIEF_TIMEZONE = ZoneInfo("Asia/Singapore")
SECTION_LIMITS = {"ai": 5, "non_ai_hot": 2}
ROOT_KEYS = {"schema_version", "date", "generated_at", "timezone", "sections"}
SECTION_KEYS = {"note", "items"}
ITEM_KEYS = {
    "hn_item_id",
    "title",
    "summary",
    "content_status",
    "why",
    "source_url",
    "discussion_url",
    "points",
    "comments",
}
OPTIONAL_ITEM_KEYS = {"generation_info"}
RETRIEVAL_METHODS = {
    "direct",
    "jina",
    "wayback",
    "github_readme",
    "github_raw",
    "youtube_caption",
    "story_text",
    "none",
    "unknown",
}
MATERIAL_STATUSES = {
    "success",
    "empty",
    "failed",
    "not_attempted",
    "not_needed",
    "unknown",
}
MATERIAL_ORIGINS = {
    "original",
    "archived_copy",
    "same_article",
    "syndicated_copy",
    "alternate_reporting",
    "unknown",
}
CONTENT_STATUSES = {"ok", "fetch_failed", "summary_failed", "title_only"}
GENERATION_STATUSES = {"success", "insufficient", "failed", "not_attempted", "unknown"}
REASONING_EFFORTS = {"none", "minimal", "low", "medium", "high", "xhigh"}
SUMMARY_SOURCES = {"web_metadata", "web_body", "hn_post", "hn_comments"}
GENERATION_REASONS = {
    "none",
    "challenge_page",
    "cloudflare_challenge",
    "datadome_challenge",
    "vercel_challenge",
    "empty_content",
    "network_timeout",
    "tls_issuer_unavailable",
    "source_material_insufficient",
    "unknown",
    "archive_unavailable",
    "response_too_large",
    "network_error",
    "http_error",
    "extraction_failed",
    "rate_limited",
    "authentication_failed",
    "provider_unavailable",
    "invalid_response",
    "no_materials",
}
MODEL_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+\-]{0,127}")


class BriefValidationError(ValueError):
    pass


def validate_brief_payload(payload) -> dict:
    if not isinstance(payload, dict) or set(payload) != ROOT_KEYS:
        raise BriefValidationError("payload must contain the exact schema v2 fields")
    if payload["schema_version"] != SCHEMA_VERSION:
        raise BriefValidationError("unsupported schema_version")

    date_label = validate_date(payload["date"])
    generated_at = validate_generated_at(payload["generated_at"])
    if payload["timezone"] != BRIEF_TIMEZONE.key:
        raise BriefValidationError(f"timezone must be {BRIEF_TIMEZONE.key}")

    raw_sections = payload["sections"]
    if not isinstance(raw_sections, dict) or set(raw_sections) != set(SECTION_LIMITS):
        raise BriefValidationError("sections must contain ai and non_ai_hot")

    sections = {}
    total_items = 0
    for section_name, item_limit in SECTION_LIMITS.items():
        section = raw_sections[section_name]
        if not isinstance(section, dict) or set(section) != SECTION_KEYS:
            raise BriefValidationError(f"invalid {section_name} section")
        note = _validate_text(
            section["note"], f"{section_name}.note", 500, allow_empty=True
        )
        items = section["items"]
        if not isinstance(items, list) or len(items) > item_limit:
            raise BriefValidationError(f"{section_name} contains too many items")
        normalized_items = [_validate_item(item) for item in items]
        total_items += len(normalized_items)
        sections[section_name] = {"note": note, "items": normalized_items}

    if total_items == 0:
        raise BriefValidationError("brief must contain at least one item")

    return {
        "schema_version": SCHEMA_VERSION,
        "date": date_label,
        "generated_at": generated_at,
        "timezone": BRIEF_TIMEZONE.key,
        "sections": sections,
    }


def _validate_item(item) -> dict:
    if not isinstance(item, dict) or not ITEM_KEYS <= set(item) <= (
        ITEM_KEYS | OPTIONAL_ITEM_KEYS
    ):
        raise BriefValidationError("item must contain the exact schema v2 fields")

    content_status = item["content_status"]
    if not isinstance(content_status, str) or content_status not in CONTENT_STATUSES:
        raise BriefValidationError("unsupported content_status")

    hn_item_id = _validate_text(item["hn_item_id"], "hn_item_id", 32)
    if not hn_item_id.isdigit():
        raise BriefValidationError("hn_item_id must contain only digits")
    source_url = _validate_http_url(item["source_url"], "source_url")
    discussion_url = _validate_http_url(item["discussion_url"], "discussion_url")
    discussion = urlsplit(discussion_url)
    discussion_ids = parse_qs(discussion.query).get("id", [])
    if (
        discussion.hostname != "news.ycombinator.com"
        or discussion.path != "/item"
        or discussion_ids != [hn_item_id]
    ):
        raise BriefValidationError("discussion_url must match hn_item_id")

    normalized = {
        "hn_item_id": hn_item_id,
        "title": _validate_text(item["title"], "title", 300),
        "summary": _validate_text(item["summary"], "summary", 4000),
        "content_status": content_status,
        "why": _validate_text(item["why"], "why", 1000),
        "source_url": source_url,
        "discussion_url": discussion_url,
        "points": validate_count(item["points"], "points"),
        "comments": validate_count(item["comments"], "comments"),
    }
    if "generation_info" in item:
        normalized["generation_info"] = _validate_generation_info(
            item["generation_info"]
        )
    return normalized


def _validate_generation_info(info) -> dict:
    info = _validate_exact_object(
        info, "generation_info", {"materials", "summary_sources", "generation"}
    )
    materials = _validate_exact_object(
        info["materials"],
        "generation_info.materials",
        {"webpage", "hn_post", "hn_comments"},
    )
    normalized_materials = {}
    for source in ("webpage", "hn_post", "hn_comments"):
        field = f"generation_info.materials.{source}"
        enums = {"status": MATERIAL_STATUSES, "reason": GENERATION_REASONS}
        if source == "webpage":
            enums.update(method=RETRIEVAL_METHODS, origin=MATERIAL_ORIGINS)
        material = _validate_exact_object(materials[source], field, set(enums))
        normalized_materials[source] = {
            key: _validate_enum(material[key], f"{field}.{key}", values)
            for key, values in enums.items()
        }

    sources = info["summary_sources"]
    if sources is not None:
        if not isinstance(sources, list) or len(sources) > len(SUMMARY_SOURCES):
            raise BriefValidationError(
                "generation_info.summary_sources must be null or a list of up to four sources"
            )
        sources = [
            _validate_enum(source, "generation_info.summary_sources", SUMMARY_SOURCES)
            for source in sources
        ]
        if len(sources) != len(set(sources)):
            raise BriefValidationError("generation_info.summary_sources must be unique")

    generation = info["generation"]
    required = {"status", "model", "reason"}
    if (
        not isinstance(generation, dict)
        or not required <= set(generation)
        or set(generation) - required - {"reasoning_effort"}
    ):
        raise BriefValidationError("generation_info.generation has invalid fields")
    optional = {}
    if "reasoning_effort" in generation:
        effort = generation["reasoning_effort"]
        optional["reasoning_effort"] = (
            _validate_enum(
                effort, "generation_info.generation.reasoning_effort", REASONING_EFFORTS
            )
            if effort is not None
            else None
        )
    model = generation["model"]
    if model is not None and (
        not isinstance(model, str) or MODEL_IDENTIFIER.fullmatch(model) is None
    ):
        raise BriefValidationError(
            "generation_info.generation.model must be null or an ASCII model identifier of up to 128 characters"
        )
    return {
        "materials": normalized_materials,
        "summary_sources": sources,
        "generation": {
            "status": _validate_enum(
                generation["status"],
                "generation_info.generation.status",
                GENERATION_STATUSES,
            ),
            "model": model,
            **optional,
            "reason": _validate_enum(
                generation["reason"],
                "generation_info.generation.reason",
                GENERATION_REASONS,
            ),
        },
    }


def _validate_exact_object(value, field, keys) -> dict:
    if not isinstance(value, dict) or set(value) != keys:
        raise BriefValidationError(f"{field} must contain the exact fields")
    return value


def _validate_enum(value, field, allowed) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise BriefValidationError(f"unsupported {field}")
    return value


def validate_date(value) -> str:
    if not isinstance(value, str):
        raise BriefValidationError("date must be a string")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise BriefValidationError("date must use YYYY-MM-DD") from exc
    if parsed.isoformat() != value:
        raise BriefValidationError("date must use canonical YYYY-MM-DD")
    return value


def validate_generated_at(value) -> str:
    if not isinstance(value, str) or len(value) > 64:
        raise BriefValidationError("generated_at must be an RFC3339 string")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise BriefValidationError("generated_at must be an RFC3339 string") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise BriefValidationError("generated_at must include a timezone offset")
    return value


def _validate_text(value, field, max_length, allow_empty=False) -> str:
    if not isinstance(value, str):
        raise BriefValidationError(f"{field} must be a string")
    cleaned = value.strip()
    if not allow_empty and not cleaned:
        raise BriefValidationError(f"{field} must not be empty")
    if len(cleaned) > max_length:
        raise BriefValidationError(f"{field} is too long")
    return cleaned


def _validate_http_url(value, field) -> str:
    url = _validate_text(value, field, 2048)
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise BriefValidationError(f"{field} must be an HTTP(S) URL")
    if parsed.username is not None or parsed.password is not None:
        raise BriefValidationError(f"{field} must not contain credentials")
    return url


def validate_count(value, field) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise BriefValidationError(f"{field} must be an integer")
    if value < 0 or value > 10_000_000:
        raise BriefValidationError(f"{field} is out of range")
    return value
