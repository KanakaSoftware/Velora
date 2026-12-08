from dotenv import load_dotenv
load_dotenv()  # must run before any google-genai/ADK imports

from app.core.docker_host import check_docker_sqlite_url, rewrite_environ_hosts
rewrite_environ_hosts()  # before LiteLLM and obstore read the model and endpoint variables

import asyncio
import logging
import time
import uuid
import warnings
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import router as v1_router
from app.core.auth.config_check import check_auth_config
from app.core.config import settings
from app.core.instance_config import (
    DatabaseSettingsUnreadable,
    app_key,
    legacy_database_saved,
    per_user_mode,
    user_count,
)
from app.core.llm import check_model_environment
from app.core.logging_config import (
    configure_logging,
    get_logger,
    bind_request_context,
    clear_request_context,
)
from app.db.session import (
    DATABASE_UNREADABLE_DETAIL,
    DatabaseNotConfigured,
    DatabaseUnreachable,
    dispose_all_engines,
    init_database,
    sweep_idle_engines,
)
from app.services.settings import run_restart_recovery
from app.services.storage import (
    STORAGE_KEY_UNREADABLE_DETAIL,
    StorageFileMissing,
    StorageSettingsUnreadable,
    init_storage,
)

# Configure structured logging before anything else.
configure_logging()

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Silence noisy third-party loggers
# ---------------------------------------------------------------------------

class _OtelContextFilter(logging.Filter):
    """Drop the spurious 'Failed to detach context' messages from OTel."""
    def filter(self, record: logging.LogRecord) -> bool:
        return "Failed to detach context" not in record.getMessage()

logging.getLogger("opentelemetry.context").addFilter(_OtelContextFilter())
warnings.filterwarnings("ignore", category=UserWarning, message=".*JSON_SCHEMA_FOR_FUNC_DECL.*")


# ---------------------------------------------------------------------------
# Application lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "app.startup",
        project=settings.PROJECT_NAME,
        version=settings.VERSION,
        cors_origins=settings.CORS_ORIGINS,
        model=settings.DEFAULT_MODEL,
    )
    app_key()  # created now, so a config file that can't be written stops startup
    if settings.DEFAULT_MODEL:
        check_model_environment()

    sweep = None
    if per_user_mode():
        # Each user's database is migrated and recovered on their first call to it.
        logger.info("app.startup.per_user_databases", users=user_count())
        if legacy_database_saved():
            logger.warning(
                "config.legacy_database_ignored", detail="Attach your database in Settings, or set DATABASE_URL."
            )
        sweep = asyncio.create_task(sweep_idle_engines())
    else:
        check_docker_sqlite_url(settings.DATABASE_URL)
        init_database(settings.DATABASE_URL)
        # Restart recovery: background agent tasks and in-flight Q&A turns died with
        # the previous process. Runs waiting for an answer resume from the database.
        # Task generation jobs died too: those runs go back to their previous status.
        await run_restart_recovery()

    await init_storage()
    await check_auth_config()

    yield
    logger.info("app.shutdown")
    if sweep is not None:
        sweep.cancel()
    await dispose_all_engines()


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title=settings.PROJECT_NAME, version=settings.VERSION, lifespan=lifespan)

_cors_origins = [settings.CORS_ORIGINS]
logger.info("cors.configured", allow_origins=_cors_origins)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Request / response middleware
# ---------------------------------------------------------------------------

@app.middleware("http")
async def request_logging_middleware(request: Request, call_next) -> Response:
    """
    Per-request structured logging.

    - Generates a unique request_id (X-Request-ID header honoured if present).
    - Binds request_id to structlog contextvars so every downstream log record
      carries it automatically.
    - Logs method, path, query string, client IP on entry.
    - Logs status_code and elapsed_ms on exit.
    - Logs full exception detail (exc_info) if the handler raises unhandled.
    """
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    client_ip = request.client.host if request.client else "unknown"

    bind_request_context(request_id=request_id)

    # Polling GET /runs/{id}/status calls are very frequent — log at DEBUG to avoid noise.
    is_poll = request.method == "GET" and request.url.path.endswith("/status")
    _log = logger.debug if is_poll else logger.info

    _log(
        "http.request.received",
        method=request.method,
        path=request.url.path,
        # Auth routes carry sign-in codes in the query: never log it.
        query=None if request.url.path.startswith("/v1/auth/") else str(request.url.query) or None,
        client_ip=client_ip,
        content_type=request.headers.get("content-type"),
    )

    start = time.perf_counter()
    try:
        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        _log(
            "http.request.completed",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            elapsed_ms=elapsed_ms,
        )
        response.headers["X-Request-ID"] = request_id
        return response
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        logger.error(
            "http.request.unhandled_exception",
            method=request.method,
            path=request.url.path,
            elapsed_ms=elapsed_ms,
            error=str(exc),
            exc_info=True,
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
            headers={"X-Request-ID": request_id},
        )
    finally:
        clear_request_context()


# ---------------------------------------------------------------------------
# Global exception handler (catches errors that slip past route handlers)
# ---------------------------------------------------------------------------

@app.exception_handler(StorageSettingsUnreadable)
async def storage_unreadable_handler(request: Request, exc: StorageSettingsUnreadable):
    """A document can't be read or written until the storage key is entered again."""
    return JSONResponse(status_code=409, content={"detail": STORAGE_KEY_UNREADABLE_DETAIL})


@app.exception_handler(StorageFileMissing)
async def storage_file_missing_handler(request: Request, exc: StorageFileMissing):
    """A stored file isn't in the user's current storage: say so instead of a 500."""
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(DatabaseNotConfigured)
@app.exception_handler(DatabaseUnreachable)
async def database_unavailable_handler(request: Request, exc: Exception):
    """The caller's database is missing or down: 503 with the message for the user."""
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(DatabaseSettingsUnreadable)
async def database_unreadable_handler(request: Request, exc: DatabaseSettingsUnreadable):
    """The caller's saved database can't be decrypted until it is entered again."""
    return JSONResponse(status_code=503, content={"detail": DATABASE_UNREADABLE_DETAIL})


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(
        "http.unhandled_exception",
        method=request.method,
        path=request.url.path,
        error_type=type(exc).__name__,
        error=str(exc),
        exc_info=True,
    )
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


app.include_router(v1_router)
