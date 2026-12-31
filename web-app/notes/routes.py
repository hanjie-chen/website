"""The notes' pages, their images, and the two ways to ask for a build."""

from pathlib import Path

import click
from flask import (
    Blueprint,
    abort,
    current_app,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)

from i18n import require_language
from internal_auth import require_token
from notes.build import build_notes, new_note, notes_are_current
from notes.navigation import build_breadcrumbs, build_docs_context, phone_trail_start
from notes.store import CURRENT, Note, assets_path, load_note, load_notes
from notes.toc import build_note_toc
from owner_auth import owner_signed_in

# No command group of its own, so the command is `flask build-notes`.
notes = Blueprint("notes", __name__, cli_group=None)


def _rendered_dir() -> str:
    return current_app.config["RENDERED_ARTICLES_DIRECTORY"]


@notes.get("/<lang>/notes")
def index(lang):
    context = build_docs_context(
        load_notes(_rendered_dir()), current_category="", lang=require_language(lang)
    )
    return render_template("note_index.html", **context)


@notes.get("/<lang>/notes/category/<path:category_path>")
def category(lang, category_path):
    context = build_docs_context(
        load_notes(_rendered_dir()),
        current_category=category_path,
        lang=require_language(lang),
    )
    if context["current_folder"] is None:
        abort(404)
    return render_template("note_index.html", **context)


@notes.get("/<lang>/notes/<path:note_path>")
def note(lang, note_path):
    current_lang = require_language(lang)
    found = load_note(_rendered_dir(), note_path)
    # With "?new" the owner writes a note here; the address holds until it is published.
    writing = "new" in request.args
    if found is None:
        note = new_note(note_path) if writing and owner_signed_in() else None
        if note is None:
            abort(404)
        page = render_note(note, "", current_lang)
        return page, {"Cache-Control": "private, no-store"}
    if writing:
        return redirect(url_for("notes.note", lang=lang, note_path=note_path))

    return render_note(*found, current_lang)


def render_note(shown: Note, content: str, lang: str) -> str:
    """Return the page of a note with this HTML, published or only previewed."""
    content, toc_items = build_note_toc(content)
    breadcrumbs = build_breadcrumbs(shown.category, lang=lang)
    return render_template(
        "note_details.html",
        note=shown,
        note_content=content,
        toc_items=toc_items,
        breadcrumbs=breadcrumbs,
        trail_start=phone_trail_start(breadcrumbs),
    )


# Nginx answers these itself; this serves them when Flask runs alone.
@notes.get("/rendered-articles/<path:filename>")
def image(filename):
    return send_from_directory(assets_path(Path(_rendered_dir()) / CURRENT), filename)


def _build_if_changed() -> int | None:
    """Build the notes and count them, or return None when they are current."""
    source = current_app.config["SOURCE_ARTICLES_DIRECTORY"]
    if notes_are_current(source, _rendered_dir()):
        return None
    return build_notes(source, _rendered_dir())


@notes.post("/internal/reindex")
def reindex():
    # Only the sync pipeline should hit this endpoint; public callers should
    # not be able to force a build of the knowledge base.
    require_token("REIMPORT_ARTICLES_TOKEN", "X-REIMPORT-ARTICLES-TOKEN")

    try:
        count = _build_if_changed()
    except Exception as error:
        # The caller logs the answer, so it says which note stopped the build.
        current_app.logger.exception("Building the notes failed")
        return {"error": str(error)}, 500
    if count is None:
        return {"status": "unchanged"}
    return {"status": "built", "notes": count}


@notes.cli.command("build-notes")
@click.option("--if-changed", is_flag=True, help="Skip when the notes are current.")
def build_notes_command(if_changed):
    """Render every note again and publish the result."""
    if if_changed:
        if _build_if_changed() is None:
            click.echo("The notes are current.")
        return
    source = current_app.config["SOURCE_ARTICLES_DIRECTORY"]
    build_notes(source, _rendered_dir(), from_scratch=True)
