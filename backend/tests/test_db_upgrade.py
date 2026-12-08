"""tests: `python -m app.db.upgrade` migrates DATABASE_URL, or skips in per-user mode."""

import pytest
from structlog.testing import capture_logs

from app.core.config import settings
from app.db import upgrade

ENV_URL = "postgresql+asyncpg://user:pw@db:5432/velora"


@pytest.fixture
def no_database(monkeypatch, tmp_path):
    """No DATABASE_URL and an empty config file location."""
    monkeypatch.setattr(settings, "DATABASE_URL", None)
    monkeypatch.setattr(settings, "CONFIG_PATH", str(tmp_path / "config.json"))


@pytest.fixture
def upgrades(monkeypatch) -> list[tuple[str, str]]:
    """Patched alembic upgrade: records (database_url, revision) per call."""
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr(
        upgrade.command, "upgrade", lambda config, revision: calls.append((config.attributes["database_url"], revision))
    )
    return calls


def test_no_database_skips(no_database, upgrades):
    with capture_logs() as logs:
        upgrade.main()
    assert upgrades == []
    assert any(log["event"] == "db.upgrade.skipped" for log in logs)


def test_database_url_is_migrated(no_database, upgrades, monkeypatch):
    monkeypatch.setattr(settings, "DATABASE_URL", ENV_URL)
    upgrade.main()
    assert upgrades == [(ENV_URL, "head")]


def test_failed_migration_raises(no_database, monkeypatch):
    def failing(config, revision):
        raise RuntimeError("migration failed")

    monkeypatch.setattr(settings, "DATABASE_URL", ENV_URL)
    monkeypatch.setattr(upgrade.command, "upgrade", failing)
    with pytest.raises(RuntimeError, match="migration failed"):  # uncaught under `python -m`: exit code 1
        upgrade.main()
