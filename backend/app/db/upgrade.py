"""Migrate DATABASE_URL at startup, or skip in per-user mode: `python -m app.db.upgrade`."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.docker_host import check_docker_sqlite_url, host_db_url
from app.core.logging_config import configure_logging, get_logger

ALEMBIC_DIR = Path(__file__).resolve().parents[2] / "alembic"

logger = get_logger(__name__)


def ensure_sqlite_folder(url: str) -> None:
    """Create a SQLite file's parent folder, which SQLite doesn't; other databases are left alone."""
    parsed = make_url(url)
    if parsed.get_backend_name() == "sqlite" and parsed.database and parsed.database != ":memory:":
        Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)


def migrate(url: str) -> tuple[str | None, str | None]:
    """Run our migrations on `url`; the Alembic revisions before and after (alembic/env.py reads
    the URL from the attributes and records the revisions there)."""
    config = Config()  # no ini file: keeps Alembic from reconfiguring the app's logging
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    ensure_sqlite_folder(url)
    config.attributes["database_url"] = host_db_url(url)
    command.upgrade(config, "head")
    return config.attributes.get("revision_before"), config.attributes.get("revision_after")


def main() -> None:
    """Migrate DATABASE_URL; in per-user mode, log and return (user databases are migrated on first use)."""
    if not settings.DATABASE_URL:
        logger.info("db.upgrade.skipped", detail="Per-user mode: each user's database is migrated on first use.")
        return
    check_docker_sqlite_url(settings.DATABASE_URL)
    migrate(settings.DATABASE_URL)


if __name__ == "__main__":
    configure_logging()
    main()
