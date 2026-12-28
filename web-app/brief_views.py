"""What the pages show of a brief: the homepage's glance and the brief's own page."""

from datetime import date
from urllib.parse import urlsplit

from daily_briefs import retention_window
from i18n import format_day, translate

OFFICIAL_SOURCE_LABELS = {
    "claude.com": "Claude 官方",
}


def brief_glance(brief: dict | None, today: date, lang: str) -> dict | None:
    """Return the homepage's glance at a brief: the first item of each section.

    The page already shows today's date, so the brief only names its own day when
    that is another one, which also tells that today's has not arrived.
    """
    if brief is None:
        return None
    sections = {name: brief["sections"][name]["items"] for name in ("ai", "non_ai_hot")}
    if not any(sections.values()):
        return None
    day = date.fromisoformat(brief["date"])
    return {
        "date": brief["date"],
        "older_label": None if day == today else format_day(day, lang, weekday=False),
        "items": [(name, items[0]) for name, items in sections.items() if items],
        "total": sum(len(items) for items in sections.values()),
    }


def brief_page(brief: dict, archive: list[dict], lang: str) -> dict:
    """Return what the brief's page shows; ``archive`` lists the retained briefs."""
    day = brief["date"]
    published = {entry["date"] for entry in archive}
    return {
        "brief_date": day,
        "brief_day_label": format_day(date.fromisoformat(day), lang, weekday=False),
        "brief_days": _day_strip(day, published, lang),
        "older_date": max((other for other in published if other < day), default=None),
        "newer_date": min((other for other in published if other > day), default=None),
        "sections": [
            {
                "name": name,
                "note": brief["sections"][name]["note"],
                "items": [
                    _item_view(item, lang) for item in brief["sections"][name]["items"]
                ],
            }
            for name in ("ai", "non_ai_hot")
        ],
    }


def _day_strip(current_date: str, published: set[str], lang: str) -> list[dict]:
    """Return every retained calendar day, oldest first.

    Days without a brief stay in the list so the strip keeps its rhythm and
    shows the gap.
    """
    return [
        {
            "date": day.isoformat(),
            "number": day.day,
            "label": format_day(day, lang),
            "published": day.isoformat() in published,
            "current": day.isoformat() == current_date,
        }
        for day in retention_window()
    ]


def _item_view(item: dict, lang: str) -> dict:
    return item | {
        "source_name": source_display_name(item["source_url"]),
        "roundup": roundup_view(item["summary"]),
        "generation": generation_view(item, lang),
    }


def source_hostname(source_url: str) -> str:
    """Return a compact display hostname for an already validated source URL."""
    try:
        hostname = urlsplit(source_url).hostname or ""
    except ValueError:
        return ""
    return hostname.lower().removeprefix("www.")


def source_display_name(source_url: str) -> str:
    """Return an allowlisted official label or the compact source hostname."""
    hostname = source_hostname(source_url)
    return OFFICIAL_SOURCE_LABELS.get(hostname, hostname)


def roundup_view(summary: str) -> dict | None:
    """Return the structured display form for the generator's roundup format.

    Only the structure decides, never the wording of the introduction: a lead, a
    blank line, then two or three "- name：description" lines.
    """
    lead, separator, raw_items = summary.partition("\n\n")
    if not separator:
        return None

    intro = lead.strip()
    lines = raw_items.splitlines()
    if not intro or len(lines) not in {2, 3}:
        return None

    items = []
    for line in lines:
        if not line.startswith("- "):
            return None
        name, separator, description = line[2:].partition("：")
        name = name.strip()
        description = description.strip()
        if not separator or not name or not description:
            return None
        items.append({"name": name, "description": description})

    return {"intro": lead, "items": items}


def generation_view(item: dict, language: str) -> list[dict]:
    """Keep material acquisition separate from declared use and summary outcome."""
    info = item.get("generation_info")
    if info is None:
        return []

    def label(key):
        return translate(language, f"briefs.generation.{key}")

    materials = []
    for source in ("webpage", "hn_post", "hn_comments"):
        material = info["materials"][source]
        notes = []
        status = material["status"]
        if source == "webpage":
            method = material["method"]
            if method not in {"none", "unknown"}:
                method_label = label(f"method.{method}")
                notes.append(
                    method_label
                    if status == "success"
                    else label("last_attempt").format(method=method_label)
                )
            origin = material["origin"]
            if origin not in {"original", "unknown"}:
                notes.append(label(f"origin.{origin}"))
        reason = material["reason"]
        if reason != "none" and not (status == "unknown" and reason == "unknown"):
            reason_label = label(f"reason.{reason}")
            if source == "webpage" and status == "success":
                reason_label = label("recovery_reason").format(reason=reason_label)
            notes.append(reason_label)
        materials.append(
            {
                "source": label(f"source.{source}"),
                "status": label(f"material_status.{status}"),
                "note": " · ".join(notes),
            }
        )

    sources = info["summary_sources"]
    if sources is None:
        source_value = label("unrecorded")
    elif sources:
        source_value = label("source_separator").join(
            label(f"source.{key}") for key in sources
        )
    else:
        source_value = label("no_sources")
    generation = info["generation"]
    outcome = label(f"status.{generation['status']}")
    if generation["model"]:
        outcome += " · " + generation["model"]
    if generation.get("reasoning_effort") is not None:
        outcome += " · " + label("reasoning_effort").format(
            effort=generation["reasoning_effort"]
        )
    return [
        {"label": label("materials"), "entries": materials},
        {
            "label": label("sources"),
            "value": source_value,
            "qualifier": label("model_reported") if sources else "",
        },
        {
            "label": label("outcome"),
            "value": outcome,
            "note": (
                label(f"reason.{generation['reason']}")
                if generation["reason"] != "none"
                and not (
                    generation["status"] == "unknown"
                    and generation["reason"] == "unknown"
                )
                else ""
            ),
        },
    ]
