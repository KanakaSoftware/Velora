"""Access tokens: 15-minute JWTs holding the user's email, signed with a key derived from the app key."""

import hashlib
import time

import jwt

from app.core.instance_config import app_key

ACCESS_TOKEN_SECONDS = 900
TOKEN_CLOCK_SKEW_SECONDS = 10
ISSUER = "velora"
TOKEN_TYPE = "access"


class InvalidAccessToken(Exception):
    """The access token is malformed, tampered with, expired or not ours."""


def signing_key() -> bytes:
    """HMAC key for access tokens and the OAuth state cookie."""
    return hashlib.sha256(b"velora-auth" + app_key()).digest()


def issue_access_token(email: str) -> str:
    """A signed access token for the lowercased email."""
    now = int(time.time())
    claims = {
        "sub": email.strip().lower(),
        "iat": now,
        "exp": now + ACCESS_TOKEN_SECONDS,
        "iss": ISSUER,
        "typ": TOKEN_TYPE,
    }
    return jwt.encode(claims, signing_key(), algorithm="HS256")


def verify_access_token(token: str) -> str:
    """The email in a valid access token; raises InvalidAccessToken otherwise."""
    try:
        claims = jwt.decode(
            token,
            signing_key(),
            algorithms=["HS256"],
            issuer=ISSUER,
            leeway=TOKEN_CLOCK_SKEW_SECONDS,
            options={"require": ["sub", "iat", "exp", "iss", "typ"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidAccessToken(str(exc)) from exc
    if claims["typ"] != TOKEN_TYPE:
        raise InvalidAccessToken("Not an access token")
    return claims["sub"]
