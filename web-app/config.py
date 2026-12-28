"""Every setting of the web app, read from the environment once.

`create_app()` copies the names in capitals into `app.config`, the only place the
rest of the code reads them from.
"""

import os
from pathlib import Path

_environment = os.environ.get("APP_ENV", os.environ.get("FLASK_ENV", "production"))
_is_dev = _environment.lower() in ("development", "dev")

SOURCE_ARTICLES_DIRECTORY = os.environ.get("SOURCE_ARTICLES_DIRECTORY", "/articles/src")
RENDERED_ARTICLES_DIRECTORY = os.environ.get(
    "RENDERED_ARTICLES_DIRECTORY", "/articles/rendered"
)
DAILY_BRIEF_DATA_DIRECTORY = os.environ.get(
    "DAILY_BRIEF_DATA_DIRECTORY", "/daily-briefs/data"
)

# An internal endpoint without its token answers 404.
REIMPORT_ARTICLES_TOKEN = os.environ.get("REIMPORT_ARTICLES_TOKEN", "")
DAILY_BRIEF_PUBLISH_TOKEN = os.environ.get("DAILY_BRIEF_PUBLISH_TOKEN", "")

# The owner's passkeys and sessions, and the address they belong to.
AUTH_DB = Path(__file__).parent.joinpath(
    "instance", "owner-dev.sqlite" if _is_dev else "owner.sqlite"
)
AUTH_ORIGIN = "https://localhost:8444" if _is_dev else "https://hanjie-chen.com"

# Flask refuses larger request bodies; briefs are the largest thing sent here.
MAX_CONTENT_LENGTH = 128 * 1024
