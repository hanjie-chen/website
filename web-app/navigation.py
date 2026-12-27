from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from i18n import SUPPORTED_LANGUAGES, public_path


@dataclass
class CategoryNode:
    path: str
    segment: str
    children: list[CategoryNode] = field(default_factory=list)
    notes: list = field(default_factory=list)
    note_count: int = 0


def split_category_path(category_path: str) -> list[str]:
    if not category_path:
        return []
    return [segment for segment in category_path.split("/") if segment]


def _require_canonical_language(lang: str) -> str:
    if lang not in SUPPORTED_LANGUAGES:
        raise ValueError(
            f"Expected canonical language in {SUPPORTED_LANGUAGES}, got {lang!r}"
        )

    return lang


def build_breadcrumbs(category_path: str, lang: str | None = None):
    """Link each level of category_path.

    Callers pass the path above the current page: its own title follows the trail.
    The knowledge base root is left to the top bar's Notes link.
    """
    lang = _require_canonical_language(lang)
    breadcrumbs = []
    walked_parts = []
    for part in split_category_path(category_path):
        walked_parts.append(part)
        breadcrumbs.append(
            {
                "label": part,
                "url": public_path(lang, f"notes/category/{'/'.join(walked_parts)}"),
            }
        )

    return breadcrumbs


# Characters the line above a note's title holds on a 360px phone.
PHONE_TRAIL_WIDTH = 38


def phone_trail_start(breadcrumbs: list[dict]) -> int:
    """Return the first level that fits on a phone beside the note's date.

    Leading levels go first, as the nearest folders say the most about a note;
    the last one always stays.
    """
    separator = len(" / ")
    date_width = len("2026-01-01")
    for start in range(len(breadcrumbs)):
        fold_width = len("…") + separator if start else 0
        labels_width = sum(
            len(crumb["label"]) + separator for crumb in breadcrumbs[start:]
        )
        if fold_width + labels_width + date_width <= PHONE_TRAIL_WIDTH:
            return start
    return max(len(breadcrumbs) - 1, 0)


def _note_sort_key(note):
    # Most recently touched first; notes without history sink to the end.
    touched = note.updated_date or note.rollout_date or date.min
    return (-(touched.toordinal()), note.title.casefold())


def _category_sort_key(node: CategoryNode):
    return (node.segment.casefold(), node.path)


def build_category_tree(notes: Iterable):
    root = {
        "path": "",
        "segment": "",
        "children": {},
        "notes": [],
    }

    for note in notes:
        current = root
        parts = split_category_path(note.category)
        walked_parts = []

        for part in parts:
            walked_parts.append(part)
            current = current["children"].setdefault(
                part,
                {
                    "path": "/".join(walked_parts),
                    "segment": part,
                    "children": {},
                    "notes": [],
                },
            )

        current["notes"].append(note)

    lookup: dict[str, CategoryNode] = {}

    def finalize(raw_node):
        node = CategoryNode(
            path=raw_node["path"],
            segment=raw_node["segment"],
            notes=sorted(raw_node["notes"], key=_note_sort_key),
        )

        children = [finalize(child) for child in raw_node["children"].values()]
        node.children = sorted(children, key=_category_sort_key)
        node.note_count = len(node.notes) + sum(
            child.note_count for child in node.children
        )
        lookup[node.path] = node
        return node

    return finalize(root), lookup


def build_docs_context(
    notes: Iterable, current_category: str = "", lang: str | None = None
):
    lang = _require_canonical_language(lang)
    notes = list(notes)
    nav_root, lookup = build_category_tree(notes)

    def folder_view(node: CategoryNode):
        ancestors = split_category_path(node.path)[:-1]
        return {
            "node": node,
            "breadcrumbs": build_breadcrumbs("/".join(ancestors), lang=lang),
        }

    current_node = lookup.get(current_category)
    return {
        "current_lang": lang,
        "current_category": current_category,
        "top_folders": nav_root.children,
        # The page shows one view and carries the rest, so opening a folder
        # needs no new page.
        "current_folder": folder_view(current_node)
        if current_category and current_node
        else None,
        "folders": [folder_view(node) for path, node in lookup.items() if path],
        "recent_notes": sorted(notes, key=_note_sort_key)[:12],
    }
