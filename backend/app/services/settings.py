"""Settings sections: show, test and save the database, the AI model and the file storage."""

import asyncio
import importlib
import json
import re
from pathlib import PurePosixPath

import httpx

from cryptography.fernet import InvalidToken
from fastapi import HTTPException, status
from sqlalchemy import Column, Integer, MetaData, Table, func, literal_column, select
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import NoSuchModuleError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.core.docker_host import host_db_url, host_url
from app.core.instance_config import (
    DatabaseSettingsUnreadable,
    per_user_mode,
    read_user_database,
    write_user_database,
)
from app.core.llm import KEY_REQUIRED_PROVIDERS, litellm_args
from app.core.logging_config import get_logger
from app.core.secrets import decrypt, encrypt
from app.core.user_errors import (
    MSSQL_ODBC_DRIVER,
    database_error_message,
    log_raw_error,
    missing_storage_secrets_message,
    model_error_message,
    storage_error_message,
)
from app.db.base import utcnow
from app.db.models import AppSetting, Run, RunStatus
from app.db.session import (
    DATABASE_UNREADABLE_DETAIL,
    DatabaseNotConfigured,
    DatabaseUnreachable,
    driver_connect_args,
    mark_migrated,
    pinned_engine,
    session_scope,
)
from app.db.upgrade import ensure_sqlite_folder, migrate as _migrate
from app.repositories import runs
from app.schemas.settings import (
    SERVER_DATABASE_KINDS,
    STORAGE_FIELDS,
    STORAGE_SECRETS,
    DatabaseSettingsIn,
    ModelSettingsIn,
    StorageSettingsIn,
    secret_out,
)
from app.services import task_generation
from app.services.storage import build_saved_storage

logger = get_logger(__name__)

MANAGED_DETAIL = "Managed by the server config."
DATABASE_BUSY_DETAIL = "A run is in progress. Change the database when it has finished."
BUSY_STATUSES = (RunStatus.QNA_RUNNING, RunStatus.GENERATING_SPEC, RunStatus.GENERATING_TASKS)

DATABASE_TEST_TIMEOUT = 15  # seconds
DATABASE_CHECK_TABLE = "velora_setup_check"
# kind → (SQLAlchemy driver, default port, uv extra that installs the driver)
DATABASE_DRIVERS: dict[str, tuple[str, int | None, str | None]] = {
    "postgresql": ("postgresql+asyncpg", 5432, None),
    "mysql": ("mysql+aiomysql", 3306, "mysql"),
    "mssql": ("mssql+aioodbc", 1433, "mssql"),
    "oracle": ("oracle+oracledb", 1521, "oracle"),
    "sqlite": ("sqlite+aiosqlite", None, "sqlite"),
}
# kind → query string the form's URL needs; ODBC needs the driver by name
DATABASE_URL_QUERY: dict[str, dict[str, str]] = {
    "mssql": {"driver": MSSQL_ODBC_DRIVER, "TrustServerCertificate": "yes"},
}

DATABASE_URL_QUERY_DETAIL = "Remove the options after ? from the URL: connection options can't be set here."
DATABASE_URL_DRIVER_DETAIL = (
    f"Use one of these drivers: {', '.join(driver for driver, _, _ in DATABASE_DRIVERS.values())}."
)
URL_PASSWORD_MASK = "***"  # how render_as_string(hide_password=True) shows a password
# SQLite files from Settings live in the data folder, named by the user.
SQLITE_FOLDER = "data/databases"
SQLITE_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
SQLITE_NAME_DETAIL = "Enter a file name only (letters, digits, - and _), not a path."

MODEL_TEST_PROMPT = "Reply with OK."
MODEL_TEST_MAX_TOKENS = 5
MODEL_TEST_TIMEOUT = 30  # seconds
API_KEY_REQUIRED = "An API key is required."

