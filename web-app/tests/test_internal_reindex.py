import pytest

from notes import routes


def test_reindex_returns_404_when_token_not_configured(client, app):
    # Endpoint is hidden (404) when server token is not configured.
    app.config["REIMPORT_ARTICLES_TOKEN"] = ""
    response = client.post("/internal/reindex")
    assert response.status_code == 404


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"X-REIMPORT-ARTICLES-TOKEN": "wrong-token"},
        {"X-REIMPORT-ARTICLES-TOKEN": "été"},
    ],
)
def test_reindex_returns_403_on_missing_wrong_or_non_ascii_token(client, app, headers):
    # Missing, wrong or non-ASCII header tokens should be rejected, never a 500.
    app.config["REIMPORT_ARTICLES_TOKEN"] = "secret-token"

    response = client.post("/internal/reindex", headers=headers)
    assert response.status_code == 403


@pytest.fixture()
def reindex(client, app, tmp_path):
    source = tmp_path / "kb"
    source.mkdir()
    app.config["REIMPORT_ARTICLES_TOKEN"] = "secret-token"
    app.config["SOURCE_ARTICLES_DIRECTORY"] = str(source)
    headers = {"X-REIMPORT-ARTICLES-TOKEN": "secret-token"}
    return source, lambda: client.post("/internal/reindex", headers=headers)


def test_reindex_builds_the_notes(client, reindex):
    source, post = reindex
    (source / "note.md").write_text("# Note\n\nbody\n")

    response = post()

    assert response.status_code == 200
    assert response.get_json() == {"status": "built", "notes": 1}
    assert "body" in client.get("/zh/notes/note").text


def test_reindex_skips_notes_that_are_current(reindex, monkeypatch):
    _source, post = reindex
    monkeypatch.setattr(routes, "notes_are_current", lambda *_args: True)

    assert post().get_json() == {"status": "unchanged"}


def test_reindex_reports_a_failed_build(reindex):
    source, post = reindex
    (source / "broken.md").write_bytes(b"\xe9")

    response = post()

    # The sync job depends on the status, and its log on the message.
    assert response.status_code == 500
    assert "broken.md" in response.get_json()["error"]


def test_the_command_can_skip_notes_that_are_current(app, reindex, monkeypatch):
    source, _post = reindex
    (source / "note.md").write_text("# Note\n")
    run = app.test_cli_runner().invoke

    monkeypatch.setattr(routes, "notes_are_current", lambda *_args: True)
    assert (
        run(args=["build-notes", "--if-changed"]).output == "The notes are current.\n"
    )
    assert "Built 1 notes" in run(args=["build-notes"]).output

    monkeypatch.setattr(routes, "notes_are_current", lambda *_args: False)
    assert "Built 1 notes" in run(args=["build-notes", "--if-changed"]).output
