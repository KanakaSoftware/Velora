"""Database engines (the shared one from DATABASE_URL, or one per user database) and session helpers."""

import asyncio
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from google.adk.sessions import DatabaseSessionService
from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.docker_host import host_db_url
from app.core.instance_config import DatabaseSettingsUnreadable, per_user_mode, read_user_database
from app.core.logging_config import get_logger
from app.db.upgrade import ensure_sqlite_folder

logger = get_logger(__name__)

# SQLite allows one write at a time: a write waits up to this many seconds for the lock.
SQLITE_BUSY_TIMEOUT = 30
# Each user database gets its own small pool.
USER_POOL_ARGS = {"pool_size": 10, "max_overflow": 3, "pool_pre_ping": True}
CONNECT_TIMEOUT = 15  # seconds, for the first connection to a user database
IDLE_SWEEP_SECONDS = 5 * 60
IDLE_DISPOSE_SECONDS = 30 * 60

DATABASE_REQUIRED_DETAIL = "Attach your database in Settings."
DATABASE_UNREADABLE_DETAIL = "The saved database can't be read. Enter it again in Settings."
RECOVER_FAILED_DETAIL = (
    "Connected, but marking your interrupted runs failed. Details are in the server log (ref {ref})."
)

# Shared mode: the only engine, created by init_database. ADK's DatabaseSessionService
# reuses it (app/agents/runner.py) and does not dispose it; main.py disposes it on shutdown.
_engine: AsyncEngine | None = None
_session_maker: async_sessionmaker[AsyncSession] | None = None


class DatabaseNotConfigured(RuntimeError):
    """The current user has no database saved."""

    def __init__(self) -> None:
        super().__init__(DATABASE_REQUIRED_DETAIL)


class DatabaseUnreachable(RuntimeError):
    """The current user's database can't be connected to, migrated or recovered; the message is for the user."""


def is_sqlite(url: str) -> bool:
    """Whether `url` is a SQLite database."""
    return make_url(url).get_backend_name() == "sqlite"


def driver_connect_args(url: str) -> dict:
    """Driver options the server always sets: aiomysql never sends a local file the server asks for."""
    return {"local_infile": False} if make_url(url).get_driver_name() == "aiomysql" else {}


def _sqlite_pragmas(dbapi_connection, _record) -> None:
    """Let reads run while a write is in progress, and enforce foreign keys as other databases do."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _create_engine(url: str, **pool_args: Any) -> AsyncEngine:
    """An engine for `url` (localhost translated in Docker): SQLite gets its folder, the busy timeout
    and pragmas, other databases `pool_args`."""
    url = host_db_url(url)
    if is_sqlite(url):
        ensure_sqlite_folder(url)
        engine = create_async_engine(url, connect_args={"timeout": SQLITE_BUSY_TIMEOUT})
        event.listen(engine.sync_engine, "connect", _sqlite_pragmas)
        return engine
    return create_async_engine(url, connect_args=driver_connect_args(url), **pool_args)


# ── Shared mode ───────────────────────────────────────────────────────────────

def init_database(url: str) -> None:
    """Create the shared engine and session maker for `url` (DATABASE_URL)."""
    global _engine, _session_maker
    _engine = _create_engine(url)
    _session_maker = async_sessionmaker(_engine, expire_on_commit=False)


def get_engine() -> AsyncEngine:
    """The shared engine."""
    if _engine is None:
        raise RuntimeError("The shared database is not initialised.")
    return _engine


# ── Per-user mode: engines keyed by database URL ──────────────────────────────

@dataclass
class _Engine:
    engine: AsyncEngine
    sessions: async_sessionmaker[AsyncSession]
    session_service: DatabaseSessionService  # ADK, on this engine
    kind: str
    last_used: float  # time.monotonic()
    open_sessions: int = 0

    @contextmanager
    def in_use(self) -> Iterator[None]:
        """Count a session (or an ADK call) as open, so the idle sweep leaves the engine alone."""
        self.open_sessions += 1
        self.last_used = time.monotonic()
        try:
            yield
        finally:
            self.open_sessions -= 1
            self.last_used = time.monotonic()


@dataclass
class CurrentDatabase:
    email: str
    url: str | None = None  # filled at the step's first database access
    kind: str | None = None


current_database: ContextVar[CurrentDatabase | None] = ContextVar("current_database", default=None)
# Set while a pair is being recovered: the recovery's own nested sessions skip recovery.
_recovering: ContextVar[bool] = ContextVar("recovering", default=False)

_engines: dict[str, _Engine] = {}  # URL -> engine
_migrated: set[str] = set()  # URLs migrated by this process
_recovered: set[tuple[str, str]] = set()  # (email, url) pairs recovered by this process
_url_locks: dict[str, asyncio.Lock] = {}
_recovery_locks: dict[tuple[str, str], asyncio.Lock] = {}


def set_current_user(email: str) -> None:
    """Start a step for `email`, with no database pinned yet."""
    current_database.set(CurrentDatabase(email))


@contextmanager
def use_database(email: str, url: str | None, kind: str | None) -> Iterator[None]:
    """Run a background job for `email` on the database pinned when it was started (or unpinned when None)."""
    token = current_database.set(CurrentDatabase(email, url, kind))
    try:
        yield
    finally:
        current_database.reset(token)


def current_user_email() -> str:
    """The current step's user (a request's caller, or a job's run owner), in both modes."""
    current = current_database.get()
    if current is None:
        raise RuntimeError("No current user")
    return current.email


