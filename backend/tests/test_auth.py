"""Sign-in: startup checks, single-account login, OAuth, access tokens and refresh-token families."""

import base64
import hashlib
import json
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
import pytest_asyncio
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from structlog.testing import capture_logs

from app.core.auth import oauth, refresh_store, single_user
from app.core.auth.config_check import check_auth_config
from app.core.auth.tokens import ISSUER, issue_access_token, signing_key
from app.core.config import settings
from main import app

BACKEND_DIR = Path(__file__).resolve().parent.parent
FRONTEND = "http://localhost:5173"
EMAIL = "owner@example.com"
PASSWORD = "test-password"
GOOGLE_DISCOVERY = "https://accounts.google.com/.well-known/openid-configuration"
CLIENT_ID = "test-client.apps.googleusercontent.com"
CLIENT_SECRET = "test-client-secret"
PROVIDER_CODE = "provider-code-123"
DISCOVERY_DOC = {
    "issuer": "https://accounts.google.com",
    "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
    "token_endpoint": "https://oauth2.googleapis.com/token",
    "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs",
}
RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class Clock:
    """A settable clock for the modules' time functions."""

    def __init__(self):
        self.offset = 0.0

    def advance(self, seconds: float) -> None:
        self.offset += seconds


class Provider:
    """A stubbed OIDC provider: discovery, token endpoint and JWKS."""

    def __init__(self):
        self.down = False
        self.discovery: httpx.Response | None = None
        self.token_error: str | None = None
        self.nonce: str | None = None
        self.claims: dict = {}
        self.token_requests: list[dict] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == GOOGLE_DISCOVERY:
            if self.down:
                raise httpx.ConnectError("connection refused", request=request)
            return self.discovery or httpx.Response(200, json=DISCOVERY_DOC)
        if url == DISCOVERY_DOC["token_endpoint"]:
            self.token_requests.append({k: v[0] for k, v in parse_qs(request.content.decode()).items()})
            if self.token_error:
                return httpx.Response(401, json={"error": self.token_error})
            return httpx.Response(200, json={"access_token": "provider-access", "token_type": "Bearer",
                                             "id_token": self.id_token()})
        if url == DISCOVERY_DOC["jwks_uri"]:
            jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(RSA_KEY.public_key()))
            return httpx.Response(200, json={"keys": [{**jwk, "kid": "test-key", "alg": "RS256", "use": "sig"}]})
        return httpx.Response(404)

    def id_token(self) -> str:
        now = int(time.time())
        claims = {
            "iss": DISCOVERY_DOC["issuer"], "aud": CLIENT_ID, "sub": "google-user-1", "iat": now, "exp": now + 300,
            "email": "Alice@Example.com", "email_verified": True, "nonce": self.nonce,
        }
        claims.update(self.claims)
        claims = {k: v for k, v in claims.items() if v is not None}
        return jwt.encode(claims, RSA_KEY, algorithm="RS256", headers={"kid": "test-key"})


@pytest.fixture(autouse=True)
def fresh_auth_state(monkeypatch, tmp_path):
    """Own config file, frontend origin and empty in-memory auth state for each test."""
    monkeypatch.setattr(settings, "CONFIG_PATH", str(tmp_path / "config.json"))
    monkeypatch.setattr(settings, "CORS_ORIGINS", FRONTEND)
    monkeypatch.setattr(settings, "AUTH_PROVIDER", "single")
    monkeypatch.setattr(settings, "SINGLE_USER_EMAIL", EMAIL)
    monkeypatch.setattr(settings, "SINGLE_USER_PASSWORD", PASSWORD)
    monkeypatch.setattr(settings, "OAUTH_REDIRECT_URI", None)
    monkeypatch.setattr(single_user, "_failures", {})
    monkeypatch.setattr(oauth, "_codes", {})
    monkeypatch.setattr(oauth, "_discovery", None)


