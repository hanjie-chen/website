import os
import sys

import pytest

# Ensure tests can import modules from web-app/ (e.g. app.py).
TESTS_DIR = os.path.dirname(__file__)
APP_DIR = os.path.abspath(os.path.join(TESTS_DIR, ".."))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from app import create_app


@pytest.fixture()
def app(tmp_path):
    """The site with its own data folders and no tokens set."""
    rendered = tmp_path / "rendered"
    briefs = tmp_path / "daily-briefs"
    rendered.mkdir()
    briefs.mkdir()
    return create_app(
        TESTING=True,
        AUTH_DB=tmp_path / "owner.sqlite",
        AUTH_ORIGIN="https://hanjie-chen.com",
        RENDERED_ARTICLES_DIRECTORY=str(rendered),
        DAILY_BRIEF_DATA_DIRECTORY=str(briefs),
        REIMPORT_ARTICLES_TOKEN="",
        DAILY_BRIEF_PUBLISH_TOKEN="",
        KNOWLEDGE_BASE_TOKEN="",
    )


@pytest.fixture()
def client(app):
    # Flask test client sends HTTP requests without starting a real server.
    return app.test_client()
