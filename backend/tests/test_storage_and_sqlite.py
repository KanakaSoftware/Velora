"""Tests: cloud-only storage URLs, the stores built from them, the Settings storage and SQLite forms."""
import json
from datetime import timedelta

import obstore
import obstore.store
import pytest
import pytest_asyncio
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.config import settings
from app.services import settings as settings_service
from app.services import storage as storage_module
from app.services.storage import AZURE_CONTAINER_DETAIL, STORAGE_URL_DETAIL
from tests.support import auth
from tests.test_self_hosted_setup import attach, config_file, own_database  # noqa: F401  (fixtures)

USER = "storage-user@example.com"
S3 = {"type": "cloud", "url": "s3://velora-docs", "region": "eu-west-1", "access_key_id": "AKIAEXAMPLE"}
NO_RETRIES = {
    "max_retries": 0,
    "retry_timeout": timedelta(seconds=1),
    "backoff": {"init_backoff": timedelta(milliseconds=10), "max_backoff": timedelta(milliseconds=10), "base": 2},
}


@pytest.fixture
def no_startup_store(monkeypatch):
    """STORAGE_URL's store is put back after the test."""
    monkeypatch.setattr(storage_module, "_storage", None)


@pytest.fixture
def from_settings(monkeypatch):
    """Storage comes from Settings; every cloud URL gets an in-memory store."""
    monkeypatch.setattr(settings, "STORAGE_URL", None)
    monkeypatch.setattr(storage_module, "_saved_storage", {})
    monkeypatch.setattr(storage_module, "build_cloud_store", lambda url, **_: obstore.store.MemoryStore())


@pytest_asyncio.fixture
async def user_database(http, own_database, tmp_path):  # noqa: F811
    """USER has a SQLite database attached, so the storage section can be saved."""
    await attach(http, USER, tmp_path / "user.db")


