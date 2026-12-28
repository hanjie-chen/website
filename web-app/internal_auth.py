"""The shared tokens other services send to the /internal/ endpoints."""

import hmac

from flask import abort, current_app, request


def require_token(setting: str, header: str) -> None:
    """Turn the request away unless its header holds the token in this setting."""
    expected = current_app.config[setting]
    if not expected:
        # Without a token the endpoint does not exist.
        abort(404)
    # Compare bytes in constant time: compare_digest rejects non-ASCII str, which
    # would turn a malformed header into a 500 instead of a 403.
    if not hmac.compare_digest(
        request.headers.get(header, "").encode(), expected.encode()
    ):
        abort(403)