# A local Ollama model below these tends to fail runs: invalid JSON, or prompts cut off.
OLLAMA_SHOW_TIMEOUT = 10  # seconds
OLLAMA_MIN_BILLION_PARAMETERS = 7
OLLAMA_MIN_CONTEXT = 16_384
OLLAMA_NO_TOOLS = "This model doesn't support tool calls, which the app's agents use. Pick a model with tool support."
OLLAMA_THINKING = (
    "This model writes its reasoning before it answers, which can break the structured replies the app needs. "
    "A model without thinking is safer."
)
OLLAMA_SMALL = (
    "Small models ({size}) often fail to produce replies the app can use. A model of 7B or more is recommended."
)
OLLAMA_SMALL_CONTEXT = (
    "This model's context is {num_ctx} tokens; the app's prompts need at least 16384, and longer ones are cut off."
)
OLLAMA_CONTEXT_UNKNOWN = (
    "Make sure Ollama's context length is at least 16384 tokens (OLLAMA_CONTEXT_LENGTH, or num_ctx in a "
    "Modelfile). Ollama's default is smaller, and longer prompts are cut off without an error."
)

# Secrets whose last 4 characters mean nothing (a password, the end of a JSON file).
_NO_LAST4 = {"password", "service_account_json"}

# Why the caller's database can't be used right now.
DATABASE_PROBLEMS = (DatabaseNotConfigured, DatabaseSettingsUnreadable, DatabaseUnreachable)


def _conflict(detail: str) -> HTTPException:
    """A 409 with `detail`."""
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


# ── Setup state and restart recovery ──────────────────────────────────────────

def problem_detail(exc: Exception) -> str:
    """The user message for one of DATABASE_PROBLEMS."""
    return DATABASE_UNREADABLE_DETAIL if isinstance(exc, DatabaseSettingsUnreadable) else str(exc)


async def database_problem() -> Exception | None:
    """Why the caller's database can't be used (one of DATABASE_PROBLEMS), or None when it works."""
    if not per_user_mode():
        return None
    try:
        await pinned_engine()
    except DATABASE_PROBLEMS as exc:
        return exc
    return None


async def setup_state() -> dict:
    """The caller's state: database_required, database_unreachable (with detail) or ready."""
    problem = await database_problem()
    if problem is None:
        return {"state": "ready"}
    if isinstance(problem, DatabaseNotConfigured):
        return {"state": "database_required"}
    return {"state": "database_unreachable", "detail": problem_detail(problem)}


async def run_restart_recovery() -> None:
    """Shared mode, at startup: fail runs whose work died with the previous process; task generation goes back a step."""
    async with session_scope() as db:
        interrupted = await runs.mark_interrupted(db)
        interrupted_task_jobs = await task_generation.recover_interrupted(db)
    logger.info(
        "app.startup.restart_recovery", interrupted_runs=interrupted, interrupted_task_jobs=interrupted_task_jobs
    )


async def busy_run_count(user_email: str | None = None) -> int:
    """Runs whose work is in progress (Q&A turn, spec or task generation); only `user_email`'s when given."""
    query = select(func.count()).select_from(Run).where(Run.status.in_(BUSY_STATUSES))
    if user_email is not None:
        query = query.where(Run.user_email == user_email)
    async with session_scope() as db:
        return await db.scalar(query)


async def get_settings(user_email: str) -> dict:
    """All three sections; model and storage need the caller's database to work."""
    problem = await database_problem()
    database = database_section(user_email, problem)
    if problem is not None:
        return {"model": {"needs_database": True}, "storage": {"needs_database": True}, "database": database}
    async with session_scope() as db:
        return {
            "model": await model_section(db, user_email),
            "storage": await storage_section(db, user_email),
            "database": database,
        }


# ── Saved rows ────────────────────────────────────────────────────────────────

