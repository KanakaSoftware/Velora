"""Shared test setup: test database, fake login and fake storage."""

import os
import tempfile
from typing import Annotated

from dotenv import load_dotenv

load_dotenv()

# Point the app's only engine at the test database before anything imports it.
# Without TEST_DATABASE_URL, use an unreachable URL so no test can touch the
# development database; database tests are skipped in that case.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if TEST_DATABASE_URL and TEST_DATABASE_URL == os.environ.get("DATABASE_URL"):
    raise RuntimeError("TEST_DATABASE_URL must be a separate database, not DATABASE_URL.")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL or "postgresql+asyncpg://unused:unused@127.0.0.1:1/unused"
# Never read or write the developer's config file; a fixed app key for saved secrets.
os.environ["CONFIG_PATH"] = os.path.join(tempfile.mkdtemp(prefix="velora-test-"), "config.json")
os.environ["SECRET_KEY"] = "test-secret-key"
# A known single account, whatever the developer's .env uses, so the app can start.
os.environ["AUTH_PROVIDER"] = "single"
os.environ["SINGLE_USER_EMAIL"] = "owner@example.com"
os.environ["SINGLE_USER_PASSWORD"] = "test-password"
# Agents are built from this at import, so tests expect this Gemini name, whatever .env sets.
# Without GOOGLE_API_KEY nothing calls the model.
os.environ["DEFAULT_MODEL"] = "gemini-3.8-flash"

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from fastapi import Header, HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.api.deps import get_current_user_email  # noqa: E402
from app.db import models  # noqa: E402, F401
from app.db.base import Base  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.db.session import get_engine, init_database  # noqa: E402
from app.services import storage as storage_module  # noqa: E402
from main import app  # noqa: E402
from tests.support import FakeStorage  # noqa: E402

init_database(os.environ["DATABASE_URL"])

# Created and owned by ADK's DatabaseSessionService.
_ADK_TABLES = ["events", "sessions", "user_states", "app_states", "adk_internal_metadata"]


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)


@pytest_asyncio.fixture(scope="session")
async def db_schema():
    """Create our tables for the test session; drop them and ADK's at the end."""
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL not set")
    async with get_engine().begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with get_engine().begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        for table in _ADK_TABLES:
            await conn.execute(text(f'DROP TABLE IF EXISTS "{table}" CASCADE'))
    await get_engine().dispose()


@pytest.fixture
def fake_storage(monkeypatch) -> FakeStorage:
    fake = FakeStorage()
    monkeypatch.setattr(settings, "STORAGE_URL", "memory:///")  # get_storage() returns _storage
    monkeypatch.setattr(storage_module, "_storage", fake)
    return fake


async def _email_from_bearer(authorization: Annotated[str | None, Header()] = None) -> str:
    """Test auth: the bearer token *is* the user's email."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    return authorization.removeprefix("Bearer ")


@pytest_asyncio.fixture
async def http():
    """API client with test login, without the test database (setup mode tests)."""
    app.dependency_overrides[get_current_user_email] = _email_from_bearer
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as client:
        yield client
    app.dependency_overrides.pop(get_current_user_email, None)


@pytest_asyncio.fixture
async def api(db_schema, fake_storage, http):
    yield http
