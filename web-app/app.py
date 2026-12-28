import os
from datetime import datetime
from urllib.parse import quote

from flask import (
    Blueprint,
    Flask,
    abort,
    current_app,
    redirect,
    render_template,
    request,
    url_for,
)

from brief_views import brief_glance, brief_page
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
    require_language,
    resolve_preferred_language,
    switch_language_path,
    translate,
)
from internal_auth import require_token
from notes.routes import notes
from owner_auth import auth, owner_signed_in
from server_status import read_server_status

# The homepage, the briefs, and what every page of the site shares.
site = Blueprint("site", __name__)


def _asset_url(filename: str) -> str:
    static_folder = current_app.static_folder or ""
    asset_path = os.path.join(static_folder, filename)

    try:
        # Use the file mtime as a stable asset version.
        # The value only changes when the file on disk changes, so templates keep
        # emitting the same URL until a CSS/JS/image update actually happens.
        version = int(os.path.getmtime(asset_path))
    except OSError:
        return url_for("static", filename=filename)

    return url_for("static", filename=filename, v=version)


def _briefs_dir() -> str:
    return current_app.config["DAILY_BRIEF_DATA_DIRECTORY"]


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


@site.app_context_processor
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


@site.after_app_request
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


@site.get("/")
def root_index():
    preferred_language = resolve_preferred_language(
        request.cookies.get(LANG_COOKIE_NAME),
        request.headers.get("Accept-Language"),
    )
    return redirect(url_for("site.index", lang=preferred_language), code=302)


@site.get("/<lang>")
def index_without_trailing_slash(lang):
    canonical_language = require_language(lang)
    return redirect(url_for("site.index", lang=canonical_language), code=302)


@site.get("/<lang>/")
def index(lang):
    current_lang = require_language(lang)
    now = _console_now()
    brief = load_current_brief(_briefs_dir())
    owner = owner_signed_in()
    page = render_template(
        "index.html",
        current_lang=current_lang,
        greeting=_console_greeting(now, current_lang),
        brief=brief_glance(brief, now.date(), current_lang),
        owner=owner,
    )
    return page, {"Cache-Control": "private, no-store"} if owner else {}


@site.get("/api/server")
def api_server():
    headers = {"Cache-Control": "private, no-store"}
    if not owner_signed_in():
        return {"error": "denied"}, 401, headers
    return read_server_status(), headers


@site.get("/<lang>/about")
def about_me(lang):
    current_lang = require_language(lang)
    return render_template("about_me.html", current_lang=current_lang)


@site.get("/<lang>/briefs")
def brief_latest(lang):
    """Open the latest brief; other days are reached from its day strip."""
    current_lang = require_language(lang)
    brief = load_current_brief(_briefs_dir())
    if brief is None:
        return render_template("brief_empty.html", current_lang=current_lang)
    return redirect(
        url_for("site.brief_detail", lang=current_lang, brief_date=brief["date"])
    )


@site.get("/<lang>/briefs/<brief_date>")
def brief_detail(lang, brief_date):
    current_lang = require_language(lang)
    brief = load_brief(_briefs_dir(), brief_date)
    if brief is None:
        abort(404)
    return render_template(
        "brief_detail.html",
        current_lang=current_lang,
        **brief_page(brief, load_brief_archive(_briefs_dir()), current_lang),
    )


@site.get("/api/briefs")
def api_briefs():
    return {"items": load_brief_archive(_briefs_dir())}


@site.get("/api/briefs/latest")
def api_brief_latest():
    brief = load_current_brief(_briefs_dir())
    if brief is None:
        return {"error": "brief_not_found"}, 404
    return brief


@site.get("/api/briefs/<brief_date>")
def api_brief_detail(brief_date):
    brief = load_brief(_briefs_dir(), brief_date)
    if brief is None:
        return {"error": "brief_not_found"}, 404
    return brief


@site.app_errorhandler(404)
def page_not_found(error):
    return render_template("404.html", error=error, url=request.url), 404


@site.post("/internal/briefs")
def publish_brief():
    require_token("DAILY_BRIEF_PUBLISH_TOKEN", "X-DAILY-BRIEF-TOKEN")
    if not request.is_json:
        return {"error": "Content-Type must be application/json"}, 415

    payload = request.get_json(silent=True)
    if payload is None:
        return {"error": "request body must contain valid JSON"}, 400
    try:
        status, normalized = store_brief(_briefs_dir(), payload)
    except BriefValidationError as exc:
        return {"error": str(exc)}, 400

    response_code = 201 if status == "created" else 200
    return {"status": status, "date": normalized["date"]}, response_code


def create_app(**settings) -> Flask:
    """Return the web app; settings given here replace those in config.py."""
    app = Flask(__name__)
    app.config.from_object("config")
    app.config.update(settings)
    app.json.ensure_ascii = False
    for blueprint in (site, notes, auth):
        app.register_blueprint(blueprint)
    return app
