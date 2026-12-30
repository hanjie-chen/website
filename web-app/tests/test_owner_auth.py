"""End-to-end WebAuthn fixtures: a discoverable ES256 key and real signatures."""

import hashlib
import json
from datetime import datetime

import cbor2
import pytest
from bs4 import BeautifulSoup
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import bytes_to_base64url as b64

import app as site
import owner_auth as auth

RP = "hanjie-chen.com"
ORIGIN = f"https://{RP}"
DAY = auth.DAY


def post(client, path, **data):
    response = client.post(
        "/auth/" + path, base_url=ORIGIN, headers={"Origin": ORIGIN}, json=data
    )
    assert response.cache_control.no_store
    return response


def session(client):
    response = client.get("/auth/session", base_url=ORIGIN)
    assert response.cache_control.no_store
    return response.json


def grant(app, *flags):
    cli = app.test_cli_runner().invoke(args=["auth", "enroll", *flags])
    assert cli.exit_code == 0, cli.exception
    assert cli.output.startswith(ORIGIN + "/zh/#enroll=")
    return cli.output.strip().split("#enroll=")[1]


def digest(data):
    return hashlib.sha256(data).digest()


class Passkey:
    def __init__(self, index=1):
        self.secret = ec.derive_private_key(index, ec.SECP256R1())
        self.key_id = digest(bytes([index]))
        self.counter = 0

    def response(
        self,
        options,
        *,
        origin=ORIGIN,
        rp=RP,
        uv=True,
        cross=False,
        attachment="platform",
    ):
        creating = "user" in options
        client_data = json.dumps(
            {
                "type": "webauthn.create" if creating else "webauthn.get",
                "challenge": options["challenge"],
                "origin": origin,
                "crossOrigin": cross,
            }
        ).encode()
        self.counter += 1
        flags = 1 | (4 if uv else 0) | (64 if creating else 0)
        data = digest(rp.encode()) + bytes([flags]) + self.counter.to_bytes(4)
        body = {"clientDataJSON": b64(client_data)}
        if creating:
            self.handle = options["user"]["id"]
            point = self.secret.public_key().public_numbers()
            cose = cbor2.dumps(
                {1: 2, 3: -7, -1: 1, -2: point.x.to_bytes(32), -3: point.y.to_bytes(32)}
            )
            data += bytes(16) + len(self.key_id).to_bytes(2) + self.key_id + cose
            body["attestationObject"] = b64(
                cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": data})
            )
        else:
            signature = self.secret.sign(
                data + digest(client_data), ec.ECDSA(hashes.SHA256())
            )
            body.update(
                userHandle=self.handle,
                authenticatorData=b64(data),
                signature=b64(signature),
            )
        return {
            "id": b64(self.key_id),
            "rawId": b64(self.key_id),
            "type": "public-key",
            "response": body,
            "authenticatorAttachment": attachment,
        }

    def register(self, client, token):
        options = post(client, "register/options", name="iPhone", grant=token)
        assert options.status_code == 200
        assert options.json["authenticatorSelection"]["residentKey"] == "required"
        assert options.json["rp"]["id"] == RP
        return post(client, "register/finish", credential=self.response(options.json))

    def authenticate(self, client, purpose="login", target=None, **kwargs):
        options = post(client, "assert/options", purpose=purpose, id=target)
        assert options.status_code == 200
        assert options.json["userVerification"] == "required"
        assert not options.json.get("allowCredentials")
        return post(
            client, "assert/finish", credential=self.response(options.json, **kwargs)
        )


@pytest.fixture
def key(app, client):
    device = Passkey()
    assert device.register(client, grant(app)).status_code == 200
    return device


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    now = [1800000000]
    monkeypatch.setattr(auth, "_now", lambda: now[0])
    return now


def test_single_use_enrollment(app, client, clock):
    assert session(client) == {"keys": [], "authenticated": False, "temporary": False}
    assert (
        post(client, "register/options", name="x", grant="invalid").status_code == 403
    )
    expired = grant(app)
    clock[0] += 600
    assert post(client, "register/options", name="x", grant=expired).status_code == 403
    token = grant(app)
    assert Passkey().register(client, token).status_code == 200
    assert not session(client)["authenticated"]
    assert post(client, "register/options", name="x", grant=token).status_code == 403
    assert app.test_cli_runner().invoke(args=["auth", "enroll"]).exit_code != 0


