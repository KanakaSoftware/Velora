"""Storage for uploads and generated documents (any obstore backend, from STORAGE_URL or Settings)."""

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Protocol

import obstore
import obstore.exceptions
import obstore.store
from cryptography.fernet import InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.docker_host import host_url
from app.core.logging_config import get_logger
from app.core.secrets import decrypt
from app.db.models import AppSetting
from app.db.session import current_user_email, pinned_database, session_scope
from app.schemas.settings import STORAGE_SCHEMES

logger = get_logger(__name__)

DEFAULT_STORAGE_DIR = "data"
STORAGE_KEY_UNREADABLE_DETAIL = "The saved storage key can't be read. Enter it again in Settings."
STORAGE_FILE_MISSING_DETAIL = "This document was saved in a storage you no longer use."
STORAGE_URL_DETAIL = "Storage URL must be a cloud URL (gs://, s3:// or az://)"
AZURE_CONTAINER_DETAIL = "az:// URLs must name the container: az://<container>"
_CHECK_PREFIX = "_velora_check"


class StorageSettingsUnreadable(Exception):
    """The saved storage's secrets can't be decrypted (the app key changed)."""

    def __init__(self) -> None:
        super().__init__(STORAGE_KEY_UNREADABLE_DETAIL)


class StorageFileMissing(Exception):
    """A stored file isn't in the current storage (usually: the user changed storage since it was saved)."""

    def __init__(self) -> None:
        super().__init__(STORAGE_FILE_MISSING_DETAIL)


class DocumentStorage(Protocol):
    async def write(self, key: str, data: bytes, content_type: str) -> str: ...   # returns key
    async def read(self, key: str) -> bytes: ...


def build_storage_key(user_email: str, project_id: str, session_id: str, *parts: str) -> str:
    """'{user_email}/{project_id}/{session_id}/' + '/'.join(parts)."""
    return "/".join([user_email, project_id, session_id, *parts])


def storage_url_error(url: str | None) -> str | None:
    """None for a gs://, s3:// or az:// URL that names its bucket or container, else the message."""
    scheme, sep, rest = (url or "").partition("://")
    if not sep or scheme not in STORAGE_SCHEMES:
        return STORAGE_URL_DETAIL
    if not rest.split("/", 1)[0]:
        return AZURE_CONTAINER_DETAIL if scheme == "az" else STORAGE_URL_DETAIL
    return None


def build_cloud_store(url: str, **credentials: str) -> obstore.store.ObjectStore:
    """The store for a cloud URL in obstore's own form; `credentials` go to its config, the rest is read
    from the environment."""
    return obstore.store.from_url(url, **credentials)


def resolve_storage_url(url: str | None) -> str:
    """STORAGE_URL, or the ./data folder as an absolute file URL when unset."""
    if not url:
        return Path(DEFAULT_STORAGE_DIR).resolve().as_uri()
    return url


def default_storage_path() -> str:
    """Absolute path of the ./data folder used when no storage is set."""
    return str(Path(DEFAULT_STORAGE_DIR).resolve())


class ObjectStorage:
    """DocumentStorage on GCS, S3, Azure, a local folder or memory, via obstore."""

    def __init__(self, url: str | None = None, *, store: obstore.store.ObjectStore | None = None):
        if store is not None:
            self._store = store
        elif url.startswith("file://"):
            self._store = obstore.store.from_url(url, mkdir=True)  # mkdir only exists for the local store
        else:
            self._store = obstore.store.from_url(url)

    async def write(self, key: str, data: bytes, content_type: str) -> str:
        """Store `data` at `key`; Content-Type is set when the file is served, not stored."""
        await obstore.put_async(self._store, key, data)
        return key

    async def read(self, key: str) -> bytes:
        """The bytes stored at `key`; raises StorageFileMissing when there is no such file."""
        try:
            result = await obstore.get_async(self._store, key)
        except (FileNotFoundError, obstore.exceptions.NotFoundError):
            raise StorageFileMissing() from None
        return bytes(await result.bytes_async())

    async def check(self) -> None:
        """Write, read back and delete a check file; raises when any step fails."""
        key = f"{_CHECK_PREFIX}/{uuid.uuid4()}.txt"
        data = b"velora storage check"
        await self.write(key, data, "text/plain")
        if await self.read(key) != data:
            raise RuntimeError("The file read back differs from the file written.")
        await obstore.delete_async(self._store, key)


def build_saved_storage(data: dict, secrets: dict) -> ObjectStorage:
    """The store for a storage section of Settings; credentials go to obstore, never to the environment."""
    if data["type"] == "local":
        return ObjectStorage(resolve_storage_url(None))
    provider = data["provider"]
    if provider == "gcs":
        credentials = {"service_account_key": secrets["service_account_json"]}
    elif provider in ("s3", "s3_compatible"):
        credentials = {
            "region": data["region"],
            "access_key_id": data["access_key_id"],
            "secret_access_key": secrets["secret_access_key"],
        }
        if provider == "s3_compatible":
            credentials["endpoint"] = host_url(data["endpoint"])
    else:  # azure
        credentials = {"account_name": data["account"], "account_key": secrets["account_key"]}
    return ObjectStorage(store=build_cloud_store(data["url"], **credentials))


# The store from STORAGE_URL, built once at startup.
_storage: DocumentStorage | None = None
# Per (pinned database URL, "" in shared mode; user): the store from their Settings, and the
# updated_at of the row it was built from (None = default folder).
_saved_storage: dict[tuple[str, str], tuple[datetime | None, DocumentStorage]] = {}


async def init_storage() -> None:
    """Create the storage from STORAGE_URL, refusing anything but a cloud URL. In production without one,
    warn: users with no saved storage use ./data."""
    global _storage
    if settings.STORAGE_URL:
        error = storage_url_error(settings.STORAGE_URL)
        if error:
            raise RuntimeError(error)
        _storage = ObjectStorage(store=build_cloud_store(settings.STORAGE_URL))
        logger.info("storage.init.done", scheme=settings.STORAGE_URL.split("://", 1)[0])
        return
    if settings.APP_ENV == "production":
        logger.warning("storage.default_local_in_production", path=default_storage_path())


async def get_storage(db: AsyncSession | None = None) -> DocumentStorage:
    """The step user's storage: STORAGE_URL, else the one they saved in Settings (rebuilt when it changes), else ./data."""
    if settings.STORAGE_URL:
        return _storage
    if db is not None:
        return await _saved_or_default_storage(db)
    async with session_scope() as own_db:
        return await _saved_or_default_storage(own_db)


async def _saved_or_default_storage(db: AsyncSession) -> DocumentStorage:
    """get_storage's lookup of the user's saved storage, on `db`."""
    email = current_user_email()
    cache_key = (pinned_database()[0] or "", email)
    updated_at = await db.scalar(
        select(AppSetting.updated_at).where(AppSetting.user_email == email, AppSetting.name == "storage")
    )
    cached = _saved_storage.get(cache_key)
    if cached is not None and cached[0] == updated_at:
        return cached[1]
    row = await db.get(AppSetting, (email, "storage")) if updated_at is not None else None
    if row is None:
        store = ObjectStorage(resolve_storage_url(None))
    else:
        try:
            secrets = decrypt(row.secrets) if row.secrets else {}
        except InvalidToken:
            raise StorageSettingsUnreadable() from None
        store = build_saved_storage(json.loads(row.data), secrets)
    _saved_storage[cache_key] = (updated_at, store)
    return store
