import hmac
import os
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from flask import (
    Flask,
    abort,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)

from brief_views import brief_glance, brief_page
from build_notes import build_notes, notes_are_current
from config import (
    DAILY_BRIEF_PUBLISH_TOKEN,
    IS_DEV,
    REIMPORT_ARTICLES_TOKEN,
    Articles_Directory,
    Daily_Briefs_Directory,
    Rendered_Articles,
)
from daily_briefs import (
    BRIEF_TIMEZONE,
    BriefValidationError,
    load_brief,
    load_brief_archive,
    load_current_brief,
    store_brief,
)
from i18n import (
    DEFAULT_LANGUAGE,
    LANG_COOKIE_NAME,
    alternate_language,
    format_day,
    get_language_from_path,
    html_lang_code,
    resolve_preferred_language,
    switch_language_path,
    translate,
)
from navigation import build_breadcrumbs, build_docs_context, phone_trail_start
from note_store import CURRENT, assets_path, load_note, load_notes
from note_views import build_note_toc
from owner_auth import init_auth, owner_signed_in
from server_status import read_server_status

# Flask route layer for the public site and the internal endpoints.
app = Flask(__name__)
app.json.ensure_ascii = False
init_auth(app, IS_DEV)

app.config["MAX_CONTENT_LENGTH"] = 128 * 1024
app.config["RENDERED_ARTICLES_FOLDER"] = Rendered_Articles


# Nginx answers these itself; this serves them when Flask runs alone.
@app.route("/rendered-articles/<path:filename>")
def rendered_articles(filename):
    build = Path(app.config["RENDERED_ARTICLES_FOLDER"]) / CURRENT
    return send_from_directory(assets_path(build), filename)


def _asset_url(filename: str) -> str:
    static_folder = app.static_folder or ""
    asset_path = os.path.join(static_folder, filename)

    try:
        # Use the file mtime as a stable asset version.
        # The value only changes when the file on disk changes, so templates keep
        # emitting the same URL until a CSS/JS/image update actually happens.
        version = int(os.path.getmtime(asset_path))
    except OSError:
        return url_for("static", filename=filename)

    return url_for("static", filename=filename, v=version)


def _token_matches(request_token: str, expected_token: str) -> bool:
    # Compare bytes in constant time: compare_digest rejects non-ASCII str, which
    # would turn a malformed header into a 500 instead of a 403.
    return hmac.compare_digest(request_token.encode(), expected_token.encode())


def _console_now() -> datetime:
    # Share the brief's day boundary so "today" means the same date on both.
    return datetime.now(BRIEF_TIMEZONE)


def _console_greeting(now: datetime, lang: str) -> dict:
    """Return the homepage's opening line: a time-of-day greeting and the date."""
    if 5 <= now.hour < 12:
        period = "morning"
    elif 12 <= now.hour < 18:
        period = "afternoon"
    else:
        period = "evening"
    return {
        "text": translate(lang, f"home.greeting.{period}"),
        "date": now.date().isoformat(),
        "date_label": format_day(now.date(), lang),
    }


@app.context_processor
def inject_template_helpers():
    # Keep template logic shallow: routes decide the language namespace, and
    # templates consume shared helpers for translated UI copy and asset URLs.
    # An unsupported prefix such as /xx/notes still matches a route before it
    # 404s, so the route's lang is checked like the path's.
    current_lang = None
    if request.view_args:
        current_lang = get_language_from_path(request.view_args.get("lang"))

    current_lang = current_lang or get_language_from_path(request.path)
    if current_lang is None:
        current_lang = DEFAULT_LANGUAGE
    target_lang = alternate_language(current_lang)
    switch_path = switch_language_path(request.path, target_lang)

    return {
        "asset_url": _asset_url,
        "current_lang": current_lang,
        "alternate_lang": target_lang,
        "html_lang": html_lang_code(current_lang),
        "switch_lang_url": quote(switch_path),
        "t": lambda key, fallback=None: translate(current_lang, key, fallback=fallback),
    }


@app.after_request
def remember_language(response):
    # "/" leads to the language opened last, so the switch is a plain link to the
    # same page. An address in a query string, such as .../docker-learn, would
    # trip the WAF's command checks. Only a page the reader opens counts, not one a
    # script fetches, as home-refresh.js does in a tab left open in another language.
    lang = get_language_from_path(request.path)
    if (
        lang
        and response.status_code == 200
        and request.headers.get("Sec-Fetch-Mode", "navigate") == "navigate"
        and request.cookies.get(LANG_COOKIE_NAME) != lang
    ):
        response.set_cookie(
            LANG_COOKIE_NAME, lang, max_age=60 * 60 * 24 * 365, samesite="Lax"
        )
    return response


def _require_supported_language(lang: str) -> str:
    canonical_language = get_language_from_path(lang)
    if canonical_language is None:
        abort(404)
    return canonical_language


@app.route("/")
def root_index():
    preferred_language = resolve_preferred_language(
        request.cookies.get(LANG_COOKIE_NAME),
        request.headers.get("Accept-Language"),
    )
    return redirect(url_for("index", lang=preferred_language), code=302)


@app.route("/<lang>")
def index_without_trailing_slash(lang):
    canonical_language = _require_supported_language(lang)
    return redirect(url_for("index", lang=canonical_language), code=302)


@app.route("/<lang>/")
def index(lang):
    current_lang = _require_supported_language(lang)
    now = _console_now()
    brief = load_current_brief(Daily_Briefs_Directory)
    owner = owner_signed_in()
    page = render_template(
        "index.html",
        current_lang=current_lang,
        greeting=_console_greeting(now, current_lang),
        brief=brief_glance(brief, now.date(), current_lang),
        owner=owner,
    )
    return page, {"Cache-Control": "private, no-store"} if owner else {}


