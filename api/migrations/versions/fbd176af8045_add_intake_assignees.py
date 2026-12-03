"""add intake assignees

Revision ID: fbd176af8045
Revises: 9d2b8a14f6c3
Create Date: 2026-10-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "fbd176af8045"
down_revision: Union[str, None] = "9d2b8a14f6c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


ASSIGNEE_FK = "fk_enquiries_assignee_id_admin_users"
ASSIGNEE_INDEX = "ix_enquiries_assignee_id"


def upgrade() -> None:
    # Batch mode supports SQLite previews as well as production databases.
    with op.batch_alter_table("enquiries") as batch_op:
        batch_op.add_column(sa.Column("assignee_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            ASSIGNEE_FK,
            "admin_users",
            ["assignee_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(ASSIGNEE_INDEX, ["assignee_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("enquiries") as batch_op:
        batch_op.drop_index(ASSIGNEE_INDEX)
        batch_op.drop_constraint(ASSIGNEE_FK, type_="foreignkey")
        batch_op.drop_column("assignee_id")
