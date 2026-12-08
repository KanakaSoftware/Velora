"""app_settings per user: keyed by (user_email, name), without updated_by

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-30

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

# MySQL's TEXT holds only 64 KB and its DATETIME drops fractions of a second.
LONG_TEXT = sa.Text().with_variant(mysql.LONGTEXT(), "mysql", "mariadb")
TIMESTAMP_TYPE = sa.DateTime(timezone=True).with_variant(mysql.DATETIME(fsp=6), "mysql", "mariadb")

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: Union[str, Sequence[str], None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Saved settings are wiped before this ships, so the table is rebuilt in its new shape.
    op.drop_table("app_settings")
    op.create_table(
        "app_settings",
        sa.Column("user_email", sa.String(length=320), nullable=False),
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("data", LONG_TEXT, nullable=False),
        sa.Column("secrets", LONG_TEXT, nullable=True),
        sa.Column("created_at", TIMESTAMP_TYPE, nullable=False),
        sa.Column("updated_at", TIMESTAMP_TYPE, nullable=False),
        sa.PrimaryKeyConstraint("user_email", "name"),
    )


def downgrade() -> None:
    op.drop_table("app_settings")
    op.create_table(
        "app_settings",
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("data", LONG_TEXT, nullable=False),
        sa.Column("secrets", LONG_TEXT, nullable=True),
        sa.Column("updated_by", sa.String(length=320), nullable=False),
        sa.Column("created_at", TIMESTAMP_TYPE, nullable=False),
        sa.Column("updated_at", TIMESTAMP_TYPE, nullable=False),
        sa.PrimaryKeyConstraint("name"),
    )
