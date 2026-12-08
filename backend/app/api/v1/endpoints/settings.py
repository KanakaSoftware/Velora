"""Settings endpoints (database, AI model, file storage) and the setup state."""

from fastapi import APIRouter, Depends
from fastapi.exceptions import RequestValidationError

from app.api.deps import CurrentUserEmailDep, DbDep, require_database
from app.core.docker_host import docker_sqlite_error
from app.schemas.settings import (
    ConnectionTestOut,
    DatabaseSavedOut,
    DatabaseSettingsIn,
    ModelSettingsIn,
    SettingsOut,
    SetupOut,
    StorageSettingsIn,
)
from app.services import settings as settings_service
from app.services.storage import storage_url_error

setup_router = APIRouter()
router = APIRouter()

_NEEDS_DATABASE = [Depends(require_database)]  # model and storage are stored in the caller's database


def _test_out(error: str | None, warnings: list[str] | None = None) -> ConnectionTestOut:
    """{ok: true}, {ok: true, warnings} or {ok: false, error}."""
    return ConnectionTestOut(ok=error is None, error=error, warnings=warnings or None)


def _reject_field(field: str, message: str | None, value: str | None) -> None:
    """A 422 on `field` with `message` as is (no "Value error, " prefix); nothing when `message` is None."""
    if message is not None:
        raise RequestValidationError([{"type": "value_error", "loc": ("body", field), "msg": message, "input": value}])


def _check_database_body(body: DatabaseSettingsIn) -> None:
    """A SQLite database is a file name in the data folder, not a path; in Docker, a SQLite URL must point; inside the data folder."""
    if body.kind == "sqlite":
        _reject_field("name", settings_service.sqlite_name_error(body.name), body.name)
    elif body.kind == "url":
        _reject_field("url", settings_service.database_url_error(body.url), body.url)
        _reject_field("url", docker_sqlite_error(body.url), body.url)


def _check_storage_body(body: StorageSettingsIn) -> None:
    """Cloud storage is a gs://, s3:// or az:// URL."""
    if body.type == "cloud":
        _reject_field("url", storage_url_error(body.url), body.url)


@setup_router.get("", response_model=SetupOut, response_model_exclude_none=True)
async def get_setup(_: CurrentUserEmailDep):
    """Whether the caller's database is attached and works."""
    return SetupOut(**await settings_service.setup_state())


@router.get("", response_model=SettingsOut)
async def get_settings(user_email: CurrentUserEmailDep):
    """All three sections; without a working database, only the database."""
    return await settings_service.get_settings(user_email)


@router.post("/database/test", response_model=ConnectionTestOut, response_model_exclude_none=True)
async def database_test(body: DatabaseSettingsIn, user_email: CurrentUserEmailDep):
    """Connect, then create and drop a table; works without a database attached."""
    _check_database_body(body)
    return _test_out(await settings_service.check_database(body, user_email))


@router.put("/database", response_model=DatabaseSavedOut)
async def save_database(body: DatabaseSettingsIn, user_email: CurrentUserEmailDep):
    """Test, migrate and save the caller's database; it applies from their next step."""
    _check_database_body(body)
    return DatabaseSavedOut(state=await settings_service.save_database(body, user_email))


@router.post(
    "/model/test", response_model=ConnectionTestOut, response_model_exclude_none=True, dependencies=_NEEDS_DATABASE
)
async def model_test(body: ModelSettingsIn, user_email: CurrentUserEmailDep, db: DbDep):
    """Send one short request to the model."""
    return _test_out(*await settings_service.check_model(db, body, user_email))


@router.put("/model", dependencies=_NEEDS_DATABASE)
async def save_model(body: ModelSettingsIn, user_email: CurrentUserEmailDep, db: DbDep) -> dict:
    """Test and save the model; used from the next step. Adds `warnings` for an Ollama model likely to fail runs."""
    return await settings_service.save_model(db, body, user_email)


@router.post(
    "/storage/test", response_model=ConnectionTestOut, response_model_exclude_none=True, dependencies=_NEEDS_DATABASE
)
async def storage_test(body: StorageSettingsIn, user_email: CurrentUserEmailDep, db: DbDep):
    """Write, read back and delete a check file."""
    _check_storage_body(body)
    return _test_out(await settings_service.check_storage(db, body, user_email))


@router.put("/storage", dependencies=_NEEDS_DATABASE)
async def save_storage(body: StorageSettingsIn, user_email: CurrentUserEmailDep, db: DbDep) -> dict:
    """Test and save the storage; used from the next file written or read."""
    _check_storage_body(body)
    return await settings_service.save_storage(db, body, user_email)
