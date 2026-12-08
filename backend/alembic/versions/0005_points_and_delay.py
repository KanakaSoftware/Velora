"""runs.hours_per_point and runs.overflow_working_days

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-28

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: Union[str, Sequence[str], None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Server defaults fill existing rows; new rows get the ORM defaults.
    with op.batch_alter_table("runs") as batch_op:
        batch_op.add_column(sa.Column("hours_per_point", sa.Float(), nullable=False, server_default="8"))
        batch_op.add_column(sa.Column("overflow_working_days", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch_op:
        batch_op.drop_column("overflow_working_days")
        batch_op.drop_column("hours_per_point")
