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

# Where the notes are written. The token lets the owner edit them on the site; the
# pages say so when it is missing.
KNOWLEDGE_BASE_REPOSITORY = "hanjie-chen/knowledge-base"
KNOWLEDGE_BASE_BRANCH = "main"
KNOWLEDGE_BASE_TOKEN = os.environ.get("KNOWLEDGE_BASE_TOKEN", "")

# The owner's passkeys and sessions, and the address they belong to.
AUTH_DB = Path(__file__).parent.joinpath(
    "instance", "owner-dev.sqlite" if _is_dev else "owner.sqlite"
)
AUTH_ORIGIN = "https://localhost:8444" if _is_dev else "https://hanjie-chen.com"

# Flask refuses larger request bodies; briefs and edited notes are the largest things
# sent here. The longest note takes a third of this.
MAX_CONTENT_LENGTH = 128 * 1024
