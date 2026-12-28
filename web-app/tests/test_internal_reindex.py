import pytest

import app as app_module


def test_reindex_returns_404_when_token_not_configured(client, monkeypatch):
    # Endpoint is hidden (404) when server token is not configured.
    monkeypatch.setattr(app_module, "REIMPORT_ARTICLES_TOKEN", "")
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
def test_reindex_returns_403_on_missing_wrong_or_non_ascii_token(
    client, monkeypatch, headers
):
    # Missing, wrong or non-ASCII header tokens should be rejected, never a 500.
    monkeypatch.setattr(app_module, "REIMPORT_ARTICLES_TOKEN", "secret-token")

    response = client.post("/internal/reindex", headers=headers)
    assert response.status_code == 403


@pytest.fixture()
def reindex(client, monkeypatch, tmp_path):
    source = tmp_path / "kb"
    source.mkdir()
    monkeypatch.setattr(app_module, "REIMPORT_ARTICLES_TOKEN", "secret-token")
    monkeypatch.setattr(app_module, "Articles_Directory", str(source))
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
    monkeypatch.setattr(app_module, "notes_are_current", lambda *_args: True)

    assert post().get_json() == {"status": "unchanged"}


def test_reindex_reports_a_failed_build(reindex):
    source, post = reindex
    (source / "broken.md").write_bytes(b"\xe9")

    response = post()

    # The sync job depends on the status, and its log on the message.
    assert response.status_code == 500
    assert "broken.md" in response.get_json()["error"]
