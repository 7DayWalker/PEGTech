"""Add manual prospecting tasks, drafts and contact history.

Revision ID: bc08d9e4a3f1
Revises: a6d9c0f3b271
Create Date: 2026-10-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bc08d9e4a3f1"
down_revision: Union[str, None] = "a6d9c0f3b271"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "prospecting_activities",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("entity_type", sa.String(length=20), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("activity_type", sa.String(length=30), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=True),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=True),
        sa.Column("outcome", sa.String(length=40), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("due_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("entity_type IN ('company', 'person')", name="ck_prospecting_activities_entity_type"),
        sa.CheckConstraint("activity_type IN ('task', 'draft', 'contact_attempt', 'note')", name="ck_prospecting_activities_type"),
        sa.CheckConstraint("status IN ('open', 'done', 'cancelled', 'draft', 'archived', 'logged')", name="ck_prospecting_activities_status"),
    )
    op.create_index("ix_prospecting_activities_id", "prospecting_activities", ["id"])
    op.create_index("ix_prospecting_activities_entity_id", "prospecting_activities", ["entity_id"])
    op.create_index("ix_prospecting_activities_activity_type", "prospecting_activities", ["activity_type"])
    op.create_index("ix_prospecting_activities_due_at", "prospecting_activities", ["due_at"])
    op.create_index("ix_prospecting_activities_created_at", "prospecting_activities", ["created_at"])
    op.create_index(
        "ix_prospecting_activities_entity",
        "prospecting_activities",
        ["entity_type", "entity_id", "created_at"],
    )
    op.create_index(
        "ix_prospecting_activities_due",
        "prospecting_activities",
        ["status", "due_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_prospecting_activities_due", table_name="prospecting_activities")
    op.drop_index("ix_prospecting_activities_entity", table_name="prospecting_activities")
    op.drop_index("ix_prospecting_activities_created_at", table_name="prospecting_activities")
    op.drop_index("ix_prospecting_activities_due_at", table_name="prospecting_activities")
    op.drop_index("ix_prospecting_activities_activity_type", table_name="prospecting_activities")
    op.drop_index("ix_prospecting_activities_entity_id", table_name="prospecting_activities")
    op.drop_index("ix_prospecting_activities_id", table_name="prospecting_activities")
    op.drop_table("prospecting_activities")
