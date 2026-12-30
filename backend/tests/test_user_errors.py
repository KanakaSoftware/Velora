"""tests: user messages for model, database, storage and run errors; raw errors only in the log."""
import os
import re
import sqlite3
from urllib.parse import quote, quote_plus

import httpx
import litellm
import obstore.exceptions
import pytest
from sqlalchemy import Table
from sqlalchemy.engine import make_url
from sqlalchemy.exc import InterfaceError
from structlog.contextvars import bound_contextvars
from structlog.testing import capture_logs

from app.core import llm
from app.core.user_errors import (
    MODEL_FALLBACK,
    STEP_FALLBACK,
    STORAGE_FALLBACK,
    database_error_message,
    model_error_message,
    step_error_message,
)
from app.db.models import RunStatus
from app.orchestrator import orchestrator as orch
from app.orchestrator.planner import AGENT_REGISTRY
from app.services import settings as settings_service
from app.services import storage as storage_module
from tests.support import DONE, FakeLlm, auth, fake_models, question, requires_db
from tests.test_projects_runs_chat import load_run, make_run, send, wait_agents
from tests.test_self_hosted_setup import (  # noqa: F401  (fixtures)
    API_KEY,
    OPENAI_MODEL,
    OWNER,
    FailingLlm,
    check,
    config_file,
    from_settings,
    own_database,
    provider,
    put,
    saved_settings_cleanup,
    sqlite_body,
)

# What a client must never see.
LEAK = re.compile(r'litellm|Exception|Error:|Traceback|\{"|sqlalche\.me')
OPENAI = {"provider": "openai", "model": "gpt-4.1", "api_base": None}
OLLAMA = {"provider": "ollama", "model": "llama3.1", "api_base": "http://localhost:11434"}
QA_RAW = (
    'GeminiException - {"error": {"code": 400, "message": "API key not valid. Please pass a valid API key.", '
    '"status": "INVALID_ARGUMENT", "details": [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", '
    '"reason": "API_KEY_INVALID"}]}}'
)
GEMINI_KEY_REJECTED = "Gemini rejected the API key. Check the key and try again."
REJECTED = "OpenAI rejected the request. Check the model name and settings."
_RESPONSE = httpx.Response(400, request=httpx.Request("POST", "https://provider.example"))


def safe(message: str) -> str:
    """`message`, after checking it carries nothing internal."""
    assert not LEAK.search(message), message
    return message


def raised(exc: BaseException) -> BaseException:
    """`exc` with a traceback, as the code sees it in an except block."""
    try:
        raise exc
    except BaseException as caught:
        return caught


def message_for(exc: BaseException, data: dict | None = OPENAI, **kwargs) -> str:
    """model_error_message called inside the except block, as the app calls it."""
    try:
        raise exc
    except BaseException as caught:
        return safe(model_error_message(caught, data, **kwargs))


def litellm_error(cls, message: str = "provider text", **extra):
    return cls(message=message, llm_provider="openai", model="gpt-4.1", **extra)


# ── Model ─────────────────────────────────────────────────────────────────────

@requires_db
async def test_qa_gemini_invalid_key(api, from_settings, provider):
    """QA's case shows our sentence in the test and in a refused save."""
    provider.error = litellm.AuthenticationError(message=QA_RAW, llm_provider="gemini", model="no-such-model")
    body = {"provider": "gemini", "model": "no-such-model", "api_key": "bad-key-1234"}

    assert (await check(api, "model", body)).json() == {"ok": False, "error": GEMINI_KEY_REJECTED}
    resp = await put(api, "model", body)
    assert (resp.status_code, resp.json()) == (400, {"detail": GEMINI_KEY_REJECTED})
    assert (await api.get("/v1/settings", headers=auth(OWNER))).json()["model"]["configured"] is False


