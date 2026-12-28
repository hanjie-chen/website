import hmac
import os
from datetime import date, datetime
from urllib.parse import quote, urlsplit

from flask import (
    Flask,
    abort,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)

from config import (
    DAILY_BRIEF_PUBLISH_TOKEN,
    IS_DEV,
    REIMPORT_ARTICLES_TOKEN,
    SQLALCHEMY_DATABASE_URI,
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
    retention_window,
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
from import_notes import import_notes
from models import Note, db
from navigation import build_breadcrumbs, build_docs_context, phone_trail_start
from note_views import build_note_toc, note_html_path, resolve_note_links
from owner_auth import init_auth, owner_signed_in
from server_status import read_server_status

# Flask route layer for the public site and the internal reindex endpoint.
app = Flask(__name__)
app.json.ensure_ascii = False
init_auth(app, IS_DEV)

# configure the database uri
app.config["SQLALCHEMY_DATABASE_URI"] = SQLALCHEMY_DATABASE_URI
app.config["MAX_CONTENT_LENGTH"] = 128 * 1024
# Register rendered_articles as additional static folder
app.config["RENDERED_ARTICLES_FOLDER"] = Rendered_Articles

# 注册rendered-articles为静态文件夹
app.add_url_rule(
    "/rendered-articles/<path:filename>",
    endpoint="rendered-articles",
    view_func=lambda filename: send_from_directory(
        app.config["RENDERED_ARTICLES_FOLDER"], filename
    ),
)

# 初始化应用
db.init_app(app)


def _all_notes():
    return db.session.execute(db.select(Note)).scalars().all()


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


def _source_hostname(source_url: str) -> str:
    """Return a compact display hostname for an already validated source URL."""
    try:
        hostname = urlsplit(source_url).hostname or ""
    except ValueError:
        return ""
    return hostname.lower().removeprefix("www.")


OFFICIAL_SOURCE_LABELS = {
    "claude.com": "Claude 官方",
}


def _adjacent_brief_dates(date_label: str) -> tuple[str | None, str | None]:
    """Return the nearest older and newer archived dates around ``date_label``."""
    dates = [entry["date"] for entry in load_brief_archive(Daily_Briefs_Directory)]
    older = max((date for date in dates if date < date_label), default=None)
    newer = min((date for date in dates if date > date_label), default=None)
    return older, newer


def _brief_days(current_date: str, lang: str) -> list[dict]:
    """Return every retained calendar day, oldest first, for the day strip.

    Days without a brief stay in the list so the strip keeps its rhythm and
    shows the gap.
    """
    published = {entry["date"] for entry in load_brief_archive(Daily_Briefs_Directory)}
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


def _brief_glance(brief: dict | None, today: date, lang: str) -> dict | None:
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


def _community_roundup_summary_view(summary: str) -> dict | None:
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


def _source_display_name(source_url: str) -> str:
    """Return an allowlisted official label or the compact source hostname."""
    hostname = _source_hostname(source_url)
    return OFFICIAL_SOURCE_LABELS.get(hostname, hostname)


def _brief_generation_view(item: dict, language: str) -> list[dict]:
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
        "source_display_name": _source_display_name,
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
        brief=_brief_glance(brief, now.date(), current_lang),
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
    notes = _all_notes()
    docs_context = build_docs_context(notes, current_category="", lang=current_lang)
    return render_template("note_index.html", **docs_context)


@app.route("/<lang>/notes/category/<path:category_path>")
def note_category(lang, category_path):
    current_lang = _require_supported_language(lang)
    notes = _all_notes()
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
    summary_views = {
        section_name: [
            _community_roundup_summary_view(item["summary"])
            for item in section["items"]
        ]
        for section_name, section in brief["sections"].items()
    }
    generation_views = {
        section_name: [
            _brief_generation_view(item, current_lang) for item in section["items"]
        ]
        for section_name, section in brief["sections"].items()
    }
    older_date, newer_date = _adjacent_brief_dates(brief["date"])
    return render_template(
        "brief_detail.html",
        current_lang=current_lang,
        brief=brief,
        brief_day_label=format_day(
            date.fromisoformat(brief["date"]), current_lang, weekday=False
        ),
        brief_days=_brief_days(brief["date"], current_lang),
        summary_views=summary_views,
        generation_views=generation_views,
        older_date=older_date,
        newer_date=newer_date,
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


@app.route("/<lang>/notes/<int:note_id>")
def view_note(lang, note_id):
    current_lang = _require_supported_language(lang)
    note = db.session.get(Note, note_id)
    if not note:
        abort(404)

    html_path = note_html_path(Rendered_Articles, note)

    try:
        with open(html_path, "r", encoding="utf-8") as f:
            note_content = f.read()
    except FileNotFoundError:
        abort(404)

    def note_url_for_path(file_path: str):
        target = db.session.execute(
            db.select(Note.id).where(Note.file_path == file_path)
        ).scalar()
        if target is None:
            return None
        return url_for("view_note", lang=current_lang, note_id=target)

    note_content = resolve_note_links(note_content, note_url_for_path)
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


if IS_DEV:
    # 在路由函数之前添加这些调试代码
    @app.route("/debug")
    def debug_info():
        # 1. 检查数据库中的笔记
        notes = db.session.execute(db.select(Note)).scalars().all()
        db_info = "Database Notes:\n"
        for note in notes:
            db_info += f"ID: {note.id}, Title: {note.title}, Path: {note.file_path}\n"

        # 2. 检查rendered_articles目录
        rendered_path = app.config["RENDERED_ARTICLES_FOLDER"]
        dir_info = f"\nRendered Articles Directory ({rendered_path}):\n"
        if os.path.exists(rendered_path):
            for root, dirs, files in os.walk(rendered_path):
                dir_info += f"Directory: {root}\n"
                for file in files:
                    dir_info += f"  File: {file}\n"
        else:
            dir_info += "Directory does not exist!\n"

        # 3. 显示应用
        config_info = "\nApp Configuration:\n"
        config_info += (
            f"RENDERED_ARTICLES_FOLDER: {app.config['RENDERED_ARTICLES_FOLDER']}\n"
        )

        return f"<pre>{db_info}\n{dir_info}\n{config_info}</pre>"


@app.route("/internal/reindex", methods=["POST"])
def reindex_notes():
    # Only the sync pipeline should hit this endpoint; public callers should
    # not be able to force a re-import of the knowledge base.
    if not REIMPORT_ARTICLES_TOKEN:
        abort(404)

    request_token = request.headers.get("X-REIMPORT-ARTICLES-TOKEN", "")
    if not _token_matches(request_token, REIMPORT_ARTICLES_TOKEN):
        abort(403)

    with app.app_context():
        import_notes(Articles_Directory, db)
    return {"status": "ok"}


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
