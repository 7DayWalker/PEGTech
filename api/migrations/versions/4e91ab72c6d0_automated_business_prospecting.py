"""Add automated business search, source-class approvals and published work contacts.

Revision ID: 4e91ab72c6d0
Revises: bc08d9e4a3f1
Create Date: 2026-10-26
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4e91ab72c6d0"
down_revision: Union[str, None] = "bc08d9e4a3f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "prospecting_source_policies",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("use_permitted", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("terms_url", sa.String(length=1000), nullable=True),
        sa.Column("privacy_policy_url", sa.String(length=1000), nullable=True),
        sa.Column("permission_basis_evidence", sa.Text(), nullable=True),
        sa.Column("terms_review_evidence", sa.Text(), nullable=True),
        sa.Column("policy_review_evidence", sa.Text(), nullable=True),
        sa.Column("approval_note", sa.Text(), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("approved_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(), nullable=True),
        sa.Column("last_decided_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("last_decided_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("source_type", name="uq_prospecting_source_policies_type"),
    )
    op.create_index("ix_prospecting_source_policies_id", "prospecting_source_policies", ["id"])
    op.create_index("ix_prospecting_source_policies_status", "prospecting_source_policies", ["status"])

    op.create_table(
        "prospecting_source_policy_reviews",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("policy_id", sa.Integer(), sa.ForeignKey("prospecting_source_policies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decision", sa.String(length=20), nullable=False),
        sa.Column("decision_note", sa.Text(), nullable=False),
        sa.Column("permission_basis_evidence", sa.Text(), nullable=True),
        sa.Column("terms_review_evidence", sa.Text(), nullable=True),
        sa.Column("policy_review_evidence", sa.Text(), nullable=True),
        sa.Column("reviewed_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_prospecting_source_policy_reviews_id", "prospecting_source_policy_reviews", ["id"])
    op.create_index("ix_prospecting_source_policy_reviews_policy_id", "prospecting_source_policy_reviews", ["policy_id"])
    op.create_index("ix_prospecting_source_policy_reviews_reviewed_at", "prospecting_source_policy_reviews", ["reviewed_at"])

    with op.batch_alter_table("prospecting_sources") as batch:
        batch.add_column(sa.Column("source_type", sa.String(length=40), nullable=False, server_default="public_business_directory"))
        batch.add_column(sa.Column("catalog_policy_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_prospecting_sources_catalog_policy_id_prospecting_source_policies",
            "prospecting_source_policies", ["catalog_policy_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_index("ix_prospecting_sources_source_type", ["source_type"])
        batch.create_index("ix_prospecting_sources_catalog_policy_id", ["catalog_policy_id"])

    with op.batch_alter_table("prospecting_discovery_runs") as batch:
        batch.add_column(sa.Column("companies_staged", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("search_context", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))

    with op.batch_alter_table("prospecting_source_pages") as batch:
        batch.add_column(sa.Column("business_count", sa.Integer(), nullable=False, server_default="0"))

    with op.batch_alter_table("prospect_companies") as batch:
        batch.add_column(sa.Column("business_email", sa.String(length=255), nullable=True))
        batch.add_column(sa.Column("business_email_source_url", sa.String(length=1000), nullable=True))
        batch.add_column(sa.Column("business_phone", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("business_phone_source_url", sa.String(length=1000), nullable=True))
        batch.add_column(sa.Column("source_type", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("auto_staged", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.create_index("ix_prospect_companies_business_email", ["business_email"])

    with op.batch_alter_table("prospects") as batch:
        batch.add_column(sa.Column("phone", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("phone_source_url", sa.String(length=1000), nullable=True))
        batch.add_column(sa.Column("source_type", sa.String(length=40), nullable=True))
        batch.add_column(sa.Column("auto_staged", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.create_index("ix_prospects_phone", ["phone"])

    with op.batch_alter_table("prospect_suppressions") as batch:
        batch.add_column(sa.Column("phone_normalized", sa.String(length=40), nullable=True))
        batch.drop_constraint("ck_prospect_suppressions_exactly_one_identifier", type_="check")
        batch.create_check_constraint(
            "ck_prospect_suppressions_exactly_one_identifier",
            "(email_normalized IS NOT NULL AND company_domain IS NULL AND phone_normalized IS NULL) OR "
            "(email_normalized IS NULL AND company_domain IS NOT NULL AND phone_normalized IS NULL) OR "
            "(email_normalized IS NULL AND company_domain IS NULL AND phone_normalized IS NOT NULL)",
        )
        batch.create_unique_constraint("uq_prospect_suppressions_phone", ["phone_normalized"])
        batch.create_index("ix_prospect_suppressions_phone_normalized", ["phone_normalized"])


def downgrade() -> None:
    with op.batch_alter_table("prospect_suppressions") as batch:
        batch.drop_index("ix_prospect_suppressions_phone_normalized")
        batch.drop_constraint("uq_prospect_suppressions_phone", type_="unique")
        batch.drop_constraint("ck_prospect_suppressions_exactly_one_identifier", type_="check")
        batch.create_check_constraint(
            "ck_prospect_suppressions_exactly_one_identifier",
            "(email_normalized IS NOT NULL AND company_domain IS NULL) OR "
            "(email_normalized IS NULL AND company_domain IS NOT NULL)",
        )
        batch.drop_column("phone_normalized")

    with op.batch_alter_table("prospects") as batch:
        batch.drop_index("ix_prospects_phone")
        batch.drop_column("auto_staged")
        batch.drop_column("source_type")
        batch.drop_column("phone_source_url")
        batch.drop_column("phone")

    with op.batch_alter_table("prospect_companies") as batch:
        batch.drop_index("ix_prospect_companies_business_email")
        batch.drop_column("auto_staged")
        batch.drop_column("source_type")
        batch.drop_column("business_phone_source_url")
        batch.drop_column("business_phone")
        batch.drop_column("business_email_source_url")
        batch.drop_column("business_email")

    with op.batch_alter_table("prospecting_source_pages") as batch:
        batch.drop_column("business_count")

    with op.batch_alter_table("prospecting_discovery_runs") as batch:
        batch.drop_column("search_context")
        batch.drop_column("companies_staged")

    with op.batch_alter_table("prospecting_sources") as batch:
        batch.drop_index("ix_prospecting_sources_catalog_policy_id")
        batch.drop_index("ix_prospecting_sources_source_type")
        batch.drop_constraint("fk_prospecting_sources_catalog_policy_id_prospecting_source_policies", type_="foreignkey")
        batch.drop_column("catalog_policy_id")
        batch.drop_column("source_type")

    op.drop_index("ix_prospecting_source_policy_reviews_reviewed_at", table_name="prospecting_source_policy_reviews")
    op.drop_index("ix_prospecting_source_policy_reviews_policy_id", table_name="prospecting_source_policy_reviews")
    op.drop_index("ix_prospecting_source_policy_reviews_id", table_name="prospecting_source_policy_reviews")
    op.drop_table("prospecting_source_policy_reviews")
    op.drop_index("ix_prospecting_source_policies_status", table_name="prospecting_source_policies")
    op.drop_index("ix_prospecting_source_policies_id", table_name="prospecting_source_policies")
    op.drop_table("prospecting_source_policies")