@pytest.fixture
def clock(monkeypatch) -> Clock:
    """Moves the refresh store, failure counter and one-time codes forward in time."""
    clock = Clock()
    real_now = refresh_store._now
    monkeypatch.setattr(refresh_store, "_now", lambda: real_now() + timedelta(seconds=clock.offset))
    monkeypatch.setattr(single_user, "_clock", lambda: time.monotonic() + clock.offset)
    monkeypatch.setattr(oauth, "_clock", lambda: time.monotonic() + clock.offset)
    return clock


@pytest.fixture
def provider(monkeypatch) -> Provider:
    """OAuth mode against the stubbed Google."""
    stub = Provider()
    monkeypatch.setattr(settings, "AUTH_PROVIDER", "oauth")
    monkeypatch.setattr(settings, "OAUTH_CLIENT_ID", CLIENT_ID)
    monkeypatch.setattr(settings, "OAUTH_CLIENT_SECRET", CLIENT_SECRET)
    monkeypatch.setattr(settings, "OAUTH_DISCOVERY_URL", GOOGLE_DISCOVERY)
    monkeypatch.setattr(oauth, "_transport", httpx.MockTransport(stub.handle))
    return stub


@pytest_asyncio.fixture
async def web():
    """API client with the real login (no conftest override)."""
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://localhost:8000"
    ) as client:
        yield client


async def call(web: AsyncClient, method: str, path: str, cookies: dict | None = None, **kwargs) -> httpx.Response:
    """One request carrying exactly the given cookies (the client's own jar is emptied)."""
    web.cookies.clear()
    headers = kwargs.pop("headers", {})
    if cookies:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
    resp = await web.request(method, path, headers=headers, **kwargs)
    web.cookies.clear()
    return resp


def set_cookie(resp: httpx.Response, name: str) -> str | None:
    """The response's Set-Cookie header for this cookie."""
    return next((h for h in resp.headers.get_list("set-cookie") if h.startswith(f"{name}=")), None)


def cookie_value(resp: httpx.Response, name: str) -> str | None:
    """The value the response sets for this cookie."""
    header = set_cookie(resp, name)
    return header.split(";", 1)[0].split("=", 1)[1] if header else None


def cleared(resp: httpx.Response, name: str) -> bool:
    """True when the response deletes this cookie."""
    header = set_cookie(resp, name)
    return header is not None and "Max-Age=0" in header


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def login(web: AsyncClient, email: str = EMAIL, password: str = PASSWORD) -> httpx.Response:
    return await call(web, "POST", "/v1/auth/login", json={"email": email, "password": password})


async def refresh(web: AsyncClient, token: str) -> httpx.Response:
    return await call(web, "POST", "/v1/auth/refresh", cookies={"velora_refresh": token})


async def oauth_sign_in(web: AsyncClient, provider: Provider, state: str | None = None) -> httpx.Response:
    """Run /oauth/start and the provider's callback; returns the callback's response."""
    start = await call(web, "GET", "/v1/auth/oauth/start")
    query = parse_qs(urlparse(start.headers["location"]).query)
    provider.nonce = provider.nonce or query["nonce"][0]
    return await call(
        web, "GET", "/v1/auth/callback",
        params={"code": PROVIDER_CODE, "state": state or query["state"][0]},
        cookies={"velora_oauth": cookie_value(start, "velora_oauth")},
    )


def redirect_query(resp: httpx.Response) -> dict[str, str]:
    """The redirect target's query values."""
    return {k: v[0] for k, v in parse_qs(urlparse(resp.headers["location"]).query).items()}


def config_content() -> dict:
    return json.loads(Path(settings.CONFIG_PATH).read_text(encoding="utf-8"))


# ── startup ───────────────────────────────────────────────────────────────────

