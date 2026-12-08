"""Tests: localhost addresses inside Docker (helpers, model, environment, errors) and SQLite paths in Docker."""
import os
import re

import litellm
import pytest

import main
from app.core import docker_host
from app.core.config import settings
from app.core.docker_host import (
    DOCKER_SQLITE_DETAIL,
    docker_sqlite_error,
    host_db_url,
    host_url,
    rewrite_environ_hosts,
)
from app.core.llm import litellm_args
from app.core.user_errors import database_error_message, model_error_message
from app.db import upgrade
from tests.support import auth
from tests.test_self_hosted_setup import config_file  # noqa: F401  (fixture)

OLLAMA = {"provider": "ollama", "model": "llama3.1", "api_base": "http://localhost:11434"}
HTTP_URLS = [
    ("http://localhost:11434/api/show?x=1", "http://host.docker.internal:11434/api/show?x=1"),
    ("http://user:pw@127.0.0.1:8080/v1", "http://user:pw@host.docker.internal:8080/v1"),
    ("http://[::1]:11434", "http://host.docker.internal:11434"),
]
DATABASE_URLS = [
    (
        "postgresql+asyncpg://u:p%40ss@localhost:5432/velora?ssl=require",
        "postgresql+asyncpg://u:p%40ss@host.docker.internal:5432/velora?ssl=require",
    ),
    ("mysql+aiomysql://u:p@127.0.0.1:3306/velora", "mysql+aiomysql://u:p@host.docker.internal:3306/velora"),
    ("postgresql+asyncpg://u:p@[::1]:5432/velora", "postgresql+asyncpg://u:p@host.docker.internal:5432/velora"),
]
OTHER_HOSTS = ["https://db.internal:5432/x", "postgresql+asyncpg://u:p@db.example.com:5432/velora"]


@pytest.fixture
def in_docker(monkeypatch):
    """As inside a container."""
    monkeypatch.setattr(docker_host, "IN_DOCKER", True)


@pytest.fixture
def outside_docker(monkeypatch):
    """As on the host."""
    monkeypatch.setattr(docker_host, "IN_DOCKER", False)


@pytest.mark.parametrize(("url", "translated"), HTTP_URLS)
def test_host_url(url, translated, monkeypatch):
    monkeypatch.setattr(docker_host, "IN_DOCKER", True)
    assert host_url(url) == translated
    monkeypatch.setattr(docker_host, "IN_DOCKER", False)
    assert host_url(url) == url


@pytest.mark.parametrize(("url", "translated"), DATABASE_URLS)
def test_host_db_url(url, translated, monkeypatch):
    monkeypatch.setattr(docker_host, "IN_DOCKER", True)
    assert host_db_url(url) == translated
    monkeypatch.setattr(docker_host, "IN_DOCKER", False)
    assert host_db_url(url) == url


def test_other_hosts_unchanged(in_docker):
    assert host_url(OTHER_HOSTS[0]) == OTHER_HOSTS[0]
    assert host_db_url(OTHER_HOSTS[1]) == OTHER_HOSTS[1]
    assert host_db_url("sqlite+aiosqlite:///data/databases/velora.db") == "sqlite+aiosqlite:///data/databases/velora.db"


def test_litellm_args_api_base(monkeypatch):
    monkeypatch.setattr(docker_host, "IN_DOCKER", False)
    assert litellm_args(OLLAMA, {})["api_base"] == "http://localhost:11434"
    monkeypatch.setattr(docker_host, "IN_DOCKER", True)
    assert litellm_args(OLLAMA, {})["api_base"] == "http://host.docker.internal:11434"


def test_environment_rewritten(in_docker, monkeypatch):
    monkeypatch.setenv("OLLAMA_API_BASE", "http://localhost:11434")
    monkeypatch.setenv("OPENAI_API_BASE", "https://api.example.com/v1")
    rewrite_environ_hosts()
    assert os.environ["OLLAMA_API_BASE"] == "http://host.docker.internal:11434"
    assert os.environ["OPENAI_API_BASE"] == "https://api.example.com/v1"


def test_errors_name_both_addresses(in_docker):
    refused = ConnectionRefusedError("[Errno 111] Connect call failed")
    assert database_error_message(refused, "postgresql+asyncpg://u:p@localhost:5432/velora", "connect") == (
        "Couldn't reach localhost:5432 (from Docker: host.docker.internal:5432). "
        "Check the host and port, and that the database is running."
    )
    unreachable = litellm.APIConnectionError(message="connection refused", llm_provider="ollama", model="llama3.1")
    assert model_error_message(unreachable, OLLAMA, timeout=30) == (
        "Couldn't reach http://localhost:11434 (from Docker: http://host.docker.internal:11434). "
        "Check the address and that the server is running."
    )


def test_errors_unchanged_outside_docker(outside_docker):
    refused = ConnectionRefusedError("[Errno 111] Connect call failed")
    assert database_error_message(refused, "postgresql+asyncpg://u:p@localhost:5432/velora", "connect") == (
        "Couldn't reach localhost:5432. Check the host and port, and that the database is running."
    )


async def test_sqlite_outside_data_folder_stops_startup(in_docker, monkeypatch, config_file):  # noqa: F811
    monkeypatch.setattr(settings, "DATABASE_URL", "sqlite+aiosqlite:////tmp/velora.db")
    with pytest.raises(RuntimeError, match=re.escape(DOCKER_SQLITE_DETAIL)):
        upgrade.main()
    with pytest.raises(RuntimeError, match=re.escape(DOCKER_SQLITE_DETAIL)):
        async with main.lifespan(main.app):
            pass

    for allowed in ("sqlite+aiosqlite:///data/databases/velora.db", "sqlite+aiosqlite:////app/data/databases/v.db"):
        docker_host.check_docker_sqlite_url(allowed)


# ── Settings: a SQLite URL in Docker ──────────────────────────────────────────

SETTINGS_USER = "docker-sqlite@example.com"
OUTSIDE_DATA = ["sqlite+aiosqlite:////home/me/x.db", "sqlite+aiosqlite:////C:/x.db"]
INSIDE_DATA = ["sqlite+aiosqlite:///data/databases/x.db", "sqlite+aiosqlite:////app/data/databases/x.db"]


async def _database_answers(http, url: str) -> list:
    """The answers of Test and Save for the URL option with `url`."""
    body = {"kind": "url", "url": url}
    return [
        await http.post("/v1/settings/database/test", json=body, headers=auth(SETTINGS_USER)),
        await http.put("/v1/settings/database", json=body, headers=auth(SETTINGS_USER)),
    ]


@pytest.mark.parametrize("url", OUTSIDE_DATA)
async def test_settings_sqlite_url_outside_data_folder(in_docker, http, url):
    for resp in await _database_answers(http, url):
        assert resp.status_code == 422
        assert [(e["loc"], e["msg"]) for e in resp.json()["detail"]] == [(["body", "url"], DOCKER_SQLITE_DETAIL)]


@pytest.mark.parametrize("url", INSIDE_DATA)
def test_settings_sqlite_url_inside_data_folder(in_docker, url):
    assert docker_sqlite_error(url) is None


@pytest.mark.parametrize("url", OUTSIDE_DATA)
def test_settings_sqlite_url_outside_docker(outside_docker, url):
    assert docker_sqlite_error(url) is None


@pytest.mark.parametrize("url", ["postgresql+asyncpg://u:p@localhost:5432/velora", "not a url", "", None])
def test_docker_sqlite_error_other_urls(in_docker, url):
    assert docker_sqlite_error(url) is None