async def _load(db: AsyncSession, user_email: str, name: str) -> tuple[AppSetting | None, dict | None]:
    """The user's row and its decrypted secrets (None when they can't be decrypted)."""
    row = await db.get(AppSetting, (user_email, name))
    if row is None:
        return None, None
    try:
        return row, decrypt(row.secrets) if row.secrets else {}
    except InvalidToken:
        return row, None


async def _save(db: AsyncSession, user_email: str, name: str, data: dict, secrets: dict) -> None:
    """Insert or replace the user's section; secrets are encrypted, and none are stored when there are none."""
    row = await db.get(AppSetting, (user_email, name))
    token = encrypt(secrets) if secrets else None
    if row is None:
        db.add(AppSetting(user_email=user_email, name=name, data=json.dumps(data), secrets=token))
    else:
        row.data, row.secrets = json.dumps(data), token
        row.updated_at = utcnow()  # even when nothing changed: the storage cache keys on it
    await db.commit()


def _secrets_out(row: AppSetting, secrets: dict | None, names: tuple[str, ...]) -> dict:
    """Each secret as {set, last4}; unreadable secrets show as set, with no last4."""
    if secrets is None:
        return {name: {"set": row.secrets is not None, "last4": None} for name in names}
    return {name: secret_out(secrets.get(name), name not in _NO_LAST4) for name in names}


# ── Database ──────────────────────────────────────────────────────────────────

def _saved_url(user_email: str) -> str | None:
    """The caller's saved database URL; None when there is none or it can't be read."""
    try:
        saved = read_user_database(user_email)
    except DatabaseSettingsUnreadable:
        return None
    return saved["url"] if saved else None


def database_section(user_email: str, problem: Exception | None = None) -> dict:
    """The caller's database as the form shows it, with `error` when it can't be used; the password is never returned."""
    if not per_user_mode():
        return {"managed_by_config": True}
    try:
        saved = read_user_database(user_email)
    except DatabaseSettingsUnreadable:
        return {"managed_by_config": False, "configured": True, "readable": False, "error": DATABASE_UNREADABLE_DETAIL}
    if saved is None:
        return {"managed_by_config": False, "configured": False}
    url = make_url(saved["url"])
    kind = saved["kind"]
    out: dict = {"managed_by_config": False}
    if kind in SERVER_DATABASE_KINDS:
        out.update(
            kind=kind, host=url.host, port=url.port, database=url.database, username=url.username,
            password=secret_out(url.password, show_last4=False),
        )
    elif kind == "sqlite":
        out.update(kind=kind, name=PurePosixPath(url.database).stem)
    else:  # url kind
        out.update(kind="url", url=url.render_as_string(hide_password=True))
    if problem is not None:
        out["error"] = problem_detail(problem)
    return out


def build_database_url(body: DatabaseSettingsIn, saved_url: str | None) -> str:
    """The URL for the form; an empty password (or *** in a url) keeps the saved one when nothing else changed."""
    saved = make_url(saved_url) if saved_url else None
    if body.kind == "url":
        url = make_url(body.url)
        if url.password == URL_PASSWORD_MASK and saved is not None and (
            saved.render_as_string(hide_password=True) == url.render_as_string(hide_password=True)
        ):
            url = saved
        return url.render_as_string(hide_password=False)
    driver, default_port, _ = DATABASE_DRIVERS[body.kind]
    if body.kind == "sqlite":
        return URL.create(driver, database=f"{SQLITE_FOLDER}/{body.name}.db").render_as_string(hide_password=False)
    url = URL.create(
        driver, username=body.username, password=body.password or None,
        host=body.host, port=body.port or default_port, database=body.database,
        query=DATABASE_URL_QUERY.get(body.kind, {}),
    )
    if not body.password and saved is not None and url.set(password=saved.password) == saved:
        url = saved
    return url.render_as_string(hide_password=False)


def database_url_error(url: str | None) -> str | None:
    """None for a URL with one of our drivers and no query string, else the message."""
    try:
        parsed = make_url(url or "")
    except Exception:
        return None
    if parsed.drivername not in {driver for driver, _, _ in DATABASE_DRIVERS.values()}:
        return DATABASE_URL_DRIVER_DETAIL
    return DATABASE_URL_QUERY_DETAIL if parsed.query else None


