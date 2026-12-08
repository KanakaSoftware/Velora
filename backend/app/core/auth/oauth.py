"""OpenID Connect sign-in: discovery, the start redirect, the callback check and one-time codes."""

import hmac
import secrets
import time
from urllib.parse import urlparse

import httpx
import jwt
from authlib.common.security import generate_token
from authlib.integrations.httpx_client import AsyncOAuth2Client, OAuthError
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.core.auth.tokens import TOKEN_CLOCK_SKEW_SECONDS, signing_key
from app.core.config import settings

HTTP_TIMEOUT_SECONDS = 5
DISCOVERY_FIELDS = ("issuer", "authorization_endpoint", "token_endpoint", "jwks_uri")
SCOPE = "openid email profile"
STATE_MAX_AGE_SECONDS = 600
CODE_SECONDS = 60
ID_TOKEN_ALGORITHMS = ["RS256", "ES256"]
CLIENT_AUTH_ERRORS = {"invalid_client", "unauthorized_client"}
# Claims that vouch for the email: the OIDC standard one, and Entra's "email domain owner verified".
VERIFIED_EMAIL_CLAIMS = ("email_verified", "xms_edov")
# Failure cases that are the admin's to fix, shown on the sign-in page as `error=config`.
CONFIG_CASES = {"client_auth", "discovery"}

_discovery: dict | None = None
# One-time code -> (email, monotonic expiry), process memory only.
_codes: dict[str, tuple[str, float]] = {}
# HTTP transport for every provider call; tests replace it with a stub.
_transport: httpx.AsyncBaseTransport | None = None


class DiscoveryInvalid(Exception):
    """The discovery URL answered, but not with an OpenID Connect discovery document."""


class DiscoveryMultiTenant(DiscoveryInvalid):
    """The discovery document is a multi-tenant one: its issuer is a template such as `{tenantid}`."""


class DiscoveryUnreachable(Exception):
    """The discovery URL couldn't be reached (timeout, DNS or connection error)."""


class OAuthFailure(Exception):
    """A sign-in that can't finish; `case` is logged, `redirect_error` goes to the sign-in page."""

    def __init__(self, case: str):
        super().__init__(case)
        self.case = case

    @property
    def redirect_error(self) -> str:
        """The `error` query value for the frontend's sign-in page."""
        return "config" if self.case in CONFIG_CASES else self.case


def _clock() -> float:
    """Monotonic seconds (patched in tests)."""
    return time.monotonic()


def discovery_host() -> str:
    """The discovery URL's host name."""
    return urlparse(settings.OAUTH_DISCOVERY_URL).hostname or ""


def issuer_host() -> str:
    """The issuer's host once discovery is loaded, else the discovery host."""
    if _discovery is not None:
        return urlparse(_discovery["issuer"]).hostname or ""
    return discovery_host()


def provider_name() -> str | None:
    """The name on the frontend's sign-in button (OAUTH_PROVIDER_NAME), or None for a generic label."""
    return (settings.OAUTH_PROVIDER_NAME or "").strip() or None


async def load_discovery() -> dict:
    """The provider's discovery document, fetched once and cached for the process."""
    global _discovery
    if _discovery is not None:
        return _discovery
    try:
        async with httpx.AsyncClient(transport=_transport, timeout=HTTP_TIMEOUT_SECONDS) as client:
            resp = await client.get(settings.OAUTH_DISCOVERY_URL)
    except httpx.TransportError as exc:
        raise DiscoveryUnreachable(str(exc) or type(exc).__name__) from exc
    if resp.is_error:
        raise DiscoveryInvalid(f"HTTP {resp.status_code}")
    try:
        document = resp.json()
    except ValueError:
        raise DiscoveryInvalid("the response is not JSON") from None
    if not isinstance(document, dict):
        raise DiscoveryInvalid("the response is not a JSON object")
    missing = [field for field in DISCOVERY_FIELDS if not document.get(field)]
    if missing:
        raise DiscoveryInvalid(f"missing {', '.join(missing)}")
    if "{" in document["issuer"]:
        # Any tenant's tokens would match a templated issuer, and data is keyed by email.
        raise DiscoveryMultiTenant(document["issuer"])
    _discovery = document
    return _discovery


async def _discovery_or_fail() -> dict:
    """The discovery document, or OAuthFailure('discovery') when it can't be loaded."""
    try:
        return await load_discovery()
    except (DiscoveryInvalid, DiscoveryUnreachable) as exc:
        raise OAuthFailure("discovery") from exc


