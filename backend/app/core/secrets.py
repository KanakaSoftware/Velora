"""Encryption of secrets saved in Settings, and masking of secrets in error text."""

import json
import sys
import traceback
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from urllib.parse import quote, quote_plus

from cryptography.fernet import Fernet, InvalidToken

from app.core.instance_config import app_key

MASK = "****"
_MIN_MASKED_LENGTH = 4


def encrypt(values: dict[str, str]) -> str:
    """A Fernet token of the JSON of `values`."""
    return Fernet(app_key()).encrypt(json.dumps(values).encode()).decode()


def decrypt(token: str) -> dict[str, str]:
    """The values in a token from encrypt; raises InvalidToken when the app key changed."""
    return json.loads(Fernet(app_key()).decrypt(token.encode()))


def readable(token: str | None) -> bool:
    """Whether a saved token (or no token) can be decrypted with the current app key."""
    if token is None:
        return True
    try:
        decrypt(token)
    except InvalidToken:
        return False
    return True


def mask_secrets(text: str, secrets: Iterable[str | None]) -> str:
    """`text` with each secret of 4+ characters, as typed or URL-encoded, replaced by ****."""
    for secret in secrets:
        if secret and len(secret) >= _MIN_MASKED_LENGTH:
            for form in dict.fromkeys((secret, quote(secret, safe=""), quote_plus(secret))):
                text = text.replace(form, MASK)
    return text


# ── Secrets in logs ───────────────────────────────────────────────────────────
# Secrets in use by the current step (the model's API key) are masked in every log record
# written during it. An exception escaping the step carries them, so logging it later, after
# the step has ended, is masked too.

_active_secrets: ContextVar[tuple[str, ...]] = ContextVar("active_secrets", default=())
_EXC_ATTR = "_velora_secrets"


@contextmanager
def secret_scope(values: Iterable[str | None]) -> Iterator[None]:
    """Mask `values` in logs written inside the block, and in logs of an exception leaving it."""
    values = tuple(v for v in values if v and len(v) >= _MIN_MASKED_LENGTH)
    token = _active_secrets.set(_active_secrets.get() + values)
    try:
        yield
    except BaseException as exc:
        try:
            setattr(exc, _EXC_ATTR, getattr(exc, _EXC_ATTR, ()) + values)
        except (AttributeError, TypeError):  # an exception type that takes no attributes
            pass
        raise
    finally:
        _active_secrets.reset(token)


def secrets_to_mask(exc: BaseException | None = None) -> tuple[str, ...]:
    """The secrets of the current step, and those carried by `exc` or any exception in its chain."""
    found = list(_active_secrets.get())
    seen: set[int] = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        found.extend(getattr(exc, _EXC_ATTR, ()))
        exc = exc.__cause__ or exc.__context__
    return tuple(dict.fromkeys(found))


def _logged_exception(exc_info) -> BaseException | None:
    """The exception a log record's exc_info refers to."""
    if exc_info is True:
        return sys.exc_info()[1]
    if isinstance(exc_info, BaseException):
        return exc_info
    if isinstance(exc_info, tuple) and len(exc_info) == 3:
        return exc_info[1]
    return None


def mask_log_secrets(_logger, _method, event_dict: dict) -> dict:
    """structlog processor: replace secrets in every string field, and in the traceback.

    When there is something to mask, the traceback is rendered here (as `exception`) so the
    renderer never prints the raw text; otherwise exc_info is left for the pretty renderer."""
    exc = _logged_exception(event_dict.get("exc_info"))
    secrets = secrets_to_mask(exc)
    if not secrets:
        return event_dict
    if exc is not None:
        event_dict.pop("exc_info", None)
        rendered = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        event_dict["exception"] = rendered
    for key, value in event_dict.items():
        if isinstance(value, str):
            event_dict[key] = mask_secrets(value, secrets)
    return event_dict
