import os
import subprocess
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urljoin

import pytest
from bs4 import BeautifulSoup

from notes import build as builder
from notes.build import (
    NoteBuildError,
    build_notes,
    notes_are_current,
    parse_note,
    split_title,
)
from notes.store import load_note, load_notes


def _write(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture()
def rendered(app):
    return Path(app.config["RENDERED_ARTICLES_DIRECTORY"])


@pytest.fixture()
def source(tmp_path):
    root = tmp_path / "kb"
    root.mkdir()
    return root


def _notes(rendered):
    return {note.path: note for note in load_notes(rendered)}


def _versions(rendered):
    return sorted(path.name for path in rendered.iterdir() if not path.is_symlink())


def test_build_covers_every_note_and_skips_auxiliary_files(source, rendered):
    for path in (
        "tools/git/commands.md",
        "devops/linux/user.md",  # a folder without any images
        "draft.md",
        "README.md",
        "AGENTS.md",
        "tools/README.md",
        "tools/CLAUDE.md",
        "tools/git/resources/i18n/commands-en.md",
        "tools/git/images/notes.md",
        "__template__/template.md",
        ".kb-tools/translator/README.md",
        ".github/workflows/notes.md",
    ):
        _write(source / path, "# Title\n")

    assert build_notes(str(source), str(rendered)) == 3
    assert set(_notes(rendered)) == {
        "devops/linux/user",
        "draft",
        "tools/git/commands",
    }


def test_split_title_takes_the_first_heading_outside_code_blocks():
    body = (
        "![cover](./images/cover.png)\n\n"
        "```shell\n# not a title\n```\n\n"
        "# `compose.yml` services\n\n"
        "## Section\n\n"
        "# A later heading\n"
    )

    title, rest = split_title(body)

    assert title == "compose.yml services"
    assert "# `compose.yml` services" not in rest
    assert "# not a title" in rest
    assert "# A later heading" in rest


def test_split_title_keeps_shorter_fences_inside_a_longer_code_block():
    body = (
        "````markdown\n```shell\n# not a title\n```\n# still code\n````\n\n"
        "# `python -m ` 命令\n"
    )

    title, rest = split_title(body)

    assert title == "python -m 命令"
    assert "# still code" in rest


def test_parse_note_reads_rollout_date_and_falls_back_to_the_file_name(tmp_path):
    dated = tmp_path / "dated.md"
    _write(dated, "---\nRolloutDate: 2026-03-06\n---\n\n# Terraform 入门指南\n\n正文\n")
    plain = tmp_path / "remote-backend.md"
    _write(plain, "## only sections\n\n正文\n")
    broken = tmp_path / "broken.md"
    _write(broken, "---\nRolloutDate: [unclosed\n---\n\n# Kept\n")

    title, rollout_date, body = parse_note(str(dated))
    assert (title, rollout_date) == ("Terraform 入门指南", date(2026, 3, 6))
    assert "Terraform 入门指南" not in body

    assert parse_note(str(plain))[:2] == ("remote-backend", None)
    # Broken front matter never hides a note.
    assert parse_note(str(broken))[0] == "Kept"


def test_build_stores_metadata_and_renders_bodies_with_images(source, rendered):
    _write(
        source / "tools/git/commands.md",
        "---\nRolloutDate: 2026-01-02\n---\n\n"
        "# Git Command 速查指南\n\n![flow](images/flow.png)\n\n## Local Workflow\n\n正文\n",
    )
    _write(source / "tools/git/images/flow.png", "fake image")
    _write(source / "devops/linux/user.md", "## 创建用户\n\nuseradd\n")

    build_notes(str(source), str(rendered))

    commands, html = load_note(rendered, "tools/git/commands")
    assert (commands.title, commands.category) == ("Git Command 速查指南", "tools/git")
    assert commands.rollout_date == date(2026, 1, 2)
    assert "Git Command 速查指南" not in html
    assert 'src="/rendered-articles/tools/git/images/flow.png"' in html
    user, _html = load_note(rendered, "devops/linux/user")
    assert (user.title, user.rollout_date) == ("user", None)


def test_folders_whose_names_differ_only_by_a_separator_stay_apart(source, rendered):
    for folder in ("a/b", "a-b"):
        _write(source / folder / "note.md", "# Note\n\n![p](images/p.png)\n")
        _write(source / folder / "images/p.png", folder)

    build_notes(str(source), str(rendered))

    for folder in ("a/b", "a-b"):
        image = rendered / "current/assets" / folder / "images/p.png"
        assert image.read_text() == folder


def test_what_leaves_the_knowledge_base_leaves_the_site(source, rendered):
    _write(source / "tools/git/commands.md", "# Commands\n")
    _write(source / "tools/git/hooks.md", "# Hooks\n")
    _write(source / "tools/git/images/old.png", "old")
    build_notes(str(source), str(rendered))

    (source / "tools/git/hooks.md").unlink()
    (source / "tools/git/images/old.png").unlink()
    build_notes(str(source), str(rendered))

    assert set(_notes(rendered)) == {"tools/git/commands"}
    assert load_note(rendered, "tools/git/hooks") is None
    assert not (rendered / "current/assets/tools/git/images/old.png").exists()


def test_a_build_keeps_only_the_version_it_replaces(source, rendered):
    _write(source / "note.md", "# Note\n")

    build_notes(str(source), str(rendered))
    first = _versions(rendered)
    assert len(first) == 1
    build_notes(str(source), str(rendered))
    second = _versions(rendered)
    assert len(second) == 2
    assert first[0] in second
    build_notes(str(source), str(rendered))
    assert len(_versions(rendered)) == 2
    assert first[0] not in _versions(rendered)


@pytest.mark.parametrize("failure", ["unreadable", "render", "empty", "reserved"])
def test_a_failed_build_leaves_the_site_as_it_was(
    source, rendered, monkeypatch, failure
):
    _write(source / "a.md", "# First\n\nold body\n")
    _write(source / "images/p.png", "old image")
    build_notes(str(source), str(rendered))
    before = _versions(rendered)

    # "a" would change and is built before the note that fails.
    _write(source / "a.md", "# Second\n\nnew body\n")
    _write(source / "images/p.png", "new image")
    if failure == "unreadable":
        (source / "b.md").write_bytes("caf\xe9".encode("latin-1"))
        message = "b.md"
    elif failure == "render":
        _write(source / "b.md", "# B\n\nBAD\n")
        render = builder.render_markdown

        def broken(body, *args):
            if "BAD" in body:
                raise ValueError("bad markup")
            return render(body, *args)

        monkeypatch.setattr(builder, "render_markdown", broken)
        message = "b.md: bad markup"
    elif failure == "empty":
        (source / "a.md").unlink()
        message = "no notes found"
    else:
        _write(source / "category/python.md", "# Python\n")
        message = "category"

    with pytest.raises(NoteBuildError, match=message):
        build_notes(str(source), str(rendered))

    note, html = load_note(rendered, "a")
    assert note.title == "First"
    assert "old body" in html
    assert (rendered / "current/assets/images/p.png").read_text() == "old image"
    assert _versions(rendered) == before


def test_an_unreadable_folder_stops_the_build(source, rendered, monkeypatch):
    _write(source / "a.md", "# A\n")
    _write(source / "tools/b.md", "# B\n")
    build_notes(str(source), str(rendered))
    scandir = os.scandir

    def broken(path):
        if str(path).endswith("tools"):
            raise OSError(5, "Input/output error", path)
        return scandir(path)

    monkeypatch.setattr(os, "scandir", broken)
    with pytest.raises(OSError, match="tools"):
        build_notes(str(source), str(rendered))
    assert set(_notes(rendered)) == {"a", "tools/b"}


def test_nothing_is_removed_until_a_first_version_is_published(source, rendered):
    _write(rendered / "tools/1.html", "from an earlier release")
    (source / "a.md").write_bytes(b"\xe9")
    with pytest.raises(NoteBuildError):
        build_notes(str(source), str(rendered))
    assert [path.name for path in rendered.iterdir()] == ["tools"]

    _write(source / "a.md", "# A\n")
    build_notes(str(source), str(rendered))
    assert (rendered / "tools/1.html").exists()
    build_notes(str(source), str(rendered))
    assert not (rendered / "tools").exists()


def test_a_first_build_that_fails_to_publish_can_be_retried(
    source, rendered, monkeypatch
):
    _write(source / "a.md", "# A\n")

    def broken(*_args):
        raise OSError(5, "Input/output error")

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", broken)
        with pytest.raises(OSError, match="Input/output error"):
            build_notes(str(source), str(rendered))

    build_notes(str(source), str(rendered))
    assert set(_notes(rendered)) == {"a"}


def test_a_relative_folder_keeps_its_current_version(source, rendered, monkeypatch):
    monkeypatch.chdir(rendered.parent)
    _write(source / "a.md", "# A\n")
    build_notes(str(source), rendered.name)
    (source / "a.md").write_bytes(b"\xe9")
    with pytest.raises(NoteBuildError):
        build_notes(str(source), rendered.name)
    assert set(_notes(rendered)) == {"a"}


def test_pages_work_before_the_first_build(client, rendered):
    assert client.get("/zh/notes").status_code == 200
    assert client.get("/zh/notes/tools/git/commands").status_code == 404


def test_a_note_opens_at_its_own_path_whatever_its_name(client, source, rendered):
    _write(
        source / "编程 语言/c++/关于 指针.md",
        "# 指针\n\n[ref](../../tools/a%20b.md#用法) [gone](missing.md)\n\n"
        "![p](images/图 1.png)\n",
    )
    _write(source / "编程 语言/c++/images/图 1.png", "image")
    _write(source / "tools/a b.md", "# Ref\n\n## 用法\n\nbody\n")
    build_notes(str(source), str(rendered))

    index = BeautifulSoup(client.get("/en/notes").text, "html.parser")
    addresses = {
        row.select_one(".notes-row-title").get_text(): row["href"]
        for row in index.select("[data-notes-view] a.notes-row")
    }
    address = addresses["指针"]
    response = client.get(address)
    assert response.status_code == 200
    page = BeautifulSoup(response.text, "html.parser")

    # Every folder above the note opens, and so does the other language's page.
    trail = page.select("nav.notes-trail a")
    assert trail[-1].get_text() == "c++"
    for link in trail:
        assert client.get(link["href"]).status_code == 200
    switch = page.select_one("a.site-language-option:not([aria-current])")
    assert switch["href"].startswith("/zh/notes/")
    assert client.get(switch["href"]).status_code == 200

    image = page.select_one(".article-body p img")
    assert client.get(image["src"]).get_data(as_text=True) == "image"

    links = {link.get_text(): link["href"] for link in page.select(".article-body p a")}
    # Links between notes are relative, resolved against the page as a browser does.
    target = urljoin(address, links["ref"])
    assert unquote(target) == "/en/notes/tools/a b#用法"
    assert client.get(target).status_code == 200
    assert client.get(urljoin(address, links["gone"])).status_code == 404


def _git(root: Path, *args, when: str | None = None):
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    if when:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{when}T12:00:00+00:00"
    subprocess.run(["git", "-C", str(root), *args], check=True, env=env)


def test_notes_are_dated_by_their_last_commit(source, rendered):
    _git(source, "init", "-q")
    _write(source / "tools/git/commands.md", "# Commands\n")
    _write(source / "personal/关于自律.md", "# 关于自律\n")
    _git(source, "add", "-A")
    _git(source, "commit", "-q", "-m", "add notes", when="2026-01-01")
    _write(source / "tools/git/commands.md", "# Commands\n\nmore\n")
    _git(source, "commit", "-q", "-am", "edit commands", when="2026-02-03")
    _write(source / "tools/git/untracked.md", "# Untracked\n")

    build_notes(str(source), str(rendered))
    notes = _notes(rendered)

    assert notes["tools/git/commands"].updated_date == date(2026, 2, 3)
    assert notes["personal/关于自律"].updated_date == date(2026, 1, 1)
    assert notes["tools/git/untracked"].updated_date is None


def test_notes_are_current_until_the_commit_or_the_renderer_changes(
    source, rendered, tmp_path, monkeypatch
):
    _write(source / "note.md", "# Note\n")
    # Without a repository there is nothing to compare, so every request builds.
    build_notes(str(source), str(rendered))
    assert not notes_are_current(str(source), str(rendered))

    _git(source, "init", "-q")
    _git(source, "add", "-A")
    _git(source, "commit", "-q", "-m", "add")
    assert not notes_are_current(str(source), str(rendered))
    build_notes(str(source), str(rendered))
    assert notes_are_current(str(source), str(rendered))

    _git(source, "commit", "-q", "--allow-empty", "-m", "next")
    assert not notes_are_current(str(source), str(rendered))
    build_notes(str(source), str(rendered))

    _write(tmp_path / "app/notes/build.py", "changed")
    monkeypatch.setattr(builder, "APP_DIR", tmp_path / "app")
    assert not notes_are_current(str(source), str(rendered))
