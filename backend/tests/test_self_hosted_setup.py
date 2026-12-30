"""Settings tests: each user's database, saved secrets, locked sections, model and storage from Settings."""
import asyncio
import io
import json
import logging
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

import litellm
import pytest
import pytest_asyncio
from alembic import command
from alembic.config import Config
from google.adk.models.google_llm import Gemini
from google.adk.models.lite_llm import LiteLlm
from sqlalchemy import delete, update
from sqlalchemy.engine import make_url
from structlog.testing import capture_logs

import main
from app.agents import runner as runner_module
from app.core import instance_config, llm
from app.core.config import settings
from app.core.logging_config import get_logger
from app.core.secrets import secret_scope
from app.db import session as session_module
from app.db.models import AppSetting, Run, RunStatus
from app.db.session import session_scope, use_database
from app.db.upgrade import ALEMBIC_DIR
from app.orchestrator import orchestrator as orch
from app.orchestrator.planner import AGENT_REGISTRY
from app.schemas.settings import DatabaseSettingsIn
from app.services import agent_service, git_reader
from app.services import settings as settings_service
from app.services import storage as storage_module
from app.services import workflow_service as ws
from tests.support import DONE, FakeLlm, auth, create_project, fake_models, question, requires_db
from tests.test_projects_runs_chat import load_run, make_run, send, wait_agents

OWNER = "settings-owner@example.com"
OTHER = "settings-other@example.com"
API_KEY = "sk-test-123456789"
OPENAI_MODEL = {"provider": "openai", "model": "gpt-4.1", "api_key": API_KEY}
S3_STORAGE = {
    "type": "cloud", "url": "s3://my-bucket", "region": "eu-west-1",
    "access_key_id": "AKIAEXAMPLE", "secret_access_key": "s3-secret-abcdef",
}
NO_MODEL = "No AI model is set. Set one in Settings."
KEY_UNREADABLE = "The saved API key can't be read. Enter it again in Settings."
STORAGE_UNREADABLE = "The saved storage key can't be read. Enter it again in Settings."
OPENAI_KEY_REJECTED = "OpenAI rejected the API key. Check the key and try again."


# ── helpers ───────────────────────────────────────────────────────────────────

