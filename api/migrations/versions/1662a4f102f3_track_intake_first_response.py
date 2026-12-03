"""track intake first response

Revision ID: 1662a4f102f3
Revises: fbd176af8045
Create Date: 2026-10-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "1662a4f102f3"
down_revision: Union[str, None] = "fbd176af8045"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


APPLICATION_RESPONSE_FK = "fk_applications_first_response_by_id_admin_users"
ENQUIRY_RESPONSE_FK = "fk_enquiries_first_response_by_id_admin_users"


def upgrade() -> None:
    with op.batch_alter_table("applications") as batch_op:
        batch_op.add_column(sa.Column("first_response_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("first_response_by_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            APPLICATION_RESPONSE_FK,
            "admin_users",
            ["first_response_by_id"],
            ["id"],
            ondelete="SET NULL",
        )

    with op.batch_alter_table("enquiries") as batch_op:
        batch_op.add_column(sa.Column("first_response_at", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("first_response_by_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            ENQUIRY_RESPONSE_FK,
            "admin_users",
            ["first_response_by_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("enquiries") as batch_op:
        batch_op.drop_constraint(ENQUIRY_RESPONSE_FK, type_="foreignkey")
        batch_op.drop_column("first_response_by_id")
        batch_op.drop_column("first_response_at")

    with op.batch_alter_table("applications") as batch_op:
        batch_op.drop_constraint(APPLICATION_RESPONSE_FK, type_="foreignkey")
        batch_op.drop_column("first_response_by_id")
        batch_op.drop_column("first_response_at")
