from datetime import date
from pathlib import Path
from urllib.parse import quote, urldefrag

from bs4 import BeautifulSoup

from notes.store import Note, html_path, load_notes, write_index

TEST_DATE = date(2026, 1, 1)


def _rendered(app):
    return Path(app.config["RENDERED_ARTICLES_DIRECTORY"])


def _insert_note(
    app,
    title="Test Note",
    path="tests/category/test-note",
    rollout_date=TEST_DATE,
    updated_date=TEST_DATE,
):
    # Add one note to the build the site serves.
    note = Note(path, title, rollout_date, updated_date)
    build = _rendered(app) / "current"
    build.mkdir(exist_ok=True)
    write_index(build, [*load_notes(_rendered(app)), note], source=None)
    return note


def _write_html(app, note, html_body):
    path = html_path(_rendered(app) / "current", note.path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html_body, encoding="utf-8")


def test_notes_index_returns_200(client):
    # Route should render note list page even when list is empty.
    response = client.get("/zh/notes")
    assert response.status_code == 200


def test_notes_index_uses_chinese_shell_labels(client):
    response = client.get("/zh/notes")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "目录" in body
    assert "最近更新" in body
    assert "还没有笔记。" in body


def test_notes_index_shows_folders_beside_recent_notes(client, app):
    _insert_note(
        app,
        title="Older Note",
        path="tools/git/older",
        rollout_date=None,
        updated_date=date(2026, 1, 1),
    )
    _insert_note(
        app,
        title="Newer Note",
        path="cloud-infra/terraform/newer",
        rollout_date=None,
        updated_date=date(2026, 2, 1),
    )

    soup = BeautifulSoup(client.get("/zh/notes").get_data(as_text=True), "html.parser")

    # The sidebar lists top-level folders by their own names, and no notes.
    tree = soup.select_one("nav.docs-sidebar")
    assert [link.get_text(strip=True) for link in tree.select("a")] == [
        "cloud-infra",
        "tools",
    ]
    # The narrow-screen disclosure folds the same tree.
    disclosure = soup.select_one("details.notes-directory-disclosure")
    assert disclosure.summary.get_text(strip=True) == "目录"
    assert len(disclosure.select("a.docs-tree-link")) == 2

    rows = soup.select(".notes-list a.notes-row")
    assert [row.select_one(".notes-row-title").get_text() for row in rows] == [
        "Newer Note",
        "Older Note",
    ]
    assert rows[0].select_one(".notes-row-path").get_text() == "cloud-infra/terraform"
    assert rows[0].select_one("time")["datetime"] == "2026-02-01"


def test_notes_index_uses_shared_english_topbar_and_marks_notes_active(client):
    response = client.get("/zh/notes")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    soup = BeautifulSoup(body, "html.parser")
    brand = soup.select_one("a.site-nav-brand")
    assert brand["href"] == "/zh/"
    assert brand.get_text(strip=True) == "hanjie site"
    for selector in (".site-nav-menu", "#site-nav-dropdown"):
        navigation = soup.select_one(selector)
        links = navigation.select("a.site-nav-link")
        assert [(link["href"], link.get_text(strip=True)) for link in links] == [
            ("/zh/notes", "Notes"),
            ("/zh/briefs", "Brief"),
            ("/zh/about", "About"),
        ]
        active_links = navigation.select("a.site-nav-link.is-active")
        assert len(active_links) == 1
        assert active_links[0]["href"] == "/zh/notes"
        assert active_links[0]["aria-current"] == "page"
    assert soup.select_one("#site-nav-toggle").get_text(strip=True) == "Notes"


def test_unprefixed_notes_index_route_returns_404(client):
    response = client.get("/notes")

    assert response.status_code == 404


def test_note_category_returns_200(client, app):
    _insert_note(
        app,
        title="Terraform Intro",
        path="tests/infra/terraform-intro",
    )

    response = client.get("/zh/notes/category/tests/infra")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Terraform Intro" in body


def test_unprefixed_note_category_route_returns_404(client, app):
    _insert_note(
        app,
        title="Terraform Intro",
        path="tests/infra/terraform-intro",
    )

    response = client.get("/notes/category/tests/infra")

    assert response.status_code == 404


