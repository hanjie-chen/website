"""The knowledge base on GitHub, read and written one note at a time.

GitHub holds the only original. The site's own copy is a mirror that every sync
resets, so an edit is a commit made there, and the site follows as after any push.
"""

import base64
import json
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from flask import current_app

from notes.store import git_blob_sha

# Two requests at most follow each other, well within Cloudflare's and Gunicorn's limits.
TIMEOUT_SECONDS = 15


class GitHubError(Exception):
    """GitHub did not do what was asked; the reason is one the page can explain.

    unconfigured  the site has no token
    token         the token is wrong, expired or may not write
    missing       there is no such note any more
    conflict      the note has changed since it was opened
    busy          GitHub refused for now
    unreachable   no usable answer
    """

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _refusal(method: str, error: HTTPError) -> str:
    if error.code == 401:
        return "token"
    if error.code == 403:
        limited = error.headers.get("x-ratelimit-remaining") == "0"
        return "busy" if limited or error.headers.get("retry-after") else "token"
    if error.code == 404:
        # What GitHub also answers to a write the token does not allow.
        return "missing" if method == "GET" else "token"
    return "busy" if error.code in (409, 422, 429) else "unreachable"


def _contents(method: str, path: str, change: dict | None = None) -> dict:
    """Call GitHub's Contents API for one file of the knowledge base."""
    token = current_app.config["KNOWLEDGE_BASE_TOKEN"]
    if not token:
        raise GitHubError("unconfigured")
    repository = current_app.config["KNOWLEDGE_BASE_REPOSITORY"]
    branch = current_app.config["KNOWLEDGE_BASE_BRANCH"]
    address = f"https://api.github.com/repos/{repository}/contents/{quote(path)}"
    if change is None:
        address += f"?ref={quote(branch)}"
        body = None
    else:
        body = json.dumps({**change, "branch": branch}).encode()
    call = Request(
        address,
        data=body,
        method=method,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "website",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urlopen(call, timeout=TIMEOUT_SECONDS) as answer:
            return json.load(answer)
    except HTTPError as error:
        current_app.logger.warning(
            "GitHub answered %s to %s %s", error.code, method, path
        )
        raise GitHubError(_refusal(method, error)) from error
    except (URLError, HTTPException, OSError, ValueError) as error:
        current_app.logger.warning("GitHub: %s %s failed: %s", method, path, error)
        raise GitHubError("unreachable") from error


def read_file(path: str) -> tuple[str, str]:
    """Return a file's text and its blob SHA."""
    file = _contents("GET", path)
    return base64.b64decode(file["content"]).decode("utf-8"), file["sha"]


def delete_file(path: str, shown_sha: str) -> None:
    """Commit a file's deletion, unless it is no longer the one that was shown."""
    change = {"message": f"Delete {path} on the website", "sha": shown_sha}
    try:
        _contents("DELETE", path, change)
    except GitHubError as refusal:
        try:
            _text, current_sha = read_file(path)
        except GitHubError as absence:
            # Gone is what was asked for, also when only the answer was lost.
            if absence.reason == "missing":
                return
            raise refusal from None
        if current_sha != shown_sha:
            raise GitHubError("conflict") from refusal
        raise


def write_file(path: str, text: str, opened_sha: str) -> str:
    """Commit a file's new text and return its new blob SHA.

    GitHub refuses when the file is no longer the one that was opened, so a change
    made elsewhere is never overwritten. Without an opened SHA the file is new, and
    GitHub refuses when there is one already.
    """
    data = text.encode("utf-8")
    new_sha = git_blob_sha(data)
    if new_sha == opened_sha:
        return new_sha
    change = {
        "message": f"{'Edit' if opened_sha else 'Add'} {path} on the website",
        "content": base64.b64encode(data).decode(),
    }
    if opened_sha:
        change["sha"] = opened_sha
    try:
        _contents("PUT", path, change)
    except GitHubError as refusal:
        # Look at what is there now: the commit may have been made although its
        # answer was lost, and a refusal does not say whether the note has changed.
        try:
            _text, current_sha = read_file(path)
        except GitHubError as absence:
            if opened_sha or absence.reason != "missing":
                raise
            raise refusal from None
        if current_sha == new_sha:
            return new_sha
        if current_sha != opened_sha:
            raise GitHubError("conflict") from refusal
        raise
    return new_sha