@app.get("/api/server")
def api_server():
    headers = {"Cache-Control": "private, no-store"}
    if not owner_signed_in():
        return {"error": "denied"}, 401, headers
    return read_server_status(), headers


@app.route("/<lang>/notes")
def note_index(lang):
    current_lang = _require_supported_language(lang)
    notes = load_notes(app.config["RENDERED_ARTICLES_FOLDER"])
    docs_context = build_docs_context(notes, current_category="", lang=current_lang)
    return render_template("note_index.html", **docs_context)


@app.route("/<lang>/notes/category/<path:category_path>")
def note_category(lang, category_path):
    current_lang = _require_supported_language(lang)
    notes = load_notes(app.config["RENDERED_ARTICLES_FOLDER"])
    docs_context = build_docs_context(
        notes, current_category=category_path, lang=current_lang
    )

    if docs_context["current_folder"] is None:
        abort(404)

    return render_template("note_index.html", **docs_context)


@app.route("/<lang>/about")
def about_me(lang):
    current_lang = _require_supported_language(lang)
    return render_template("about_me.html", current_lang=current_lang)


@app.route("/<lang>/briefs")
def brief_latest(lang):
    """Open the latest brief; other days are reached from its day strip."""
    current_lang = _require_supported_language(lang)
    brief = load_current_brief(Daily_Briefs_Directory)
    if brief is None:
        return render_template("brief_empty.html", current_lang=current_lang)
    return redirect(
        url_for("brief_detail", lang=current_lang, brief_date=brief["date"])
    )


@app.route("/<lang>/briefs/<brief_date>")
def brief_detail(lang, brief_date):
    current_lang = _require_supported_language(lang)
    brief = load_brief(Daily_Briefs_Directory, brief_date)
    if brief is None:
        abort(404)
    return render_template(
        "brief_detail.html",
        current_lang=current_lang,
        **brief_page(brief, load_brief_archive(Daily_Briefs_Directory), current_lang),
    )


@app.get("/api/briefs")
def api_briefs():
    return {"items": load_brief_archive(Daily_Briefs_Directory)}


@app.get("/api/briefs/latest")
def api_brief_latest():
    brief = load_current_brief(Daily_Briefs_Directory)
    if brief is None:
        return {"error": "brief_not_found"}, 404
    return brief


@app.get("/api/briefs/<brief_date>")
def api_brief_detail(brief_date):
    brief = load_brief(Daily_Briefs_Directory, brief_date)
    if brief is None:
        return {"error": "brief_not_found"}, 404
    return brief


# deal with 404 error
@app.errorhandler(404)
def page_not_found(error_info):  # 接受异常对象作为参数
    # print(f"Error: {error_info}, Description: {error_info.description}, URL: {request.url}") # 打印错误信息到控制台
    return render_template(
        "404.html", error=error_info, url=request.url
    ), 404  # 将错误信息传递给模板


@app.route("/<lang>/notes/<path:note_path>")
def view_note(lang, note_path):
    current_lang = _require_supported_language(lang)
    found = load_note(app.config["RENDERED_ARTICLES_FOLDER"], note_path)
    if found is None:
        abort(404)

    note, note_content = found
    note_content, toc_items = build_note_toc(note_content)
    breadcrumbs = build_breadcrumbs(note.category, lang=current_lang)
    return render_template(
        "note_details.html",
        note=note,
        note_content=note_content,
        toc_items=toc_items,
        breadcrumbs=breadcrumbs,
        trail_start=phone_trail_start(breadcrumbs),
    )


@app.route("/internal/reindex", methods=["POST"])
def reindex_notes():
    # Only the sync pipeline should hit this endpoint; public callers should
    # not be able to force a re-import of the knowledge base.
    if not REIMPORT_ARTICLES_TOKEN:
        abort(404)

    request_token = request.headers.get("X-REIMPORT-ARTICLES-TOKEN", "")
    if not _token_matches(request_token, REIMPORT_ARTICLES_TOKEN):
        abort(403)

    rendered = app.config["RENDERED_ARTICLES_FOLDER"]
    try:
        if notes_are_current(Articles_Directory, rendered):
            return {"status": "unchanged"}
        return {"status": "built", "notes": build_notes(Articles_Directory, rendered)}
    except Exception as error:
        # The caller logs the answer, so it says which note stopped the build.
        app.logger.exception("Building the notes failed")
        return {"error": str(error)}, 500


@app.cli.command("build-notes")
def build_notes_command():
    """Build every note now, even when nothing changed."""
    build_notes(Articles_Directory, app.config["RENDERED_ARTICLES_FOLDER"])


@app.route("/internal/briefs", methods=["POST"])
def publish_brief():
    if not DAILY_BRIEF_PUBLISH_TOKEN:
        abort(404)

    request_token = request.headers.get("X-DAILY-BRIEF-TOKEN", "")
    if not _token_matches(request_token, DAILY_BRIEF_PUBLISH_TOKEN):
        abort(403)
    if not request.is_json:
        return {"error": "Content-Type must be application/json"}, 415

    payload = request.get_json(silent=True)
    if payload is None:
        return {"error": "request body must contain valid JSON"}, 400
    try:
        status, normalized = store_brief(Daily_Briefs_Directory, payload)
    except BriefValidationError as exc:
        return {"error": str(exc)}, 400

    response_code = 201 if status == "created" else 200
    return {"status": status, "date": normalized["date"]}, response_code