def test_unknown_note_category_returns_404(client):
    assert client.get("/zh/notes/category/no/such-folder").status_code == 404


def test_category_lists_subfolders_then_its_own_notes(client, app):
    _insert_note(
        app,
        title="Terraform Intro",
        path="tests/infra/terraform-intro",
    )
    _insert_note(
        app,
        title="Second Infra Note",
        path="tests/infra/second",
    )
    _insert_note(
        app,
        title="Top Note",
        path="tests/top",
    )

    response = client.get("/zh/notes/category/tests")
    soup = BeautifulSoup(response.get_data(as_text=True), "html.parser")

    assert response.status_code == 200
    assert soup.select_one("h1.docs-page-title").get_text(strip=True) == "tests"
    rows = soup.select(".notes-list a.notes-row")
    assert [row.select_one(".notes-row-title").get_text() for row in rows] == [
        "infra/",
        "Top Note",
    ]
    assert rows[0]["href"] == "/zh/notes/category/tests/infra"
    assert rows[0].select_one(".notes-row-aside").get_text(strip=True) == "2 篇笔记"
    # The folder's notes stay out of the tree, which lists folders only.
    tree = soup.select_one("nav.docs-sidebar")
    assert "Top Note" not in tree.get_text()
    active = tree.select_one("a.docs-tree-link.is-active")
    assert active.get_text(strip=True) == "tests"
    assert active["aria-current"] == "page"


def test_every_folder_travels_with_the_page_while_the_sidebar_stays_top_level(
    client, app
):
    _insert_note(
        app,
        title="Deep Note",
        path="tests/infra/terraform/deep",
    )

    soup = BeautifulSoup(
        client.get("/zh/notes/category/tests/infra").get_data(as_text=True),
        "html.parser",
    )

    # The current top-level folder is marked, though the page is further down.
    links = soup.select("nav.docs-sidebar a.docs-tree-link")
    assert [link.get_text(strip=True) for link in links] == ["tests"]
    assert "is-active" in links[0]["class"]
    assert links[0]["aria-current"] == "true"

    # notes-directory.js opens these in place of the current view.
    views = {
        template["data-notes-path"]: template
        for template in soup.select("template[data-notes-path]")
    }
    assert set(views) == {
        "/zh/notes",
        "/zh/notes/category/tests",
        "/zh/notes/category/tests/infra",
        "/zh/notes/category/tests/infra/terraform",
    }
    deepest = views["/zh/notes/category/tests/infra/terraform"]
    assert deepest["data-title"] == "terraform · Notes"
    assert "Deep Note" in str(deepest)


def test_index_and_folders_share_one_heading_line(client, app):
    _insert_note(
        app,
        title="Deep Note",
        path="tests/infra/terraform/deep",
    )

    index = BeautifulSoup(client.get("/zh/notes").get_data(as_text=True), "html.parser")
    heading = index.select_one(".notes-content .notes-heading .notes-title")
    assert heading.name == "h2"
    assert heading.get_text(strip=True) == "最近更新"

    folder = BeautifulSoup(
        client.get("/zh/notes/category/tests/infra/terraform").get_data(as_text=True),
        "html.parser",
    )
    line = folder.select_one(".notes-content .notes-heading")
    # Ancestors sit small before the folder's name, on the title's own line.
    assert [a["href"] for a in line.select("nav.notes-trail a")] == [
        "/zh/notes/category/tests",
        "/zh/notes/category/tests/infra",
    ]
    assert line.select_one("h1.notes-title").get_text(strip=True) == "terraform"
    assert len(folder.select("nav.notes-trail")) == 1


def test_english_folder_count_uses_singular_for_one_note(client, app):
    _insert_note(
        app,
        title="Terraform Intro",
        path="tests/infra/terraform-intro",
    )

    soup = BeautifulSoup(
        client.get("/en/notes/category/tests").get_data(as_text=True), "html.parser"
    )

    assert soup.select_one(".notes-folder-row .notes-row-aside").get_text(
        strip=True
    ) == ("1 note")


