"""
Structured logging configuration using structlog.

Call configure_logging() once at app startup (main.py lifespan).

Output format
-------------
LOG_FORMAT=dev   (default) – colourful, human-readable console output
LOG_FORMAT=json             – newline-delimited JSON, one object per record

Every log record includes:
  timestamp  – ISO-8601 UTC
  level      – debug / info / warning / error / critical
  logger     – dotted module path  (e.g. app.orchestrator.orchestrator)
  event      – the log message string
  + any keyword args bound via bind_request_context() or passed directly

Third-party libraries (FastAPI, uvicorn, google-adk, …) are routed through
stdlib logging and then bridged into structlog so everything lands in one stream.

Utilities
---------
bind_request_context(session_id, request_id)
    Bind per-request fields to structlog contextvars so every log record
    emitted during that request automatically carries them.

clear_request_context()
    Drop the contextvars bindings (call in middleware finally-block).

timed(logger, event, **kw)
    Async context manager that logs event.start on enter and
    event.done (with elapsed_ms) on exit, or event.error on exception.
"""

from __future__ import annotations

import contextlib
import logging
import logging.handlers
import os
import sys
import time
from pathlib import Path
from typing import Any

import structlog


def _mask_log_secrets(logger: Any, method: str, event_dict: dict) -> dict:
    """Mask the step's secrets (API keys) in a record; see app.core.secrets.mask_log_secrets."""
    from app.core.secrets import mask_log_secrets  # imported late: logging is set up first

    return mask_log_secrets(logger, method, event_dict)


def configure_logging() -> None:
    """Configure structlog + stdlib root logger.  Call once at startup."""
    log_level_name = os.environ.get("LOG_LEVEL", "INFO").upper()
    log_level = getattr(logging, log_level_name, logging.INFO)
    log_format = os.environ.get("LOG_FORMAT", "dev").lower()

    shared_processors: list = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        _mask_log_secrets,  # last: sees the final fields and the exception
    ]

    renderer = (
        structlog.processors.JSONRenderer()
        if log_format == "json"
        else structlog.dev.ConsoleRenderer(colors=True)
    )

    structlog.configure(
        processors=shared_processors
        + [structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        processor=renderer,
        foreign_pre_chain=shared_processors,
    )

    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(stdout_handler)
    root_logger.setLevel(log_level)

    # Local-only file logging — only active when LOG_FILE is set.
    # Leave LOG_FILE unset (or empty) in production to skip file output.
    log_file = os.environ.get("LOG_FILE", "").strip()
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            log_path,
            maxBytes=10 * 1024 * 1024,  # 10 MB per file
            backupCount=5,
            encoding="utf-8",
        )
        # Mirror the terminal format exactly, but strip ANSI colour codes
        # (colour escapes render as garbage in plain-text files).
        file_renderer = (
            structlog.processors.JSONRenderer()
            if log_format == "json"
            else structlog.dev.ConsoleRenderer(colors=False)
        )
        file_formatter = structlog.stdlib.ProcessorFormatter(
            processor=file_renderer,
            foreign_pre_chain=shared_processors,
        )
        file_handler.setFormatter(file_formatter)
        root_logger.addHandler(file_handler)

    # Silence very noisy third-party loggers.
    for name in (
        "opentelemetry",
        "google.auth",
        "urllib3.connectionpool",
        "httpx",
        # ADK/Gemini model-call internals: "Sending out request", "Response received",
        # "AFC is enabled" — not useful at INFO in dev; keep warnings/errors.
        "google_adk",
        "google_genai",
        "aiosqlite",
    ):
        logging.getLogger(name).setLevel(logging.WARNING)


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Return a structlog logger bound to *name* (defaults to caller module)."""
    return structlog.get_logger(name)


def bind_request_context(**kw: Any) -> None:
    """Bind key/value pairs to structlog contextvars for the current async task.

    Typical usage in FastAPI middleware::

        bind_request_context(request_id=req_id, session_id=sid)
    """
    structlog.contextvars.bind_contextvars(**kw)


def clear_request_context() -> None:
    """Clear all structlog contextvars bindings (call in middleware finally-block)."""
    structlog.contextvars.clear_contextvars()


@contextlib.asynccontextmanager
async def timed(logger: Any, event: str, **kw: Any):
    """Async context manager that logs timing around a block.

    Emits ``<event>.start`` on entry, ``<event>.done`` with elapsed_ms on
    clean exit, and ``<event>.error`` with exc_info on exception (then re-raises).

    Example::

        async with timed(logger, "orchestrator.agent", agent=name, session_id=sid):
            output = await ctx.run_node(agent, agent_input)
    """
    logger.debug(f"{event}.start", **kw)
    t0 = time.perf_counter()
    try:
        yield
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        logger.info(f"{event}.done", elapsed_ms=elapsed_ms, **kw)
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        logger.error(
            f"{event}.error",
            elapsed_ms=elapsed_ms,
            error=str(exc),
            exc_info=True,
            **kw,
        )
        raise
