"""The briefs' pages, their public API and the endpoint that publishes them."""

from flask import (
    Blueprint,
    abort,
    current_app,
    redirect,
    render_template,
    request,
    url_for,
)

from briefs.schema import BriefValidationError
from briefs.store import (
    load_brief,
    load_brief_archive,
    load_current_brief,
    store_brief,
)
from briefs.views import brief_page
from i18n import require_language
from internal_auth import require_token

briefs = Blueprint("briefs", __name__)


def _directory() -> str:
    return current_app.config["DAILY_BRIEF_DATA_DIRECTORY"]


@briefs.get("/<lang>/briefs")
def latest(lang):
    """Open the latest brief; other days are reached from its day strip."""
    current_lang = require_language(lang)
    brief = load_current_brief(_directory())
    if brief is None:
        return render_template("brief_empty.html", current_lang=current_lang)
    return redirect(url_for("briefs.day", lang=current_lang, brief_date=brief["date"]))


@briefs.get("/<lang>/briefs/<brief_date>")
def day(lang, brief_date):
    current_lang = require_language(lang)
    brief = load_brief(_directory(), brief_date)
    if brief is None:
        abort(404)
    return render_template(
        "brief_detail.html",
        current_lang=current_lang,
        **brief_page(brief, load_brief_archive(_directory()), current_lang),
    )


@briefs.get("/api/briefs")
def api_archive():
    return {"items": load_brief_archive(_directory())}


@briefs.get("/api/briefs/latest")
def api_latest():
    return load_current_brief(_directory()) or ({"error": "brief_not_found"}, 404)


@briefs.get("/api/briefs/<brief_date>")
def api_day(brief_date):
    return load_brief(_directory(), brief_date) or ({"error": "brief_not_found"}, 404)


@briefs.post("/internal/briefs")
def publish():
    require_token("DAILY_BRIEF_PUBLISH_TOKEN", "X-DAILY-BRIEF-TOKEN")
    if not request.is_json:
        return {"error": "Content-Type must be application/json"}, 415

    payload = request.get_json(silent=True)
    if payload is None:
        return {"error": "request body must contain valid JSON"}, 400
    try:
        status, stored = store_brief(_directory(), payload)
    except BriefValidationError as exc:
        return {"error": str(exc)}, 400

    response_code = 201 if status == "created" else 200
    return {"status": status, "date": stored["date"]}, response_code
