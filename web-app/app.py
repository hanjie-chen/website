import os
import secrets
from datetime import datetime
from urllib.parse import quote

from flask import (
    Blueprint,
    Flask,
    current_app,
    g,
    redirect,
    render_template,
    request,
    url_for,
)

from briefs.routes import briefs
from briefs.schema import BRIEF_TIMEZONE
from briefs.store import load_current_brief
from briefs.views import brief_glance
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
from notes.editing import editing
from notes.routes import notes
from owner_auth import auth, owner_signed_in
from server_status import CONTAINERS, read_server_status

# The homepage, the about page, and what every page of the site shares.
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


def _console_now() -> datetime:
    # Share the brief's day boundary so "today" means the same date on both.
    return datetime.now(BRIEF_TIMEZONE)


def _console_greeting(now: datetime, lang: str, phase: str = "day") -> dict:
    """Return the homepage's opening line: a time-of-day greeting and the date."""
    if phase == "night":
        period = "night"
    elif 5 <= now.hour < 12:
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


def _owner_phase(now: datetime) -> str:
    """Return the part of the owner's day, which decides what the homepage puts first."""
    clock = (now.hour, now.minute)
    if clock < (5, 0) or clock >= (22, 0):
        return "night"
    if clock < (10, 0):
        return "morning"
    if clock < (18, 30):
        return "day"
    return "evening" if clock < (21, 30) else "closing"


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

    g.page_nonce = secrets.token_urlsafe(16)

    return {
        "asset_url": _asset_url,
        "page_nonce": g.page_nonce,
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


@site.after_app_request
def allow_only_own_code(response):
    # Notes and their previews carry HTML of any origin into pages where the owner is
    # signed in. The browser then runs none of its scripts or event handlers, and applies
    # none of its style sheets, which would restyle the whole page; style attributes work.
    if response.mimetype == "text/html":
        own = f"'self' 'nonce-{g.get('page_nonce', '')}'"
        response.headers["Content-Security-Policy"] = (
            f"script-src {own}; style-src-elem {own}; "
            "object-src 'none'; base-uri 'none'"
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
    brief = load_current_brief(current_app.config["DAILY_BRIEF_DATA_DIRECTORY"])
    owner = owner_signed_in()
    phase = _owner_phase(now) if owner else "day"
    page = render_template(
        "index.html",
        current_lang=current_lang,
        greeting=_console_greeting(now, current_lang, phase),
        phase=phase,
        brief=brief_glance(brief, now.date(), current_lang),
        owner=owner,
        container_count=len(CONTAINERS),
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


@site.app_errorhandler(404)
def page_not_found(error):
    return render_template("404.html", error=error, url=request.url), 404


def create_app(**settings) -> Flask:
    """Return the web app; settings given here replace those in config.py."""
    app = Flask(__name__)
    app.config.from_object("config")
    app.config.update(settings)
    app.json.ensure_ascii = False
    for blueprint in (site, notes, editing, briefs, auth):
        app.register_blueprint(blueprint)
    return app
