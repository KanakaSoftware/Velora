"""The local config file (each user's database, app key, refresh tokens)."""

import base64
import copy
import hashlib
import json
import os
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

# Config keys from before per-user databases: no longer read, only warned about.
LEGACY_DATABASE_KEYS = ("database_url", "database_kind")

_app_key: bytes | None = None
# One read-modify-write of the config file at a time, so two saves never lose an entry.
_write_lock = threading.Lock()


class DatabaseSettingsUnreadable(Exception):
    """A user's saved database can't be decrypted (the app key changed)."""


def config_path() -> Path:
    """The config file's path (CONFIG_PATH)."""
    return Path(settings.CONFIG_PATH)


def read_config() -> dict:
    """The config file's content, or {} when there is none."""
    path = config_path()
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write(content: dict) -> None:
    """Write the config file: to a temp file, then swapped in, mode 0600."""
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".config-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(content, indent=2))
        os.chmod(tmp, 0o600)  # only the read-only bit applies on Windows
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_config(**values: str) -> None:
    """Merge `values` into the config file."""
    with _write_lock:
        _write({**read_config(), **values})


@contextmanager
def edit_refresh_tokens() -> Iterator[dict]:
    """The config file's `refresh_tokens` map, read and written back (if changed) under the write lock."""
    with _write_lock:
        content = read_config()
        before = copy.deepcopy(content.get("refresh_tokens", {}))
        tokens = content.setdefault("refresh_tokens", {})
        yield tokens
        if tokens != before:
            _write(content)


def resolve_database_url() -> str | None:
    """DATABASE_URL (shared mode), else None (per-user mode)."""
    return settings.DATABASE_URL


def per_user_mode() -> bool:
    """True when DATABASE_URL is not set: each user attaches their own database."""
    return not settings.DATABASE_URL


def read_user_database(email: str) -> dict | None:
    """The user's saved {url, kind}, or None; raises DatabaseSettingsUnreadable when it can't be decrypted."""
    from app.core.secrets import decrypt

    entry = read_config().get("users", {}).get(email.lower())
    if entry is None:
        return None
    try:
        return decrypt(entry["database"])
    except InvalidToken:
        raise DatabaseSettingsUnreadable() from None


def write_user_database(email: str, url: str, kind: str) -> None:
    """Save the user's database, encrypted, leaving other users' entries as they are."""
    from app.core.secrets import encrypt

    token = encrypt({"url": url, "kind": kind})
    with _write_lock:
        content = read_config()
        users = content.setdefault("users", {})
        users[email.lower()] = {"database": token}
        _write(content)


def user_count() -> int:
    """The number of users with a saved database."""
    return len(read_config().get("users", {}))


def legacy_database_saved() -> bool:
    """Whether the config file still has a database saved before per-user databases."""
    config = read_config()
    return any(key in config for key in LEGACY_DATABASE_KEYS)


def app_key() -> bytes:
    """The Fernet key for saved secrets: from SECRET_KEY, else the config file, else generated into it."""
    global _app_key
    if _app_key is None:
        if settings.SECRET_KEY:
            _app_key = base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest())
        else:
            key = read_config().get("secret_key")
            if not key:
                key = Fernet.generate_key().decode()
                try:
                    write_config(secret_key=key)
                except OSError as exc:
                    raise RuntimeError(
                        f"Can't write CONFIG_PATH ({config_path()}). "
                        "Make the folder writable or set SECRET_KEY in .env."
                    ) from exc
            _app_key = key.encode()
    return _app_key
