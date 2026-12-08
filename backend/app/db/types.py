"""Column types that keep long text on MySQL and MariaDB, and UTC timestamps on MySQL, MariaDB and SQLite."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Text
from sqlalchemy.dialects import mysql
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator, TypeEngine

MYSQL_DIALECTS = ("mysql", "mariadb")
"""Dialect names SQLAlchemy uses for MySQL and MariaDB."""

NAIVE_TIMESTAMP_DIALECTS = (*MYSQL_DIALECTS, "sqlite")
"""Dialects whose timestamp columns store no time zone: values are written and read as UTC."""

LongText = Text().with_variant(mysql.LONGTEXT(), *MYSQL_DIALECTS)
"""Text of any size: MySQL's TEXT holds only 64 KB, so LONGTEXT there; Text elsewhere."""


class UtcDateTime(TypeDecorator):
    """A UTC timestamp: tzinfo=UTC on MySQL, MariaDB and SQLite too, and microseconds on MySQL and MariaDB."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def load_dialect_impl(self, dialect: Dialect) -> TypeEngine:
        """DATETIME(6) on MySQL and MariaDB; the usual timestamp type elsewhere."""
        if dialect.name in MYSQL_DIALECTS:
            return dialect.type_descriptor(mysql.DATETIME(fsp=6))
        return dialect.type_descriptor(self.impl)

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """On MySQL, MariaDB and SQLite, an aware value is stored as its UTC clock time."""
        if dialect.name in NAIVE_TIMESTAMP_DIALECTS and value is not None and value.tzinfo is not None:
            return value.astimezone(timezone.utc)
        return value

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        """On MySQL, MariaDB and SQLite, a naive value read back is UTC."""
        if dialect.name in NAIVE_TIMESTAMP_DIALECTS and value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value
