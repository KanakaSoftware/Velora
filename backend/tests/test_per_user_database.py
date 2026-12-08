"""Per-user databases and per-user settings: isolation, shared files, pinning, migration and recovery once
per start, model and storage per user, errors and logs."""
import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path

import obstore
import obstore.store
import pytest
import pytest_asyncio
from structlog.testing import capture_logs

import main
from app.agents import runner as runner_module
from app.core import instance_config, llm
from app.core.config import settings
from app.db import session as session_module
from app.db import upgrade
from app.db.models import Project, Run, RunDocument, RunStatus
from app.db.session import DATABASE_UNREADABLE_DETAIL, session_scope, use_database
from app.orchestrator.planner import AGENT_OUTPUT_MAP
from app.repositories import runs
from app.schemas.settings import DatabaseSettingsIn
from app.services import settings as settings_service
from app.services import storage as storage_module
from app.services import task_generation
from app.services import workflow_service as ws
from app.services.storage import STORAGE_FILE_MISSING_DETAIL
from tests.support import auth, create_project, create_run
from tests.test_self_hosted_setup import (  # noqa: F401  (fixtures)
    OPENAI_MODEL,
    attach,
    config_file,
    own_database,
    provider,
    sqlite_body,
)

ALICE = "alice@clinic.example"
BOB = "bob@library.example"
ALICE_KEY = "sk-alice-key-1111"
BOB_KEY = "sk-bob-key-2222"
REQUIRED = {"detail": "Attach your database in Settings."}


# ── helpers ───────────────────────────────────────────────────────────────────

def form_url(path: Path) -> str:
    """The URL Settings saves for a SQLite file."""
    return settings_service.build_database_url(DatabaseSettingsIn(**sqlite_body(path)), None)


def save_entry(email: str, path: Path) -> None:
    """Save `email`'s database in the config file directly, as if saved before a restart."""
    instance_config.write_user_database(email, form_url(path), "sqlite")


def save_unreadable(email: str) -> None:
    """A config entry that can't be decrypted, as after the app key changed."""
    users = instance_config.read_config().get("users", {})
    instance_config.write_config(users={**users, email: {"database": "not-a-fernet-token"}})


async def restart() -> None:
    """As after a server restart: no engine, nothing migrated or recovered."""
    await session_module.dispose_all_engines()
    session_module._migrated.clear()
    session_module._recovered.clear()


async def add_run(email: str, run_id: str, status: RunStatus) -> None:
    """A project and a run of `email`, in `status`, in their database."""
    with use_database(email, None, None):
        async with session_scope() as db:
            db.add(Project(id=f"p-{run_id}", user_email=email, name="P"))
            db.add(Run(session_id=run_id, project_id=f"p-{run_id}", user_email=email, run_number=1, status=status))


def query(path: Path, sql: str) -> list[tuple]:
    """Rows from the SQLite file, read without going through the app."""
    with closing(sqlite3.connect(path)) as conn:
        return conn.execute(sql).fetchall()


def file_status(path: Path, run_id: str) -> str:
    """A run's status in the SQLite file."""
    return query(path, f"SELECT status FROM runs WHERE session_id = '{run_id}'")[0][0]


async def setup_state(client, email: str) -> dict:
    return (await client.get("/v1/setup", headers=auth(email))).json()


async def project_list(client, email: str) -> list[dict]:
    return (await client.get("/v1/projects", headers=auth(email))).json()["projects"]


async def user_settings(client, email: str) -> dict:
    return (await client.get("/v1/settings", headers=auth(email))).json()


class Counter:
    """Wraps a function and counts its calls."""

    def __init__(self, func):
        self.func, self.calls = func, 0

    def __call__(self, *args, **kwargs):
        self.calls += 1
        return self.func(*args, **kwargs)


async def save_model(client, email: str, api_key: str):
    """PUT the OpenAI model with `api_key` as `email`."""
    return await client.put("/v1/settings/model", json={**OPENAI_MODEL, "api_key": api_key}, headers=auth(email))


async def save_cloud_storage(client, email: str, url: str) -> None:
    """Save an S3 URL as `email`'s storage (an in-memory store per URL, see from_settings)."""
    storage = {"type": "cloud", "url": url, "region": "eu-west-1", "access_key_id": "AKIA", "secret_access_key": "s"}
    assert (await client.put("/v1/settings/storage", json=storage, headers=auth(email))).status_code == 200