@pytest.mark.parametrize(
    "origin", [None, "https://other.example", "https://sub.hanjie-chen.com"]
)
def test_csrf(client, origin):
    headers = {"Origin": origin} if origin else {}
    for path in (
        "assert/options",
        "assert/finish",
        "register/options",
        "register/finish",
        "logout",
    ):
        assert (
            client.post(
                "/auth/" + path, json={}, headers=headers, base_url=ORIGIN
            ).status_code
            == 403
        )


@pytest.mark.parametrize("path", ["assert%2Foptions", "assert/%6Fptions"])
def test_encoded_auth_path_rejected_before_creating_challenge(app, client, path):
    response = post(client, path, purpose="login")
    assert response.status_code == 400
    assert not app.config["AUTH_DB"].exists()


def test_path_check_only_applies_to_auth_paths(client):
    assert client.get("/auth%2Fsession", base_url=ORIGIN).status_code == 400
    assert client.get("/auth/session?q=a%20b", base_url=ORIGIN).status_code == 200
    assert client.get("/zh/%61bout", base_url=ORIGIN).status_code == 200


@pytest.mark.parametrize("uri, status", [("/auth/session", 200), (None, 400)])
def test_auth_requires_a_raw_uri(client, uri, status):
    response = client.get(
        "/auth/session",
        base_url=ORIGIN,
        environ_overrides={"RAW_URI": None, "REQUEST_URI": uri},
    )
    assert response.status_code == status


@pytest.mark.parametrize("attachment", ["cross-platform", None, "unknown"])
def test_temporary_session(client, key, clock, attachment):
    response = key.authenticate(client, attachment=attachment)
    assert response.json["temporary"]
    assert "Max-Age=36000;" in response.headers["Set-Cookie"]
    clock[0] += 10 * 3600 - 1
    assert session(client)["temporary"]
    clock[0] += 1
    assert not session(client)["authenticated"]


def test_platform_session(client, key, clock):
    result = key.authenticate(client)
    assert not result.json["temporary"]
    cookie = result.headers["Set-Cookie"]
    for attr in (
        "HttpOnly",
        "Secure",
        "SameSite=Lax",
        "Path=/",
        "Max-Age=7776000",
    ):
        assert attr in cookie
    for interval in (29, 29, 29, 2):
        clock[0] += interval * DAY
        assert session(client)["authenticated"]
    clock[0] += DAY
    assert not session(client)["authenticated"]
    key.authenticate(client)
    clock[0] += 30 * DAY
    assert not session(client)["authenticated"]


def test_owner_check_follows_the_session(client, key, clock):
    def check():
        response = client.get("/auth/owner", base_url=ORIGIN)
        assert response.cache_control.no_store
        return response.status_code

    assert check() == 401
    client.set_cookie(auth.SESSION, "forged", domain=RP, path="/")
    assert check() == 401
    key.authenticate(client)
    for _ in range(2):
        # Each check counts as activity, so the 30-day idle limit starts over.
        clock[0] += 29 * DAY
        assert check() == 204
    clock[0] += 30 * DAY
    assert check() == 401
    key.authenticate(client)
    assert check() == 204
    post(client, "logout")
    assert check() == 401


def test_logout_revokes_session_and_pending_grant(client, key):
    key.authenticate(client)
    token = client.get_cookie(auth.SESSION, domain=RP, path="/").value
    invite = key.authenticate(client, "add").json["grant"]
    assert post(client, "logout").status_code == 200
    client.set_cookie(auth.SESSION, token, domain=RP, path="/")
    assert not session(client)["authenticated"]
    assert post(client, "register/options", name="x", grant=invite).status_code == 403


def test_management_requires_fresh_proof_and_binds_session(app, client, key):
    assert post(client, "assert/options", purpose="add").status_code == 403
    key.authenticate(client)
    target = session(client)["keys"][0]["id"]
    assert key.authenticate(client, "delete", target).status_code == 409
    assert key.authenticate(client, "add", uv=False).status_code == 403
    token = key.authenticate(client, "add").json["grant"]
    other = app.test_client()
    key.authenticate(other)
    assert post(other, "register/options", name="x", grant=token).status_code == 403
    second = Passkey(2)
    assert second.register(client, token).status_code == 200
    assert len(session(client)["keys"]) == 2
    assert second.authenticate(client, "delete", target).status_code == 200
    assert not session(other)["authenticated"]
    assert not session(client)["authenticated"]
    assert key.authenticate(client).status_code == 403
    assert second.authenticate(client).status_code == 200


