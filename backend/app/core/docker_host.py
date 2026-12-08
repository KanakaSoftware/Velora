"""Inside Docker, addresses of the user's own machine (localhost) go to host.docker.internal."""

import os
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy.engine import make_url

IN_DOCKER = Path("/.dockerenv").exists()
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
DOCKER_HOST = "host.docker.internal"
# Addresses LiteLLM and obstore read from the environment.
HOST_URL_VARIABLES = ("OLLAMA_API_BASE", "OPENAI_API_BASE", "AWS_ENDPOINT")
DOCKER_DATA_DIR = PurePosixPath("/app/data")
DOCKER_SQLITE_DETAIL = (
    "In Docker, the SQLite file must be in the data folder: use sqlite+aiosqlite:///data/databases/<name>.db"
)


def host_url(url: str) -> str:
    """An http(s) URL whose host is local, pointed at DOCKER_HOST in Docker; otherwise unchanged."""
    if not IN_DOCKER:
        return url
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or parts.hostname not in LOCAL_HOSTS:
        return url
    userinfo = parts.netloc.rpartition("@")[0]
    netloc = (f"{userinfo}@" if userinfo else "") + DOCKER_HOST + (f":{parts.port}" if parts.port else "")
    return urlunsplit(parts._replace(netloc=netloc))


def host_db_url(url: str) -> str:
    """A SQLAlchemy URL whose host is local, pointed at DOCKER_HOST in Docker; otherwise unchanged."""
    if not IN_DOCKER:
        return url
    parsed = make_url(url)
    if parsed.host not in LOCAL_HOSTS:
        return url
    return parsed.set(host=DOCKER_HOST).render_as_string(hide_password=False)


def rewrite_environ_hosts() -> None:
    """Point HOST_URL_VARIABLES at DOCKER_HOST in os.environ when they name a local host."""
    for name in HOST_URL_VARIABLES:
        if os.environ.get(name):
            os.environ[name] = host_url(os.environ[name])


def docker_sqlite_error(url: str | None) -> str | None:
    """In Docker, the message for a SQLite URL whose absolute path is outside the mounted data folder; else None."""
    if not IN_DOCKER or not url:
        return None
    try:
        parsed = make_url(url)
    except Exception:
        return None
    if parsed.get_backend_name() != "sqlite" or not parsed.database:
        return None
    path = PurePosixPath(parsed.database)
    if path.is_absolute() and DOCKER_DATA_DIR not in (path, *path.parents):
        return DOCKER_SQLITE_DETAIL
    return None


def check_docker_sqlite_url(url: str | None) -> None:
    """Startup: in Docker, refuse a SQLite DATABASE_URL with an absolute path outside the mounted data folder."""
    error = docker_sqlite_error(url)
    if error:
        raise RuntimeError(error)