@pytest.fixture
def from_settings(monkeypatch) -> dict[str, obstore.store.MemoryStore]:
    """Model and storage come from each user's Settings, not .env; cloud URLs get an in-memory store each."""
    monkeypatch.setattr(settings, "DEFAULT_MODEL", None)
    monkeypatch.setattr(settings, "STORAGE_URL", None)
    stores: dict[str, obstore.store.MemoryStore] = {}
    monkeypatch.setattr(
        storage_module, "build_cloud_store", lambda url, **_: stores.setdefault(url, obstore.store.MemoryStore())
    )
    return stores


@pytest_asyncio.fixture
async def shared_database(own_database, monkeypatch, tmp_path):
    """Shared mode (DATABASE_URL set) on a migrated SQLite file, so it needs no database server."""
    url = form_url(tmp_path / "shared.db")
    await asyncio.to_thread(upgrade.migrate, url)
    monkeypatch.setattr(session_module, "_engine", None)
    monkeypatch.setattr(session_module, "_session_maker", None)
    monkeypatch.setattr(settings, "DATABASE_URL", url)
    session_module.init_database(url)
    yield
    await session_module.get_engine().dispose()


@pytest.fixture
def counters(monkeypatch) -> dict[str, Counter]:
    """Counts migrations and recoveries."""
    counted = {"migrate": Counter(upgrade.migrate), "recover": Counter(runs.mark_interrupted)}
    monkeypatch.setattr(upgrade, "migrate", counted["migrate"])
    monkeypatch.setattr(runs, "mark_interrupted", counted["recover"])
    return counted


# ── isolation and sharing ─────────────────────────────────────────────────────

async def test_user_database_isolation(http, own_database, tmp_path):
    await attach(http, ALICE, tmp_path / "alice.db")
    await attach(http, BOB, tmp_path / "bob.db")

    await create_project(http, ALICE)

    assert len(await project_list(http, ALICE)) == 1
    assert await project_list(http, BOB) == []
    assert query(tmp_path / "bob.db", "SELECT count(*) FROM projects") == [(0,)]
    assert query(tmp_path / "alice.db", "SELECT count(*) FROM projects") == [(1,)]


async def test_settings_rows_per_database(http, own_database, tmp_path, provider, from_settings):
    await attach(http, ALICE, tmp_path / "alice.db")
    await attach(http, BOB, tmp_path / "bob.db")

    assert (await save_model(http, ALICE, ALICE_KEY)).status_code == 200
    await save_cloud_storage(http, ALICE, "s3://alice-files")

    bob = await user_settings(http, BOB)
    assert bob["model"] == {"managed_by_config": False, "configured": False}
    assert bob["storage"]["is_default"] is True
    alice = await user_settings(http, ALICE)
    assert alice["model"]["configured"] is True and alice["storage"]["is_default"] is False


async def test_shared_database_users(http, own_database, tmp_path, provider, from_settings):
    team = tmp_path / "team.db"
    await attach(http, ALICE, team)
    await attach(http, BOB, team)

    with capture_logs() as logs:
        assert (await save_model(http, ALICE, ALICE_KEY)).status_code == 200
        await save_cloud_storage(http, ALICE, "s3://alice-files")
        await create_project(http, ALICE)
        bob = await user_settings(http, BOB)

    assert bob["model"] == {"managed_by_config": False, "configured": False}
    assert bob["storage"]["is_default"] is True
    assert await project_list(http, BOB) == []
    assert len(session_module._engines) == 1
    assert [log["event"] for log in logs].count("db.engine.created") == 1


# ── recovery ──────────────────────────────────────────────────────────────────

async def test_recovery_filtered_by_owner(http, own_database, tmp_path):
    team = tmp_path / "team.db"
    await attach(http, ALICE, team)
    await attach(http, BOB, team)
    await add_run(BOB, "bob-old", RunStatus.GENERATING_SPEC)
    await restart()

    await project_list(http, ALICE)  # Alice's first call after the restart
    await add_run(ALICE, "alice-live", RunStatus.GENERATING_SPEC)
    assert file_status(team, "bob-old") == RunStatus.GENERATING_SPEC

    await project_list(http, BOB)  # Bob's first call
    assert file_status(team, "alice-live") == RunStatus.GENERATING_SPEC
    assert file_status(team, "bob-old") == RunStatus.FAILED


