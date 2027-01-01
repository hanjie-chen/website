"""Editing, creating and deleting notes: who may, what GitHub is asked, what its
answers mean.
"""

import base64
import io
import json
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import date
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote

import pytest
from bs4 import BeautifulSoup

from notes import editing, github, routes
from notes.store import (
    Note,
    build_lock,
    drop_note,
    git_blob_sha,
    html_path,
    load_notes,
    write_index,
)

ORIGIN = "https://hanjie-chen.com"
PATH = "tools/docker learn/命令"
OLD = "---\nRolloutDate: 2026-01-01\n---\n# Old\n\nbody\n"
NEW = "---\nRolloutDate: 2026-02-02\n---\n# New title\n\n## Part\n\n`rm -rf /`\n"


def sha(text):
    return git_blob_sha(text.encode())


class GitHub:
    """One file behind the Contents API, checking a write's SHA as GitHub does."""

    def __init__(self, text):
        self.text = text
        self.requests = []
        # What the next requests meet instead of an answer, by method.
        self.failures = {}
        self.loses_answers = False

    def refuse(self, request, code, headers=None):
        message = Message()
        for name, value in (headers or {}).items():
            message[name] = value
        raise HTTPError(request.full_url, code, "", message, io.BytesIO(b"{}"))

    def __call__(self, request, timeout):
        assert timeout
        method = request.get_method()
        self.requests.append(request)
        failure = self.failures.get(method)
        if isinstance(failure, Exception):
            raise failure
        if failure:
            self.refuse(request, *failure)
        sent = json.loads(request.data) if method != "GET" else {}
        if self.text is None and (method == "GET" or "sha" in sent):
            self.refuse(request, 404)
        if method == "DELETE":
            if sent["sha"] != sha(self.text):
                self.refuse(request, 409)
            self.text = None
            if self.loses_answers:
                raise TimeoutError
            return io.BytesIO(b"{}")
        if method == "PUT":
            if self.text is not None and "sha" not in sent:
                self.refuse(request, 422)
            if self.text is not None and sent["sha"] != sha(self.text):
                self.refuse(request, 409)
            self.text = base64.b64decode(sent["content"]).decode()
            if self.loses_answers:
                raise TimeoutError
        # GitHub wraps the content.
        content = base64.encodebytes(self.text.encode()).decode()
        answer = {"content": content, "sha": sha(self.text)}
        return io.BytesIO(json.dumps(answer).encode())


@pytest.fixture()
def knowledge_base(app, monkeypatch):
    note = Note(PATH, "Old", date(2026, 1, 1), date(2026, 1, 3), sha(OLD))
    build = Path(app.config["RENDERED_ARTICLES_DIRECTORY"]) / "current"
    build.mkdir()
    write_index(build, [note], source=None)
    html_path(build, PATH).parent.mkdir(parents=True)
    html_path(build, PATH).write_text("<p>body</p>", encoding="utf-8")
    app.config["KNOWLEDGE_BASE_TOKEN"] = "a-token"
    server = GitHub(OLD)
    monkeypatch.setattr(github, "urlopen", server)
    return server


@pytest.fixture()
def owner(monkeypatch):
    for module in (editing, routes):
        monkeypatch.setattr(module, "owner_signed_in", lambda: True)


def post(client, endpoint, origin=ORIGIN, **sent):
    headers = {"Origin": origin} if origin else {}
    # Written here, as browsers write it: Flask's own client cannot send every string.
    return client.post(
        f"/api/notes/{endpoint}",
        headers=headers,
        data=json.dumps(sent),
        content_type="application/json",
    )


def delete(client, shown=OLD, path=PATH, lang="zh"):
    return post(client, f"{lang}/delete/{path}", sha=sha(shown))


def save(client, text=NEW, opened=OLD, path=PATH):
    return post(client, "save", path=path, text=text, sha=sha(opened))


