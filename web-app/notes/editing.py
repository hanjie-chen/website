"""What the note editor asks for: a note's source, a preview, a save, and whether the
site has caught up. All of it is for the signed-in owner only.

The browser side is static/note-editor.js.
"""

from dataclasses import replace

from flask import Blueprint, abort, current_app, request

from i18n import require_language
from notes.build import parse_note, render_body
from notes.github import GitHubError, read_file, replace_file
from notes.routes import render_note
from notes.store import Note, find_note
from owner_auth import owner_signed_in

editing = Blueprint("editing", __name__, url_prefix="/api/notes")

# Never 502 or 504: Cloudflare would put its own page in place of the reason.
STATUS = {"missing": 404, "conflict": 409}


@editing.before_request
def owner_only():
    # Nginx passes the two POST endpoints on unchecked, so nothing is read before this.
    if (
        request.method == "POST"
        and request.headers.get("Origin") != current_app.config["AUTH_ORIGIN"]
    ):
        return {"error": "denied"}, 403
    if not owner_signed_in():
        return {"error": "session"}, 401


@editing.after_request
def answer_as_is(response):
    # Without no-transform Cloudflare hides every address, such as git@github.com, in a
    # preview's HTML; its script shows them again only when a whole page loads.
    response.headers["Cache-Control"] = "private, no-store, no-transform"
    return response


@editing.errorhandler(GitHubError)
def explain(error):
    return {"error": error.reason}, STATUS.get(error.reason, 503)


def _published(note_path) -> Note:
    """Return a note the site lists, so no request reaches any other file."""
    note = isinstance(note_path, str) and find_note(
        current_app.config["RENDERED_ARTICLES_DIRECTORY"], note_path
    )
    return note or abort(404)


def _submitted() -> tuple[Note, str, dict]:
    """Return the note a request is about, its new text, and the whole request."""
    sent = request.get_json(silent=True)
    if not isinstance(sent, dict) or not isinstance(sent.get("text"), str):
        abort(400)
    try:
        sent["text"].encode("utf-8")
    except UnicodeEncodeError:
        abort(400)
    return _published(sent.get("path")), sent["text"], sent


def _render(note: Note, text: str) -> tuple[Note, str]:
    """Return the note as the next build would show it, or refuse what would stop one."""
    try:
        title, rollout_date, body = parse_note(text, f"{note.path}.md")
        html = render_body(body, note.category)
    except Exception:
        current_app.logger.exception("Rendering an edit of %s failed", note.path)
        abort(422)
    return replace(note, title=title, rollout_date=rollout_date), html


@editing.errorhandler(404)
def no_such_note(_error):
    return {"error": "missing"}, 404


@editing.errorhandler(422)
def not_renderable(_error):
    return {"error": "render"}, 422


@editing.get("/source/<path:note_path>")
def source(note_path):
    # From GitHub, not from the mirror, which is behind right after a save.
    text, sha = read_file(f"{_published(note_path).path}.md")
    return {"text": text, "sha": sha}


@editing.get("/shown/<path:note_path>")
def shown(note_path):
    """Tell which version of a note the site shows, to know when a save has arrived."""
    return {"sha": _published(note_path).blob_sha}


@editing.post("/<lang>/preview")
def preview(lang):
    note, text, _sent = _submitted()
    return render_note(*_render(note, text), require_language(lang))


@editing.post("/save")
def save():
    note, text, sent = _submitted()
    if not isinstance(sent.get("sha"), str):
        abort(400)
    # One note that cannot be rendered keeps every later change off the site.
    _render(note, text)
    return {"sha": replace_file(f"{note.path}.md", text, sent["sha"])}