def test_console_add_preserves_keys_sessions_and_pending_sign_in(app, client, key):
    assert key.authenticate(client).status_code == 200
    original = session(client)["keys"]
    other = app.test_client()
    options = post(other, "assert/options", purpose="login").json
    pc = app.test_client()
    token = grant(app, "--add")
    assert session(client)["authenticated"]
    second = Passkey(2)
    assert second.register(pc, token).status_code == 200
    assert not session(pc)["authenticated"]
    assert post(pc, "register/options", name="PC", grant=token).status_code == 403
    keys = session(client)["keys"]
    assert len(keys) == 2
    assert keys[:1] == original
    assert (
        post(other, "assert/finish", credential=key.response(options)).status_code
        == 200
    )
    assert second.authenticate(pc).status_code == 200


def test_console_add_requires_existing_key_and_excludes_recovery(app, client):
    runner = app.test_cli_runner()
    assert runner.invoke(args=["auth", "enroll", "--add"]).exit_code != 0
    key = Passkey()
    key.register(client, grant(app))
    key.authenticate(client)
    conflict = runner.invoke(args=["auth", "enroll", "--add", "--recover"])
    assert conflict.exit_code == 2
    assert session(client)["authenticated"]


def test_console_add_expires_and_supersedes_older_requests(app, client, key, clock):
    expired = grant(app, "--add")
    clock[0] += 600
    assert post(client, "register/options", name="PC", grant=expired).status_code == 403
    unused = grant(app, "--add")
    token = grant(app, "--add")
    assert post(client, "register/options", name="PC", grant=unused).status_code == 403
    options = post(client, "register/options", name="PC", grant=token).json
    current = grant(app, "--add")
    pc = Passkey(2)
    assert (
        post(client, "register/finish", credential=pc.response(options)).status_code
        == 403
    )
    assert pc.register(client, current).status_code == 200


@pytest.mark.parametrize("mode", ["settings", "--add", "--recover"])
def test_only_recovery_allows_replacing_an_existing_passkey(app, client, key, mode):
    if mode == "settings":
        key.authenticate(client)
        token = key.authenticate(client, "add").json["grant"]
    else:
        token = grant(app, mode)

    options = post(client, "register/options", name="iPhone", grant=token).json
    assert options["user"]["id"] == key.handle
    excluded = [item["id"] for item in options.get("excludeCredentials", [])]
    assert excluded == ([] if mode == "--recover" else [b64(key.key_id)])


def test_recovery(app, client, key):
    key.authenticate(client)
    token = grant(app, "--recover")
    assert not session(client)["authenticated"]
    replacement = Passkey(2)
    assert replacement.register(client, token).status_code == 200
    assert key.authenticate(client).status_code == 403
    assert replacement.authenticate(client).status_code == 200


@pytest.mark.parametrize(
    "change",
    [
        {"uv": False},
        {"origin": "https://fake.example"},
        {"rp": "fake.example"},
        {"cross": True},
    ],
)
def test_verification_required(app, client, change):
    opt = post(client, "register/options", name="x", grant=grant(app)).json
    key = Passkey()
    assert (
        post(
            client, "register/finish", credential=key.response(opt, **change)
        ).status_code
        == 403
    )
    assert key.register(client, grant(app)).status_code == 200
    assert key.authenticate(client, **change).status_code == 403
    assert not session(client)["authenticated"]


def test_challenge_binding_and_replay(app, client, key, clock):
    def signed():
        return key.response(post(client, "assert/options", purpose="login").json)

    def finish(body, browser=client):
        return post(browser, "assert/finish", credential=body).status_code

    first = signed()
    assert finish(first, app.test_client()) == 403
    clock[0] += auth.FLOW_TTL
    assert finish(first) == 403
    current = signed()
    assert finish(first) == 403
    assert finish(current) == 200
    assert finish(current) == 403
    broken = signed()
    broken["response"]["signature"] = b64(b"invalid")
    assert finish(broken) == 403
    wrong = signed()
    wrong["response"]["userHandle"] = b64(b"unknown")
    assert finish(wrong) == 403


def test_bad_requests_never_enroll_or_login(client):
    assert post(client, "assert/options", purpose="unknown").status_code == 400
    assert post(client, "register/options", name="", grant="x").status_code == 400
    assert post(client, "register/finish", credential={}).status_code == 403
    post(client, "assert/options", purpose="login")
    assert post(client, "assert/finish", credential={}).status_code == 403
    assert post(client, "assert/finish", credential=None).status_code == 400
    assert not session(client)["authenticated"]