def test_strangers_get_nothing(client, knowledge_base):
    answers = [
        client.get(f"/api/notes/source/{PATH}"),
        client.get(f"/api/notes/shown/{PATH}"),
        post(client, "zh/preview", path=PATH, text=NEW),
        save(client),
        delete(client),
    ]

    for answer in answers:
        assert answer.status_code == 401
        assert answer.get_json() == {"error": "session"}
        assert answer.cache_control.no_store
    assert knowledge_base.requests == []


@pytest.mark.parametrize("origin", [None, "https://example.com"])
def test_other_sites_cannot_write_for_the_owner(client, knowledge_base, owner, origin):
    answer = post(client, "save", origin, path=PATH, text=NEW, sha=sha(OLD))

    assert answer.status_code == 403
    assert answer.get_json() == {"error": "denied"}
    assert knowledge_base.requests == []


def test_source_is_the_text_on_github(client, knowledge_base, owner):
    # The mirror may be behind it.
    knowledge_base.text = NEW

    answer = client.get(f"/api/notes/source/{PATH}")

    assert answer.get_json() == {"text": NEW, "sha": sha(NEW)}
    assert answer.cache_control.no_store
    [request] = knowledge_base.requests
    assert request.full_url == (
        "https://api.github.com/repos/hanjie-chen/knowledge-base/contents/"
        "tools/docker%20learn/%E5%91%BD%E4%BB%A4.md?ref=main"
    )
    assert request.get_header("Authorization") == "Bearer a-token"


def test_shown_tells_the_version_on_the_site(client, knowledge_base, owner):
    knowledge_base.text = NEW

    assert client.get(f"/api/notes/shown/{PATH}").get_json() == {"sha": sha(OLD)}


def test_preview_is_the_whole_page_of_the_new_text(client, knowledge_base, owner):
    answer = post(client, "en/preview", path=PATH, text=NEW)
    # Cloudflare would hide the note's addresses in it.
    assert answer.cache_control.no_transform

    page = BeautifulSoup(answer.text, "html.parser")
    assert page.html["lang"] == "en"
    assert page.title.get_text() == "New title"
    assert page.select_one(".article-body h1").get_text() == "New title"
    assert page.select_one(".article-body code").get_text() == "rm -rf /"
    assert page.select_one(".article-toc a")["href"] == "#part"
    assert page.select_one(".article-meta time")["datetime"] == "2026-01-03"
    assert knowledge_base.requests == []


def test_save_commits_the_text(client, knowledge_base, owner):
    answer = save(client)

    assert answer.status_code == 200
    assert answer.get_json() == {"sha": sha(NEW)}
    assert knowledge_base.text == NEW
    [request] = knowledge_base.requests
    sent = json.loads(request.data)
    assert sent["branch"] == "main"
    assert sent["message"] == f"Edit {PATH}.md on the website"
    assert sent["sha"] == sha(OLD)


def test_saving_the_same_text_makes_no_commit(client, knowledge_base, owner):
    assert save(client, text=OLD).get_json() == {"sha": sha(OLD)}
    assert knowledge_base.requests == []


def test_save_never_overwrites_another_change(client, knowledge_base, owner):
    knowledge_base.text = "# Written elsewhere\n"

    answer = save(client)

    assert answer.status_code == 409
    assert answer.get_json() == {"error": "conflict"}
    assert knowledge_base.text == "# Written elsewhere\n"


def test_a_commit_whose_answer_was_lost_counts_as_saved(client, knowledge_base, owner):
    knowledge_base.loses_answers = True

    assert save(client).get_json() == {"sha": sha(NEW)}
    # Trying again, as the owner would after an error, is no conflict either.
    knowledge_base.loses_answers = False
    assert save(client).get_json() == {"sha": sha(NEW)}


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        ((401,), "token"),
        ((403,), "token"),
        ((404,), "token"),
        ((403, {"x-ratelimit-remaining": "0"}), "busy"),
        ((409,), "busy"),
        ((429,), "busy"),
        ((500,), "unreachable"),
        (URLError("no route"), "unreachable"),
        (TimeoutError(), "unreachable"),
    ],
)
def test_a_refused_save_says_why(client, knowledge_base, owner, failure, reason):
    knowledge_base.failures["PUT"] = failure

    answer = save(client)

    assert answer.status_code == 503
    assert answer.get_json() == {"error": reason}


