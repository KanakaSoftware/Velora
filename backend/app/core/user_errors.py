"""Short messages for errors sent to clients; the raw error goes only to the log."""

import re
import sqlite3
from collections.abc import Iterable, Iterator
from http import HTTPStatus
from secrets import token_hex

import structlog
from sqlalchemy.engine import make_url

from app.core.docker_host import host_db_url, host_url
from app.core.llm import ModelNotConfigured, ModelSettingsUnreadable, is_model_error, step_model_data
from app.core.logging_config import get_logger
from app.core.parsing import is_invalid_output
from app.core.secrets import mask_secrets, secret_scope, secrets_to_mask
from app.schemas.messages import ERROR_TEXTS

logger = get_logger(__name__)

REF_LENGTH = 8

# Settings label of each provider ("other" and unknown ones: "the provider").
PROVIDER_LABELS = {
    "gemini": "Gemini",
    "anthropic": "Anthropic",
    "openai": "OpenAI",
    "openrouter": "OpenRouter",
    "ollama": "Ollama",
    "openai_compatible": "the OpenAI-compatible server",
}
# Label of LiteLLM's llm_provider, when there is no saved section (DEFAULT_MODEL).
LLM_PROVIDER_LABELS = {
    "gemini": "Gemini",
    "vertex_ai": "Gemini",
    "ollama": "Ollama",
    "ollama_chat": "Ollama",
    "anthropic": "Anthropic",
    "openai": "OpenAI",
    "openrouter": "OpenRouter",
}
UNKNOWN_PROVIDER = "the provider"

STORAGE_LABELS = {
    "gcs": "Google Cloud Storage",
    "s3": "Amazon S3",
    "s3_compatible": "S3-compatible",
    "azure": "Azure Blob Storage",
}
STORAGE_SECRET_LABELS = {
    "secret_access_key": "secret access key",
    "account_key": "account key",
    "service_account_json": "service account JSON",
}

MODEL_FALLBACK = "The AI model request failed. Details are in the server log (ref {ref})."
DATABASE_FALLBACK = "Couldn't connect to the database. Details are in the server log (ref {ref})."
STORAGE_FALLBACK = "The storage test failed. Details are in the server log (ref {ref})."
STEP_FALLBACK = "An unexpected error stopped this step. Details are in the server log (ref {ref})."

MSSQL_ODBC_DRIVER = "ODBC Driver 18 for SQL Server"  # the ODBC driver the SQL Server form's URL names

# Database error codes, by cause.
_LOGIN_SQLSTATES = {"28000", "28P01"}
_LOGIN_CODES = {1045, 18456, "ORA-01017"}
_NO_DATABASE_SQLSTATES = {"3D000"}
_NO_DATABASE_CODES = {1049, 4060}
_ORACLE_SERVICE_CODES = {"ORA-12514", "DPY-6001"}
_UNREACHABLE_CODES = {2003, 2005, "DPY-6005"}
_MSSQL_NATIVE = re.compile(r"\((\d+)\)")
_ODBC_DRIVER_MISSING_SQLSTATES = {"IM002"}
_CERTIFICATE_SQLSTATES = {"08001"}


# ── Reference and log ─────────────────────────────────────────────────────────