async def test_recovery_after_switching_back(http, own_database, tmp_path):
    first, second = tmp_path / "a.db", tmp_path / "b.db"
    await attach(http, ALICE, second)
    await attach(http, ALICE, first)
    await add_run(ALICE, "stuck", RunStatus.QNA_RUNNING)
    save_entry(ALICE, second)  # switched while the run was busy, then the server stopped
    await restart()

    await project_list(http, ALICE)  # first call after the restart, on b
    assert file_status(first, "stuck") == RunStatus.QNA_RUNNING

    await attach(http, ALICE, first)
    await project_list(http, ALICE)
    assert file_status(first, "stuck") == RunStatus.FAILED


async def test_busy_check_per_owner(http, own_database, tmp_path):
    team = tmp_path / "team.db"
    await attach(http, ALICE, team)
    await attach(http, BOB, team)
    await add_run(BOB, "bob-busy", RunStatus.GENERATING_SPEC)

    await attach(http, ALICE, tmp_path / "alice.db")


async def test_first_call_prepares_once(http, own_database, tmp_path, counters):
    await attach(http, ALICE, tmp_path / "alice.db")
    await restart()

    first, second = await asyncio.gather(
        http.get("/v1/projects", headers=auth(ALICE)), http.get("/v1/projects", headers=auth(ALICE))
    )

    assert first.status_code == second.status_code == 200
    assert len(session_module._engines) == 1
    assert (counters["migrate"].calls, counters["recover"].calls) == (1, 1)


async def test_idle_engine_recreated(http, own_database, tmp_path, counters):
    await attach(http, ALICE, tmp_path / "alice.db")
    await project_list(http, ALICE)
    calls = (counters["migrate"].calls, counters["recover"].calls)

    await session_module.dispose_idle_engines(max_idle=0)
    assert session_module._engines == {}
    await project_list(http, ALICE)
    assert len(session_module._engines) == 1
    assert (counters["migrate"].calls, counters["recover"].calls) == calls

    # An ADK call in progress keeps the engine from looking idle.
    entry = next(iter(session_module._engines.values()))
    started, release = asyncio.Event(), asyncio.Event()

    async def slow_get_session(**kwargs):
        started.set()
        await release.wait()

    entry.session_service.get_session = slow_get_session
    with use_database(ALICE, None, None):
        call = asyncio.create_task(
            runner_module.get_session_service().get_session(app_name="a", user_id=ALICE, session_id="s")
        )
    await started.wait()
    await session_module.dispose_idle_engines(max_idle=0)
    assert len(session_module._engines) == 1
    release.set()
    await call


# ── pinning ───────────────────────────────────────────────────────────────────