def test_view_note_returns_404_for_missing_note(client):
    # An unknown path should return 404.
    response = client.get("/zh/notes/tests/no-such-note")
    assert response.status_code == 404


def test_unprefixed_note_detail_route_returns_404(client, app):
    note = _insert_note(app)
    _write_html(app, note, "<h2>Test Content</h2>")

    response = client.get(f"/notes/{note.path}")

    assert response.status_code == 404


def test_view_note_returns_200_for_existing_note(client, app):
    # /<lang>/notes/<path> needs an index entry and the rendered HTML.
    note = _insert_note(app)
    _write_html(app, note, "<h2>Test Content</h2>")

    response = client.get(f"/en/notes/{note.path}")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Test Content" in body
    assert 'href="/en/notes/category/tests"' in body
    assert 'href="/en/notes/category/tests/category"' in body


def test_english_view_note_shows_the_note_as_written(client, app):
    # Notes have one language; /en/ only switches the interface.
    note = _insert_note(app, title="中文标题", path="tests/category/guide")
    _write_html(app, note, "<p>中文内容</p>")

    body = client.get(f"/en/notes/{note.path}").get_data(as_text=True)

    assert "<title>中文标题</title>" in body
    assert "中文内容" in body


def test_view_note_uses_chinese_shell_labels(client, app):
    note = _insert_note(
        app,
        title="Chinese Shell Note",
        updated_date=date(2026, 2, 1),
        path="tests/chinese/shell",
    )
    _write_html(app, note, "<h2>中文内容</h2>")

    response = client.get(f"/zh/notes/{note.path}")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "作者" not in body
    # Only the later of the two dates shows.
    assert '<time datetime="2026-01-01">' not in body
    assert '<time datetime="2026-02-01">' in body
    assert "本页目录" in body


def test_view_note_renders_nested_toc_markup(client, app):
    note = _insert_note(
        app,
        title="Nested TOC Note",
        path="tests/nested/toc",
    )
    _write_html(app, note, "<h2>Intro</h2><h3>Setup</h3><h4>Git Add</h4>")

    response = client.get(f"/zh/notes/{note.path}")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    soup = BeautifulSoup(body, "html.parser")
    contents = soup.select_one("nav[data-article-toc]")
    links = [link["href"] for link in contents.select("a")]
    assert links == ["#intro", "#setup"]
    assert contents.select_one("li li a")["href"] == "#setup"
    # The side contents need no visible label, only an accessible name.
    assert contents["aria-label"] == "本页目录"
    assert "本页目录" not in contents.get_text()
    # Portrait screens get one dash per entry, in the same order.
    dashes = soup.select("nav[data-article-toc-rail] a")
    assert [(dash["href"], dash.get_text(strip=True)) for dash in dashes] == [
        ("#intro", "Intro"),
        ("#setup", "Setup"),
    ]
    # Touch screens get a button that opens the same entries as a sheet.
    button = soup.select_one("button[data-article-toc-button]")
    sheet = soup.select_one("nav[data-article-toc-sheet]")
    assert button["aria-label"] == "本页目录"
    assert button["popovertarget"] == sheet["id"]
    assert sheet.has_attr("popover")
    assert [link["href"] for link in sheet.select("a")] == links


def test_view_note_includes_image_preview_modal_and_script(client, app):
    note = _insert_note(
        app,
        title="Image Preview Note",
        path="tests/images/preview",
    )
    _write_html(
        app,
        note,
        '<p><img src="/rendered-articles/tests/images/resources/images/cover.png" alt="架构图"></p>',
    )

    response = client.get(f"/zh/notes/{note.path}")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert (
        '<dialog class="image-preview" aria-label="图片预览" data-image-preview-modal>'
        in body
    )
    assert "data-image-preview-target" in body
    assert "/static/article-image-preview.js?v=" in body
    assert 'aria-label="关闭图片预览"' in body


