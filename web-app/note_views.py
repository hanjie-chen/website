from __future__ import annotations

import os
import re
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup

from custom_md_extensions.note_link_extension import NOTE_LINK_PREFIX

# The title is the note's single `#` heading and leaves the body, so the body's
# outline starts below it.
BODY_HEADINGS = ("h2", "h3", "h4", "h5", "h6")


def _slugify_heading(text: str) -> str:
    slug = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE).strip().lower()
    slug = re.sub(r"[-\s]+", "-", slug, flags=re.UNICODE)
    return slug or "section"


def build_note_toc(note_content: str):
    """Add stable heading ids and return the outline shown beside the note.

    The outline lists the two highest heading levels the note uses, whichever
    they are: notes may start at `###`. Deeper headings only get ids.
    """
    soup = BeautifulSoup(note_content, "html.parser")
    headings = []
    slug_counts = {}

    for heading in soup.find_all(BODY_HEADINGS):
        text = heading.get_text(" ", strip=True)
        if not text:
            continue

        slug = _slugify_heading(text)
        slug_counts[slug] = slug_counts.get(slug, 0) + 1
        count = slug_counts[slug]
        heading["id"] = slug if count == 1 else f"{slug}-{count}"
        headings.append((heading.name, heading["id"], text))

    listed = sorted({name for name, _, _ in headings})[:2]
    toc_items = []
    current_top = None
    for name, heading_id, text in headings:
        if name not in listed:
            continue
        level = listed.index(name) + 1
        toc_item = {"id": heading_id, "text": text, "level": level, "children": []}
        if level == 1:
            current_top = toc_item
        if level == 1 or current_top is None:
            toc_items.append(toc_item)
        else:
            current_top["children"].append(toc_item)

    return str(soup), toc_items


def resolve_note_links(note_content: str, note_url_for_path) -> str:
    """Point links to other notes at their pages.

    note_url_for_path(path) returns the page URL of the note at that knowledge
    base path, or None. Links to notes that are gone keep their path and 404.
    """
    soup = BeautifulSoup(note_content, "html.parser")
    for link in soup.find_all("a", href=True):
        if not link["href"].startswith(NOTE_LINK_PREFIX):
            continue
        parts = urlsplit(link["href"])
        url = note_url_for_path(unquote(parts.path[len(NOTE_LINK_PREFIX) :]))
        if url:
            link["href"] = url + (f"#{parts.fragment}" if parts.fragment else "")
    return str(soup)


def rendered_folder_name(category: str) -> str:
    """The rendered tree is flat: one folder per category, for its HTML and images."""
    return category.replace(os.sep, "-")


def note_html_path(rendered_dir: str, note) -> str:
    folder = rendered_folder_name(note.category)
    return os.path.join(rendered_dir, folder, f"{note.id}.html")