async def test_background_job_uses_pinned_database(http, own_database, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DEFAULT_MODEL", "fake-model")  # model_scope loads nothing
    first, second = tmp_path / "a.db", tmp_path / "b.db"
    await attach(http, ALICE, second)
    await attach(http, ALICE, first)
    started, release = asyncio.Event(), asyncio.Event()

    async def fake_generate(run_id: str, list_no: int) -> None:
        started.set()
        await release.wait()
        async with session_scope() as db:
            db.add(Project(id=f"job-{list_no}", user_email=ALICE, name="From the job"))

    monkeypatch.setattr(task_generation, "_generate", fake_generate)

    with use_database(ALICE, None, None):
        async with session_scope():
            pass  # the request touches its database, which pins it
        ws.start_tasks_job("run-1", 1, ALICE)
    await started.wait()
    save_entry(ALICE, second)  # Alice saves another database while the job runs
    release.set()
    await ws._agent_tasks["run-1"]

    assert query(first, "SELECT id FROM projects") == [("job-1",)]
    assert query(second, "SELECT id FROM projects") == []

    await task_generation.generate_tasks_job("run-1", 2, ALICE)  # started with nothing pinned
    assert query(second, "SELECT id FROM projects") == [("job-2",)]


async def test_no_current_user_raises(own_database):
    with pytest.raises(RuntimeError, match="No current user"):
        async with session_scope():
            pass


# ── config file, states and errors ────────────────────────────────────────────

async def test_config_entry_encrypted(own_database, config_file):
    url = "postgresql+asyncpg://velora:s3cret-pw@db.example:5432/clinic"

    await asyncio.gather(*(
        asyncio.to_thread(instance_config.write_user_database, f"user{n}@example.com", url, "postgresql")
        for n in range(8)
    ))

    text = config_file.read_text()
    assert "s3cret-pw" not in text and "db.example" not in text
    assert len(instance_config.read_config()["users"]) == 8
    assert instance_config.read_user_database("user3@example.com") == {"url": url, "kind": "postgresql"}


async def test_email_casing(http, own_database, tmp_path):
    mixed = "Alice@Clinic.Example"
    await attach(http, mixed, tmp_path / "alice.db")

    assert list(instance_config.read_config()["users"]) == [mixed.lower()]
    assert await setup_state(http, "ALICE@clinic.example") == {"state": "ready"}
    project_id = await create_project(http, mixed)
    await create_run(http, mixed, project_id)
    assert query(tmp_path / "alice.db", "SELECT user_email FROM runs") == [(mixed,)]


async def test_unreadable_database_section(http, own_database):
    save_unreadable(ALICE)

    assert (await user_settings(http, ALICE))["database"] == {
        "managed_by_config": False, "configured": True, "readable": False, "error": DATABASE_UNREADABLE_DETAIL,
    }


async def test_setup_states(http, own_database, tmp_path):
    assert await setup_state(http, ALICE) == {"state": "database_required"}

    save_unreadable(ALICE)
    assert await setup_state(http, ALICE) == {"state": "database_unreachable", "detail": DATABASE_UNREADABLE_DETAIL}

    (tmp_path / "blocker").write_text("")  # a file where the folder should be
    missing = tmp_path / "blocker" / "app.db"
    save_entry(ALICE, missing)
    assert await setup_state(http, ALICE) == {
        "state": "database_unreachable",
        "detail": f"Can't open or create the file {missing}. Check that the folder exists and is writable.",
    }

    await attach(http, ALICE, tmp_path / "alice.db")
    assert await setup_state(http, ALICE) == {"state": "ready"}


async def test_routes_blocked_without_database(http, own_database):
    resp = await http.get("/v1/projects", headers=auth(ALICE))
    assert (resp.status_code, resp.json()) == (503, REQUIRED)

    sections = await user_settings(http, ALICE)
    assert sections["model"] == sections["storage"] == {"needs_database": True}


async def test_shared_mode(http, shared_database, from_settings, provider, tmp_path):
    assert await setup_state(http, ALICE) == {"state": "ready"}
    assert (await user_settings(http, ALICE))["database"] == {"managed_by_config": True}
    resp = await http.put("/v1/settings/database", json=sqlite_body(tmp_path / "x.db"), headers=auth(ALICE))
    assert (resp.status_code, resp.json()["detail"]) == (409, settings_service.MANAGED_DETAIL)

    assert (await save_model(http, ALICE, ALICE_KEY)).status_code == 200
    assert (await user_settings(http, BOB))["model"] == {"managed_by_config": False, "configured": False}


# ── model and storage per user ────────────────────────────────────────────────

async def test_settings_per_user_shared_mode(http, shared_database, from_settings, provider, tmp_path):
    assert (await save_model(http, ALICE, ALICE_KEY)).status_code == 200
    await save_cloud_storage(http, ALICE, "s3://alice-files")
    assert (await save_model(http, BOB, BOB_KEY)).status_code == 200
    await save_cloud_storage(http, BOB, "s3://bob-files")

    alice, bob = await user_settings(http, ALICE), await user_settings(http, BOB)
    assert (alice["model"]["api_key"]["last4"], bob["model"]["api_key"]["last4"]) == ("1111", "2222")
    assert (alice["storage"]["url"], bob["storage"]["url"]) == ("s3://alice-files", "s3://bob-files")
    with use_database(ALICE, None, None):
        assert (await llm.load_saved_model()).secrets == (ALICE_KEY,)
        await (await storage_module.get_storage()).write("a.txt", b"alice", "text/plain")
    assert bytes(obstore.get(from_settings["s3://alice-files"], "a.txt").bytes()) == b"alice"
    assert obstore.list(from_settings["s3://bob-files"]).collect() == []


async def test_model_missing_blocks_only_that_user(http, shared_database, from_settings, provider):
    assert (await save_model(http, ALICE, ALICE_KEY)).status_code == 200

    alice = await http.post(f"/v1/projects/{await create_project(http, ALICE)}/runs", headers=auth(ALICE))
    bob = await http.post(f"/v1/projects/{await create_project(http, BOB)}/runs", headers=auth(BOB))

    assert alice.status_code == 201
    assert (bob.status_code, bob.json()["detail"]) == (409, llm.MODEL_NOT_SET_DETAIL)


async def test_blank_secret_reuses_own_only(http, shared_database, from_settings, provider):
    assert (await save_model(http, ALICE, ALICE_KEY)).status_code == 200
    blank = {**OPENAI_MODEL, "api_key": ""}

    tested = await http.post("/v1/settings/model/test", json=blank, headers=auth(BOB))
    assert tested.json() == {"ok": False, "error": settings_service.API_KEY_REQUIRED}
    saved = await http.put("/v1/settings/model", json=blank, headers=auth(BOB))
    assert (saved.status_code, saved.json()["detail"]) == (400, settings_service.API_KEY_REQUIRED)

    assert (await http.post("/v1/settings/model/test", json=blank, headers=auth(ALICE))).json() == {"ok": True}
    assert provider.calls[-1]["api_key"] == ALICE_KEY


async def test_missing_file_message(http, own_database, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DEFAULT_MODEL", "fake-model")
    monkeypatch.setattr(settings, "STORAGE_URL", None)
    monkeypatch.chdir(tmp_path)  # the default ./data folder, empty
    await attach(http, ALICE, tmp_path / "alice.db")
    run_id = (await create_run(http, ALICE, await create_project(http, ALICE)))["run_id"]
    with use_database(ALICE, None, None):
        async with session_scope() as db:  # saved in a storage Alice no longer uses
            db.add(RunDocument(
                session_id=run_id, session_key=AGENT_OUTPUT_MAP["hld"][1], version=1, stage_no=1,
                storage_key="old-storage/hld.md",
            ))

    resp = await http.get(f"/v1/runs/{run_id}/documents/hld", headers=auth(ALICE))

    assert (resp.status_code, resp.json()) == (404, {"detail": STORAGE_FILE_MISSING_DETAIL})


# ── logs ──────────────────────────────────────────────────────────────────────

async def test_legacy_config_warning(own_database):
    instance_config.write_config(database_url="sqlite+aiosqlite:///old.db", database_kind="sqlite")

    with capture_logs() as logs:
        async with main.lifespan(main.app):
            pass

    assert any(log["event"] == "config.legacy_database_ignored" for log in logs)


async def test_engine_logs(http, own_database, tmp_path):
    team = tmp_path / "team.db"
    await attach(http, ALICE, team)
    await restart()
    (tmp_path / "blocker").write_text("")  # a file where the folder should be
    save_entry(BOB, tmp_path / "blocker" / "app.db")
    save_unreadable("carol@example.com")

    with capture_logs() as logs:
        await project_list(http, ALICE)
        await session_module.dispose_idle_engines(max_idle=0)
        await http.get("/v1/projects", headers=auth(BOB))
        await http.get("/v1/projects", headers=auth("carol@example.com"))

    events = {log["event"]: log for log in logs}
    created = events["db.engine.created"]
    assert (created["user"], created["kind"]) == (ALICE, "url")
    assert created["migrated_from"] == created["migrated_to"]
    recovered = events["db.user.recovered"]
    assert (recovered["user"], recovered["interrupted_runs"], recovered["interrupted_task_jobs"]) == (ALICE, 0, 0)
    assert events["db.engine.disposed"]["kind"] == "url"
    failed = events["db.engine.failed"]
    assert (failed["user"], failed["kind"], failed["stage"]) == (BOB, "sqlite", "connect")
    assert events["db.user_database.unreadable"]["user"] == "carol@example.com"
    assert "sqlite+aiosqlite" not in str(logs)
