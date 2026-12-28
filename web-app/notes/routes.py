"""The notes' pages, their images, and the two ways to ask for a build."""

from pathlib import Path

from flask import Blueprint, abort, current_app, render_template, send_from_directory

from i18n import require_language
from internal_auth import require_token
from notes.build import build_notes, notes_are_current
from notes.navigation import build_breadcrumbs, build_docs_context, phone_trail_start
from notes.store import CURRENT, assets_path, load_note, load_notes
from notes.toc import build_note_toc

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
    if found is None:
        abort(404)

    shown, content = found
    content, toc_items = build_note_toc(content)
    breadcrumbs = build_breadcrumbs(shown.category, lang=current_lang)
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


@notes.post("/internal/reindex")
def reindex():
    # Only the sync pipeline should hit this endpoint; public callers should
    # not be able to force a build of the knowledge base.
    require_token("REIMPORT_ARTICLES_TOKEN", "X-REIMPORT-ARTICLES-TOKEN")

    source = current_app.config["SOURCE_ARTICLES_DIRECTORY"]
    try:
        if notes_are_current(source, _rendered_dir()):
            return {"status": "unchanged"}
        return {"status": "built", "notes": build_notes(source, _rendered_dir())}
    except Exception as error:
        # The caller logs the answer, so it says which note stopped the build.
        current_app.logger.exception("Building the notes failed")
        return {"error": str(error)}, 500


@notes.cli.command("build-notes")
def build_notes_command():
    """Build every note now, even when nothing changed."""
    build_notes(current_app.config["SOURCE_ARTICLES_DIRECTORY"], _rendered_dir())