def test_a_note_gone_from_github_is_reported(client, knowledge_base, owner):
    knowledge_base.text = None

    for answer in (client.get(f"/api/notes/source/{PATH}"), save(client)):
        assert answer.status_code == 404
        assert answer.get_json() == {"error": "missing"}


def test_without_a_token_the_site_says_so(app, client, knowledge_base, owner):
    app.config["KNOWLEDGE_BASE_TOKEN"] = ""

    for answer in (client.get(f"/api/notes/source/{PATH}"), save(client)):
        assert answer.status_code == 503
        assert answer.get_json() == {"error": "unconfigured"}
    assert knowledge_base.requests == []


@pytest.mark.parametrize(
    "path",
    [
        "loose",
        "tools/README",
        "tools/AGENTS",
        "tools/.hidden",
        ".github/workflows/x",
        "__template__/x",
        "tools/images/x",
        "resources/x",
        "category/x",
        "../secret",
        "tools/../secret",
        "tools//x",
        "/tools/x",
        "tools/",
        "tools/ x",
        "tools/a:b",
        "tools/a\\b",
        "tools/100%",
        "tools/a\nb",
        "tools/readme",
        "tools/Images/x",
        "tools/CON",
        "tools/nul.old",
        "aux/x",
        "tools./x",
        "tools/commands.html/x",
        "tools/commands.md/x",
        "tools/" + "字" * 84,
        "",
        None,
        ["x"],
    ],
)
def test_nothing_but_notes_can_be_written(client, knowledge_base, owner, path):
    for answer in (
        save(client, path=path),
        post(client, "save", path=path, text=NEW, sha=""),
        post(client, "zh/preview", path=path, text=NEW),
    ):
        assert answer.status_code == 404
    assert knowledge_base.requests == []


def test_a_new_note_opens_with_its_title(client, knowledge_base, owner):
    knowledge_base.text = None

    page = client.get("/zh/notes/tools/新/C%23?new")

    assert page.status_code == 200
    assert page.cache_control.no_store
    editor = BeautifulSoup(page.text, "html.parser").select_one("[data-note-editor]")
    assert editor["data-path"] == "tools/新/C#"
    assert editor["data-sha"] == ""
    answer = client.get("/api/notes/source/tools/新/C%23")
    assert answer.get_json() == {"text": "# C#\n\n", "sha": ""}
    assert client.get("/api/notes/shown/tools/新/C%23").get_json() == {"sha": ""}


@pytest.mark.parametrize(
    "path",
    ["tools/readme-guide", "tools/console", "tools/v1.2/x.html", "x/" + "字" * 83],
)
def test_names_close_to_refused_ones_are_fine(client, knowledge_base, owner, path):
    knowledge_base.text = None

    assert post(client, "save", path=path, text=NEW, sha="").status_code == 200


def test_the_first_save_creates_the_note(client, knowledge_base, owner):
    knowledge_base.text = None

    answer = post(client, "save", path="tools/新/笔记", text=NEW, sha="")

    assert answer.get_json() == {"sha": sha(NEW)}
    [request] = knowledge_base.requests
    assert request.full_url.endswith("/contents/tools/%E6%96%B0/%E7%AC%94%E8%AE%B0.md")
    sent = json.loads(request.data)
    assert "sha" not in sent
    assert sent["message"] == "Add tools/新/笔记.md on the website"
    # Until the site has it, the page goes on from what was saved.
    source = client.get("/api/notes/source/tools/新/笔记").get_json()
    assert source == {"text": NEW, "sha": sha(NEW)}