def test_view_note_includes_katex_assets(client, app):
    note = _insert_note(
        app,
        title="Math Note",
        path="tests/math/note",
    )
    _write_html(
        app,
        note,
        '<p>尺寸：140cm <span class="arithmatex">\\(\\times\\)</span> 80cm</p>',
    )

    response = client.get(f"/zh/notes/{note.path}")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "/static/vendor/katex/katex.min.css?v=" in body
    assert "/static/vendor/katex/katex.min.js?v=" in body
    assert "/static/vendor/katex/contrib/auto-render.min.js?v=" in body
    assert "/static/math-render.js?v=" in body


def test_view_note_leaves_category_browsing_to_breadcrumbs(client, app):
    note = _insert_note(
        app,
        title="Primary Note",
        path="tests/shared/primary",
    )
    _insert_note(
        app,
        title="Sibling Note",
        path="tests/shared/sibling",
    )

    _write_html(app, note, "<h2>Primary Content</h2>")

    response = client.get(f"/zh/notes/{note.path}")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "docs-tree" not in body
    assert "Sibling Note" not in body
    trail = BeautifulSoup(body, "html.parser").select_one("nav.notes-trail")
    assert [link["href"] for link in trail.select("a")][-1] == (
        "/zh/notes/category/tests/shared"
    )
    assert "Primary Note" not in trail.get_text()
    # The folders and the date share one line above the title.
    header = BeautifulSoup(body, "html.parser").select_one(".article-header")
    assert header.select_one(".article-meta + h1") is not None
    assert header.select_one(".article-meta time")["datetime"] == "2026-01-01"


def test_the_folders_above_a_note_open_whatever_their_names(app, client):
    note = _insert_note(app, title="Start", path="tests/C#/100% 基础/start")
    _write_html(app, note, "<p>Content</p>")

    for page in (note.path, f"category/{note.category}"):
        body = client.get(f"/zh/notes/{quote(page)}").text
        trail = BeautifulSoup(body, "html.parser").select(".notes-trail-link")
        assert "C#" in [link.get_text() for link in trail]
        for link in trail:
            # A browser asks for the address up to any "#".
            assert client.get(urldefrag(link["href"]).url).status_code == 200


def test_note_page_keeps_internal_links_in_same_language_namespace(client, app):
    note = _insert_note(
        app,
        title="Language Scoped Note",
        path="tests/category/language-scoped",
    )

    _write_html(app, note, "<h2>Scoped Content</h2>")

    response = client.get(f"/en/notes/{note.path}")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'href="/en/notes"' in body
    assert 'href="/en/notes/category/tests"' in body
    assert 'href="/en/notes/category/tests/category"' in body


def test_view_note_folds_a_long_trail_for_phones(client, app):
    note = _insert_note(
        app,
        title="Deep Note",
        path="devops/docker-learn/03-images/popular-images/deep",
    )
    _write_html(app, note, "<p>Deep</p>")

    body = client.get(f"/zh/notes/{note.path}").get_data(as_text=True)
    trail = BeautifulSoup(body, "html.parser").select_one("nav.notes-trail")

    fold = trail.select_one("a.is-fold")
    assert fold["href"] == "/zh/notes/category/devops/docker-learn/03-images"
    assert fold["aria-label"] == "03-images"
    assert [a.get_text() for a in trail.select("a.is-folded")] == [
        "devops",
        "docker-learn",
        "03-images",
    ]


def test_view_note_shows_only_the_dates_it_knows(client, app):
    undated = _insert_note(
        app,
        title="Draft",
        path="tests/category/draft",
        rollout_date=None,
        updated_date=date(2026, 3, 4),
    )
    bare = _insert_note(
        app,
        title="No History",
        path="tests/category/bare",
        rollout_date=None,
        updated_date=None,
    )
    _write_html(app, undated, "<p>Draft body</p>")
    _write_html(app, bare, "<p>Bare body</p>")

    body = client.get(f"/zh/notes/{undated.path}").get_data(as_text=True)
    meta = BeautifulSoup(body, "html.parser").select_one(".article-meta")
    assert " ".join(meta.time.parent.get_text().split()) == "更新 2026-03-04"

    body = client.get(f"/zh/notes/{bare.path}").get_data(as_text=True)
    assert BeautifulSoup(body, "html.parser").select_one(".article-meta time") is None