def _serializer() -> URLSafeTimedSerializer:
    """Signs the state cookie with the auth signing key."""
    return URLSafeTimedSerializer(signing_key(), salt="velora-oauth")


async def start(redirect_uri: str) -> tuple[str, str]:
    """(the provider's authorization URL, the signed state cookie value)."""
    document = await _discovery_or_fail()
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = generate_token(48)
    async with AsyncOAuth2Client(
        settings.OAUTH_CLIENT_ID, scope=SCOPE, redirect_uri=redirect_uri, code_challenge_method="S256"
    ) as client:
        url, _ = client.create_authorization_url(
            document["authorization_endpoint"], state=state, code_verifier=verifier, nonce=nonce
        )
    cookie = _serializer().dumps({"state": state, "nonce": nonce, "verifier": verifier, "redirect_uri": redirect_uri})
    return url, cookie


async def finish(code: str | None, state: str | None, error: str | None, cookie: str | None) -> str:
    """The verified, lowercased email of a finished sign-in; raises OAuthFailure with its case."""
    if error:
        raise OAuthFailure("cancelled")
    saved = None
    if cookie:
        try:
            saved = _serializer().loads(cookie, max_age=STATE_MAX_AGE_SECONDS)
        except BadSignature:
            saved = None
    if not saved or not state or not hmac.compare_digest(saved["state"], state):
        raise OAuthFailure("state")
    if not code:
        raise OAuthFailure("provider")

    document = await _discovery_or_fail()
    try:
        async with AsyncOAuth2Client(
            settings.OAUTH_CLIENT_ID,
            settings.OAUTH_CLIENT_SECRET,
            redirect_uri=saved["redirect_uri"],
            transport=_transport,
            timeout=HTTP_TIMEOUT_SECONDS,
        ) as client:
            token = await client.fetch_token(document["token_endpoint"], code=code, code_verifier=saved["verifier"])
    except OAuthError as exc:
        raise OAuthFailure("client_auth" if exc.error in CLIENT_AUTH_ERRORS else "provider") from exc
    except Exception as exc:  # network errors, a non-JSON answer: every outcome must redirect
        raise OAuthFailure("provider") from exc

    claims = await _validate_id_token(token.get("id_token"), document, saved["nonce"])
    email = claims.get("email")
    if not email or not _email_verified(claims):
        raise OAuthFailure("email")
    return email.strip().lower()


def _email_verified(claims: dict) -> bool:
    """True when `email_verified` (Google, Okta…) or `xms_edov` (Entra) is the JSON boolean true."""
    return any(claims.get(claim) is True for claim in VERIFIED_EMAIL_CLAIMS)


async def _validate_id_token(id_token: str | None, document: dict, nonce: str) -> dict:
    """The ID token's claims after checking signature (JWKS), iss, aud, exp and nonce."""
    if not id_token:
        raise OAuthFailure("provider")
    try:
        async with httpx.AsyncClient(transport=_transport, timeout=HTTP_TIMEOUT_SECONDS) as client:
            resp = await client.get(document["jwks_uri"])
        resp.raise_for_status()
        keys = jwt.PyJWKSet.from_dict(resp.json()).keys
        kid = jwt.get_unverified_header(id_token).get("kid")
        key = next(k for k in keys if kid is None or k.key_id == kid)
        claims = jwt.decode(
            id_token,
            key.key,
            algorithms=ID_TOKEN_ALGORITHMS,
            audience=settings.OAUTH_CLIENT_ID,
            issuer=document["issuer"],
            leeway=TOKEN_CLOCK_SKEW_SECONDS,
            options={"require": ["iss", "aud", "exp", "nonce"]},
        )
    except Exception as exc:  # any fetch, key or claim problem is the same failure
        raise OAuthFailure("provider") from exc
    if not hmac.compare_digest(str(claims["nonce"]), nonce):
        raise OAuthFailure("provider")
    return claims


def issue_code(email: str) -> str:
    """A one-time code (60 s, single use) the frontend exchanges for tokens."""
    now = _clock()
    for expired in [c for c, (_, expires) in _codes.items() if expires <= now]:
        del _codes[expired]
    code = secrets.token_urlsafe(32)
    _codes[code] = (email, now + CODE_SECONDS)
    return code


def redeem_code(code: str) -> str | None:
    """The code's email, once; None for an unknown, used or expired code."""
    entry = _codes.pop(code, None)
    if entry is None or entry[1] <= _clock():
        return None
    return entry[0]
