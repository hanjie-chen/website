from datetime import date
from pathlib import Path

from bs4 import BeautifulSoup

import app as app_module
from models import Note, db

TEST_DATE = date(2026, 1, 1)


def _insert_note(
    title="Test Note",
    category="tests/category",
    file_path="tests/category/test-note.md",
    rollout_date=TEST_DATE,
    updated_date=TEST_DATE,
):
    # Create one deterministic note row for route tests.
    note = Note(
        title=title,
        category=category,
        file_path=file_path,
        rollout_date=rollout_date,
        updated_date=updated_date,
        content_hash="a" * 64,
    )
    db.session.add(note)
    db.session.commit()
    return note


def _write_html(note, html_body):
    html_dir = Path(app_module.Rendered_Articles) / note.category.replace("/", "-")
    html_dir.mkdir(parents=True, exist_ok=True)
    (html_dir / f"{note.id}.html").write_text(html_body, encoding="utf-8")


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
    with app.app_context():
        _insert_note(
            title="Older Note",
            category="tools/git",
            file_path="tools/git/older.md",
            rollout_date=None,
            updated_date=date(2026, 1, 1),
        )
        _insert_note(
            title="Newer Note",
            category="cloud-infra/terraform",
            file_path="cloud-infra/terraform/newer.md",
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


def test_article_routes_are_gone(client, app):
    # Ids were reassigned when notes replaced articles, so old links are not redirected.
    with app.app_context():
        note = _insert_note()
        _write_html(note, "<p>Body</p>")

    for path in (
        "/zh/articles",
        f"/zh/articles/{note.id}",
        "/zh/articles/category/tests/category",
    ):
        assert client.get(path).status_code == 404


def test_note_category_returns_200(client, app):
    with app.app_context():
        _insert_note(
            title="Terraform Intro",
            category="tests/infra",
            file_path="tests/infra/terraform-intro.md",
        )

    response = client.get("/zh/notes/category/tests/infra")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Terraform Intro" in body


def test_unprefixed_note_category_route_returns_404(client, app):
    with app.app_context():
        _insert_note(
            title="Terraform Intro",
            category="tests/infra",
            file_path="tests/infra/terraform-intro.md",
        )

    response = client.get("/notes/category/tests/infra")

    assert response.status_code == 404


def test_unknown_note_category_returns_404(client):
    assert client.get("/zh/notes/category/no/such-folder").status_code == 404


def test_category_lists_subfolders_then_its_own_notes(client, app):
    with app.app_context():
        _insert_note(
            title="Terraform Intro",
            category="tests/infra",
            file_path="tests/infra/terraform-intro.md",
        )
        _insert_note(
            title="Second Infra Note",
            category="tests/infra",
            file_path="tests/infra/second.md",
        )
        _insert_note(
            title="Top Note",
            category="tests",
            file_path="tests/top.md",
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
    with app.app_context():
        _insert_note(
            title="Deep Note",
            category="tests/infra/terraform",
            file_path="tests/infra/terraform/deep.md",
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
    with app.app_context():
        _insert_note(
            title="Deep Note",
            category="tests/infra/terraform",
            file_path="tests/infra/terraform/deep.md",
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
    assert folder.select("nav.docs-breadcrumb") == []


def test_english_folder_count_uses_singular_for_one_note(client, app):
    with app.app_context():
        _insert_note(
            title="Terraform Intro",
            category="tests/infra",
            file_path="tests/infra/terraform-intro.md",
        )

    soup = BeautifulSoup(
        client.get("/en/notes/category/tests").get_data(as_text=True), "html.parser"
    )

    assert soup.select_one(".notes-folder-row .notes-row-aside").get_text(
        strip=True
    ) == ("1 note")


def test_view_note_returns_404_for_missing_note(client):
    # Unknown note id should return 404.
    response = client.get("/zh/notes/999999")
    assert response.status_code == 404


def test_unprefixed_note_detail_route_returns_404(client, app):
    with app.app_context():
        note = _insert_note()
        _write_html(note, "<h2>Test Content</h2>")

    response = client.get(f"/notes/{note.id}")

    assert response.status_code == 404


def test_view_note_returns_200_for_existing_note(client, app):
    # /<lang>/notes/<id> requires both DB metadata and rendered HTML file.
    with app.app_context():
        note = _insert_note()
        _write_html(note, "<h2>Test Content</h2>")
        note_id = note.id

    response = client.get(f"/en/notes/{note_id}")
    body = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Test Content" in body
    assert 'href="/en/notes/category/tests"' in body
    assert 'href="/en/notes/category/tests/category"' in body


def test_english_view_note_shows_the_note_as_written(client, app):
    # Notes have one language; /en/ only switches the interface.
    with app.app_context():
        note = _insert_note(title="中文标题", file_path="tests/category/guide.md")
        _write_html(note, "<p>中文内容</p>")
        note_id = note.id

    body = client.get(f"/en/notes/{note_id}").get_data(as_text=True)

    assert "<title>中文标题</title>" in body
    assert "中文内容" in body


def test_view_note_uses_chinese_shell_labels(client, app):
    with app.app_context():
        note = _insert_note(
            title="Chinese Shell Note",
            category="tests/chinese",
            file_path="tests/chinese/shell.md",
        )
        note.updated_date = date(2026, 2, 1)
        db.session.commit()
        _write_html(note, "<h2>中文内容</h2>")

    response = client.get(f"/zh/notes/{note.id}")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "作者" not in body
    # Only the later of the two dates shows.
    assert '<time datetime="2026-01-01">' not in body
    assert '<time datetime="2026-02-01">' in body
    assert "本页目录" in body


def test_view_note_renders_nested_toc_markup(client, app):
    with app.app_context():
        note = _insert_note(
            title="Nested TOC Note",
            category="tests/nested",
            file_path="tests/nested/toc.md",
        )
        _write_html(note, "<h2>Intro</h2><h3>Setup</h3><h4>Git Add</h4>")

    response = client.get(f"/zh/notes/{note.id}")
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
    with app.app_context():
        note = _insert_note(
            title="Image Preview Note",
            category="tests/images",
            file_path="tests/images/preview.md",
        )
        _write_html(
            note,
            '<p><img src="/rendered-articles/tests-images/resources/images/cover.png" alt="架构图"></p>',
        )

    response = client.get(f"/zh/notes/{note.id}")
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
    with app.app_context():
        note = _insert_note(
            title="Math Note",
            category="tests/math",
            file_path="tests/math/note.md",
        )
        _write_html(
            note,
            '<p>尺寸：140cm <span class="arithmatex">\\(\\times\\)</span> 80cm</p>',
        )

    response = client.get(f"/zh/notes/{note.id}")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "/static/vendor/katex/katex.min.css?v=" in body
    assert "/static/vendor/katex/katex.min.js?v=" in body
    assert "/static/vendor/katex/contrib/auto-render.min.js?v=" in body
    assert "/static/math-render.js?v=" in body


def test_view_note_leaves_category_browsing_to_breadcrumbs(client, app):
    with app.app_context():
        note = _insert_note(
            title="Primary Note",
            category="tests/shared",
            file_path="tests/shared/primary.md",
        )
        _insert_note(
            title="Sibling Note",
            category="tests/shared",
            file_path="tests/shared/sibling.md",
        )

        _write_html(note, "<h2>Primary Content</h2>")

    response = client.get(f"/zh/notes/{note.id}")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "docs-tree" not in body
    assert "Sibling Note" not in body
    trail = BeautifulSoup(body, "html.parser").select_one("nav.docs-breadcrumb")
    assert [link["href"] for link in trail.select("a")][-1] == (
        "/zh/notes/category/tests/shared"
    )
    assert "Primary Note" not in trail.get_text()
    # The folders and the date share one line above the title.
    header = BeautifulSoup(body, "html.parser").select_one(".article-header")
    assert header.select_one(".article-meta + h1") is not None
    assert header.select_one(".article-meta time")["datetime"] == "2026-01-01"


def test_note_page_keeps_internal_links_in_same_language_namespace(client, app):
    with app.app_context():
        note = _insert_note(
            title="Language Scoped Note",
            category="tests/category",
            file_path="tests/category/language-scoped.md",
        )

        _write_html(note, "<h2>Scoped Content</h2>")

    response = client.get(f"/en/notes/{note.id}")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'href="/en/notes"' in body
    assert 'href="/en/notes/category/tests"' in body
    assert 'href="/en/notes/category/tests/category"' in body


def test_view_note_folds_a_long_trail_for_phones(client, app):
    with app.app_context():
        note = _insert_note(
            title="Deep Note",
            category="devops/docker-learn/03-images/popular-images",
            file_path="devops/docker-learn/03-images/popular-images/deep.md",
        )
        _write_html(note, "<p>Deep</p>")

    body = client.get(f"/zh/notes/{note.id}").get_data(as_text=True)
    trail = BeautifulSoup(body, "html.parser").select_one("nav.docs-breadcrumb")

    fold = trail.select_one("a.is-fold")
    assert fold["href"] == "/zh/notes/category/devops/docker-learn/03-images"
    assert fold["aria-label"] == "03-images"
    assert [a.get_text() for a in trail.select("a.is-folded")] == [
        "devops",
        "docker-learn",
        "03-images",
    ]


def test_view_note_shows_only_the_dates_it_knows(client, app):
    with app.app_context():
        undated = _insert_note(
            title="Draft",
            file_path="tests/category/draft.md",
            rollout_date=None,
            updated_date=date(2026, 3, 4),
        )
        bare = _insert_note(
            title="No History",
            file_path="tests/category/bare.md",
            rollout_date=None,
            updated_date=None,
        )
        _write_html(undated, "<p>Draft body</p>")
        _write_html(bare, "<p>Bare body</p>")

    body = client.get(f"/zh/notes/{undated.id}").get_data(as_text=True)
    meta = BeautifulSoup(body, "html.parser").select_one(".article-meta")
    assert " ".join(meta.time.parent.get_text().split()) == "更新 2026-03-04"

    body = client.get(f"/zh/notes/{bare.id}").get_data(as_text=True)
    assert BeautifulSoup(body, "html.parser").select_one(".article-meta time") is None


def test_view_note_points_links_between_notes_at_their_pages(client, app):
    with app.app_context():
        source = _insert_note(title="SSH", file_path="tests/category/ssh.md")
        target = _insert_note(
            title="Server", category="tests/other", file_path="tests/other/server.md"
        )
        _write_html(
            source,
            '<p><a href="/notes/path/tests/other/server.md#setup">server</a>'
            ' <a href="/notes/path/tests/gone.md">gone</a></p>',
        )
        source_id, target_id = source.id, target.id

    body = client.get(f"/en/notes/{source_id}").get_data(as_text=True)
    links = {
        link.get_text(): link["href"]
        for link in BeautifulSoup(body, "html.parser").select(".article-body p a")
    }

    assert links["server"] == f"/en/notes/{target_id}#setup"
    # A link to a note that no longer exists keeps its path and 404s.
    assert links["gone"] == "/notes/path/tests/gone.md"
