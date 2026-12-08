"""projects, run columns for projects/stages/chat, run_documents.stage_no

Revision ID: 0002
Revises: 0001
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
revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# There is no production data, so the NOT NULL columns are added without defaults.
def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_email", sa.String(length=320), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", LONG_TEXT, nullable=True),
        sa.Column("deleted_at", TIMESTAMP_TYPE, nullable=True),
        sa.Column("created_at", TIMESTAMP_TYPE, nullable=False),
        sa.Column("updated_at", TIMESTAMP_TYPE, nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_projects_user_email"), "projects", ["user_email"], unique=False)

    # Batch mode: SQLite rebuilds the table; other databases run plain ALTERs.
    with op.batch_alter_table("runs") as batch_op:
        batch_op.add_column(sa.Column("project_id", sa.String(length=36), nullable=False))
        batch_op.add_column(sa.Column("run_number", sa.Integer(), nullable=False))
        batch_op.add_column(sa.Column("note", sa.String(length=200), nullable=True))
        batch_op.add_column(sa.Column("start_date", sa.Date(), nullable=False))
        batch_op.add_column(sa.Column("target_end_date", sa.Date(), nullable=False))
        batch_op.add_column(sa.Column("failed_step", sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column("current_stage_no", sa.Integer(), nullable=False))
        batch_op.add_column(sa.Column("messages", sa.JSON(), nullable=False))
        batch_op.add_column(sa.Column("messages_version", sa.Integer(), nullable=False))
        batch_op.add_column(sa.Column("deleted_at", TIMESTAMP_TYPE, nullable=True))
        batch_op.create_foreign_key("fk_runs_project_id_projects", "projects", ["project_id"], ["id"])
        batch_op.create_index(op.f("ix_runs_project_id"), ["project_id"], unique=False)
        batch_op.create_unique_constraint("uq_runs_project_id_run_number", ["project_id", "run_number"])

    with op.batch_alter_table("run_documents") as batch_op:
        batch_op.add_column(sa.Column("stage_no", sa.Integer(), nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("run_documents") as batch_op:
        batch_op.drop_column("stage_no")

    with op.batch_alter_table("runs") as batch_op:
        batch_op.drop_constraint("uq_runs_project_id_run_number", type_="unique")
        batch_op.drop_index(op.f("ix_runs_project_id"))
        batch_op.drop_constraint("fk_runs_project_id_projects", type_="foreignkey")
        for column in (
            "deleted_at", "messages_version", "messages", "current_stage_no", "failed_step",
            "target_end_date", "start_date", "note", "run_number", "project_id",
        ):
            batch_op.drop_column(column)

    op.drop_index(op.f("ix_projects_user_email"), table_name="projects")
    op.drop_table("projects")
