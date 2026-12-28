"""One owner, discoverable WebAuthn credentials and revocable browser sessions."""

import hashlib
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import click
from flask import Blueprint, abort, current_app, g, jsonify, request
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import (
    options_to_json_dict,
    parse_authentication_credential_json,
    parse_client_data_json,
    parse_registration_credential_json,
)
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

auth = Blueprint("auth", __name__, url_prefix="/auth")
DAY = 86400
FLOW_TTL = 300
# Site-wide, because Nginx also checks the session in front of the log panel. Lax,
# because browsers drop a Strict cookie when another site or app opens a page here.
SESSION = "__Host-owner"
FLOW = "__Host-ceremony"
COOKIE = {"secure": True, "httponly": True, "samesite": "Lax", "path": "/"}
UV = UserVerificationRequirement.REQUIRED


def init_auth(app, dev):
    app.config.update(
        AUTH_DB=Path(app.instance_path)
        / ("owner-dev.sqlite" if dev else "owner.sqlite"),
        AUTH_ORIGIN="https://localhost:8444" if dev else "https://hanjie-chen.com",
    )
    app.register_blueprint(auth)


def _now():
    return int(time.time())


def _digest(token):
    return hashlib.sha256(token.encode()).digest()


@contextmanager
def _transaction():
    # The note importer is free to drop/recreate its own database. Keep owner
    # data separate, and serialize one-use transitions across Gunicorn workers.
    path = current_app.config["AUTH_DB"]
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.touch(mode=0o600)
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
            PRAGMA foreign_keys = ON;
            BEGIN IMMEDIATE;
            CREATE TABLE IF NOT EXISTS keys (
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                credential BLOB NOT NULL UNIQUE, public_key BLOB NOT NULL,
                counter INTEGER NOT NULL, created INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS owner (
                id INTEGER PRIMARY KEY CHECK (id=1), handle BLOB NOT NULL
            );
            INSERT OR IGNORE INTO owner VALUES (1, randomblob(32));
            CREATE TABLE IF NOT EXISTS sessions (
                token BLOB PRIMARY KEY, key_id INTEGER NOT NULL REFERENCES keys(id) ON DELETE CASCADE,
                temporary INTEGER NOT NULL, expires INTEGER NOT NULL, last_seen INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS pending (
                token BLOB PRIMARY KEY, purpose TEXT NOT NULL, expires INTEGER NOT NULL,
                session BLOB REFERENCES sessions(token) ON DELETE CASCADE,
                challenge BLOB, name TEXT, target INTEGER
            );
        """)
        now = _now()
        db.execute(
            "DELETE FROM sessions WHERE expires<=? OR last_seen<=?",
            (now, now - 30 * DAY),
        )
        db.execute("DELETE FROM pending WHERE expires<=?", (now,))
        yield db
        db.commit()


def _handle(db):
    return db.execute("SELECT handle FROM owner").fetchone()[0]


def _issue(
    db, purpose, *, session=None, challenge=None, name=None, target=None, ttl=FLOW_TTL
):
    token = secrets.token_urlsafe(32)
    db.execute(
        "INSERT INTO pending VALUES (?,?,?,?,?,?,?)",
        (_digest(token), purpose, _now() + ttl, session, challenge, name, target),
    )
    return token


@auth.cli.command("enroll")
@click.option(
    "--add", is_flag=True, help="Add a key and keep existing keys and sessions."
)
@click.option(
    "--recover",
    is_flag=True,
    help="Replace all existing keys on successful enrollment.",
)
def enroll(add, recover):
    """Print a private one-use link for the owner at the server console."""
    if add and recover:
        raise click.UsageError("Choose either --add or --recover.")
    with _transaction() as db:
        enrolled = db.execute("SELECT 1 FROM keys LIMIT 1").fetchone()
        if add and not enrolled:
            raise click.ClickException(
                "For the first key, run auth enroll without --add."
            )
        if enrolled and not (add or recover):
            raise click.ClickException(
                "Already enrolled. Add a key in Settings or run auth enroll --add."
            )
        if recover:
            db.execute("DELETE FROM pending")
            db.execute("DELETE FROM sessions")
        else:
            # Supersede console links and their in-progress registrations only.
            db.execute(
                "DELETE FROM pending WHERE session IS NULL "
                "AND purpose IN ('enroll','recover','register','replace')"
            )
        grant = _issue(db, "recover" if recover else "enroll", ttl=600)
    click.echo(f"{current_app.config['AUTH_ORIGIN']}/zh/#enroll={grant}")


@auth.before_request
def check_request():
    # Flask decodes paths that Cloudflare's exact rate-limit rule may not match.
    uri = request.environ.get("RAW_URI") or request.environ.get("REQUEST_URI")
    if not uri or "%" in uri.partition("?")[0]:
        abort(400)
    if request.method == "POST":
        if request.headers.get("Origin") != current_app.config["AUTH_ORIGIN"]:
            abort(403)
        g.body = request.get_json(silent=True)
        if not isinstance(g.body, dict):
            abort(400)
    g.session_token = _digest(request.cookies.get(SESSION, ""))


@auth.after_request
def no_store(response):
    response.headers["Cache-Control"] = "private, no-store"
    return response


@auth.errorhandler(400)
@auth.errorhandler(401)
@auth.errorhandler(403)
@auth.errorhandler(409)
def denied(error):
    return {"error": "denied"}, error.code


def _session(db):
    return db.execute(
        "SELECT * FROM sessions WHERE token=?", (g.session_token,)
    ).fetchone()


def _use_session(db):
    """Return the caller's live session, counting this request as activity."""
    return db.execute(
        "UPDATE sessions SET last_seen=? WHERE token=? RETURNING *",
        (_now(), g.session_token),
    ).fetchone()


def owner_signed_in():
    """Tell any route whether the request comes from the signed-in owner."""
    token = request.cookies.get(SESSION)
    if not token:
        return False
    g.session_token = _digest(token)
    with _transaction() as db:
        return _use_session(db) is not None


@auth.get("/owner")
def owner_check():
    """Answer Nginx's auth_request: 204 for the signed-in owner, 401 otherwise."""
    if not owner_signed_in():
        abort(401)
    return "", 204


@auth.get("/session")
def session_status():
    guest = {"authenticated": False, "temporary": False, "keys": []}
    if not request.cookies.get(SESSION):
        return guest
    with _transaction() as db:
        session = _use_session(db)
        if not session:
            return guest
        keys = db.execute("SELECT id,name,created FROM keys ORDER BY id")
        return {
            "authenticated": True,
            "temporary": bool(session["temporary"]),
            "keys": [dict(k) for k in keys],
        }


@auth.post("/logout")
def logout():
    with _transaction() as db:
        db.execute("DELETE FROM sessions WHERE token=?", (g.session_token,))
        db.execute(
            "DELETE FROM pending WHERE token=?",
            (_digest(request.cookies.get(FLOW, "")),),
        )
    response = jsonify(ok=True)
    for name in (SESSION, FLOW):
        response.delete_cookie(name, **COOKIE)
    return response


def _options(options, token):
    response = jsonify(options_to_json_dict(options))
    response.set_cookie(FLOW, token, max_age=FLOW_TTL, **COOKIE)
    return response


def _consume(db, token, purposes):
    row = db.execute(
        "DELETE FROM pending WHERE token=? RETURNING *", (_digest(token),)
    ).fetchone()
    if not row or row["purpose"] not in purposes:
        abort(403)
    if row["session"] is not None and row["session"] != g.session_token:
        abort(403)
    return row


def _rp_id():
    return urlsplit(current_app.config["AUTH_ORIGIN"]).hostname


@auth.post("/register/options")
def register_options():
    grant, name = g.body.get("grant"), g.body.get("name")
    if (
        not isinstance(grant, str)
        or not isinstance(name, str)
        or not 0 < len(name.strip()) <= 64
        or not name.strip().isprintable()
    ):
        abort(400)
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", grant):
        abort(403)
    with _transaction() as db:
        invite = _consume(db, grant, ("enroll", "recover", "grant"))
        recover = invite["purpose"] == "recover"
        excluded = []
        if not recover:
            excluded = [
                PublicKeyCredentialDescriptor(id=r[0])
                for r in db.execute("SELECT credential FROM keys")
            ]
        options = generate_registration_options(
            rp_id=_rp_id(),
            rp_name="hanjie site",
            user_name="hanjie",
            user_id=_handle(db),
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.REQUIRED,
                require_resident_key=True,
                user_verification=UV,
            ),
            exclude_credentials=excluded,
        )
        token = _issue(
            db,
            "replace" if recover else "register",
            challenge=options.challenge,
            name=name.strip(),
            session=invite["session"],
        )
    return _options(options, token)


@auth.post("/assert/options")
def assertion_options():
    purpose = g.body.get("purpose")
    if purpose not in ("login", "add", "delete"):
        abort(400)
    with _transaction() as db:
        target = None
        if purpose != "login" and not _session(db):
            abort(403)
        if purpose == "delete":
            target = g.body.get("id")
            if type(target) is not int or not 0 < target < 2**63:
                abort(400)
        if purpose == "login":
            # Bound anonymous pending state even under repeated abandoned prompts.
            db.execute(
                "DELETE FROM pending WHERE rowid IN ("
                "SELECT rowid FROM pending WHERE purpose='login' "
                "ORDER BY rowid DESC LIMIT -1 OFFSET 255)"
            )
        options = generate_authentication_options(rp_id=_rp_id(), user_verification=UV)
        token = _issue(
            db,
            purpose,
            session=None if purpose == "login" else g.session_token,
            challenge=options.challenge,
            target=target,
        )
    return _options(options, token)


def _verify(db, flow, *, registering):
    data = g.body.get("credential")
    if not isinstance(data, dict):
        abort(400)
    # The optional client hint is not part of the signed result. Do not
    # reject a valid signature if a browser reports a new attachment type.
    data = data.copy()
    data.pop("authenticatorAttachment", None)
    expected = {
        "expected_rp_id": _rp_id(),
        "expected_origin": current_app.config["AUTH_ORIGIN"],
        "expected_challenge": flow["challenge"],
        "require_user_verification": True,
    }
    try:
        if registering:
            cred = parse_registration_credential_json(data)
        else:
            cred = parse_authentication_credential_json(data)
        if parse_client_data_json(cred.response.client_data_json).cross_origin:
            abort(403)
        if registering:
            result = verify_registration_response(credential=cred, **expected)
            if result.credential_id != cred.raw_id:
                abort(403)
            return result
        key = db.execute(
            "SELECT * FROM keys WHERE credential=?", (cred.raw_id,)
        ).fetchone()
        if not key or cred.response.user_handle != _handle(db):
            abort(403)
        result = verify_authentication_response(
            credential=cred,
            credential_public_key=key["public_key"],
            credential_current_sign_count=key["counter"],
            **expected,
        )
    except (
        WebAuthnException,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        OverflowError,
    ):
        abort(403)
    db.execute(
        "UPDATE keys SET counter=? WHERE id=?", (result.new_sign_count, key["id"])
    )
    return key["id"]


@auth.post("/register/finish")
def register_finish():
    with _transaction() as db:
        flow = _consume(db, request.cookies.get(FLOW, ""), ("register", "replace"))
        result = _verify(db, flow, registering=True)
        if db.execute(
            "SELECT 1 FROM keys WHERE credential=?", (result.credential_id,)
        ).fetchone():
            abort(409)
        if flow["purpose"] == "replace":
            db.execute("DELETE FROM pending")
            db.execute("DELETE FROM keys")
        db.execute(
            "INSERT INTO keys(name,credential,public_key,counter,created) VALUES(?,?,?,?,?)",
            (
                flow["name"],
                result.credential_id,
                result.credential_public_key,
                result.sign_count,
                _now(),
            ),
        )
    return {"ok": True}


def _login(db, key_id):
    # Attachment is a browser hint, not signed evidence of device ownership.
    temporary = g.body["credential"].get("authenticatorAttachment") != "platform"
    ttl = DAY if temporary else 90 * DAY
    token = secrets.token_urlsafe(32)
    now = _now()
    db.execute("DELETE FROM sessions WHERE token=?", (g.session_token,))
    db.execute(
        "INSERT INTO sessions VALUES(?,?,?,?,?)",
        (_digest(token), key_id, temporary, now + ttl, now),
    )
    response = jsonify(ok=True, temporary=temporary)
    response.set_cookie(SESSION, token, max_age=ttl, **COOKIE)
    return response


@auth.post("/assert/finish")
def assertion_finish():
    with _transaction() as db:
        flow = _consume(db, request.cookies.get(FLOW, ""), ("login", "add", "delete"))
        key_id = _verify(db, flow, registering=False)
        if flow["purpose"] == "login":
            return _login(db, key_id)
        if flow["purpose"] == "add":
            return {"grant": _issue(db, "grant", session=g.session_token)}
        if db.execute("SELECT count(*) FROM keys").fetchone()[0] <= 1:
            abort(409)
        if not db.execute("DELETE FROM keys WHERE id=?", (flow["target"],)).rowcount:
            abort(409)
    return {"ok": True}
