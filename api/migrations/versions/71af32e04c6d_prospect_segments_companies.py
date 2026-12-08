"""Add editable ICP segments and separate company records.

Revision ID: 71af32e04c6d
Revises: c3f75f1b9a20
Create Date: 2026-10-26
"""
from hashlib import sha256
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "71af32e04c6d"
down_revision: Union[str, None] = "c3f75f1b9a20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


PILOT_MARKETS = [
    {"country_code": "NG", "country_name": "Nigeria", "cities": ["Lagos", "Abuja", "Port Harcourt"], "language": "en"},
]
FUTURE_MARKETS = [
    {"country_code": "US", "country_name": "United States", "language": "en"},
    {"country_code": "CA", "country_name": "Canada", "language": "en", "regions": ["English-speaking Canada"]},
    {"country_code": "GB", "country_name": "United Kingdom", "language": "en"},
]

# Draft ICPs use archetypes rather than named companies. They are editable
# planning examples, not verified market facts, customer lists, or lead records.
SEGMENTS = [
    {
        "slug": "education-providers",
        "name": "Education providers",
        "description": "Independent schools, tutoring and learning centres, and vocational or professional training providers.",
        "offer": "Potential PEGTech fit: web/mobile products, AI-enabled workflows, digital marketing, brand/design, or technology consulting; confirm the actual need before qualification.",
        "pain_point": "Possible challenge: improving digital enrolment, learner communications, or online service delivery. Treat this as a hypothesis until confirmed from a permitted source or directly with the business.",
        "criteria": [
            "Education or training provider with a clear operating location in a target market.",
            "A proprietor, founder, director, or other relevant decision-maker can be identified from a permitted source.",
            "A specific digital, product, marketing, or workflow need is supported by evidence; do not infer it from sector alone.",
        ],
        "reference_examples": ["Independent school group (archetype)", "Professional training provider (archetype)"],
        "priority_rank": 2,
    },
    {
        "slug": "growing-startups",
        "name": "Growing startups",
        "description": "Early-stage companies building a product or service and showing credible signs of growth or an upcoming digital build.",
        "offer": "Potential PEGTech fit: product engineering, web/mobile development, AI solutions, design, or technology consulting; confirm scope and timing with the company.",
        "pain_point": "Possible challenge: shipping and improving a digital product while the team and customer base are changing. Validate the need; growth-stage status alone is not proof of fit.",
        "criteria": [
            "An identifiable company and product/service operating in a target market.",
            "A founder, CEO, CTO, or product decision-maker is evidenced by a permitted source.",
            "Public evidence supports a current product, scale, launch, or modernization initiative relevant to PEGTech's services.",
        ],
        "reference_examples": ["Early-stage B2B technology company (archetype)", "Digital consumer startup preparing a product launch (archetype)"],
        "priority_rank": 2,
    },
    {
        "slug": "sme-founders",
        "name": "SME founders",
        "description": "Founder- or owner-led small and medium-sized businesses in the pilot cities, with a real product or service and a plausible digital-growth opportunity.",
        "offer": "Potential PEGTech fit: websites, mobile apps, AI/automation, digital marketing, brand/design, and technology consulting, scoped to the owner's stated goal.",
        "pain_point": "Possible challenge: a basic digital presence or manual customer workflows may not keep pace with growth. Confirm the actual problem and desired outcome before marking fit.",
        "criteria": [
            "Operating SME with public evidence of a real product or service in Lagos, Abuja, or Port Harcourt for the pilot.",
            "Founder, owner, CEO, or managing director is identifiable from a permitted source.",
            "A relevant growth, customer-acquisition, product, or workflow need is evidenced rather than assumed.",
            "No suppression or opt-out match; keep person-level contact details to the minimum necessary.",
        ],
        "reference_examples": ["Founder-led local services business expanding bookings (archetype)", "Nigerian consumer brand developing online sales (archetype)"],
        "priority_rank": 1,
    },
    {
        "slug": "mobile-first-businesses",
        "name": "Mobile-first businesses",
        "description": "Businesses whose customer acquisition, transactions, or service experience depends substantially on mobile products or mobile web.",
        "offer": "Potential PEGTech fit: mobile app development, responsive web, integrations, AI-enabled workflows, product design, or technology consulting.",
        "pain_point": "Possible challenge: fragmented mobile journeys or an ageing app/site may create friction. Only qualify when a permitted source or the business itself supports that need.",
        "criteria": [
            "A customer or employee workflow is demonstrably mobile-led.",
            "The organisation operates in a target market and has a relevant product/service.",
            "A product owner, founder, technology lead, or business decision-maker is evidenced.",
        ],
        "reference_examples": ["Mobile-led commerce or booking business (archetype)", "Field-service company with a mobile workflow (archetype)"],
        "priority_rank": 2,
    },
    {
        "slug": "smb-saas-founders",
        "name": "SMB SaaS Founders",
        "description": "Founders of small and midsize software-as-a-service companies selling a recurring digital product.",
        "offer": "Potential PEGTech fit: product engineering, mobile/web development, AI features, UX/brand design, and technology consulting, subject to a documented product need.",
        "pain_point": "Possible challenge: prioritising product improvements, onboarding, integrations, or a mobile experience with limited engineering capacity. Verify before qualification.",
        "criteria": [
            "A SaaS product and operating business can be verified from a permitted public source.",
            "Founder, CEO, CTO, or product/engineering decision-maker is evidenced.",
            "A relevant roadmap, integration, usability, or delivery need has direct supporting evidence.",
        ],
        "reference_examples": ["Vertical SaaS founder serving local businesses (archetype)", "Small B2B software team adding a mobile experience (archetype)"],
        "priority_rank": 2,
    },
    {
        "slug": "smb-service-firms",
        "name": "SMB service firms",
        "description": "Small and midsize professional, creative, technical, and local-service firms selling expertise or ongoing services.",
        "offer": "Potential PEGTech fit: websites and client portals, lead-capture workflows, automation/AI, digital marketing, brand/design, or technology consulting.",
        "pain_point": "Possible challenge: manual enquiry handling, inconsistent digital lead generation, or disconnected service-delivery steps. These are hypotheses to validate, not assumed facts.",
        "criteria": [
            "A small or midsize firm actively provides a clear B2B or consumer service in a target market.",
            "Owner, founder, CEO, or managing director is evidenced by a permitted source.",
            "A stated or observable digital, customer-acquisition, or workflow opportunity is recorded with a source citation.",
            "No suppression or opt-out match; a public email is recorded only when the reviewed source explicitly publishes it.",
        ],
        "reference_examples": ["Professional services practice improving its enquiry flow (archetype)", "Creative or IT services firm expanding delivery capacity (archetype)"],
        "priority_rank": 1,
    },
]