def test_creating_never_overwrites_a_note(client, knowledge_base, owner):
    answer = post(client, "save", path="tools/new", text=NEW, sha="")

    assert answer.status_code == 409
    assert knowledge_base.text == OLD


def test_a_creation_whose_answer_was_lost_counts_as_saved(
    client, knowledge_base, owner
):
    knowledge_base.text = None
    knowledge_base.loses_answers = True

    answer = post(client, "save", path="tools/new", text=NEW, sha="")

    assert answer.get_json() == {"sha": sha(NEW)}


@pytest.mark.parametrize(
    ("failure", "reason"),
    [((404,), "token"), ((422,), "busy"), ((500,), "unreachable")],
)
def test_a_refused_creation_says_why(client, knowledge_base, owner, failure, reason):
    knowledge_base.text = None
    knowledge_base.failures["PUT"] = failure

    answer = post(client, "save", path="tools/new", text=NEW, sha="")

    assert answer.status_code == 503
    assert answer.get_json() == {"error": reason}


def test_only_the_owner_gets_a_page_for_a_new_note(client, knowledge_base):
    assert client.get("/zh/notes/tools/new?new").status_code == 404


def test_a_page_for_a_new_note_is_asked_for(client, knowledge_base, owner):
    assert client.get("/zh/notes/tools/new").status_code == 404
    assert client.get("/zh/notes/tools/README?new").status_code == 404


def test_a_published_note_has_one_address(client, knowledge_base):
    answer = client.get(f"/zh/notes/{PATH}?new")

    assert answer.status_code == 302
    assert client.get(answer.location).status_code == 200
    assert "?" not in answer.location


@pytest.mark.parametrize(
    "sent",
    [
        {},
        {"path": PATH, "sha": "x"},
        {"path": PATH, "text": 1, "sha": "x"},
        {"path": PATH, "text": "x"},
        {"path": PATH, "text": "\ud800", "sha": "x"},
    ],
)
def test_malformed_saves_are_refused(client, knowledge_base, owner, sent):
    assert post(client, "save", **sent).status_code == 400
    assert knowledge_base.requests == []


def test_a_text_the_site_cannot_render_is_not_saved(
    client, knowledge_base, owner, monkeypatch
):
    # It would keep every later change of the knowledge base off the site.
    def fail(*_args):
        raise ValueError("broken")

    monkeypatch.setattr(editing, "render_body", fail)

    for answer in (save(client), post(client, "zh/preview", path=PATH, text=NEW)):
        assert answer.status_code == 422
        assert answer.get_json() == {"error": "render"}
    assert knowledge_base.requests == []


def test_note_pages_offer_the_editor_only_through_scripts(client, knowledge_base):
    page = BeautifulSoup(client.get(f"/zh/notes/{PATH}").text, "html.parser")

    # Hidden until passkeys.js knows the owner is signed in.
    menu = page.select_one("[data-note-actions]")
    assert menu.has_attr("hidden")
    events = [button["data-event"] for button in menu.select("button")]
    assert events == ["note-edit", "note-delete"]
    assert page.select_one("dialog[data-note-delete]")
    editor = page.select_one("template[data-note-editor]")
    assert editor["data-path"] == PATH
    assert editor["data-sha"] == sha(OLD)
    assert json.loads(editor["data-text"])["conflict"]
    # A reader's browser does not fetch the editor.
    fetched = [script["src"] for script in page.select("script[src]")]
    assert not [src for src in fetched if "codemirror" in src or "note-editor" in src]


def test_a_deleted_note_is_gone_at_once(app, client, knowledge_base, owner):
    rendered = app.config["RENDERED_ARTICLES_DIRECTORY"]
    other = Note("tools/docker learn/other", "Other")
    write_index(Path(rendered) / "current", [*load_notes(rendered), other], source=None)

    answer = delete(client)

    [request] = knowledge_base.requests
    assert request.get_method() == "DELETE"
    sent = json.loads(request.data)
    assert sent["sha"] == sha(OLD)
    assert sent["message"] == f"Delete {PATH}.md on the website"
    assert unquote(answer.get_json()["next"]) == (
        "/zh/notes/category/tools/docker learn"
    )
    # Without waiting for the next build.
    assert client.get(f"/zh/notes/{PATH}").status_code == 404
    assert load_notes(rendered) == [other]