async def test_startup_requires_single_vars(monkeypatch):
    monkeypatch.setattr(settings, "SINGLE_USER_PASSWORD", "")
    with pytest.raises(RuntimeError, match="SINGLE_USER_PASSWORD is required when AUTH_PROVIDER=single"):
        await check_auth_config()
    monkeypatch.setattr(settings, "SINGLE_USER_PASSWORD", PASSWORD)
    monkeypatch.setattr(settings, "SINGLE_USER_EMAIL", "")
    with pytest.raises(RuntimeError, match="SINGLE_USER_EMAIL is required when AUTH_PROVIDER=single"):
        await check_auth_config()


async def test_startup_requires_oauth_vars(provider, monkeypatch):
    for name in ("OAUTH_CLIENT_ID", "OAUTH_CLIENT_SECRET", "OAUTH_DISCOVERY_URL"):
        with monkeypatch.context() as m:
            m.setattr(settings, name, "")
            with pytest.raises(RuntimeError, match=f"{name} is required when AUTH_PROVIDER=oauth"):
                await check_auth_config()
    monkeypatch.setattr(settings, "OAUTH_DISCOVERY_URL", "http://accounts.google.com/.well-known/openid-configuration")
    with pytest.raises(RuntimeError, match="https://"):
        await check_auth_config()


async def test_startup_invalid_provider(monkeypatch):
    monkeypatch.setattr(settings, "AUTH_PROVIDER", "oaut")
    with pytest.raises(RuntimeError, match='AUTH_PROVIDER must be "single" or "oauth", got "oaut"'):
        await check_auth_config()


async def test_startup_bad_discovery(provider, monkeypatch):
    without_jwks = {k: v for k, v in DISCOVERY_DOC.items() if k != "jwks_uri"}
    for answer in (
        httpx.Response(404),
        httpx.Response(200, text="<html>Sign in</html>"),
        httpx.Response(200, json=without_jwks),
    ):
        provider.discovery = answer
        monkeypatch.setattr(oauth, "_discovery", None)
        with pytest.raises(RuntimeError, match="doesn't point to an OpenID Connect discovery document"):
            await check_auth_config()


async def test_startup_discovery_unreachable(provider, web):
    provider.down = True
    with capture_logs() as logs:
        await check_auth_config()
    assert any(log["event"] == "auth.discovery_unreachable" for log in logs)

    provider.down = False
    resp = await call(web, "GET", "/v1/auth/oauth/start")
    assert resp.status_code == 302
    assert resp.headers["location"].startswith(DISCOVERY_DOC["authorization_endpoint"])


async def test_startup_warnings(provider, monkeypatch):
    with capture_logs() as logs:
        await check_auth_config()
    events = {log["event"]: log for log in logs}
    assert events["auth.redirect_uri"]["derived_from_request"] is True

    monkeypatch.setattr(settings, "OAUTH_REDIRECT_URI", "https://velora.example.com/v1/auth/callback")
    with capture_logs() as logs:
        await check_auth_config()
    events = {log["event"]: log for log in logs}
    assert events["auth.redirect_uri"]["redirect_uri"] == "https://velora.example.com/v1/auth/callback"


# ── OAuth configuration problems ──────────────────────────────────────────────

async def test_oauth_start_provider_down(provider, web):
    provider.down = True
    resp = await call(web, "GET", "/v1/auth/oauth/start")
    assert (resp.status_code, resp.headers["location"]) == (302, f"{FRONTEND}/sign-in?error=config")


async def test_oauth_callback_client_auth(provider, web):
    provider.token_error = "invalid_client"
    with capture_logs() as logs:
        resp = await oauth_sign_in(web, provider)
    assert resp.headers["location"] == f"{FRONTEND}/sign-in?error=config"
    assert any(log["event"] == "auth.oauth_failed" and log["case"] == "client_auth" for log in logs)


