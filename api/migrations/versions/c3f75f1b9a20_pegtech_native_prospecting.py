"""PEGTech-owned public-web prospecting tables (no vendor integration)

Revision ID: c3f75f1b9a20
Revises: 1662a4f102f3
Create Date: 2026-10-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3f75f1b9a20"
down_revision: Union[str, None] = "1662a4f102f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "prospecting_sources",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("label", sa.String(length=160), nullable=False),
        sa.Column("origin_url", sa.String(length=500), nullable=False),
        sa.Column("hostname", sa.String(length=255), nullable=False),
        sa.Column("terms_url", sa.String(length=1000), nullable=True),
        sa.Column("privacy_policy_url", sa.String(length=1000), nullable=True),
        sa.Column("permission_basis_evidence", sa.Text(), nullable=True),
        sa.Column("terms_review_evidence", sa.Text(), nullable=True),
        sa.Column("policy_review_evidence", sa.Text(), nullable=True),
        sa.Column("use_permitted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("approval_note", sa.Text(), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("last_decided_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("last_decided_at", sa.DateTime(), nullable=True),
        sa.Column("approved_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.Column("robots_status", sa.String(length=30), nullable=True),
        sa.Column("robots_checked_at", sa.DateTime(), nullable=True),
        sa.Column("robots_crawl_delay_seconds", sa.Float(), nullable=True),
        sa.Column("last_request_at", sa.DateTime(), nullable=True),
        sa.Column("crawl_lock_until", sa.DateTime(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("hostname", name="uq_prospecting_sources_hostname"),
    )
    op.create_index("ix_prospecting_sources_id", "prospecting_sources", ["id"])
    op.create_index("ix_prospecting_sources_hostname", "prospecting_sources", ["hostname"])
    op.create_index("ix_prospecting_sources_status", "prospecting_sources", ["status"])
    op.create_index("ix_prospecting_sources_created_at", "prospecting_sources", ["created_at"])

    op.create_table(
        "prospecting_source_reviews",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("prospecting_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decision", sa.String(length=20), nullable=False),
        sa.Column("decision_note", sa.Text(), nullable=False),
        sa.Column("permission_basis_evidence", sa.Text(), nullable=True),
        sa.Column("terms_review_evidence", sa.Text(), nullable=True),
        sa.Column("policy_review_evidence", sa.Text(), nullable=True),
        sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_prospecting_source_reviews_id", "prospecting_source_reviews", ["id"])
    op.create_index("ix_prospecting_source_reviews_source_id", "prospecting_source_reviews", ["source_id"])
    op.create_index("ix_prospecting_source_reviews_reviewed_at", "prospecting_source_reviews", ["reviewed_at"])

    op.create_table(
        "prospecting_discovery_runs",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("prospecting_sources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("page_urls", sa.JSON(), nullable=False),
        sa.Column("pages_requested", sa.Integer(), nullable=False),
        sa.Column("pages_fetched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("prospects_staged", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("suppressed_skipped", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="running"),
        sa.Column("robots_status", sa.String(length=30), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_prospecting_discovery_runs_id", "prospecting_discovery_runs", ["id"])
    op.create_index("ix_prospecting_discovery_runs_source_id", "prospecting_discovery_runs", ["source_id"])
    op.create_index("ix_prospecting_discovery_runs_status", "prospecting_discovery_runs", ["status"])
    op.create_index("ix_prospecting_discovery_runs_created_at", "prospecting_discovery_runs", ["created_at"])

    op.create_table(
        "prospecting_source_pages",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("prospecting_discovery_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("prospecting_sources.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("url", sa.String(length=1000), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=True),
        sa.Column("title", sa.String(length=500), nullable=True),
        sa.Column("content_sha256", sa.String(length=64), nullable=True),
        sa.Column("contact_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("fetch_error", sa.Text(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("run_id", "url", name="uq_prospecting_source_pages_run_url"),
    )
    op.create_index("ix_prospecting_source_pages_id", "prospecting_source_pages", ["id"])
    op.create_index("ix_prospecting_source_pages_run_id", "prospecting_source_pages", ["run_id"])
    op.create_index("ix_prospecting_source_pages_source_id", "prospecting_source_pages", ["source_id"])

    op.create_table(
        "prospects",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("discovery_run_id", sa.Integer(), sa.ForeignKey("prospecting_discovery_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("dedupe_key", sa.String(length=64), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=True),
        sa.Column("job_title", sa.String(length=255), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("email_source_url", sa.String(length=1000), nullable=True),
        sa.Column("company_name", sa.String(length=255), nullable=True),
        sa.Column("company_domain", sa.String(length=255), nullable=True),
        sa.Column("profile_url", sa.String(length=1000), nullable=True),
        sa.Column("source_urls", sa.JSON(), nullable=False),
        sa.Column("source_evidence", sa.Text(), nullable=True),
        sa.Column("review_status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("fit_status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("fit_score", sa.Integer(), nullable=True),
        sa.Column("fit_notes", sa.Text(), nullable=True),
        sa.Column("fit_reviewed_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("fit_reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("opted_out", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("dedupe_key", name="uq_prospects_dedupe_key"),
    )
    op.create_index("ix_prospects_id", "prospects", ["id"])
    op.create_index("ix_prospects_discovery_run_id", "prospects", ["discovery_run_id"])
    op.create_index("ix_prospects_email", "prospects", ["email"])
    op.create_index("ix_prospects_company_domain", "prospects", ["company_domain"])
    op.create_index("ix_prospects_review_status", "prospects", ["review_status"])
    op.create_index("ix_prospects_created_at", "prospects", ["created_at"])

    op.create_table(
        "prospect_suppressions",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("email_normalized", sa.String(length=255), nullable=True),
        sa.Column("company_domain", sa.String(length=255), nullable=True),
        sa.Column("reason", sa.String(length=120), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "(email_normalized IS NOT NULL AND company_domain IS NULL) OR "
            "(email_normalized IS NULL AND company_domain IS NOT NULL)",
            name="ck_prospect_suppressions_exactly_one_identifier",
        ),
        sa.UniqueConstraint("email_normalized", name="uq_prospect_suppressions_email"),
        sa.UniqueConstraint("company_domain", name="uq_prospect_suppressions_domain"),
    )
    op.create_index("ix_prospect_suppressions_id", "prospect_suppressions", ["id"])
    op.create_index("ix_prospect_suppressions_email_normalized", "prospect_suppressions", ["email_normalized"])
    op.create_index("ix_prospect_suppressions_company_domain", "prospect_suppressions", ["company_domain"])
    op.create_index("ix_prospect_suppressions_created_at", "prospect_suppressions", ["created_at"])


def downgrade() -> None:
    op.drop_table("prospect_suppressions")
    op.drop_table("prospects")
    op.drop_table("prospecting_source_pages")
    op.drop_table("prospecting_source_reviews")
    op.drop_table("prospecting_discovery_runs")
    op.drop_table("prospecting_sources")
