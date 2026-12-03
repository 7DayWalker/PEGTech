"""add durable notification outbox

Revision ID: 9d2b8a14f6c3
Revises: 7ca5f4cddb99
Create Date: 2026-10-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9d2b8a14f6c3"
down_revision: Union[str, None] = "7ca5f4cddb99"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "notification_outbox",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("notification_type", sa.String(length=40), nullable=False),
        sa.Column("source_id", sa.Integer(), nullable=False),
        sa.Column("recipient", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(), nullable=True),
        sa.Column("locked_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("provider_id", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_notification_outbox_created_at"), "notification_outbox", ["created_at"], unique=False)
    op.create_index(op.f("ix_notification_outbox_id"), "notification_outbox", ["id"], unique=False)
    op.create_index(op.f("ix_notification_outbox_next_attempt_at"), "notification_outbox", ["next_attempt_at"], unique=False)
    op.create_index(op.f("ix_notification_outbox_notification_type"), "notification_outbox", ["notification_type"], unique=False)
    op.create_index(op.f("ix_notification_outbox_source_id"), "notification_outbox", ["source_id"], unique=False)
    op.create_index(op.f("ix_notification_outbox_status"), "notification_outbox", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_notification_outbox_status"), table_name="notification_outbox")
    op.drop_index(op.f("ix_notification_outbox_source_id"), table_name="notification_outbox")
    op.drop_index(op.f("ix_notification_outbox_notification_type"), table_name="notification_outbox")
    op.drop_index(op.f("ix_notification_outbox_next_attempt_at"), table_name="notification_outbox")
    op.drop_index(op.f("ix_notification_outbox_id"), table_name="notification_outbox")
    op.drop_index(op.f("ix_notification_outbox_created_at"), table_name="notification_outbox")
    op.drop_table("notification_outbox")
