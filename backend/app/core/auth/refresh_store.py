"""Refresh tokens: one family per sign-in session in the config file, stored as SHA-256 hashes."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from app.core.instance_config import edit_refresh_tokens
from app.core.logging_config import get_logger

logger = get_logger(__name__)

REFRESH_TOKEN_SECONDS = 7 * 24 * 3600
GRACE_SECONDS = 30


class InvalidRefreshToken(Exception):
    """The refresh token is unknown, expired, or was reused after the grace window."""


def _now() -> datetime:
    """The current UTC time (patched in tests)."""
    return datetime.now(UTC)


def _hash(token: str) -> str:
    """The SHA-256 hex digest stored instead of the token."""
    return hashlib.sha256(token.encode()).hexdigest()


def _iso(moment: datetime) -> str:
    """A UTC timestamp as written to the config file."""
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(value: str) -> datetime:
    """A timestamp read back from the config file."""
    return datetime.fromisoformat(value)


def _find(families: dict, digest: str) -> tuple[str, dict] | None:
    """The family whose current or previous token has this hash."""
    for family_id, entry in families.items():
        if digest in (entry["current"], entry["previous"]):
            return family_id, entry
    return None


def create(email: str) -> str:
    """A new sign-in session; returns its first token and prunes expired sessions."""
    token = secrets.token_urlsafe(32)
    now = _now()
    with edit_refresh_tokens() as families:
        for family_id in [f for f, entry in families.items() if _parse(entry["expires_at"]) <= now]:
            del families[family_id]
        families[str(uuid.uuid4())] = {
            "email": email,
            "current": _hash(token),
            "expires_at": _iso(now + timedelta(seconds=REFRESH_TOKEN_SECONDS)),
            "previous": None,
            "rotated_at": _iso(now),
        }
    return token


def rotate(token: str) -> tuple[str, str | None]:
    """(email, new token), or (email, None) for the replaced token inside the grace window."""
    digest = _hash(token)
    now = _now()
    new_token = None
    with edit_refresh_tokens() as families:
        found = _find(families, digest)
        if found is None:
            failure = "unknown"
        else:
            family_id, entry = found
            email = entry["email"]
            if entry["current"] == digest:
                if _parse(entry["expires_at"]) <= now:
                    failure = "expired"
                else:
                    new_token = secrets.token_urlsafe(32)
                    entry.update(
                        current=_hash(new_token),
                        previous=digest,
                        rotated_at=_iso(now),
                        expires_at=_iso(now + timedelta(seconds=REFRESH_TOKEN_SECONDS)),
                    )
                    failure = None
            elif (now - _parse(entry["rotated_at"])).total_seconds() <= GRACE_SECONDS:
                failure = None
            else:
                del families[family_id]
                failure = "reused"

    if failure == "reused":
        logger.warning("auth.refresh_reused", email=email, family=family_id)
    if failure:
        raise InvalidRefreshToken(failure)
    if new_token is None:
        logger.info("auth.refresh_grace", email=email, family=family_id)
    return email, new_token


def revoke(token: str) -> None:
    """End the session this token belongs to; an unknown token is ignored."""
    digest = _hash(token)
    with edit_refresh_tokens() as families:
        found = _find(families, digest)
        if found is not None:
            del families[found[0]]
