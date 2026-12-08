"""tasks table and the task-list columns on runs

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-15

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

# MySQL's TEXT holds only 64 KB and its DATETIME drops fractions of a second.
LONG_TEXT = sa.Text().with_variant(mysql.LONGTEXT(), "mysql", "mariadb")
TIMESTAMP_TYPE = sa.DateTime(timezone=True).with_variant(mysql.DATETIME(fsp=6), "mysql", "mariadb")

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NULLABLE_RUN_COLUMNS = (
    "task_source_versions", "final_source_versions", "previous_status",
    "draft_list_no", "final_list_no", "tasks_finalized_at",
)


def upgrade() -> None:
    with op.batch_alter_table("runs") as batch_op:
        batch_op.add_column(sa.Column("task_source_versions", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("final_source_versions", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("previous_status", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("draft_list_no", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("final_list_no", sa.Integer(), nullable=True))
        # Server defaults fill existing rows; new rows get the ORM defaults.
        batch_op.add_column(sa.Column("next_list_no", sa.Integer(), nullable=False, server_default="1"))
        batch_op.add_column(
            sa.Column("schedule_overflow", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("tasks_finalized_at", TIMESTAMP_TYPE, nullable=True))

    # SQL Server refuses a foreign key that cascades into its own table (error 1785).
    ondelete = None if op.get_context().dialect.name == "mssql" else "CASCADE"
    op.create_table(
        "tasks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("run_id", sa.String(length=36), nullable=False),
        sa.Column("list_no", sa.Integer(), nullable=False),
        sa.Column("parent_id", sa.String(length=36), nullable=True),
        sa.Column("item_type", sa.String(length=8), nullable=False),
        sa.Column("item_key", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("description", LONG_TEXT, nullable=True),
        sa.Column("type", sa.String(length=16), nullable=True),
        sa.Column("persona", sa.String(length=200), nullable=True),
        sa.Column("narrative", LONG_TEXT, nullable=True),
        sa.Column("linked_br", sa.String(length=32), nullable=True),
        sa.Column("acceptance_criteria", sa.JSON(), nullable=False),
        sa.Column("spec_refs", sa.JSON(), nullable=False),
        sa.Column("depends_on", sa.JSON(), nullable=False),
        sa.Column("estimate", sa.Float(), nullable=True),
        sa.Column("estimate_unit", sa.String(length=8), nullable=True),
        sa.Column("priority", sa.String(length=16), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=True),
        sa.Column("planned_start", sa.Date(), nullable=True),
        sa.Column("planned_end", sa.Date(), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_edited", sa.Boolean(), nullable=False),
        sa.Column("created_at", TIMESTAMP_TYPE, nullable=False),
        sa.Column("updated_at", TIMESTAMP_TYPE, nullable=False),
        sa.ForeignKeyConstraint(["run_id"], ["runs.session_id"], name="fk_tasks_run_id_runs"),
        sa.ForeignKeyConstraint(["parent_id"], ["tasks.id"], name="fk_tasks_parent_id_tasks", ondelete=ondelete),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("run_id", "list_no", "item_key", name="uq_tasks_run_id_list_no_item_key"),
    )


def downgrade() -> None:
    op.drop_table("tasks")
    with op.batch_alter_table("runs") as batch_op:
        for column in ("schedule_overflow", "next_list_no", *_NULLABLE_RUN_COLUMNS):
            batch_op.drop_column(column)
