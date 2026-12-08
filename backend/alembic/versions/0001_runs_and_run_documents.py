"""runs and run_documents

Revision ID: 0001
Revises:
Create Date: 2026-10-14

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

# MySQL's TEXT holds only 64 KB and its DATETIME drops fractions of a second.
LONG_TEXT = sa.Text().with_variant(mysql.LONGTEXT(), "mysql", "mariadb")
TIMESTAMP_TYPE = sa.DateTime(timezone=True).with_variant(mysql.DATETIME(fsp=6), "mysql", "mariadb")

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "runs",
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("user_email", sa.String(length=320), nullable=False),
        sa.Column("requirements", LONG_TEXT, nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("error", LONG_TEXT, nullable=True),
        sa.Column("created_at", TIMESTAMP_TYPE, nullable=False),
        sa.Column("updated_at", TIMESTAMP_TYPE, nullable=False),
        sa.PrimaryKeyConstraint("session_id"),
    )
    op.create_index(op.f("ix_runs_user_email"), "runs", ["user_email"], unique=False)
    op.create_table(
        "run_documents",
        sa.Column("session_id", sa.String(length=36), nullable=False),
        sa.Column("session_key", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(length=1024), nullable=False),
        sa.Column("created_at", TIMESTAMP_TYPE, nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["runs.session_id"]),
        sa.PrimaryKeyConstraint("session_id", "session_key", "version"),
    )


def downgrade() -> None:
    op.drop_table("run_documents")
    op.drop_index(op.f("ix_runs_user_email"), table_name="runs")
    op.drop_table("runs")