def error_ref(run_id: str | None = None) -> str:
    """The run ID's prefix, else the request ID's, else a random one."""
    if run_id:
        return run_id[:REF_LENGTH]
    request_id = structlog.contextvars.get_contextvars().get("request_id")
    return str(request_id)[:REF_LENGTH] if request_id else token_hex(REF_LENGTH // 2)


def log_raw_error(
    event: str,
    exc: BaseException,
    secrets: Iterable[str | None] = (),
    run_id: str | None = None,
    *,
    ref: str | None = None,
    traceback: bool = True,
    **fields,
) -> str:
    """Log the masked raw error at warning, with its type and reference; return the reference.
    The traceback is logged only with `traceback` (errors we don't recognise; a known cause needs one line)."""
    ref = ref or error_ref(run_id)
    if run_id:
        fields["run_id"] = run_id
    secrets = tuple(secrets) + secrets_to_mask(exc)
    inner = list(_chain(exc))[-1]  # ADK's wrapper says only that the node failed
    raw = mask_secrets(str(inner) or type(inner).__name__, secrets)
    if traceback:
        fields["exc_info"] = True
    with secret_scope(secrets):  # the traceback is rendered with these masked too
        logger.warning(event, error=raw, error_type=type(inner).__name__, error_ref=ref, **fields)
    return ref


# ── Exception chains ──────────────────────────────────────────────────────────

def _chain(exc: BaseException | None) -> Iterator[BaseException]:
    """`exc` and what it wraps: ADK's `.error` and `__cause__`, as is_model_error unwraps them."""
    seen: set[int] = set()
    while isinstance(exc, BaseException) and id(exc) not in seen:
        seen.add(id(exc))
        yield exc
        inner = getattr(exc, "error", None)
        exc = inner if isinstance(inner, BaseException) else exc.__cause__


def find_error(exc: BaseException | None, types: type | tuple[type, ...]) -> BaseException | None:
    """The first exception of `types` in the chain."""
    return next((e for e in _chain(exc) if isinstance(e, types)), None)


def _own_message(exc: BaseException) -> str | None:
    """The message of an error we wrote for users, anywhere in the chain."""
    from app.services.git_reader import GitReadError  # imported here: services sit above app.core
    from app.services.storage import StorageFileMissing, StorageSettingsUnreadable
    from app.services.task_generation import TaskGenerationError
    from app.services.uploads import UploadsUnreadable

    own = (
        GitReadError, TaskGenerationError, ModelNotConfigured, ModelSettingsUnreadable,
        StorageSettingsUnreadable, StorageFileMissing, UploadsUnreadable,
    )
    error = find_error(exc, own)
    return str(error) if error else None


def _litellm_error(exc: BaseException) -> BaseException | None:
    """The first LiteLLM exception in the chain."""
    return next((e for e in _chain(exc) if type(e).__module__.startswith("litellm")), None)


def is_request_refused(exc: BaseException) -> bool:
    """The model's provider rejected the request's content, not the key, the context size or the content policy."""
    import litellm
    from google.genai.errors import ClientError

    if find_error(exc, (litellm.ContextWindowExceededError, litellm.ContentPolicyViolationError)):
        return False
    if find_error(exc, (litellm.BadRequestError, litellm.UnprocessableEntityError)):
        return True
    gemini_error = find_error(exc, ClientError)  # ADK's own Gemini class; a wrong key is a 400 there too
    return gemini_error is not None and gemini_error.code == HTTPStatus.BAD_REQUEST and "API key" not in str(gemini_error)


def may_be_caused_by_files(exc: BaseException) -> bool:
    """Whether the same request could work with fewer files: it was refused, was too long or was blocked.
    Not every server refuses a picture with a 400: OpenRouter answers 404, llama.cpp and Ollama 500."""
    import litellm

    return is_request_refused(exc) or find_error(exc, (
        litellm.ContextWindowExceededError, litellm.ContentPolicyViolationError,
        litellm.NotFoundError, litellm.InternalServerError,
        litellm.APIError,  # other codes, such as 413 (request too large)
    )) is not None


# ── Model ────────────────────────────────────────────────────────────────

def _sentence(text: str) -> str:
    """`text` with a capital first letter ("the provider …" → "The provider …")."""
    return text[:1].upper() + text[1:]


def _model_names(error: BaseException | None, data: dict | None) -> tuple[str, str, str | None]:
    """Provider label, model name and api_base: from the section, else from the LiteLLM exception."""
    if data:
        return PROVIDER_LABELS.get(data.get("provider"), UNKNOWN_PROVIDER), data.get("model") or "", data.get("api_base")
    provider = getattr(error, "llm_provider", None)
    return LLM_PROVIDER_LABELS.get(provider, UNKNOWN_PROVIDER), getattr(error, "model", None) or "", None


def _model_message(error: BaseException | None, data: dict | None, timeout: int | None) -> str | None:
    """The message for a LiteLLM exception, or None for "Anything else". `timeout`: a test's, None in a run."""
    import litellm

    provider, model, api_base = _model_names(error, data)
    if isinstance(error, litellm.AuthenticationError):
        return f"{_sentence(provider)} rejected the API key. Check the key and try again."
    if isinstance(error, litellm.PermissionDeniedError):
        return f'This API key can\'t use "{model}". Check the key\'s access, or pick another model.'
    if isinstance(error, litellm.NotFoundError):
        return f'{_sentence(provider)} has no model named "{model}". Check the model name.'
    if isinstance(error, litellm.RateLimitError):
        return (
            f"{_sentence(provider)} refused the request: rate limit or quota reached. "
            "Try again later, or check your plan."
        )
    if isinstance(error, litellm.Timeout):
        if timeout is None:
            return f"{_sentence(provider)} took too long to answer. Try again later."
        return f"No answer from {provider} within {timeout} s."
    if isinstance(error, litellm.APIConnectionError):
        if api_base:
            return (
                f"Couldn't reach {api_base}{_from_docker(api_base, host_url(api_base))}. "
                "Check the address and that the server is running."
            )
        return f"Couldn't reach {provider}. Check the network connection."
    if isinstance(error, (litellm.ServiceUnavailableError, litellm.InternalServerError)):
        return f"{_sentence(provider)} is unavailable right now. Try again later."
    if isinstance(error, (litellm.BadRequestError, litellm.UnprocessableEntityError)):
        return f"{_sentence(provider)} rejected the request. Check the model name and settings."
    return None


def model_error_message(
    exc: BaseException,
    data: dict | None = None,
    *,
    secrets: Iterable[str | None] = (),
    timeout: int | None = None,
    event: str = "settings.model.test_failed",
    run_id: str | None = None,
    **fields,
) -> str:
    """A model call failed: the message. `data` defaults to the current step's section;
    `timeout` is the test's (None in a run step)."""
    ref = error_ref(run_id)
    message = _own_message(exc) or _model_message(_litellm_error(exc), data or step_model_data(), timeout)
    log_raw_error(event, exc, secrets, run_id, ref=ref, traceback=message is None, **fields)
    return message or MODEL_FALLBACK.format(ref=ref)


# ── Run steps ────────────────────────────────────────────────────────────

def step_error_message(exc: BaseException, run_id: str, failed_step: str | None = None) -> str:
    """runs.error for a failed step: a model message, the invalid-output text, or the fallback."""
    own = _own_message(exc)
    if own is None and (is_model_error(exc) or _litellm_error(exc) is not None):
        return model_error_message(exc, event="workflow.step.failed", run_id=run_id, failed_step=failed_step)
    ref = error_ref(run_id)
    message = own or (ERROR_TEXTS["model_output_error"] if is_invalid_output(exc) else None)
    log_raw_error(
        "workflow.step.failed", exc, run_id=run_id, ref=ref, traceback=message is None, failed_step=failed_step
    )
    return message or STEP_FALLBACK.format(ref=ref)


# ── Database ─────────────────────────────────────────────────────────────

def _database_codes(exc: BaseException) -> set:
    """SQLSTATEs, driver codes and Oracle codes found anywhere in the chain."""
    codes: set = set()
    for e in _chain(exc):
        for err in (e, getattr(e, "orig", None)):
            if err is None:
                continue
            for attr in ("sqlstate", "pgcode"):
                if isinstance(getattr(err, attr, None), str):
                    codes.add(getattr(err, attr))
            args = getattr(err, "args", ())
            if args and isinstance(args[0], int):  # MySQL
                codes.add(args[0])
            if args and isinstance(args[0], str) and re.fullmatch(r"[0-9A-Z]{5}", args[0]):  # ODBC SQLSTATE
                codes.add(args[0])
                if len(args) > 1:
                    codes.update(int(n) for n in _MSSQL_NATIVE.findall(str(args[1])))
            full_code = getattr(args[0], "full_code", None) if args else None  # Oracle
            if isinstance(full_code, str):
                codes.add(full_code)
    return codes


def _host_port(url) -> str:
    """host:port of the URL, or just the host when no port is set."""
    return f"{url.host}:{url.port}" if url.port else str(url.host)


def _from_docker(address: str, translated: str) -> str:
    """The note " (from Docker: <translated>)" when Docker changed the address, else an empty string."""
    return f" (from Docker: {translated})" if translated != address else ""


def database_error_message(exc: BaseException, url: str, stage: str) -> str:
    """A database test (`connect`, `create_table`) or migration (`migrate`) failed: the message."""
    parsed = make_url(url)
    event = "settings.database.migrate_failed" if stage == "migrate" else "settings.database.test_failed"
    ref = error_ref()
    message = _database_message(exc, parsed, stage)
    log_raw_error(event, exc, [parsed.password], ref=ref, traceback=message is None, stage=stage)
    if stage == "migrate":
        return f"Connected, but creating the app's tables failed. Details are in the server log (ref {ref})."
    return message or DATABASE_FALLBACK.format(ref=ref)


def _database_message(exc: BaseException, parsed, stage: str) -> str | None:
    """The message for a known cause; None for a migration or an unknown cause (both need the traceback)."""
    if stage == "migrate":
        return None
    if stage == "create_table":
        if parsed.drivername.startswith("sqlite"):
            reason = next((str(e) for e in _chain(exc) if isinstance(e, sqlite3.OperationalError)), None)
            return (
                f"Can't write to the file {parsed.database}{f': {reason}' if reason else ''}. "
                "Check that the folder is writable and that no other program has the file open."
            )
        return (
            f'Connected, but this account can\'t create tables in "{parsed.database}". '
            "Give it permission to create tables."
        )
    codes = _database_codes(exc)
    if _odbc_driver_missing(exc, codes):
        return _odbc_driver_message(parsed)
    if _certificate_untrusted(exc, parsed, codes):
        return (
            "SQL Server's certificate couldn't be verified. For a server with a self-signed certificate "
            "(local, Docker or newly installed), add TrustServerCertificate=yes to the URL. "
            "Otherwise, install a certificate the backend machine trusts."
        )
    if codes & (_LOGIN_SQLSTATES | _LOGIN_CODES):
        return "The database rejected the username or password."
    if codes & (_NO_DATABASE_SQLSTATES | _NO_DATABASE_CODES):
        return (
            f'Database "{parsed.database}" doesn\'t exist on {_host_port(parsed)}. Create it first, or check the name.'
        )
    if codes & _ORACLE_SERVICE_CODES:
        return (
            f'The service name "{parsed.database}" isn\'t known at {_host_port(parsed)}. '
            "Check the service name (for example FREEPDB1)."
        )
    if parsed.drivername.startswith("sqlite"):
        if any(isinstance(e, (sqlite3.OperationalError, OSError)) for e in _chain(exc)):
            return f"Can't open or create the file {parsed.database}. Check that the folder exists and is writable."
    elif (
        codes & _UNREACHABLE_CODES
        or any(isinstance(c, str) and c.startswith("08") for c in codes)
        or any(isinstance(e, OSError) for e in _chain(exc))
    ):
        address = _host_port(parsed)
        translated = _host_port(make_url(host_db_url(parsed.render_as_string(hide_password=False))))
        return (
            f"Couldn't reach {address}{_from_docker(address, translated)}. "
            "Check the host and port, and that the database is running."
        )
    return None


def _odbc_driver_missing(exc: BaseException, codes: set) -> bool:
    """The ODBC driver manager had no driver to load: IM002, or unixODBC's "Can't open lib"."""
    if codes & _ODBC_DRIVER_MISSING_SQLSTATES:
        return True
    return "01000" in codes and any("Can't open lib" in str(e) for e in _chain(exc))


def _certificate_untrusted(exc: BaseException, parsed, codes: set) -> bool:
    """SQL Server's ODBC driver couldn't verify the server's certificate."""
    return (
        parsed.drivername.startswith("mssql")
        and bool(codes & _CERTIFICATE_SQLSTATES)
        and any("SSL Provider" in str(e) and "certificate" in str(e) for e in _chain(exc))
    )


def _odbc_driver_message(parsed) -> str:
    """What to install or change, by the ODBC driver the URL names."""
    driver = parsed.query.get("driver")
    if driver == MSSQL_ODBC_DRIVER:
        return (
            f"{MSSQL_ODBC_DRIVER} isn't installed on the machine running the backend. Install it, or, if you "
            "have Driver 17, choose URL and add driver=ODBC+Driver+17+for+SQL+Server to the connection URL."
        )
    if driver:
        return (
            f"{driver} isn't installed on the machine running the backend. Install it, or name a driver "
            "that is installed in the URL."
        )
    return (
        "No ODBC driver was found for this URL: it names none, or the DSN or connection string it uses "
        "isn't set up on this machine. Add driver=ODBC+Driver+18+for+SQL+Server (or the version you have), "
        "then try again."
    )


# ── Storage ──────────────────────────────────────────────────────────────

def missing_storage_secrets_message(provider: str, missing: list[str]) -> str:
    """The secrets still to enter, by their Settings labels."""
    labels = " and ".join(STORAGE_SECRET_LABELS.get(name, name) for name in missing)
    return f"Enter the {labels} for {STORAGE_LABELS[provider]}."


def storage_error_message(exc: BaseException, data: dict, secrets: Iterable[str | None] = ()) -> str:
    """A storage test failed: the message."""
    ref = error_ref()
    message = _own_message(exc) or _storage_message(exc, data)
    log_raw_error("settings.storage.test_failed", exc, secrets, ref=ref, traceback=message is None, type=data["type"])
    return message or STORAGE_FALLBACK.format(ref=ref)


def _storage_message(exc: BaseException, data: dict) -> str | None:
    """The message for a known cause; None for an unknown one."""
    from obstore.exceptions import NotFoundError, PermissionDeniedError, UnauthenticatedError

    from app.services.storage import default_storage_path

    chain = list(_chain(exc))
    if data["type"] == "local":
        if any(isinstance(e, (OSError, NotFoundError, PermissionDeniedError)) for e in chain):
            return f"Can't write to the folder {default_storage_path()}. Check that it exists and is writable."
        return None
    label = STORAGE_LABELS[data["provider"]]
    noun = "container" if data["provider"] == "azure" else "bucket"
    bucket = data["url"].split("://", 1)[1].split("/", 1)[0]
    if any(isinstance(e, NotFoundError) for e in chain):
        return f'{label} has no {noun} "{bucket}". Check the name and region.'
    if any(isinstance(e, (UnauthenticatedError, PermissionDeniedError)) for e in chain):
        return f'{label} rejected the credentials, or they can\'t write to "{bucket}".'
    return None
