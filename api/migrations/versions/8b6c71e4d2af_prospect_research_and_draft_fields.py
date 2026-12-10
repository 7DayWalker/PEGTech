"""Persist evidence-backed service-fit research and CRM duplicate counts.

Revision ID: 8b6c71e4d2af
Revises: 4e91ab72c6d0
Create Date: 2026-10-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8b6c71e4d2af"
down_revision: Union[str, None] = "4e91ab72c6d0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("prospecting_discovery_runs") as batch:
        batch.add_column(sa.Column("duplicates_skipped", sa.Integer(), nullable=False, server_default="0"))

    with op.batch_alter_table("prospect_companies") as batch:
        batch.add_column(sa.Column("recommended_offer", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("research_confidence", sa.String(length=20), nullable=True))
        batch.add_column(
            sa.Column("research_evidence", sa.JSON(), nullable=False, server_default=sa.text("'[]'"))
        )


def downgrade() -> None:
    with op.batch_alter_table("prospect_companies") as batch:
        batch.drop_column("research_evidence")
        batch.drop_column("research_confidence")
        batch.drop_column("recommended_offer")
    with op.batch_alter_table("prospecting_discovery_runs") as batch:
        batch.drop_column("duplicates_skipped")