@pytest.mark.parametrize(("error", "data", "expected"), [
    (litellm_error(litellm.AuthenticationError), OPENAI, "OpenAI rejected the API key. Check the key and try again."),
    (litellm_error(litellm.AuthenticationError), {**OPENAI, "provider": "other"},
     "The provider rejected the API key. Check the key and try again."),
    (litellm_error(litellm.PermissionDeniedError, response=_RESPONSE), OPENAI,
     'This API key can\'t use "gpt-4.1". Check the key\'s access, or pick another model.'),
    (litellm_error(litellm.NotFoundError), OPENAI, 'OpenAI has no model named "gpt-4.1". Check the model name.'),
    (litellm_error(litellm.RateLimitError), OPENAI,
     "OpenAI refused the request: rate limit or quota reached. Try again later, or check your plan."),
    (litellm_error(litellm.Timeout), OPENAI, "No answer from OpenAI within 30 s."),
    (litellm_error(litellm.APIConnectionError), OPENAI, "Couldn't reach OpenAI. Check the network connection."),
    (litellm_error(litellm.APIConnectionError), OLLAMA,
     "Couldn't reach http://localhost:11434. Check the address and that the server is running."),
    (litellm_error(litellm.ServiceUnavailableError), OPENAI, "OpenAI is unavailable right now. Try again later."),
    (litellm_error(litellm.InternalServerError), OPENAI, "OpenAI is unavailable right now. Try again later."),
    (litellm_error(litellm.BadRequestError), OPENAI, REJECTED),
    (litellm_error(litellm.UnprocessableEntityError, response=_RESPONSE), OPENAI, REJECTED),
    (litellm_error(litellm.ContentPolicyViolationError), OPENAI, REJECTED),
    (litellm_error(litellm.ContextWindowExceededError), OPENAI, REJECTED),
])
def test_model_message_per_cause(error, data, expected):
    """One case per model error cause."""
    assert message_for(error, data, timeout=30) == expected


def test_bad_request_hides_provider_text():
    """Gemini's 400 for a bad model name gives our sentence, none of the provider's."""
    body = '{"error": {"code": 400, "message": "models/gemini-9 is not found for API version v1beta"}}'
    error = litellm.BadRequestError(message=f"GeminiException - {body}", llm_provider="gemini", model="gemini-9")
    message = message_for(error, {"provider": "gemini", "model": "gemini-9", "api_base": None})
    assert message == "Gemini rejected the request. Check the model name and settings."


def test_unknown_error_falls_back_with_ref():
    """The fallback quotes the ref the log has, with the raw text and traceback; a known cause
    is logged in one line, without the traceback."""
    with capture_logs() as logs, bound_contextvars(request_id="abcdef12-3456-7890"):
        message = message_for(RuntimeError('socket said {"internal": 1}'))
    assert message == MODEL_FALLBACK.format(ref="abcdef12")
    log = next(log for log in logs if log["event"] == "settings.model.test_failed")
    assert (log["error_ref"], log["error"], log["exc_info"]) == ("abcdef12", 'socket said {"internal": 1}', True)

    with capture_logs() as logs:
        message_for(litellm_error(litellm.AuthenticationError, QA_RAW))
    assert QA_RAW in logs[-1]["error"] and "exc_info" not in logs[-1]

    with capture_logs() as logs:  # no request, no run: a random ref
        message = message_for(RuntimeError("no context"))
    ref = logs[-1]["error_ref"]
    assert re.fullmatch(r"[0-9a-f]{8}", ref) and message == MODEL_FALLBACK.format(ref=ref)


def test_url_encoded_key_masked_in_log():
    """A key with +, / and = is masked in its URL-encoded forms too."""
    key = "ab+c/d=1234"
    raw = f"GET https://provider.example/v1?key={quote(key, safe='')}&alt={quote_plus(key)} failed ({key})"
    with capture_logs() as logs:
        message_for(RuntimeError(raw), secrets=[key])
    logged = logs[-1]["error"]
    assert "****" in logged
    for form in (key, quote(key, safe=""), quote_plus(key)):
        assert form not in logged


# ── Database ──────────────────────────────────────────────────────────────────

@requires_db
async def test_database_login_and_unknown_database(api):
    """Database errors against the test server: wrong password, unknown database."""
    url = make_url(os.environ["TEST_DATABASE_URL"])
    wrong = url.set(password="wrong-pass-123").render_as_string(hide_password=False)
    assert safe(await settings_service.check_database_url(wrong)) == "The database rejected the username or password."

    missing = url.set(database="no_such_database_spec7").render_as_string(hide_password=False)
    assert safe(await settings_service.check_database_url(missing)) == (
        f'Database "no_such_database_spec7" doesn\'t exist on {url.host}:{url.port}. '
        "Create it first, or check the name."
    )