class FakeProvider:
    """Stands in for litellm.acompletion: records each call, raises `error` when set."""

    def __init__(self):
        self.calls: list[dict] = []
        self.error: Exception | None = None

    async def __call__(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error


def auth_error(message: str) -> litellm.AuthenticationError:
    return litellm.AuthenticationError(message=message, llm_provider="openai", model="gpt-4.1")


@pytest.fixture
def provider(monkeypatch) -> FakeProvider:
    fake = FakeProvider()
    monkeypatch.setattr(litellm, "acompletion", fake)
    return fake


@pytest.fixture
def config_file(monkeypatch, tmp_path) -> Path:
    path = tmp_path / "instance" / "config.json"
    monkeypatch.setattr(settings, "CONFIG_PATH", str(path))
    return path


@pytest_asyncio.fixture
async def saved_settings_cleanup():
    """Saved model and storage rows don't leak into other tests."""
    yield
    async with session_scope() as db:
        await db.execute(delete(AppSetting))


@pytest.fixture
def from_settings(monkeypatch, saved_settings_cleanup):
    """Model and storage come from Settings, not .env (the test database stays managed by .env)."""
    monkeypatch.setattr(settings, "DEFAULT_MODEL", None)
    monkeypatch.setattr(settings, "STORAGE_URL", None)
    monkeypatch.setattr(storage_module, "_saved_storage", {})


@pytest_asyncio.fixture
async def own_database(monkeypatch, config_file):
    """Per-user mode, as at a fresh start: no engine, nothing migrated or recovered, no runner built.
    The shared test database is back in use afterwards."""
    monkeypatch.setattr(settings, "DATABASE_URL", None)
    monkeypatch.setattr(runner_module, "_session_service", None)
    monkeypatch.setattr(ws, "_runner", None)
    monkeypatch.setattr(agent_service, "_REGISTRY", {})
    monkeypatch.setattr(storage_module, "_saved_storage", {})
    for name in ("_engines", "_migrated", "_recovered", "_url_locks", "_recovery_locks"):
        monkeypatch.setattr(session_module, name, type(getattr(session_module, name))())
    yield
    for entry in session_module._engines.values():
        await entry.engine.dispose()


def shared_database_url() -> str:
    """The shared test database's URL, password included."""
    return session_module.get_engine().url.render_as_string(hide_password=False)


def saved_path(email: str) -> str:
    """The SQLite file saved as `email`'s database."""
    return make_url(instance_config.read_user_database(email)["url"]).database


def sqlite_body(path: Path) -> dict:
    """The Settings body for a SQLite file anywhere (the URL option; the SQLite option names a file in data/)."""
    return {"kind": "url", "url": f"sqlite+aiosqlite:///{path}"}


async def attach(client, email: str, path: Path) -> None:
    """Attach a SQLite file as `email`'s database."""
    resp = await client.put("/v1/settings/database", json=sqlite_body(path), headers=auth(email))
    assert resp.json() == {"state": "ready"}, resp.text


async def get_settings(client) -> dict:
    return (await client.get("/v1/settings", headers=auth(OWNER))).json()


async def put(client, section: str, body: dict):
    return await client.put(f"/v1/settings/{section}", json=body, headers=auth(OWNER))


async def check(client, section: str, body: dict):
    """POST /v1/settings/{section}/test."""
    return await client.post(f"/v1/settings/{section}/test", json=body, headers=auth(OWNER))


async def stamp_test_database() -> None:
    """The test database is built with create_all: mark it as migrated, as a real one is."""
    config = Config()
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.attributes["database_url"] = shared_database_url()
    await asyncio.to_thread(command.stamp, config, "head")


async def no_busy_runs() -> None:
    """End the current user's busy runs in their database."""
    async with session_scope() as db:
        await db.execute(
            update(Run).where(Run.status.in_(settings_service.BUSY_STATUSES)).values(status=RunStatus.FAILED)
        )


# ── 1. a user without a database ──────────────────────────────────────────────

async def test_database_required_per_user(http, own_database, tmp_path, config_file):
    async with main.lifespan(main.app):  # the backend starts with no database
        pass
    await attach(http, OTHER, tmp_path / "other.db")

    assert (await http.get("/v1/setup", headers=auth(OWNER))).json() == {"state": "database_required"}
    assert await get_settings(http) == {
        "database": {"managed_by_config": False, "configured": False},
        "model": {"needs_database": True},
        "storage": {"needs_database": True},
    }
    projects = await http.get("/v1/projects", headers=auth(OWNER))
    model = await put(http, "model", OPENAI_MODEL)
    for resp in (projects, model):
        assert (resp.status_code, resp.json()) == (503, {"detail": "Attach your database in Settings."})
    assert (await http.get("/v1/projects", headers=auth(OTHER))).status_code == 200
    assert (await http.get("/v1/health")).status_code == 200


# ── 2. a user's first database ────────────────────────────────────────────────

async def test_first_database_connects_without_restart(http, own_database, tmp_path, config_file):
    db_path = tmp_path / "velora.db"

    await attach(http, OWNER, db_path)

    with closing(sqlite3.connect(db_path)) as conn:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchall() == [("0007",)]
    assert saved_path(OWNER) == str(db_path)
    assert (await http.get("/v1/setup", headers=auth(OWNER))).json() == {"state": "ready"}
    assert (await http.post("/v1/projects", json={"name": "P"}, headers=auth(OWNER))).status_code == 201


# ── 3. changing the database ──────────────────────────────────────────────────

async def test_change_database_applies_at_once(http, own_database, tmp_path):
    first, second = tmp_path / "first.db", tmp_path / "second.db"
    await attach(http, OWNER, first)
    with use_database(OWNER, None, None):
        await make_run(http, OWNER, RunStatus.GENERATING_SPEC)

    resp = await put(http, "database", sqlite_body(second))
    assert (resp.status_code, resp.json()["detail"]) == (409, settings_service.DATABASE_BUSY_DETAIL)
    assert saved_path(OWNER) == str(first)
    with use_database(OWNER, None, None):
        await no_busy_runs()

    await attach(http, OWNER, second)
    assert (await http.get("/v1/setup", headers=auth(OWNER))).json() == {"state": "ready"}
    assert (await http.get("/v1/projects", headers=auth(OWNER))).json()["projects"] == []
    with closing(sqlite3.connect(first)) as conn:
        assert conn.execute("SELECT count(*) FROM projects").fetchone() == (1,)


# ── 4. database URL, masked password, driver errors ───────────────────────────

@requires_db
async def test_database_url_password_and_errors(api, own_database):
    url = make_url(shared_database_url())
    assert url.password, "TEST_DATABASE_URL needs a password for this test"
    real = url.render_as_string(hide_password=False)
    shown = url.render_as_string(hide_password=True)
    await stamp_test_database()

    await put(api, "database", {"kind": "url", "url": real})
    database = (await get_settings(api))["database"]
    assert (database["kind"], database["url"]) == ("url", shown)
    assert "***" in shown and url.password not in json.dumps(database)

    assert (await put(api, "database", {"kind": "url", "url": shown})).status_code == 200
    assert instance_config.read_user_database(OWNER)["url"] == real
    moved = url.set(host="127.0.0.1" if url.host != "127.0.0.1" else "localhost")
    resp = await put(api, "database", {"kind": "url", "url": moved.render_as_string(hide_password=True)})
    assert resp.status_code == 400
    assert instance_config.read_user_database(OWNER)["url"] == real

    bad = {
        "kind": "postgresql", "host": url.host, "port": url.port, "database": url.database,
        "username": url.username, "password": "wrong-pass-123",
    }
    result = (await check(api, "database", bad)).json()
    assert result == {"ok": False, "error": "The database rejected the username or password."}

    mssql = {"kind": "mssql", "host": "db", "database": "d", "username": "u", "password": "p"}
    assert (await check(api, "database", mssql)).json() == {
        "ok": False,
        "error": "The mssql driver isn't installed. Install it with: uv sync --extra mssql, then try again.",
    }


SQL_SERVER_FORM = {"kind": "mssql", "host": "db", "database": "d", "username": "u", "password": "p"}


def form_url(body: dict, saved_url: str | None = None) -> str:
    """The URL Test and Save build from the database form."""
    return settings_service.build_database_url(DatabaseSettingsIn(**body), saved_url)


def test_sql_server_form_url_names_odbc_driver():
    url = make_url(form_url(SQL_SERVER_FORM))
    assert (url.drivername, url.port) == ("mssql+aioodbc", 1433)
    assert dict(url.query) == {"driver": "ODBC Driver 18 for SQL Server", "TrustServerCertificate": "yes"}
    for kind in ("postgresql", "mysql", "oracle"):
        assert not make_url(form_url({**SQL_SERVER_FORM, "kind": kind})).query


def test_sql_server_form_round_trip(monkeypatch, config_file):
    saved = form_url(SQL_SERVER_FORM)
    assert form_url({**SQL_SERVER_FORM, "password": ""}, saved) == saved
    assert make_url(form_url({**SQL_SERVER_FORM, "host": "other", "password": ""}, saved)).password is None
    postgres = {**SQL_SERVER_FORM, "kind": "postgresql"}
    assert make_url(form_url({**postgres, "password": ""}, form_url(postgres))).password == "p"

    monkeypatch.setattr(settings, "DATABASE_URL", None)
    instance_config.write_user_database(OWNER, saved, "mssql")
    section = settings_service.database_section(OWNER)
    shown = {field: section[field] for field in ("kind", "host", "port", "database", "username")}
    assert shown == {"kind": "mssql", "host": "db", "port": 1433, "database": "d", "username": "u"}
    assert "ODBC" not in json.dumps(section) and section["password"]["set"]
    assert form_url({**shown, "password": ""}, saved) == saved


# ── 5. secrets are encrypted, kept and masked ─────────────────────────────────

@requires_db
async def test_model_key_encrypted_kept_and_masked(api, from_settings, provider):
    resp = await put(api, "model", OPENAI_MODEL)
    assert resp.status_code == 200 and resp.json()["api_key"] == {"set": True, "last4": "6789"}
    async with session_scope() as db:
        row = await db.get(AppSetting, (OWNER, "model"))
    assert API_KEY not in row.secrets and API_KEY not in row.data
    assert (await get_settings(api))["model"]["api_key"] == {"set": True, "last4": "6789"}

    assert (await put(api, "model", {**OPENAI_MODEL, "api_key": ""})).status_code == 200
    assert provider.calls[-1]["api_key"] == API_KEY
    assert (await get_settings(api))["model"]["api_key"] == {"set": True, "last4": "6789"}

    provider.error = auth_error(f"Incorrect API key provided: {API_KEY}")
    with capture_logs() as logs:
        result = (await check(api, "model", {**OPENAI_MODEL, "api_key": ""})).json()
    assert result == {"ok": False, "error": OPENAI_KEY_REJECTED}
    assert logs and API_KEY not in json.dumps(logs, default=str)


# ── 6. a changed app key ──────────────────────────────────────────────────────

@requires_db
async def test_changed_app_key_makes_secrets_unreadable(api, from_settings, provider, monkeypatch, config_file):
    async def stored(self):
        return None

    monkeypatch.setattr(storage_module.ObjectStorage, "check", stored)
    assert (await put(api, "model", OPENAI_MODEL)).status_code == 200
    assert (await put(api, "storage", S3_STORAGE)).status_code == 200
    run = await make_run(api, OWNER)

    monkeypatch.setattr(settings, "SECRET_KEY", "another-key")
    monkeypatch.setattr(instance_config, "_app_key", None)
    after = await get_settings(api)
    assert after["model"]["readable"] is False and after["storage"]["readable"] is False

    first = await send(api, run["run_id"], OWNER, message="Build a clinic app")
    assert (first.status_code, first.json()["detail"]) == (409, KEY_UNREADABLE)
    assert (await put(api, "model", OPENAI_MODEL)).status_code == 200  # the key entered again
    new_run = await api.post(f"/v1/projects/{run['project_id']}/runs", headers=auth(OWNER))
    assert (new_run.status_code, new_run.json()["detail"]) == (409, STORAGE_UNREADABLE)

    monkeypatch.setattr(settings, "SECRET_KEY", None)
    monkeypatch.setattr(instance_config, "_app_key", None)
    key = instance_config.app_key()
    assert json.loads(config_file.read_text())["secret_key"] == key.decode()
    instance_config._app_key = None  # the next start
    assert instance_config.app_key() == key


# ── 7. sections set in .env are locked ────────────────────────────────────────

@requires_db
async def test_env_sections_are_locked(api, monkeypatch):
    monkeypatch.setattr(settings, "DEFAULT_MODEL", "gemini-3.8-flash")
    monkeypatch.setattr(settings, "STORAGE_URL", "memory:///")
    assert settings.DATABASE_URL

    assert await get_settings(api) == {
        "database": {"managed_by_config": True},
        "model": {"managed_by_config": True},
        "storage": {"managed_by_config": True},
    }
    for section, body in [
        ("database", {"kind": "sqlite", "name": "x"}),
        ("model", OPENAI_MODEL),
        ("storage", {"type": "local"}),
    ]:
        resp = await put(api, section, body)
        assert (resp.status_code, resp.json()["detail"]) == (409, "Managed by the server config.")
    assert isinstance(llm.build_model(), Gemini)


# ── 8. providers ──────────────────────────────────────────────────────────────

@requires_db
async def test_provider_mapping_and_failed_test(api, from_settings, provider):
    cases = [
        ("gemini", {"model": "gemini-3.8-flash"}, "k-1", "gemini/gemini-3.8-flash", "k-1", None),
        ("anthropic", {"model": "claude-sonnet-4-5"}, "k-2", "anthropic/claude-sonnet-4-5", "k-2", None),
        ("openai", {"model": "gpt-4.1"}, "k-3", "openai/gpt-4.1", "k-3", None),
        ("openrouter", {"model": "anthropic/claude-sonnet-4.5"}, "k-4", "openrouter/anthropic/claude-sonnet-4.5", "k-4", None),
        ("openai_compatible", {"model": "qwen", "api_base": "http://gpu:8000/v1"}, None, "openai/qwen", "none",
         "http://gpu:8000/v1"),
        ("ollama", {"model": "llama3.1", "api_base": "http://localhost:11434"}, None, "ollama_chat/llama3.1", "none",
         "http://localhost:11434"),
        ("other", {"model": "mistral/mistral-large", "api_base": "http://proxy/v1"}, "k-7", "mistral/mistral-large",
         "k-7", "http://proxy/v1"),
    ]
    for provider_name, data, key, name, sent_key, api_base in cases:
        model = llm.build_saved_model({"provider": provider_name, "api_base": None, **data}, {"api_key": key})
        assert isinstance(model, LiteLlm) and model.model == name
        args = model._additional_args
        assert (args.get("api_key"), args.get("api_base"), args["num_retries"]) == (sent_key, api_base, 6)
        assert args["timeout"] == 600

    other = await check(api, "model", {"provider": "other", "model": "no-slash", "api_key": "k"})
    assert other.status_code == 422

    provider.error = auth_error("bad key")
    result = (await check(api, "model", OPENAI_MODEL)).json()
    assert result == {"ok": False, "error": OPENAI_KEY_REJECTED}
    assert (await put(api, "model", OPENAI_MODEL)).status_code == 400
    assert (await get_settings(api))["model"] == {"managed_by_config": False, "configured": False}


# ── 9. no model → runs can't start ────────────────────────────────────────────

@requires_db
async def test_no_model_blocks_runs(api, monkeypatch, saved_settings_cleanup):
    run = await make_run(api, OWNER)
    monkeypatch.setattr(settings, "DEFAULT_MODEL", None)
    sid = run["run_id"]

    responses = [
        await api.post(f"/v1/projects/{run['project_id']}/runs", headers=auth(OWNER)),
        await send(api, sid, OWNER, message="Build a clinic app"),
        await api.post(f"/v1/runs/{sid}/tasks/generate", headers=auth(OWNER)),
        await api.post("/v1/agents/run", json={"agent_name": "infra", "message": "hi"}, headers=auth(OWNER)),
    ]
    for resp in responses:
        assert (resp.status_code, resp.json()["detail"]) == (409, NO_MODEL)
    assert (await load_run(sid)).status == RunStatus.CREATED


# ── 10. a model saved during a Q&A turn ───────────────────────────────────────

class SavingLlm(FakeLlm):
    """A fake saved model that, while it answers, has someone save another model."""
    switch_to: str | None = None

    async def generate_content_async(self, llm_request, stream=False):
        if self.switch_to:
            async with session_scope() as db:
                row = await db.get(AppSetting, (OWNER, "model"))
                row.data = json.dumps({**json.loads(row.data), "model": self.switch_to})
        async for response in super().generate_content_async(llm_request, stream):
            yield response


@requires_db
async def test_model_change_applies_from_next_step(api, from_settings, provider, monkeypatch, fake_storage):
    fake_models(monkeypatch, [DONE])
    saved = {
        "first-model": SavingLlm(model="first", replies=[question("Q0?")], switch_to="second-model"),
        "second-model": SavingLlm(model="second", replies=[DONE]),
    }
    monkeypatch.setattr(llm, "build_saved_model", lambda data, secrets: saved[data["model"]])
    monkeypatch.setattr(orch.pick_my_brain_agent, "model", llm.build_model())  # the shared SettingsModel
    assert (await put(api, "model", {**OPENAI_MODEL, "model": "first-model"})).status_code == 200
    sid = (await make_run(api, OWNER))["run_id"]

    resp = await send(api, sid, OWNER, message="Build a clinic app")
    assert resp.json()["question"]["content"] == "Q0?"  # the turn finished with the first model
    assert (saved["first-model"].calls, saved["second-model"].calls) == (1, 0)

    await send(api, sid, OWNER, answer="PostgreSQL")
    await wait_agents(sid)
    assert (saved["first-model"].calls, saved["second-model"].calls) == (1, 1)
    assert (await load_run(sid)).status == RunStatus.SPEC_READY

    await send(api, sid, OWNER, feedback="Add an admin panel")
    await wait_agents(sid)
    row = await load_run(sid)
    assert row.status == RunStatus.SPEC_READY and row.messages[-1]["kind"] == "output"


# ── 11. repository size from the model ────────────────────────────────────────

@requires_db
async def test_repo_char_limit(api, from_settings, provider, monkeypatch, fake_storage):
    def model_info(name):
        if name == "openai/small-32k":
            return {"max_input_tokens": 32_000}
        raise Exception(f"{name} isn't mapped")

    monkeypatch.setattr(litellm, "get_model_info", model_info)

    monkeypatch.setattr(settings, "REPO_MAX_TOTAL_CHARS", 1234)
    assert llm.repo_char_limit() == 1234
    monkeypatch.setattr(settings, "REPO_MAX_TOTAL_CHARS", None)
    monkeypatch.setattr(settings, "DEFAULT_MODEL", "gemini-3.8-flash")
    assert llm.repo_char_limit() == 250_000
    monkeypatch.setattr(settings, "DEFAULT_MODEL", None)

    await put(api, "model", {"provider": "ollama", "model": "mystery", "api_base": "http://localhost:11434"})
    with use_database(OWNER, None, None):
        async with llm.model_scope():
            assert llm.repo_char_limit() == 16_000

    await put(api, "model", {"provider": "openai", "model": "small-32k", "api_key": API_KEY})
    with use_database(OWNER, None, None):
        async with llm.model_scope():
            assert llm.repo_char_limit() == 64_000

    async def clone(clone_url, dest, branch):
        Path(dest).mkdir(parents=True)
        for n in range(20):
            (Path(dest) / f"module_{n:02}.py").write_text("x" * 5_000)

    monkeypatch.setattr(git_reader, "_git_clone", clone)
    fake_models(monkeypatch, [question("Which database?")])
    sid = (await make_run(api, OWNER))["run_id"]
    await send(api, sid, OWNER, repo_url="https://example.com/org/repo.git")
    requirements = (await load_run(sid)).requirements
    assert "total content budget reached" in requirements
    assert 64_000 < len(requirements) < 64_000 + 5_000


# ── 12. model error during spec generation ────────────────────────────────────

class FailingLlm(FakeLlm):
    async def generate_content_async(self, llm_request, stream=False):
        raise auth_error(f"Incorrect API key provided: {API_KEY}")
        yield  # an async generator, like the real model


@requires_db
async def test_model_error_fails_run_with_model_error(api, from_settings, provider, monkeypatch, fake_storage):
    assert (await put(api, "model", OPENAI_MODEL)).status_code == 200
    fake_models(monkeypatch, [question("Q0?"), DONE])
    monkeypatch.setattr(AGENT_REGISTRY["hld"], "model", FailingLlm(model="fake", replies=[""]))
    sid = (await make_run(api, OWNER))["run_id"]

    await send(api, sid, OWNER, message="Build a clinic app")
    await send(api, sid, OWNER, answer="PostgreSQL")
    await wait_agents(sid)

    row = await load_run(sid)
    assert row.status == RunStatus.FAILED and row.messages[-1]["error_code"] == "model_error"
    assert row.error == OPENAI_KEY_REJECTED


@contextmanager
def rendered_logs():
    """Everything logged meanwhile, as the app's own log handler renders it."""
    out = io.StringIO()
    handler = logging.StreamHandler(out)
    handler.setFormatter(logging.getLogger().handlers[0].formatter)
    logging.getLogger().addHandler(handler)
    try:
        yield out
    finally:
        logging.getLogger().removeHandler(handler)


def test_secrets_masked_in_logs_and_tracebacks():
    """A step's key is masked in logs written during it, and in the log of an error leaving it."""
    logger = get_logger("tests.masking")
    with rendered_logs() as out:
        try:
            with secret_scope([API_KEY]):
                logger.warning("inside.step", error=f"bad key {API_KEY}")
                logging.getLogger("litellm").warning("provider said %s", API_KEY)  # a library's own log
                raise RuntimeError(f"Incorrect API key provided: {API_KEY}")
        except RuntimeError as exc:
            logger.error("after.step", error=str(exc), exc_info=True)
        logger.info("unrelated", value="not-a-secret")
    text = out.getvalue()
    assert API_KEY not in text
    assert text.count("****") >= 4  # two fields, the library message and the traceback
    assert "Traceback" in text and "not-a-secret" in text


@requires_db
async def test_model_error_key_masked_in_logs(api, from_settings, provider, monkeypatch, fake_storage):
    assert (await put(api, "model", OPENAI_MODEL)).status_code == 200
    fake_models(monkeypatch, [question("Q0?"), DONE])
    monkeypatch.setattr(AGENT_REGISTRY["hld"], "model", FailingLlm(model="fake", replies=[""]))
    sid = (await make_run(api, OWNER))["run_id"]

    with rendered_logs() as out:
        await send(api, sid, OWNER, message="Build a clinic app")
        await send(api, sid, OWNER, answer="PostgreSQL")
        await wait_agents(sid)
    text = out.getvalue()
    assert "background_task.failed" in text and "****" in text
    assert API_KEY not in text


# ── 13. storage ───────────────────────────────────────────────────────────────

@requires_db
async def test_storage_default_folder_and_saved_local(api, from_settings, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    with use_database(OWNER, None, None):
        storage = await storage_module.get_storage()
    await storage.write("a/b.txt", b"hello", "text/plain")
    assert (tmp_path / "data" / "a" / "b.txt").read_bytes() == b"hello"
    section = (await get_settings(api))["storage"]
    assert section == {"managed_by_config": False, "type": "local", "is_default": True}

    monkeypatch.setattr(settings, "APP_ENV", "production")
    with capture_logs() as logs:
        await storage_module.init_storage()
    assert any(log["event"] == "storage.default_local_in_production" for log in logs)

    saved = await put(api, "storage", {"type": "local"})
    assert saved.json() == {"managed_by_config": False, "type": "local", "is_default": True}
    assert not list((tmp_path / "data").glob("_velora_check/*"))  # the check file was written, read and deleted
    with use_database(OWNER, None, None):
        await (await storage_module.get_storage()).write("a/c.txt", b"next", "text/plain")
    assert (tmp_path / "data" / "a" / "c.txt").read_bytes() == b"next"