def sqlite_name_error(name: str | None) -> str | None:
    """None for a SQLite file name the form accepts, else the message."""
    return None if name and SQLITE_NAME.fullmatch(name) else SQLITE_NAME_DETAIL


def _missing_driver_message(url: str) -> str | None:
    """How to install the driver the URL names; None for a driver we don't know."""
    drivername = make_url(url).drivername
    for kind, (driver, _, extra) in DATABASE_DRIVERS.items():
        if driver == drivername and extra:
            return f"The {kind} driver isn't installed. Install it with: uv sync --extra {extra}, then try again."
    return None


async def check_database_url(url: str) -> str | None:
    """None when the database can be reached and the account can create tables, else the error.
    Connects to localhost through Docker's host name when in Docker; the error names `url` as typed."""
    importlib.invalidate_caches()  # find a driver installed while the backend runs
    try:
        ensure_sqlite_folder(url)
        engine = create_async_engine(host_db_url(url), poolclass=NullPool, connect_args=driver_connect_args(url))
    except (ModuleNotFoundError, NoSuchModuleError) as exc:
        return _missing_driver_message(url) or database_error_message(exc, url, "connect")
    except Exception as exc:  # a URL SQLAlchemy can't parse
        return database_error_message(exc, url, "connect")
    check_table = Table(DATABASE_CHECK_TABLE, MetaData(), Column("id", Integer, primary_key=True))
    stage = "connect"
    try:
        async with asyncio.timeout(DATABASE_TEST_TIMEOUT):
            async with engine.begin() as conn:
                await conn.execute(select(literal_column("1")))  # Oracle gets FROM DUAL
                # Connected: from here on (the drop before the create included) a failure means
                # the account can't create tables.
                stage = "create_table"
                await conn.run_sync(lambda sync_conn: check_table.drop(sync_conn, checkfirst=True))
                await conn.run_sync(check_table.create)
                await conn.run_sync(check_table.drop)
    except TimeoutError:
        return f"No answer from the database within {DATABASE_TEST_TIMEOUT} s."
    except ModuleNotFoundError as exc:
        return _missing_driver_message(url) or database_error_message(exc, url, stage)
    except Exception as exc:
        return database_error_message(exc, url, stage)
    finally:
        await engine.dispose()
    return None


async def check_database(body: DatabaseSettingsIn, user_email: str) -> str | None:
    """Test the database in the form; a blank password reuses the caller's saved one."""
    if not per_user_mode():
        raise _conflict(MANAGED_DETAIL)
    return await check_database_url(build_database_url(body, _saved_url(user_email)))


async def save_database(body: DatabaseSettingsIn, user_email: str) -> str:
    """Test, migrate and save the caller's database; their next step uses it ("ready")."""
    if not per_user_mode():
        raise _conflict(MANAGED_DETAIL)
    # A guard for the user, not a lock: a step started meanwhile finishes on the database it pinned.
    if await database_problem() is None and await busy_run_count(user_email):
        raise _conflict(DATABASE_BUSY_DETAIL)
    url = build_database_url(body, _saved_url(user_email))
    error = await check_database_url(url)
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    try:
        await asyncio.to_thread(_migrate, url)
    except Exception as exc:
        message = database_error_message(exc, url, "migrate")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message) from None
    mark_migrated(url)
    write_user_database(user_email, url, body.kind)
    logger.info("settings.database.saved", user=user_email, kind=body.kind)
    return "ready"


# ── Model ─────────────────────────────────────────────────────────────────────