async def test_database_unreachable_and_sqlite_file(tmp_path):
    """Database errors without a server: a closed port, a SQLite file whose folder can't be created."""
    closed = "postgresql+asyncpg://user:secret-pass@127.0.0.1:1/app"
    assert safe(await settings_service.check_database_url(closed)) == (
        "Couldn't reach 127.0.0.1:1. Check the host and port, and that the database is running."
    )
    (tmp_path / "blocker").write_text("a file where the folder should be")
    path = tmp_path / "blocker" / "app.db"
    assert safe(await settings_service.check_database_url(f"sqlite+aiosqlite:///{path}")) == (
        f"Can't open or create the file {path}. Check that the folder exists and is writable."
    )


async def test_database_create_table_and_migration(http, own_database, tmp_path, monkeypatch, config_file):
    """A failure creating the check table; a failing migration on save (400, with the request's ref)."""
    def refuse(*args, **kwargs):
        raise RuntimeError("permission denied for schema public")

    url = f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    with monkeypatch.context() as patch:
        patch.setattr(Table, "create", refuse)
        assert safe(await settings_service.check_database_url(url)) == (
            f"Can't write to the file {tmp_path / 'app.db'}. "
            "Check that the folder is writable and that no other program has the file open."
        )

    def failing_migration(url):
        raise RuntimeError("alembic: relation already exists")

    monkeypatch.setattr(settings_service, "_migrate", failing_migration)
    resp = await http.put(
        "/v1/settings/database", json=sqlite_body(tmp_path / "app.db"),
        headers={**auth(OWNER), "X-Request-ID": "feed1234-0000"},
    )
    assert (resp.status_code, safe(resp.json()["detail"])) == (
        400, "Connected, but creating the app's tables failed. Details are in the server log (ref feed1234).",
    )
    assert not config_file.exists()


def test_create_table_messages():
    """A SQLite write failure names the file and SQLite's reason; other databases keep the account message."""
    disk = sqlite3.OperationalError("disk I/O error")
    assert database_error_message(disk, "sqlite+aiosqlite:///data/databases/velora.db", "create_table") == (
        "Can't write to the file data/databases/velora.db: disk I/O error. "
        "Check that the folder is writable and that no other program has the file open."
    )
    wrapped = RuntimeError("wrapper")
    wrapped.__cause__ = sqlite3.OperationalError("database is locked")
    assert "velora.db: database is locked." in database_error_message(
        wrapped, "sqlite+aiosqlite:///data/databases/velora.db", "create_table"
    )
    denied = RuntimeError("permission denied for schema public")
    assert database_error_message(denied, "postgresql+asyncpg://u:p@db:5432/velora", "create_table") == (
        'Connected, but this account can\'t create tables in "velora". Give it permission to create tables.'
    )


ODBC_FORM_URL = "mssql+aioodbc://u:p@db:1433/d?TrustServerCertificate=yes&driver=ODBC+Driver+18+for+SQL+Server"
ODBC_NOT_FOUND = (
    "[IM002] [Microsoft][ODBC Driver Manager] Data source name not found and no default driver specified "
    "(0) (SQLDriverConnect)"
)
ODBC_CANT_OPEN_LIB = (
    "[01000] [unixODBC][Driver Manager]Can't open lib 'ODBC Driver 18 for SQL Server' : file not found "
    "(0) (SQLDriverConnect)"
)
DRIVER_18_MISSING = (
    "ODBC Driver 18 for SQL Server isn't installed on the machine running the backend. Install it, or, if you "
    "have Driver 17, choose URL and add driver=ODBC+Driver+17+for+SQL+Server to the connection URL."
)
NO_ODBC_DRIVER = (
    "No ODBC driver was found for this URL: it names none, or the DSN or connection string it uses "
    "isn't set up on this machine. Add driver=ODBC+Driver+18+for+SQL+Server (or the version you have), "
    "then try again."
)


def odbc_error(sqlstate: str, message: str) -> InterfaceError:
    """A pyodbc error as SQLAlchemy raises it from connect()."""
    return InterfaceError(None, None, Exception(sqlstate, message))


