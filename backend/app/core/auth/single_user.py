"""Single-account sign-in: the credential check and the per-IP failed-attempt counter."""

import hmac
import time

from app.core.config import settings

MAX_FAILURES = 5
FAILURE_WINDOW_SECONDS = 15 * 60

# Client IP -> times of its recent failed attempts (process memory only).
_failures: dict[str, list[float]] = {}


def _clock() -> float:
    """Monotonic seconds (patched in tests)."""
    return time.monotonic()


def _recent(ip: str) -> list[float]:
    """The IP's failures inside the window, dropping older ones."""
    cutoff = _clock() - FAILURE_WINDOW_SECONDS
    recent = [t for t in _failures.get(ip, []) if t > cutoff]
    if recent:
        _failures[ip] = recent
    else:
        _failures.pop(ip, None)
    return recent


def is_locked(ip: str) -> bool:
    """True while the IP has reached the failure limit inside the window."""
    return len(_recent(ip)) >= MAX_FAILURES


def record_failure(ip: str) -> None:
    """Count a failed attempt for the IP."""
    _failures[ip] = [*_recent(ip), _clock()]


def clear_failures(ip: str) -> None:
    """Forget the IP's failed attempts after a successful sign-in."""
    _failures.pop(ip, None)


def check_credentials(email: str, password: str) -> bool:
    """True when the email (any casing) and password match the configured account."""
    email_ok = hmac.compare_digest(
        email.strip().lower().encode(), settings.SINGLE_USER_EMAIL.strip().lower().encode()
    )
    password_ok = hmac.compare_digest(password.encode(), settings.SINGLE_USER_PASSWORD.encode())
    return email_ok and password_ok


def account_email() -> str:
    """The configured account's email, lowercased: its identity."""
    return settings.SINGLE_USER_EMAIL.strip().lower()