async def model_section(db: AsyncSession, user_email: str) -> dict:
    """The model saved in Settings; the API key shows only as {set, last4}."""
    if settings.DEFAULT_MODEL:
        return {"managed_by_config": True}
    row, secrets = await _load(db, user_email, "model")
    if row is None:
        return {"managed_by_config": False, "configured": False}
    return {
        "managed_by_config": False,
        "configured": True,
        "readable": secrets is not None,
        **json.loads(row.data),
        **_secrets_out(row, secrets, ("api_key",)),
    }


def _model_values(body: ModelSettingsIn, saved: dict | None) -> tuple[dict, dict]:
    """The fields to save; an empty api_key keeps the saved one."""
    data = {"provider": body.provider, "model": body.model, "api_base": body.api_base}
    api_key = body.api_key or (saved or {}).get("api_key")
    return data, ({"api_key": api_key} if api_key and body.provider != "ollama" else {})


async def _check_model_values(data: dict, secrets: dict) -> str | None:
    """None when one short request succeeds, else a user message (the raw error is logged)."""
    if data["provider"] in KEY_REQUIRED_PROVIDERS and not secrets.get("api_key"):
        return API_KEY_REQUIRED
    import litellm

    try:
        await litellm.acompletion(
            **litellm_args(data, secrets),
            messages=[{"role": "user", "content": MODEL_TEST_PROMPT}],
            max_tokens=MODEL_TEST_MAX_TOKENS,
            timeout=MODEL_TEST_TIMEOUT,
            num_retries=0,
        )
    except Exception as exc:
        return model_error_message(
            exc, data, secrets=secrets.values(), timeout=MODEL_TEST_TIMEOUT, provider=data["provider"]
        )
    return None


def _billion_parameters(size: str | None) -> float | None:
    """Ollama's parameter_size ("3.1B", "494.03M") in billions; None when it can't be read."""
    match = re.fullmatch(r"([\d.]+)\s*([BM])", size or "")
    if not match:
        return None
    value = float(match.group(1))
    return value if match.group(2) == "B" else value / 1000


async def model_warnings(data: dict) -> list[str]:
    """Warnings about an Ollama model that is likely to fail runs, from Ollama's own description of it.
    Empty for other providers, or when Ollama can't describe the model."""
    if data["provider"] != "ollama":
        return []
    try:
        async with httpx.AsyncClient(timeout=OLLAMA_SHOW_TIMEOUT) as client:
            response = await client.post(f"{host_url(data['api_base']).rstrip('/')}/api/show", json={"model": data["model"]})
            response.raise_for_status()
            info = response.json()
    except Exception as exc:  # an older Ollama, or the model test already reported the problem
        log_raw_error("settings.model.ollama_show_failed", exc, traceback=False)
        return []

    warnings = []
    capabilities = info.get("capabilities")
    if capabilities is not None and "tools" not in capabilities:
        warnings.append(OLLAMA_NO_TOOLS)
    if capabilities and "thinking" in capabilities:
        warnings.append(OLLAMA_THINKING)
    size = (info.get("details") or {}).get("parameter_size")
    billions = _billion_parameters(size)
    if billions is not None and billions < OLLAMA_MIN_BILLION_PARAMETERS:
        warnings.append(OLLAMA_SMALL.format(size=size))
    num_ctx = re.search(r"^num_ctx\s+(\d+)", info.get("parameters") or "", re.MULTILINE)
    if num_ctx is None:
        warnings.append(OLLAMA_CONTEXT_UNKNOWN)  # set by OLLAMA_CONTEXT_LENGTH, or left at the default
    elif int(num_ctx.group(1)) < OLLAMA_MIN_CONTEXT:
        warnings.append(OLLAMA_SMALL_CONTEXT.format(num_ctx=num_ctx.group(1)))
    return warnings


async def check_model(db: AsyncSession, body: ModelSettingsIn, user_email: str) -> tuple[str | None, list[str]]:
    """Test the model in the form: the error, or warnings about a model likely to fail runs."""
    if settings.DEFAULT_MODEL:
        raise _conflict(MANAGED_DETAIL)
    _, saved = await _load(db, user_email, "model")
    data, secrets = _model_values(body, saved)
    error = await _check_model_values(data, secrets)
    return error, [] if error else await model_warnings(data)