@pytest.mark.parametrize(
    ("left", "place"),
    [("tools/git/x", "/en/notes/category/tools"), ("toolsmith/x", "/en/notes")],
)
def test_after_the_last_note_of_a_folder_comes_the_one_above(
    app, client, knowledge_base, owner, left, place
):
    rendered = app.config["RENDERED_ARTICLES_DIRECTORY"]
    notes = [*load_notes(rendered), Note(left, "X")]
    write_index(Path(rendered) / "current", notes, source=None)

    assert delete(client, lang="en").get_json() == {"next": place}
    assert client.get(place).status_code == 200


def test_a_note_changed_since_it_was_shown_is_not_deleted(
    client, knowledge_base, owner
):
    knowledge_base.text = NEW

    answer = delete(client)

    assert answer.status_code == 409
    assert answer.get_json() == {"error": "conflict"}
    assert knowledge_base.text == NEW
    assert client.get(f"/zh/notes/{PATH}").status_code == 200


def test_deletions_wait_for_a_build_and_for_each_other(app, knowledge_base):
    rendered = Path(app.config["RENDERED_ARTICLES_DIRECTORY"])
    notes = [Note(f"tools/{number}", str(number)) for number in range(9)]

    with ThreadPoolExecutor() as pool, build_lock(rendered):
        deletions = [pool.submit(drop_note, rendered, n.path) for n in notes[1:]]
        assert not wait(deletions, timeout=0.2).done
        # What the build under way brings back.
        write_index(rendered / "current", notes, source=None)

    for deletion in deletions:
        deletion.result()
    assert load_notes(rendered) == notes[:1]


@pytest.mark.parametrize("already_gone", [True, False])
def test_a_note_that_is_gone_counts_as_deleted(
    client, knowledge_base, owner, already_gone
):
    if already_gone:
        knowledge_base.text = None
    knowledge_base.loses_answers = True

    assert delete(client).status_code == 200
    assert client.get(f"/zh/notes/{PATH}").status_code == 404


@pytest.mark.parametrize(
    ("failure", "reason"), [((404,), "token"), ((500,), "unreachable")]
)
def test_a_refused_deletion_says_why(client, knowledge_base, owner, failure, reason):
    knowledge_base.failures["DELETE"] = failure

    answer = delete(client)

    assert answer.status_code == 503
    assert answer.get_json() == {"error": reason}
    assert client.get(f"/zh/notes/{PATH}").status_code == 200


@pytest.mark.parametrize("path", ["tools/README", ".github/workflows/x", "category/x"])
def test_nothing_but_notes_can_be_deleted(client, knowledge_base, owner, path):
    assert delete(client, path=path).status_code == 404
    assert knowledge_base.requests == []


def test_a_deletion_names_the_version_shown(client, knowledge_base, owner):
    assert post(client, f"zh/delete/{PATH}").status_code == 400
    assert knowledge_base.requests == []


def test_every_view_of_the_notes_page_can_create_a_note(client, knowledge_base):
    page = BeautifulSoup(client.get("/zh/notes").text, "html.parser")

    # note-new.css shows it to the signed-in owner only.
    views = page.select("[data-notes-view], template[data-notes-path]")
    assert len(views) == 4
    assert all(str(view).count('class="notes-add"') == 1 for view in views)
    assert json.loads(page.select_one("[data-note-new]")["data-text"])["exists"]


def test_other_pages_have_no_editor(client):
    page = BeautifulSoup(client.get("/zh/notes").text, "html.parser")

    # passkeys.js offers /edit and /delete only where it finds the first of these.
    assert not page.select(
        "[data-note-editor], [data-note-actions], [data-note-delete]"
    )