async def test_auth_config(web, monkeypatch):
    resp = await call(web, "GET", "/v1/auth/config")
    assert resp.json() == {"provider": "single", "provider_name": None}
    monkeypatch.setattr(settings, "AUTH_PROVIDER", "oauth")
    monkeypatch.setattr(settings, "OAUTH_PROVIDER_NAME", "Google")
    assert (await call(web, "GET", "/v1/auth/config")).json() == {"provider": "oauth", "provider_name": "Google"}
    monkeypatch.setattr(settings, "OAUTH_PROVIDER_NAME", None)
    assert (await call(web, "GET", "/v1/auth/config")).json() == {"provider": "oauth", "provider_name": None}


# ── single account ────────────────────────────────────────────────────────────

async def test_single_login_ok(web, db_schema):
    resp = await login(web, email="Owner@Example.COM")
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 900 and body["email"] == EMAIL
    header = set_cookie(resp, "velora_refresh")
    assert header is not None
    assert "HttpOnly" in header and "SameSite=lax" in header and "Path=/v1/auth" in header

    projects = await call(web, "GET", "/v1/projects", headers=bearer(body["access_token"]))
    assert projects.status_code == 200


async def test_single_login_wrong(web):
    resp = await login(web, password="wrong")
    assert (resp.status_code, resp.json()) == (401, {"detail": "That email and password don't match."})
    assert set_cookie(resp, "velora_refresh") is None


async def test_single_login_rate_limit(web):
    for _ in range(4):
        assert (await login(web, password="wrong")).status_code == 401
    assert (await login(web)).status_code == 200  # clears the count
    for _ in range(5):
        assert (await login(web, password="wrong")).status_code == 401
    resp = await login(web, password="wrong")
    assert (resp.status_code, resp.json()) == (429, {"detail": "Too many failed attempts. Try again in a few minutes."})


async def test_rate_limit_blocks_right_password(web, clock):
    for _ in range(5):
        await login(web, password="wrong")
    resp = await login(web)
    assert resp.status_code == 429
    assert "access_token" not in resp.json() and set_cookie(resp, "velora_refresh") is None

    clock.advance(15 * 60 + 1)
    assert (await login(web)).status_code == 200