async def save_model(db: AsyncSession, body: ModelSettingsIn, user_email: str) -> dict:
    """Test and save the model; it is used from the next step."""
    if settings.DEFAULT_MODEL:
        raise _conflict(MANAGED_DETAIL)
    _, saved = await _load(db, user_email, "model")
    data, secrets = _model_values(body, saved)
    error = await _check_model_values(data, secrets)
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    await _save(db, user_email, "model", data, secrets)
    logger.info("settings.model.saved", provider=body.provider, model=body.model)
    warnings = await model_warnings(data)
    return {**await model_section(db, user_email), **({"warnings": warnings} if warnings else {})}


# ── Storage ───────────────────────────────────────────────────────────────────

async def storage_section(db: AsyncSession, user_email: str) -> dict:
    """The storage saved in Settings, or the default folder; secrets show only as {set, last4}."""
    if settings.STORAGE_URL:
        return {"managed_by_config": True}
    row, secrets = await _load(db, user_email, "storage")
    data = json.loads(row.data) if row is not None else {"type": "local"}
    if data["type"] == "local":
        return {"managed_by_config": False, "type": "local", "is_default": True}
    return {
        "managed_by_config": False,
        "is_default": False,
        "readable": secrets is not None,
        **data,
        **_secrets_out(row, secrets, STORAGE_SECRETS[data["provider"]]),
    }


def _storage_values(
    body: StorageSettingsIn, saved_data: dict | None, saved_secrets: dict | None
) -> tuple[dict, dict, list[str]]:
    """The fields to save and the secrets still missing; an empty secret keeps the saved secret of the same
    name (so S3 -> S3-compatible keeps the secret access key)."""
    if body.type == "local":
        return {"type": "local"}, {}, []
    provider = body.provider
    data = {
        "type": "cloud", "provider": provider, "url": body.url,
        **{name: getattr(body, name) for name in STORAGE_FIELDS[provider]},
    }
    saved = saved_secrets if saved_data and saved_data.get("type") == "cloud" else None
    secrets, missing = {}, []
    for name in STORAGE_SECRETS[provider]:
        value = getattr(body, name) or (saved or {}).get(name)
        if value:
            secrets[name] = value
        else:
            missing.append(name)
    return data, secrets, missing


async def _saved_storage_values(
    db: AsyncSession, body: StorageSettingsIn, user_email: str
) -> tuple[dict, dict, list[str]]:
    """_storage_values against the user's saved storage."""
    row, saved_secrets = await _load(db, user_email, "storage")
    return _storage_values(body, json.loads(row.data) if row is not None else None, saved_secrets)


async def _check_storage_values(data: dict, secrets: dict, missing: list[str]) -> str | None:
    """None when a check file can be written, read back and deleted, else a user message (the raw error is logged)."""
    if missing:
        return missing_storage_secrets_message(data["provider"], missing)
    try:
        await build_saved_storage(data, secrets).check()
    except Exception as exc:
        return storage_error_message(exc, data, secrets.values())
    return None


async def check_storage(db: AsyncSession, body: StorageSettingsIn, user_email: str) -> str | None:
    """Test the storage in the form."""
    return await _check_storage_values(*await _saved_storage_values(db, body, user_email))


async def save_storage(db: AsyncSession, body: StorageSettingsIn, user_email: str) -> dict:
    """Test and save the storage; it is used from the next file written or read."""
    if settings.STORAGE_URL:
        raise _conflict(MANAGED_DETAIL)
    data, secrets, missing = await _saved_storage_values(db, body, user_email)
    error = await _check_storage_values(data, secrets, missing)
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
    await _save(db, user_email, "storage", data, secrets)
    logger.info("settings.storage.saved", type=body.type, provider=body.provider)
    return await storage_section(db, user_email)
