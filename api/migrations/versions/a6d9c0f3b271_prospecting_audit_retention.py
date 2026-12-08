"""Add creator attribution and minimized prospecting audit events.

Revision ID: a6d9c0f3b271
Revises: 71af32e04c6d
Create Date: 2026-10-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a6d9c0f3b271"
down_revision: Union[str, None] = "71af32e04c6d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("prospect_companies") as batch:
        batch.add_column(sa.Column("created_by_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_prospect_companies_created_by_id_admin_users",
            "admin_users", ["created_by_id"], ["id"], ondelete="SET NULL",
        )
    with op.batch_alter_table("prospects") as batch:
        batch.add_column(sa.Column("created_by_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_prospects_created_by_id_admin_users",
            "admin_users", ["created_by_id"], ["id"], ondelete="SET NULL",
        )
    with op.batch_alter_table("prospecting_discovery_runs") as batch:
        batch.add_column(sa.Column("worker_lease_until", sa.DateTime(), nullable=True))
        batch.create_index("ix_prospecting_discovery_runs_worker_lease_until", ["worker_lease_until"])
    op.create_index("ix_prospecting_runs_source_status", "prospecting_discovery_runs", ["source_id", "status"])
    op.create_index("ix_prospecting_runs_staff_created_at", "prospecting_discovery_runs", ["created_by_id", "created_at"])
    op.create_index("ix_prospecting_runs_status_created", "prospecting_discovery_runs", ["status", "created_at"])
    op.create_index("ix_prospecting_runs_status_lease", "prospecting_discovery_runs", ["status", "worker_lease_until"])

    op.create_table(
        "prospecting_record_events",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("entity_type", sa.String(length=20), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=30), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("changed_fields", sa.JSON(), nullable=False),
        sa.Column("before_state", sa.JSON(), nullable=True),
        sa.Column("after_state", sa.JSON(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "entity_type IN ('company', 'person')",
            name="ck_prospecting_record_events_entity_type",
        ),
        sa.CheckConstraint(
            "event_type IN ('created', 'review_updated', 'source_updated', 'suppressed')",
            name="ck_prospecting_record_events_event_type",
        ),
    )
    op.create_index("ix_prospecting_record_events_id", "prospecting_record_events", ["id"])
    op.create_index("ix_prospecting_record_events_actor_id", "prospecting_record_events", ["actor_id"])
    op.create_index("ix_prospecting_record_events_occurred_at", "prospecting_record_events", ["occurred_at"])
    op.create_index(
        "ix_prospecting_record_events_entity",
        "prospecting_record_events",
        ["entity_type", "entity_id", "occurred_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_prospecting_record_events_entity", table_name="prospecting_record_events")
    op.drop_index("ix_prospecting_record_events_occurred_at", table_name="prospecting_record_events")
    op.drop_index("ix_prospecting_record_events_actor_id", table_name="prospecting_record_events")
    op.drop_index("ix_prospecting_record_events_id", table_name="prospecting_record_events")
    op.drop_table("prospecting_record_events")

    op.drop_index("ix_prospecting_runs_status_lease", table_name="prospecting_discovery_runs")
    op.drop_index("ix_prospecting_runs_status_created", table_name="prospecting_discovery_runs")
    op.drop_index("ix_prospecting_runs_staff_created_at", table_name="prospecting_discovery_runs")
    op.drop_index("ix_prospecting_runs_source_status", table_name="prospecting_discovery_runs")
    with op.batch_alter_table("prospecting_discovery_runs") as batch:
        batch.drop_index("ix_prospecting_discovery_runs_worker_lease_until")
        batch.drop_column("worker_lease_until")
    with op.batch_alter_table("prospects") as batch:
        batch.drop_constraint("fk_prospects_created_by_id_admin_users", type_="foreignkey")
        batch.drop_column("created_by_id")
    with op.batch_alter_table("prospect_companies") as batch:
        batch.drop_constraint("fk_prospect_companies_created_by_id_admin_users", type_="foreignkey")
        batch.drop_column("created_by_id")
