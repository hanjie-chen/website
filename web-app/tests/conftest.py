import os
import sys

import pytest

# Ensure tests can import modules from web-app/ (e.g. app.py).
TESTS_DIR = os.path.dirname(__file__)
APP_DIR = os.path.abspath(os.path.join(TESTS_DIR, ".."))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import app as app_module


@pytest.fixture()
def app(tmp_path):
    # Use a per-test temporary rendered folder to avoid polluting real data.
    test_rendered_path = tmp_path / "rendered"
    test_rendered_path.mkdir(parents=True, exist_ok=True)

    # Save original runtime settings and restore them after each test.
    original_rendered_folder = app_module.app.config.get("RENDERED_ARTICLES_FOLDER")
    original_briefs = app_module.Daily_Briefs_Directory
    briefs_path = tmp_path / "daily-briefs"
    briefs_path.mkdir(parents=True, exist_ok=True)

    app_module.app.config.update(
        TESTING=True,
        AUTH_DB=tmp_path / "owner.sqlite",
        AUTH_ORIGIN="https://hanjie-chen.com",
        RENDERED_ARTICLES_FOLDER=str(test_rendered_path),
    )
    app_module.Daily_Briefs_Directory = str(briefs_path)

    yield app_module.app

    app_module.Daily_Briefs_Directory = original_briefs
    app_module.app.config["RENDERED_ARTICLES_FOLDER"] = original_rendered_folder


@pytest.fixture()
def client(app):
    # Flask test client sends HTTP requests without starting a real server.
    return app.test_client()
