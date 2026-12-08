from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.tokens import InvalidAccessToken, verify_access_token
from app.core.config import settings
from app.core.instance_config import per_user_mode
from app.core.llm import MODEL_KEY_UNREADABLE_DETAIL, MODEL_NOT_SET_DETAIL
from app.core.logging_config import get_logger
from app.core.secrets import readable
from app.db.models import AppSetting, Project, Run
from app.db.session import get_db, pinned_engine, set_current_user
from app.repositories import projects, runs
from app.services.storage import STORAGE_KEY_UNREADABLE_DETAIL

logger = get_logger(__name__)


async def get_api_key(x_api_key: Annotated[str | None, Header()] = None) -> str:
    if not x_api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing API key")
    return x_api_key


ApiKeyDep = Annotated[str, Depends(get_api_key)]


async def get_current_user_email(authorization: Annotated[str | None, Header()] = None) -> str:
    """Verify our access token in the Authorization header and return its (lowercased) email.

    The frontend attaches this header on every request — the email is never trusted
    from request body/form data, only from the signed token.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")

    token = authorization.removeprefix("Bearer ")
    try:
        return verify_access_token(token)
    except InvalidAccessToken as exc:
        logger.warning("auth.token_verification_failed", error=str(exc))
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token") from exc


async def get_current_user(email: Annotated[str, Depends(get_current_user_email)]) -> str:
    """The verified email, set as the current user for the request's database access.
    Must stay async: a sync dependency runs in a thread with a copy of the context, so the
    value would not reach the route."""
    set_current_user(email)
    return email


CurrentUserEmailDep = Annotated[str, Depends(get_current_user)]


async def require_database(_: CurrentUserEmailDep) -> None:
    """503 before any work when the caller's database is missing, unreadable or down (per-user mode)."""
    if per_user_mode():
        await pinned_engine()


async def get_user_db(_: CurrentUserEmailDep) -> AsyncIterator[AsyncSession]:
    """A session on the caller's database; depending on the user sets them before the session opens."""
    async for db in get_db():
        yield db


DbDep = Annotated[AsyncSession, Depends(get_user_db)]


async def require_run_settings(user_email: CurrentUserEmailDep, db: DbDep) -> None:
    """409 unless the caller's run can use the model and the storage: DEFAULT_MODEL or their readable
    saved model, and no saved storage of theirs whose secrets can't be read."""
    if not settings.DEFAULT_MODEL:
        model = await db.get(AppSetting, (user_email, "model"))
        if model is None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MODEL_NOT_SET_DETAIL)
        if not readable(model.secrets):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MODEL_KEY_UNREADABLE_DETAIL)
    if not settings.STORAGE_URL:
        storage = await db.get(AppSetting, (user_email, "storage"))
        if storage is not None and not readable(storage.secrets):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=STORAGE_KEY_UNREADABLE_DETAIL)


RunSettingsDep = Depends(require_run_settings)


def not_found() -> HTTPException:
    """404 for an ID that doesn't exist, belongs to someone else or is deleted (never 403, so IDs can't be probed)."""
    return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")


async def get_owned_project(project_id: str, user_email: CurrentUserEmailDep, db: DbDep) -> Project:
    project = await projects.get_for_user(db, project_id, user_email)
    if project is None:
        raise not_found()
    return project


async def get_owned_run(run_id: str, user_email: CurrentUserEmailDep, db: DbDep) -> Run:
    """404 unless the run and its project exist, belong to the caller and aren't deleted."""
    run = await runs.get_for_user(db, run_id, user_email)
    if run is None:
        raise not_found()
    return run


OwnedProjectDep = Annotated[Project, Depends(get_owned_project)]
OwnedRunDep = Annotated[Run, Depends(get_owned_run)]