def test_homepage_adds_the_name_and_server_for_the_owner(client, key, monkeypatch):
    def brief_of(page):
        return page.text.split('class="home-sheet home-brief"')[1].split("</section>")[
            0
        ]

    monkeypatch.setattr(site, "_console_now", lambda: datetime(2026, 12, 18, 10))
    for lang, greeting, containers in (
        ("zh", "早上好，hanjie。", "4 个容器"),
        ("en", "Good morning, hanjie.", "4 containers"),
    ):
        guest = client.get(f"/{lang}/", base_url=ORIGIN)
        assert "data-server" not in guest.text
        assert "hanjie.</h1>" not in guest.text and "hanjie。</h1>" not in guest.text
        assert "data-report" not in guest.text
        assert key.authenticate(client).status_code == 200
        owner = client.get(f"/{lang}/", base_url=ORIGIN)
        assert owner.headers["Cache-Control"] == "private, no-store"
        assert f">{greeting}</h1>" in owner.text
        assert "data-server" in owner.text
        assert "data-report" in owner.text
        assert f">{containers}</button>" in owner.text
        # Both read the same brief.
        assert brief_of(owner) == brief_of(guest)
        for page in (guest, owner):
            assert "data-site-command hidden" in page.text
            assert "data-auth-actions hidden" in page.text
            assert "/static/passkeys.js?v=" in page.text
            assert "/static/css/passkeys.css?v=" in page.text
            # The HTML never discloses credentials, even when a session is valid.
            assert "iPhone" not in page.text
        assert session(client)["keys"][0]["name"] == "iPhone"
        assert post(client, "logout").status_code == 200
        # The head differs in every response, by the nonce of its script.
        again = client.get(f"/{lang}/", base_url=ORIGIN)
        assert again.text.partition("<body")[2] == guest.text.partition("<body")[2]


@pytest.mark.parametrize(
    ("hour", "minute", "phase", "greeting", "line"),
    [
        (4, 59, "night", "晚安", "今天辛苦了。"),
        (5, 0, "morning", "早上好", None),
        (9, 59, "morning", "早上好", None),
        (10, 0, "day", "早上好", None),
        (18, 29, "day", "晚上好", None),
        (18, 30, "evening", "晚上好", "10 点以前，都是你的。"),
        (21, 29, "evening", "晚上好", "10 点以前，都是你的。"),
        (21, 30, "closing", "晚上好", "挑个喜欢的，给今晚收个尾吧。"),
        (21, 59, "closing", "晚上好", "挑个喜欢的，给今晚收个尾吧。"),
        (22, 0, "night", "晚安", "今天辛苦了。"),
    ],
)
def test_homepage_puts_the_owner_before_the_server(
    client, key, monkeypatch, hour, minute, phase, greeting, line
):
    monkeypatch.setattr(
        site, "_console_now", lambda: datetime(2026, 12, 18, hour, minute)
    )

    def home():
        page = client.get("/zh/", base_url=ORIGIN).text
        return BeautifulSoup(page, "html.parser").select_one(".home")

    guest = home()
    assert guest["data-phase"] == "day"
    assert not guest.select(".home-top p, .home-rest")
    assert "晚安" not in guest.text

    assert key.authenticate(client).status_code == 200
    owner = home()
    assert owner["data-phase"] == phase
    assert owner.h1.text == f"{greeting}，hanjie。"
    said = owner.select_one(".home-top p:not([data-report])")
    assert (said and said.text) == line
    # By day her report stands beside the greeting, in the evening below it; from the
    # last half hour until mid-morning she keeps quiet about the server.
    assert bool(owner.select(".home-top [data-report]")) == (phase == "day")
    assert bool(owner.select(".home-top + [data-report]")) == (phase == "evening")
    # At night the sheets wait behind one line, still there to be opened.
    assert len(owner.select("details.home-rest > .home-sheet")) == (
        2 if phase == "night" else 0
    )
    assert len(owner.select(".home-sheet")) == 2


def test_server_numbers_are_for_the_owner_only(client, key, monkeypatch):
    monkeypatch.setattr(site, "read_server_status", lambda: {"memory": "private"})

    def read():
        response = client.get("/api/server", base_url=ORIGIN)
        assert response.headers["Cache-Control"] == "private, no-store"
        return response

    assert (read().status_code, read().json) == (401, {"error": "denied"})
    client.set_cookie(auth.SESSION, "forged", domain=RP, path="/")
    assert read().status_code == 401
    key.authenticate(client)
    assert (read().status_code, read().json) == (200, {"memory": "private"})
    post(client, "logout")
    assert read().status_code == 401