def pinned_database() -> tuple[str | None, str | None]:
    """The current step's pinned (url, kind), for handing to a background job it starts."""
    current = current_database.get()
    return (current.url, current.kind) if current else (None, None)


def mark_migrated(url: str) -> None:
    """Record that `url` was migrated by this process (Settings migrates before it saves)."""
    _migrated.add(url)


async def engine_for(url: str, kind: str, user: str) -> _Engine:
    """The engine for `url`: cached, or created (and migrated once per process) on first use."""
    entry = _engines.get(url)
    if entry is not None:
        return entry
    async with _url_locks.setdefault(url, asyncio.Lock()):
        entry = _engines.get(url)
        if entry is not None:
            return entry
        from app.core.user_errors import database_error_message
        from app.db.upgrade import migrate

        stage = "connect"
        engine = None
        revisions: dict = {}
        try:
            engine = _create_engine(url, **USER_POOL_ARGS)
            async with asyncio.timeout(CONNECT_TIMEOUT):
                async with engine.connect():
                    pass
            if url not in _migrated:
                stage = "migrate"
                before, after = await asyncio.to_thread(migrate, url)
                revisions = {"migrated_from": before, "migrated_to": after}
                _migrated.add(url)
        except Exception as exc:
            if engine is not None:
                await engine.dispose()
            message = database_error_message(exc, url, stage)
            logger.error("db.engine.failed", user=user, kind=kind, stage=stage, error=message)
            raise DatabaseUnreachable(message) from None
        entry = _Engine(
            engine=engine,
            sessions=async_sessionmaker(engine, expire_on_commit=False),
            session_service=DatabaseSessionService(db_engine=engine),
            kind=kind,
            last_used=time.monotonic(),
        )
        _engines[url] = entry
        logger.info("db.engine.created", user=user, kind=kind, **revisions)
        return entry


async def _recover(entry: _Engine, email: str, url: str) -> None:
    """Restart recovery of `email`'s runs in this database, once per process."""
    key = (email, url)
    if key in _recovered or _recovering.get():
        return
    async with _recovery_locks.setdefault(key, asyncio.Lock()):
        if key in _recovered:
            return
        from app.repositories import runs
        from app.services import task_generation

        token = _recovering.set(True)
        try:
            with entry.in_use():
                async with entry.sessions() as db:
                    interrupted = await runs.mark_interrupted(db, email)
                    await db.commit()
                async with entry.sessions() as db:
                    task_jobs = await task_generation.recover_interrupted(db, email)
                    await db.commit()
        except Exception as exc:
            from app.core.user_errors import log_raw_error

            ref = log_raw_error("db.user.recover_failed", exc, [make_url(url).password], user=email, kind=entry.kind)
            raise DatabaseUnreachable(RECOVER_FAILED_DETAIL.format(ref=ref)) from None
        finally:
            _recovering.reset(token)
        _recovered.add(key)
    logger.info(
        "db.user.recovered", user=email, kind=entry.kind, interrupted_runs=interrupted, interrupted_task_jobs=task_jobs
    )


async def pinned_engine() -> _Engine:
    """The current step's engine (per-user mode): pins the user's database on first access."""
    current = current_database.get()
    if current is None:
        raise RuntimeError("No current user")
    if current.url is None:
        try:
            saved = read_user_database(current.email)
        except DatabaseSettingsUnreadable:
            logger.warning("db.user_database.unreadable", user=current.email)
            raise
        if saved is None:
            raise DatabaseNotConfigured()
        current.url, current.kind = saved["url"], saved["kind"]
    entry = await engine_for(current.url, current.kind, current.email)
    await _recover(entry, current.email, current.url)
    return entry


async def dispose_idle_engines(max_idle: float = IDLE_DISPOSE_SECONDS) -> None:
    """Dispose engines with no open session that have been unused for `max_idle` seconds."""
    now = time.monotonic()
    for url, entry in list(_engines.items()):
        idle = now - entry.last_used
        if entry.open_sessions == 0 and idle >= max_idle:
            del _engines[url]  # first, so no new step picks it up
            await entry.engine.dispose()
            logger.info("db.engine.disposed", kind=entry.kind, idle_minutes=round(idle / 60))


async def sweep_idle_engines() -> None:
    """Background task: dispose idle engines every IDLE_SWEEP_SECONDS."""
    while True:
        await asyncio.sleep(IDLE_SWEEP_SECONDS)
        try:
            await dispose_idle_engines()
        except Exception:
            logger.exception("db.engine.sweep_failed")


async def dispose_all_engines() -> None:
    """Shutdown: dispose the shared engine and every user engine."""
    if _engine is not None:
        await _engine.dispose()  # ADK does not dispose an engine it was given
    while _engines:
        _, entry = _engines.popitem()
        await entry.engine.dispose()


# ── Sessions ──────────────────────────────────────────────────────────────────

def _shared_sessions() -> async_sessionmaker[AsyncSession]:
    """The shared session maker."""
    if _session_maker is None:
        raise RuntimeError("The shared database is not initialised.")
    return _session_maker


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one AsyncSession per request, on the shared or the pinned database."""
    if not per_user_mode():
        async with _shared_sessions()() as db:
            yield db
        return
    entry = await pinned_engine()
    with entry.in_use():
        async with entry.sessions() as db:
            yield db


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """AsyncSession for code that runs outside a request (orchestrator, background tasks).
    Commits on exit."""
    if not per_user_mode():
        async with _shared_sessions()() as db:
            yield db
            await db.commit()
        return
    entry = await pinned_engine()
    with entry.in_use():
        async with entry.sessions() as db:
            yield db
            await db.commit()