def service_account_json() -> str:
    """A service account key obstore accepts (a real RSA key, never sent anywhere)."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    return json.dumps({
        "type": "service_account", "project_id": "p", "private_key_id": "1",
        "private_key": key.decode(), "client_email": "velora@p.iam.gserviceaccount.com",
    })


# ── STORAGE_URL at startup ────────────────────────────────────────────────────

@pytest.mark.parametrize("url", ["file:///C:/velora", "C:/velora", "/data", "http://files.example/x"])
async def test_storage_url_refused_at_startup(url, monkeypatch, no_startup_store):
    monkeypatch.setattr(settings, "STORAGE_URL", url)
    with pytest.raises(RuntimeError) as refused:
        await storage_module.init_storage()
    assert str(refused.value) == STORAGE_URL_DETAIL


@pytest.mark.parametrize("url", ["gs://b", "s3://b", "az://c", "az://c/p"])
async def test_cloud_storage_url_accepted(url, monkeypatch, no_startup_store):
    built = []
    monkeypatch.setattr(storage_module, "build_cloud_store", lambda u, **c: built.append((u, c)) or obstore.store.MemoryStore())
    monkeypatch.setattr(settings, "STORAGE_URL", url)
    await storage_module.init_storage()
    assert built == [(url, {})]  # credentials from the environment


async def test_azure_url_without_container(monkeypatch, no_startup_store):
    monkeypatch.setattr(settings, "STORAGE_URL", "az://")
    with pytest.raises(RuntimeError) as refused:
        await storage_module.init_storage()
    assert str(refused.value) == AZURE_CONTAINER_DETAIL


# ── stores built from the URL ─────────────────────────────────────────────────

def test_settings_stores():
    def store(data: dict, secrets: dict):
        return storage_module.build_saved_storage({"type": "cloud", **data}, secrets)._store

    azure = store({"provider": "azure", "url": "az://docs/team-a", "account": "velorastore"}, {"account_key": "a2V5"})
    assert (azure.config["account_name"], azure.config["container_name"], azure.prefix) == ("velorastore", "docs", "team-a")
    s3 = store(
        {"provider": "s3", "url": "s3://bucket/team-a", "region": "eu-west-1", "access_key_id": "AKIA"},
        {"secret_access_key": "secret"},
    )
    assert (s3.config["bucket"], s3.config["region"], s3.prefix) == ("bucket", "eu-west-1", "team-a")
    gcs = store({"provider": "gcs", "url": "gs://bucket/team-a"}, {"service_account_json": service_account_json()})
    assert (gcs.config["bucket"], gcs.prefix) == ("bucket", "team-a")


async def test_env_stores(monkeypatch, no_startup_store):
    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    for url, bucket in (("s3://bucket/team-a", "bucket"), ("gs://bucket/team-a", "bucket")):
        monkeypatch.setattr(settings, "STORAGE_URL", url)
        await storage_module.init_storage()
        assert (storage_module._storage._store.config["bucket"], storage_module._storage._store.prefix) == (
            bucket, "team-a",
        )


def test_env_azure_account(monkeypatch):
    """The account comes from AZURE_STORAGE_ACCOUNT_NAME: the emulator's request URL shows account, container
    and prefix (no request leaves the machine; the emulator port is closed)."""
    monkeypatch.setenv("AZURE_STORAGE_ACCOUNT_NAME", "velorastore")
    monkeypatch.setenv("AZURE_STORAGE_USE_EMULATOR", "true")
    store = storage_module.build_cloud_store("az://docs/team-a", retry_config=NO_RETRIES)
    with pytest.raises(Exception) as failed:
        obstore.put(store, "x.txt", b"1")
    assert "/velorastore/docs/team-a/x.txt" in str(failed.value)


# ── Settings: storage ─────────────────────────────────────────────────────────

async def save(http, body: dict):
    return await http.put("/v1/settings/storage", json=body, headers=auth(USER))


async def test_settings_local_storage(http, user_database, from_settings, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    resp = await save(http, {"type": "local"})
    assert resp.json() == {"managed_by_config": False, "type": "local", "is_default": True}


async def test_settings_cloud_storage(http, user_database, from_settings):
    missing = await save(http, {"type": "cloud", "url": "s3://velora-docs", "secret_access_key": "s"})
    assert missing.status_code == 422 and "region, access_key_id required for s3" in missing.text
    no_account = await save(http, {"type": "cloud", "url": "az://docs", "account_key": "k"})
    assert no_account.status_code == 422 and "account required for azure" in no_account.text
    gcs = await save(http, {"type": "cloud", "url": "gs://velora-docs", "service_account_json": "{}"})
    assert (gcs.status_code, gcs.json()["provider"]) == (200, "gcs")

    first = await save(http, {**S3, "secret_access_key": "secret-1234"})
    assert first.json() == {
        "managed_by_config": False, "is_default": False, "readable": True, "type": "cloud", "provider": "s3",
        **{k: S3[k] for k in ("url", "region", "access_key_id")},
        "secret_access_key": {"set": True, "last4": "1234"},
    }
    kept = await save(http, {**S3, "url": "s3://velora-docs/team-a", "secret_access_key": ""})
    assert (kept.status_code, kept.json()["secret_access_key"]) == (200, {"set": True, "last4": "1234"})
    compatible = await save(http, {**S3, "endpoint": "http://localhost:9000", "secret_access_key": ""})
    assert (compatible.status_code, compatible.json()["provider"], compatible.json()["secret_access_key"]) == (
        200, "s3_compatible", {"set": True, "last4": "1234"},
    )
    other_names = await save(http, {"type": "cloud", "url": "az://docs", "account": "velorastore", "account_key": ""})
    assert (other_names.status_code, other_names.json()["detail"]) == (
        400, "Enter the account key for Azure Blob Storage.",
    )


@pytest.mark.parametrize("url", ["C:/velora", "/home/me/files", "file:///C:/velora", None])
async def test_settings_storage_url_refused(http, user_database, from_settings, url):
    for resp in (
        await save(http, {"type": "cloud", "url": url}),
        await http.post("/v1/settings/storage/test", json={"type": "cloud", "url": url}, headers=auth(USER)),
    ):
        assert resp.status_code == 422
        assert [(e["loc"], e["msg"]) for e in resp.json()["detail"]] == [(["body", "url"], STORAGE_URL_DETAIL)]


# ── Settings: SQLite ──────────────────────────────────────────────────────────

async def test_sqlite_name(http, own_database, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.chdir(tmp_path)
    body = {"kind": "sqlite", "name": "velora"}
    assert settings_service.build_database_url(settings_service.DatabaseSettingsIn(**body), None) == (
        "sqlite+aiosqlite:///data/databases/velora.db"
    )
    resp = await http.put("/v1/settings/database", json=body, headers=auth(USER))
    assert resp.json() == {"state": "ready"}, resp.text
    assert (tmp_path / "data" / "databases" / "velora.db").is_file()
    assert settings_service.database_section(USER) == {"managed_by_config": False, "kind": "sqlite", "name": "velora"}


@pytest.mark.parametrize("name", ["a/b", "a\\b", "C:x", "..", "", "x" * 65])
async def test_sqlite_name_refused(http, own_database, name):  # noqa: F811
    for path in ("/v1/settings/database", "/v1/settings/database/test"):
        method = http.put if path.endswith("database") else http.post
        resp = await method(path, json={"kind": "sqlite", "name": name}, headers=auth(USER))
        assert resp.status_code == 422
        assert [(e["loc"], e["msg"]) for e in resp.json()["detail"]] == [
            (["body", "name"], settings_service.SQLITE_NAME_DETAIL)
        ]
