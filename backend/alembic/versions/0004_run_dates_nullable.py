"""runs.start_date and runs.target_end_date nullable (set by the first message)

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-21

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("runs") as batch_op:
        for column in ("start_date", "target_end_date"):
            batch_op.alter_column(column, existing_type=sa.Date(), nullable=True)


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch_op:
        for column in ("start_date", "target_end_date"):
            batch_op.alter_column(column, existing_type=sa.Date(), nullable=False)