async def test_email_lowercased(web, provider, db_schema, fake_storage, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_PROVIDER", "single")
    monkeypatch.setattr(settings, "SINGLE_USER_EMAIL", "Alice@Example.com")
    single_body = (await login(web, email="alice@example.com")).json()
    assert single_body["email"] == "alice@example.com"
    first = await call(web, "POST", "/v1/projects", json={"name": "From single"},
                       headers=bearer(single_body["access_token"]))
    assert first.status_code == 201

    monkeypatch.setattr(settings, "AUTH_PROVIDER", "oauth")
    callback = await oauth_sign_in(web, provider)  # the provider says Alice@Example.com
    oauth_body = (await call(web, "POST", "/v1/auth/exchange", json=redirect_query(callback))).json()
    assert oauth_body["email"] == "alice@example.com"
    second = await call(web, "POST", "/v1/projects", json={"name": "From Google"},
                        headers=bearer(oauth_body["access_token"]))

    listed = await call(web, "GET", "/v1/projects", headers=bearer(oauth_body["access_token"]))
    ids = {p["id"] for p in listed.json()["projects"]}
    assert {first.json()["id"], second.json()["id"]} <= ids


async def test_login_wrong_provider(web, provider, monkeypatch):
    assert (await login(web)).status_code == 404
    monkeypatch.setattr(settings, "AUTH_PROVIDER", "single")
    assert (await call(web, "GET", "/v1/auth/oauth/start")).status_code == 404


# ── access tokens ─────────────────────────────────────────────────────────────

async def test_access_token_expiry(web):
    now = int(time.time())

    def token(exp: int) -> str:
        claims = {"sub": EMAIL, "iat": now - 1000, "exp": exp, "iss": ISSUER, "typ": "access"}
        return jwt.encode(claims, signing_key(), algorithm="HS256")

    within_leeway = await call(web, "GET", "/v1/setup", headers=bearer(token(now - 5)))
    assert within_leeway.status_code != 401
    expired = await call(web, "GET", "/v1/setup", headers=bearer(token(now - 11)))
    assert (expired.status_code, expired.json()) == (401, {"detail": "Invalid or expired token"})

    good = issue_access_token(EMAIL)
    tampered = good[:-2] + ("AA" if not good.endswith("AA") else "BB")
    assert (await call(web, "GET", "/v1/setup", headers=bearer(tampered))).status_code == 401


# ── refresh tokens ────────────────────────────────────────────────────────────

async def test_refresh_rotates(web, clock):
    old = cookie_value(await login(web), "velora_refresh")
    resp = await refresh(web, old)
    assert resp.status_code == 200 and resp.json()["email"] == EMAIL
    new = cookie_value(resp, "velora_refresh")
    assert new and new != old

    clock.advance(31)
    assert (await refresh(web, old)).status_code == 401


async def test_refresh_grace_window(web, clock):
    first = cookie_value(await login(web), "velora_refresh")
    rotated = await refresh(web, first)
    second = cookie_value(rotated, "velora_refresh")

    clock.advance(1)
    again = await refresh(web, first)
    assert again.status_code == 200 and again.json()["access_token"]
    assert set_cookie(again, "velora_refresh") is None
    assert (await refresh(web, second)).status_code == 200


async def test_refresh_grace_window_repeat(web, clock):
    first = cookie_value(await login(web), "velora_refresh")
    second = cookie_value(await refresh(web, first), "velora_refresh")
    for _ in range(3):
        clock.advance(5)
        resp = await refresh(web, first)
        assert resp.status_code == 200 and set_cookie(resp, "velora_refresh") is None

    clock.advance(16)  # 31 s after the rotation
    assert (await refresh(web, first)).status_code == 401
    assert (await refresh(web, second)).status_code == 401


async def test_refresh_reuse_revokes_family(web, clock):
    first = cookie_value(await login(web), "velora_refresh")
    second = cookie_value(await refresh(web, first), "velora_refresh")
    clock.advance(31)
    with capture_logs() as logs:
        assert (await refresh(web, first)).status_code == 401
    assert any(log["event"] == "auth.refresh_reused" for log in logs)
    assert (await refresh(web, second)).status_code == 401


async def test_refresh_old_token_no_revoke(web, clock):
    first = cookie_value(await login(web), "velora_refresh")
    second = cookie_value(await refresh(web, first), "velora_refresh")
    third = cookie_value(await refresh(web, second), "velora_refresh")
    clock.advance(31)
    assert (await refresh(web, first)).status_code == 401
    assert (await refresh(web, third)).status_code == 200


async def test_refresh_concurrent_same_cookie():
    token = refresh_store.create(EMAIL)
    barrier = threading.Barrier(2)
    results = []

    def worker():
        barrier.wait()
        results.append(refresh_store.rotate(token))

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    new_tokens = [new for _, new in results]
    assert new_tokens.count(None) == 1  # one rotated, the other took the grace path
    family = next(iter(config_content()["refresh_tokens"].values()))
    rotated = next(t for t in new_tokens if t)
    assert family["current"] == hashlib.sha256(rotated.encode()).hexdigest()


async def test_refresh_store_one_entry_per_session():
    token = refresh_store.create(EMAIL)
    for _ in range(50):
        _, token = refresh_store.rotate(token)
    families = config_content()["refresh_tokens"]
    assert len(families) == 1
    assert set(next(iter(families.values()))) == {"email", "current", "previous", "expires_at", "rotated_at"}


async def test_refresh_expired(web, clock):
    token = cookie_value(await login(web), "velora_refresh")
    clock.advance(7 * 24 * 3600 + 1)
    resp = await refresh(web, token)
    assert (resp.status_code, resp.json()) == (401, {"detail": "Session expired"})
    assert cleared(resp, "velora_refresh")


async def test_logout(web):
    token = cookie_value(await login(web), "velora_refresh")
    resp = await call(web, "POST", "/v1/auth/logout", cookies={"velora_refresh": token})
    assert resp.status_code == 204 and cleared(resp, "velora_refresh")
    assert (await refresh(web, token)).status_code == 401
    assert (await call(web, "POST", "/v1/auth/logout")).status_code == 204


async def test_refresh_store_no_raw_token(clock):
    old = refresh_store.create(EMAIL)
    clock.advance(8 * 24 * 3600)
    new = refresh_store.create(EMAIL)
    text = Path(settings.CONFIG_PATH).read_text(encoding="utf-8")
    assert old not in text and new not in text
    families = config_content()["refresh_tokens"]
    assert len(families) == 1  # the expired session was pruned
    assert next(iter(families.values()))["current"] == hashlib.sha256(new.encode()).hexdigest()


# ── OAuth ─────────────────────────────────────────────────────────────────────

async def test_oauth_start(provider, web, monkeypatch):
    resp = await call(web, "GET", "/v1/auth/oauth/start")
    assert resp.status_code == 302
    assert resp.headers["location"].startswith(DISCOVERY_DOC["authorization_endpoint"])
    query = redirect_query(resp)
    assert query["response_type"] == "code" and query["client_id"] == CLIENT_ID
    assert query["scope"] == "openid email profile" and query["code_challenge_method"] == "S256"
    assert query["state"] and query["nonce"] and query["code_challenge"]
    assert query["redirect_uri"] == "http://localhost:8000/v1/auth/callback"
    assert set_cookie(resp, "velora_oauth") is not None

    monkeypatch.setattr(settings, "OAUTH_REDIRECT_URI", "https://velora.example.com/v1/auth/callback")
    resp = await call(web, "GET", "/v1/auth/oauth/start")
    assert redirect_query(resp)["redirect_uri"] == "https://velora.example.com/v1/auth/callback"


async def test_oauth_callback_success(provider, web):
    start = await call(web, "GET", "/v1/auth/oauth/start")
    challenge = redirect_query(start)["code_challenge"]
    query = redirect_query(start)
    provider.nonce = query["nonce"]
    resp = await call(
        web, "GET", "/v1/auth/callback", params={"code": PROVIDER_CODE, "state": query["state"]},
        cookies={"velora_oauth": cookie_value(start, "velora_oauth")},
    )
    assert resp.status_code == 302
    assert resp.headers["location"].startswith(f"{FRONTEND}/auth/complete?code=")
    assert cleared(resp, "velora_oauth")
    verifier = provider.token_requests[0]["code_verifier"]
    digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    assert digest == challenge

    code = redirect_query(resp)["code"]
    exchanged = await call(web, "POST", "/v1/auth/exchange", json={"code": code})
    assert exchanged.status_code == 200 and exchanged.json()["email"] == "alice@example.com"
    assert set_cookie(exchanged, "velora_refresh") is not None
    again = await call(web, "POST", "/v1/auth/exchange", json={"code": code})
    assert (again.status_code, again.json()) == (400, {"detail": "Sign-in link expired. Please sign in again."})


async def test_oauth_callback_failures(provider, web):
    cancelled = await call(web, "GET", "/v1/auth/callback", params={"error": "access_denied"})
    assert cancelled.headers["location"] == f"{FRONTEND}/sign-in?error=cancelled"

    bad_state = await oauth_sign_in(web, provider, state="not-the-state")
    assert bad_state.headers["location"] == f"{FRONTEND}/sign-in?error=state"

    cases = [
        ({"nonce": "wrong-nonce"}, "provider"),
        ({"aud": "someone-else"}, "provider"),
        ({"email": None}, "email"),
        ({"email_verified": False}, "email"),
    ]
    for claims, case in cases:
        provider.claims = claims
        provider.nonce = None
        resp = await oauth_sign_in(web, provider)
        assert resp.headers["location"] == f"{FRONTEND}/sign-in?error={case}", claims


async def test_entra_xms_edov(provider, web):
    provider.claims = {"email_verified": None, "xms_edov": True, "email": "Bob@Contoso.com"}
    callback = await oauth_sign_in(web, provider)
    assert callback.headers["location"].startswith(f"{FRONTEND}/auth/complete?code=")
    exchanged = await call(web, "POST", "/v1/auth/exchange", json=redirect_query(callback))
    assert exchanged.json()["email"] == "bob@contoso.com"


async def test_entra_unverified(provider, web):
    cases = [
        {"xms_edov": False},
        {"xms_edov": "true"},
        {},
        {"xms_edov": True, "email": None},
    ]
    for claims in cases:
        provider.claims = {"email_verified": None, **claims}
        provider.nonce = None
        resp = await oauth_sign_in(web, provider)
        assert resp.headers["location"] == f"{FRONTEND}/sign-in?error=email", claims


async def test_entra_other_tenant(provider, web):
    provider.claims = {
        "iss": "https://login.microsoftonline.com/another-tenant/v2.0", "email_verified": None, "xms_edov": True,
    }
    resp = await oauth_sign_in(web, provider)
    assert resp.headers["location"] == f"{FRONTEND}/sign-in?error=provider"


async def test_startup_rejects_multi_tenant(provider, monkeypatch):
    for tenant in ("common", "organizations", "Consumers"):
        monkeypatch.setattr(
            settings, "OAUTH_DISCOVERY_URL",
            f"https://login.microsoftonline.com/{tenant}/v2.0/.well-known/openid-configuration",
        )
        with pytest.raises(RuntimeError, match="must use your Entra tenant ID"):
            await check_auth_config()

    monkeypatch.setattr(settings, "OAUTH_DISCOVERY_URL", GOOGLE_DISCOVERY)
    provider.discovery = httpx.Response(
        200, json={**DISCOVERY_DOC, "issuer": "https://login.microsoftonline.com/{tenantid}/v2.0"}
    )
    with pytest.raises(RuntimeError, match="is a multi-tenant endpoint"):
        await check_auth_config()


async def test_exchange_code_expiry(provider, web, clock):
    code = oauth.issue_code("alice@example.com")
    clock.advance(61)
    resp = await call(web, "POST", "/v1/auth/exchange", json={"code": code})
    assert resp.status_code == 400


# ── secrets and Firebase ──────────────────────────────────────────────────────

async def test_no_secrets_logged(provider, web, monkeypatch):
    with capture_logs() as logs:
        monkeypatch.setattr(settings, "AUTH_PROVIDER", "single")
        await login(web, password="wrong")
        signed_in = await login(web)
        refreshed = await refresh(web, cookie_value(signed_in, "velora_refresh"))

        monkeypatch.setattr(settings, "AUTH_PROVIDER", "oauth")
        callback = await oauth_sign_in(web, provider)
        code = redirect_query(callback)["code"]
        exchanged = await call(web, "POST", "/v1/auth/exchange", json={"code": code})

    secrets = [
        PASSWORD, CLIENT_SECRET, PROVIDER_CODE, code,
        signed_in.json()["access_token"], cookie_value(signed_in, "velora_refresh"),
        refreshed.json()["access_token"], cookie_value(refreshed, "velora_refresh"),
        exchanged.json()["access_token"], cookie_value(exchanged, "velora_refresh"),
    ]
    logged = json.dumps(logs, default=str)
    for secret in secrets:
        assert secret not in logged


async def test_firebase_removed():
    sources = [BACKEND_DIR / "main.py", *(BACKEND_DIR / "app").rglob("*.py")]
    assert not [p for p in sources if "firebase_admin" in p.read_text(encoding="utf-8")]
    assert "firebase-admin" not in (BACKEND_DIR / "pyproject.toml").read_text(encoding="utf-8")
    assert not hasattr(settings, "FIREBASE_PROJECT_ID")