def test_odbc_driver_missing():
    """The driver the URL names isn't installed (Windows IM002, unixODBC "Can't open lib"), or none is named."""
    assert safe(database_error_message(odbc_error("IM002", ODBC_NOT_FOUND), ODBC_FORM_URL, "connect")) == (
        DRIVER_18_MISSING
    )
    assert database_error_message(odbc_error("01000", ODBC_CANT_OPEN_LIB), ODBC_FORM_URL, "connect") == (
        DRIVER_18_MISSING
    )

    driver_17 = "mssql+aioodbc://u:p@db:1433/d?driver=ODBC+Driver+17+for+SQL+Server"
    message = safe(database_error_message(odbc_error("IM002", ODBC_NOT_FOUND), driver_17, "connect"))
    assert message == (
        "ODBC Driver 17 for SQL Server isn't installed on the machine running the backend. Install it, or name "
        "a driver that is installed in the URL."
    )
    assert "driver=ODBC+Driver+17" not in message

    for url in (
        "mssql+aioodbc://u:p@db:1433/d", "mssql+aioodbc://u:p@mydsn", "mssql+aioodbc:///?odbc_connect=DSN%3Dmydsn",
    ):
        assert database_error_message(odbc_error("IM002", ODBC_NOT_FOUND), url, "connect") == NO_ODBC_DRIVER


ODBC_URL_UNTRUSTED = "mssql+aioodbc://u:p@db:1433/d?driver=ODBC+Driver+18+for+SQL+Server"
CERT_UNTRUSTED_WINDOWS = (
    "[08001] [Microsoft][ODBC Driver 18 for SQL Server]SSL Provider: The certificate chain was issued by an "
    "authority that is not trusted. (-2146893019) (SQLDriverConnect)"
)
CERT_UNTRUSTED_LINUX = (
    "[08001] [Microsoft][ODBC Driver 18 for SQL Server]SSL Provider: [error:0A000086:SSL routines::certificate "
    "verify failed:self-signed certificate] (-1) (SQLDriverConnect)"
)
CERT_UNTRUSTED = (
    "SQL Server's certificate couldn't be verified. For a server with a self-signed certificate (local, Docker "
    "or newly installed), add TrustServerCertificate=yes to the URL. Otherwise, install a certificate the "
    "backend machine trusts."
)


def test_sql_server_certificate_untrusted():
    """Driver 18 rejected a self-signed certificate, on Windows and on unixODBC."""
    for text in (CERT_UNTRUSTED_WINDOWS, CERT_UNTRUSTED_LINUX):
        assert database_error_message(odbc_error("08001", text), ODBC_URL_UNTRUSTED, "connect") == CERT_UNTRUSTED


def test_other_08001_errors_unchanged():
    """A wrong host on SQL Server, and the certificate text on another database, still say "Couldn't reach"."""
    no_host = (
        "[08001] [Microsoft][ODBC Driver 18 for SQL Server]TCP Provider: No such host is known. "
        "(11001) (SQLDriverConnect)"
    )
    assert database_error_message(odbc_error("08001", no_host), ODBC_URL_UNTRUSTED, "connect") == (
        "Couldn't reach db:1433. Check the host and port, and that the database is running."
    )
    postgres = "postgresql+asyncpg://u:p@db:5432/d"
    assert database_error_message(odbc_error("08001", CERT_UNTRUSTED_WINDOWS), postgres, "connect") == (
        "Couldn't reach db:5432. Check the host and port, and that the database is running."
    )


# ── Storage ───────────────────────────────────────────────────────────────────