def upgrade() -> None:
    op.create_table(
        "prospecting_segments",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("offer", sa.Text(), nullable=True),
        sa.Column("pain_point", sa.Text(), nullable=True),
        sa.Column("criteria", sa.JSON(), nullable=False),
        sa.Column("reference_examples", sa.JSON(), nullable=False),
        sa.Column("target_markets", sa.JSON(), nullable=False),
        sa.Column("priority_rank", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="active"),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by_id", sa.Integer(), sa.ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("slug", name="uq_prospecting_segments_slug"),
        sa.CheckConstraint("priority_rank >= 1", name="ck_prospecting_segments_priority_rank"),
        sa.CheckConstraint("status IN ('active', 'paused', 'archived')", name="ck_prospecting_segments_status"),
    )
    op.create_index("ix_prospecting_segments_id", "prospecting_segments", ["id"])
    op.create_index("ix_prospecting_segments_status", "prospecting_segments", ["status"])
    op.create_index("ix_prospecting_segments_created_at", "prospecting_segments", ["created_at"])

    op.create_table(
        "prospect_companies",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("segment_id", sa.Integer(), sa.ForeignKey("prospecting_segments.id", ondelete="SET NULL"), nullable=True),
        sa.Column("discovery_run_id", sa.Integer(), sa.ForeignKey("prospecting_discovery_runs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("dedupe_key", sa.String(length=64), nullable=False),
        sa.Column("company_name", sa.String(length=255), nullable=False),
        sa.Column("website_url", sa.String(length=1000), nullable=True),
        sa.Column("company_domain", sa.String(length=255), nullable=True),
        sa.Column("industry", sa.String(length=160), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column("region", sa.String(length=120), nullable=True),
        sa.Column("country_code", sa.String(length=2), nullable=True),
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
        sa.UniqueConstraint("dedupe_key", name="uq_prospect_companies_dedupe_key"),
        sa.CheckConstraint("fit_score IS NULL OR fit_score BETWEEN 0 AND 100", name="ck_prospect_companies_fit_score"),
    )
    op.create_index("ix_prospect_companies_id", "prospect_companies", ["id"])
    op.create_index("ix_prospect_companies_segment_id", "prospect_companies", ["segment_id"])
    op.create_index("ix_prospect_companies_discovery_run_id", "prospect_companies", ["discovery_run_id"])
    op.create_index("ix_prospect_companies_company_name", "prospect_companies", ["company_name"])
    op.create_index("ix_prospect_companies_company_domain", "prospect_companies", ["company_domain"])
    op.create_index("ix_prospect_companies_city", "prospect_companies", ["city"])
    op.create_index("ix_prospect_companies_country_code", "prospect_companies", ["country_code"])
    op.create_index("ix_prospect_companies_review_status", "prospect_companies", ["review_status"])
    op.create_index("ix_prospect_companies_created_at", "prospect_companies", ["created_at"])
    op.create_index("ix_prospect_companies_geo", "prospect_companies", ["country_code", "city"])

    with op.batch_alter_table("prospecting_discovery_runs") as batch:
        batch.add_column(sa.Column("segment_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_prospecting_discovery_runs_segment_id_prospecting_segments",
            "prospecting_segments", ["segment_id"], ["id"], ondelete="SET NULL",
        )
    op.create_index("ix_prospecting_discovery_runs_segment_id", "prospecting_discovery_runs", ["segment_id"])

    with op.batch_alter_table("prospects") as batch:
        batch.add_column(sa.Column("company_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_prospects_company_id_prospect_companies",
            "prospect_companies", ["company_id"], ["id"], ondelete="SET NULL",
        )
    op.create_index("ix_prospects_company_id", "prospects", ["company_id"])

    segment_table = sa.table(
        "prospecting_segments",
        sa.column("slug", sa.String), sa.column("name", sa.String),
        sa.column("description", sa.Text), sa.column("offer", sa.Text),
        sa.column("pain_point", sa.Text), sa.column("criteria", sa.JSON),
        sa.column("reference_examples", sa.JSON), sa.column("target_markets", sa.JSON),
        sa.column("priority_rank", sa.Integer), sa.column("status", sa.String),
    )
    op.bulk_insert(segment_table, [
        {
            **segment,
            "target_markets": {"pilot": PILOT_MARKETS, "future": FUTURE_MARKETS},
            "status": "active",
        }
        for segment in SEGMENTS
    ])

    # Preserve the existing combined contact rows while creating an independent,
    # still-pending company review record where a company name was captured.
    bind = op.get_bind()
    metadata = sa.MetaData()
    prospects = sa.Table("prospects", metadata, autoload_with=bind)
    companies = sa.Table("prospect_companies", metadata, autoload_with=bind)
    grouped: dict[str, int] = {}
    rows = bind.execute(sa.select(
        prospects.c.id, prospects.c.company_name, prospects.c.company_domain,
        prospects.c.source_urls, prospects.c.source_evidence, prospects.c.created_at,
        prospects.c.discovery_run_id,
    )).mappings().all()
    for row in rows:
        name = (row["company_name"] or "").strip()
        domain = (row["company_domain"] or "").strip().lower().removeprefix("www.").rstrip(".")
        if not name and not domain:
            continue
        key_value = f"domain:{domain}" if domain else f"name:{' '.join(name.casefold().split())}"
        dedupe_key = sha256(key_value.encode("utf-8")).hexdigest()
        company_id = grouped.get(dedupe_key)
        if company_id is None:
            company_id = bind.execute(
                sa.select(companies.c.id).where(companies.c.dedupe_key == dedupe_key)
            ).scalar_one_or_none()
        if company_id is None:
            company_name = name or domain
            evidence = row["source_evidence"] or "Migrated from a previously captured contact record; company-level review is pending."
            bind.execute(companies.insert().values(
                segment_id=None,
                discovery_run_id=row["discovery_run_id"],
                dedupe_key=dedupe_key,
                company_name=company_name[:255],
                company_domain=domain or None,
                source_urls=row["source_urls"] or [],
                source_evidence=evidence,
                review_status="pending",
                fit_status="pending",
                opted_out=False,
                created_at=row["created_at"],
                updated_at=row["created_at"],
            ))
            company_id = bind.execute(
                sa.select(companies.c.id).where(companies.c.dedupe_key == dedupe_key)
            ).scalar_one()
            grouped[dedupe_key] = company_id
        bind.execute(prospects.update().where(prospects.c.id == row["id"]).values(company_id=company_id))


def downgrade() -> None:
    op.drop_index("ix_prospects_company_id", table_name="prospects")
    with op.batch_alter_table("prospects") as batch:
        batch.drop_constraint("fk_prospects_company_id_prospect_companies", type_="foreignkey")
        batch.drop_column("company_id")
    op.drop_index("ix_prospecting_discovery_runs_segment_id", table_name="prospecting_discovery_runs")
    with op.batch_alter_table("prospecting_discovery_runs") as batch:
        batch.drop_constraint("fk_prospecting_discovery_runs_segment_id_prospecting_segments", type_="foreignkey")
        batch.drop_column("segment_id")
    op.drop_table("prospect_companies")
    op.drop_table("prospecting_segments")