async def test_storage_messages(tmp_path, monkeypatch):
    """Storage errors: local folder, a missing secret, obstore's not-found, unauthenticated and generic errors."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data").write_text("a file where the folder should be")
    assert safe(await settings_service._check_storage_values({"type": "local"}, {}, [])) == (
        f"Can't write to the folder {tmp_path / 'data'}. Check that it exists and is writable."
    )

    s3 = {
        "type": "cloud", "provider": "s3", "url": "s3://my-bucket/team-a",
        "region": "eu-west-1", "access_key_id": "AKIAEXAMPLE",
    }
    assert await settings_service._check_storage_values(s3, {}, ["secret_access_key"]) == (
        "Enter the secret access key for Amazon S3."
    )

    secrets = {"secret_access_key": "s3-secret-abcdef"}
    cases = [
        (obstore.exceptions.NotFoundError("NoSuchBucket"), 'Amazon S3 has no bucket "my-bucket". Check the name and region.'),
        (obstore.exceptions.UnauthenticatedError("InvalidAccessKeyId"),
         'Amazon S3 rejected the credentials, or they can\'t write to "my-bucket".'),
    ]
    for error, expected in cases:
        async def failing_check(self, error=error):
            raise error

        monkeypatch.setattr(storage_module.ObjectStorage, "check", failing_check)
        assert safe(await settings_service._check_storage_values(s3, secrets, [])) == expected

    async def generic(self):
        raise obstore.exceptions.GenericError("error sending request for url (https://s3.example)")

    monkeypatch.setattr(storage_module.ObjectStorage, "check", generic)
    with capture_logs() as logs:
        message = await settings_service._check_storage_values(s3, secrets, [])
    assert safe(message) == STORAGE_FALLBACK.format(ref=logs[-1]["error_ref"])


# ── Runs ──────────────────────────────────────────────────────────────────────

class BrokenLlm(FakeLlm):
    """A fake model that fails with an error that isn't a model error."""

    async def generate_content_async(self, llm_request, stream=False):
        raise RuntimeError('internal state {"step": 3}')
        yield  # an async generator, like the real model


@requires_db
async def test_spec_generation_errors(api, from_settings, provider, monkeypatch, fake_storage):
    """A model error and an unexpected error in the background spec generation."""
    assert (await put(api, "model", OPENAI_MODEL)).status_code == 200
    fake_models(monkeypatch, [question("Q0?"), DONE])
    monkeypatch.setattr(AGENT_REGISTRY["hld"], "model", FailingLlm(model="fake", replies=[""]))
    sid = (await make_run(api, OWNER))["run_id"]
    await send(api, sid, OWNER, message="Build a clinic app")
    await send(api, sid, OWNER, answer="PostgreSQL")
    await wait_agents(sid)

    row = await load_run(sid)
    assert (row.status, safe(row.error)) == (
        RunStatus.FAILED, "OpenAI rejected the API key. Check the key and try again."
    )
    assert row.messages[-1]["error_code"] == "model_error"
    body = (await api.get(f"/v1/runs/{sid}", headers=auth(OWNER))).text
    assert "litellm" not in body and API_KEY not in body

    monkeypatch.setattr(AGENT_REGISTRY["hld"], "model", BrokenLlm(model="fake", replies=[""]))
    sid = (await make_run(api, OWNER))["run_id"]
    await send(api, sid, OWNER, message="Build a clinic app")
    await send(api, sid, OWNER, answer="PostgreSQL")
    await wait_agents(sid)
    assert safe((await load_run(sid)).error) == STEP_FALLBACK.format(ref=sid[:8])


@requires_db
async def test_qna_turn_unexpected_error(api, monkeypatch, fake_storage):
    """An unexpected error in a Q&A turn: the fallback with the run's ref, logged with the same ref."""
    fake_models(monkeypatch, [question("Q0?")])
    monkeypatch.setattr(orch.pick_my_brain_agent, "model", BrokenLlm(model="fake", replies=[""]))
    sid = (await make_run(api, OWNER))["run_id"]

    with capture_logs() as logs:
        resp = await send(api, sid, OWNER, message="Build a clinic app")
    assert (resp.status_code, resp.json()["status"]) == (200, RunStatus.FAILED)
    assert safe((await load_run(sid)).error) == STEP_FALLBACK.format(ref=sid[:8])
    failed = [log for log in logs if log["event"] == "workflow.step.failed"]
    assert failed and failed[0]["error_ref"] == sid[:8] and failed[0]["run_id"] == sid


def test_run_step_timeout_and_default_model(monkeypatch):
    """A run's timeout has no seconds; without a saved section the label comes from llm_provider."""
    step = llm._StepModel(model=None, secrets=(), data=OPENAI)
    token = llm._step_model.set(step)
    try:
        timeout = raised(litellm.Timeout(message="Request timed out", llm_provider="openai", model="gpt-4.1"))
        assert safe(step_error_message(timeout, "run12345-abcd")) == "OpenAI took too long to answer. Try again later."
    finally:
        llm._step_model.reset(token)

    error = raised(litellm.AuthenticationError(message=QA_RAW, llm_provider="vertex_ai", model="gemini-3.8-flash"))
    assert safe(step_error_message(error, "run12345-abcd")) == GEMINI_KEY_REJECTED
