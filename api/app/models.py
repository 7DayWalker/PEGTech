"""
SQLAlchemy 2.x ORM models for PEGTech — client-services agency platform.
"""
from datetime import datetime, date
from typing import Optional, List
from sqlalchemy import (
    String, Integer, Float, Date, DateTime, ForeignKey, Text, UniqueConstraint, Boolean, Numeric, LargeBinary
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db import Base


# ---------------------------------------------------------------------------
# Auth / users
# ---------------------------------------------------------------------------
class AdminUser(Base):
    """Staff members who run the agency."""
    __tablename__ = "admin_users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(500), nullable=False)
    name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    role: Mapped[str] = mapped_column(String(40), default="staff")  # staff, owner
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    projects = relationship("Project", back_populates="owner")
    applications = relationship(
        "Application", back_populates="reviewer", foreign_keys="Application.reviewer_id"
    )


class ClientUser(Base):
    """Client portal users."""
    __tablename__ = "client_users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    client = relationship("Client", back_populates="users")


# ---------------------------------------------------------------------------
# Clients & projects
# ---------------------------------------------------------------------------
class Client(Base):
    """Client companies."""
    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    company: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    contact_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    industry: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    market: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    engagement: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    campaign: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    channels: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)  # JSON list
    kpi_label: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="active")  # active, paused, completed
    rag: Mapped[str] = mapped_column(String(20), default="green")  # green, amber, red
    week_label: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    strategist_id: Mapped[Optional[int]] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    delivery_lead_id: Mapped[Optional[int]] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    success_lead_id: Mapped[Optional[int]] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    # Last time any staff member viewed this client's Message Center —
    # drives the "unread message" badge on the Clients list (shared across
    # staff; this is a single shared inbox, not per-user read state).
    last_read_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    users = relationship("ClientUser", back_populates="client", cascade="all, delete-orphan")
    projects = relationship("Project", back_populates="client", cascade="all, delete-orphan")
    deliverables = relationship("Deliverable", back_populates="client", cascade="all, delete-orphan")
    weekly_updates = relationship("WeeklyUpdate", back_populates="client", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="client", cascade="all, delete-orphan")
    messages = relationship("ClientMessage", back_populates="client", cascade="all, delete-orphan")
    escalations = relationship("Escalation", back_populates="client", cascade="all, delete-orphan")
    qa_reviews = relationship("QAReview", back_populates="client", cascade="all, delete-orphan")
    strategist = relationship("AdminUser", foreign_keys=[strategist_id])
    delivery_lead = relationship("AdminUser", foreign_keys=[delivery_lead_id])
    success_lead = relationship("AdminUser", foreign_keys=[success_lead_id])


class Project(Base):
    """Client projects."""
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id: Mapped[Optional[int]] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="planning")  # planning, active, paused, completed, archived
    budget_usd: Mapped[Optional[float]] = mapped_column(Numeric(12, 2), nullable=True)
    started_at: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    due_at: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    client = relationship("Client", back_populates="projects")
    owner = relationship("AdminUser", back_populates="projects")
    deliverables = relationship("Deliverable", back_populates="project", cascade="all, delete-orphan")


class Deliverable(Base):
    """Project deliverables."""
    __tablename__ = "deliverables"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    due_label: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="todo")  # todo, in_progress, review, done
    sort: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    client = relationship("Client", back_populates="deliverables")
    project = relationship("Project", back_populates="deliverables")


class WeeklyUpdate(Base):
    """Weekly progress updates for clients."""
    __tablename__ = "weekly_updates"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    week_label: Mapped[str] = mapped_column(String(40), nullable=False)
    headline: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    kpis: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON
    status: Mapped[str] = mapped_column(String(20), default="published")  # draft, published
    entered_by: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    published_by: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    client = relationship("Client", back_populates="weekly_updates")


class ClientMessage(Base):
    """Messages exchanged between staff and a client (dashboard inbox thread)."""
    __tablename__ = "client_messages"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    sender: Mapped[str] = mapped_column(String(20), default="staff")  # staff, client
    author: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    client = relationship("Client", back_populates="messages")


# ---------------------------------------------------------------------------
# Leads & campaigns
# ---------------------------------------------------------------------------
class Lead(Base):
    """Prospect leads."""
    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    business_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    source: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    service: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    score: Mapped[str] = mapped_column(String(10), default="WARM")  # HOT / WARM / COLD
    ai_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # AI-computed 0-100
    # Why the AI gave this score (shown as a tooltip/detail next to the
    # priority badge) — distinct from the staff-controlled `score` tag,
    # which AI scoring never overwrites.
    ai_score_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Which provider actually answered (e.g. "gemini"), or NULL when every
    # chain tier was unreachable and this fell back to the rule-based
    # scorer — surfaced so staff can tell a real AI read from a stub guess.
    ai_score_provider: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    ai_scored_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    value_usd: Mapped[float] = mapped_column(Float, default=0)
    stage: Mapped[int] = mapped_column(Integer, default=0)  # 0=new, 1=contacted, 2=qualified, 3=proposal, 4=won
    email: Mapped[Optional[str]] = mapped_column(String(200), nullable=True, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    state: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    country: Mapped[str] = mapped_column(String(50), default="US")
    website: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    email_confidence: Mapped[str] = mapped_column(String(20), default="none")
    email_source: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # Research-time signal (set at CSV import, mirrors email_confidence) —
    # distinct from whatsapp_unreachable below, which is a post-send
    # signal. This one answers "did the research turn up any evidence this
    # business is reachable on WhatsApp at all" (e.g. a WhatsApp contact
    # button on their Google Business Profile or website, or someone
    # manually confirming the number via a wa.me click-to-chat check)
    # before a single message is ever sent. This is reachability only, not
    # permission to message. Expected values: "verified" (a wa.me check or
    # equivalent actually confirmed it), "claimed" (a WhatsApp button/link
    # was found but not personally confirmed), or "none" (no evidence found).
    # Business-initiated/template sends separately require recorded opt-in.
    whatsapp_confidence: Mapped[str] = mapped_column(String(20), default="none")
    # Free text noting *where* that evidence came from, e.g. "Google
    # Business Profile Message button" or "Confirmed via wa.me link
    # 2026-11-30" — kept distinct from email_source for the same reason
    # the confidence fields are distinct.
    whatsapp_evidence: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # Explicit, documented permission to receive WhatsApp messages from
    # PEGTech. A public number/wa.me check only establishes reachability;
    # it is not an opt-in. Cold template sends require all three fields.
    whatsapp_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    whatsapp_opt_in_source: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    whatsapp_opt_in_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    # Set only for Meta error 131026 (recipient cannot be reached on
    # WhatsApp), never for marketing suppression such as 131049. Surfaced
    # in the Leads list and Message Center to avoid retrying a dead channel.
    whatsapp_unreachable: Mapped[bool] = mapped_column(Boolean, default=False)
    whatsapp_unreachable_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    email_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    opt_out: Mapped[bool] = mapped_column(Boolean, default=False)
    unsubscribe_token: Mapped[Optional[str]] = mapped_column(String(255), unique=True, index=True, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_contacted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    # Set once this lead is auto-converted to a Client on reaching the 'Won'
    # stage (stage 4), so the conversion never fires twice.
    converted_client_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("clients.id", ondelete="SET NULL"), nullable=True,
    )
    # Last time any staff member viewed this lead's Message Center — drives
    # the "unread message" badge on the Leads list (shared across staff;
    # this is a single shared inbox, not per-user read state).
    last_read_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    sends = relationship("CampaignSend", back_populates="lead", cascade="all, delete-orphan")


class Campaign(Base):
    """Marketing campaigns."""
    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    body_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    body_html: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    channel: Mapped[str] = mapped_column(String(20), default="email")  # email, whatsapp
    status: Mapped[str] = mapped_column(String(40), default="draft")  # draft, active, paused, completed
    total_leads: Mapped[int] = mapped_column(Integer, default=0)
    sent_count: Mapped[int] = mapped_column(Integer, default=0)
    replied_count: Mapped[int] = mapped_column(Integer, default=0)
    opt_out_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    owner = relationship("AdminUser")
    sends = relationship("CampaignSend", back_populates="campaign", cascade="all, delete-orphan")


class CampaignSend(Base):
    """Individual campaign sends."""
    __tablename__ = "campaign_sends"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    campaign_id: Mapped[Optional[int]] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=True, index=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    recipient: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="pending")  # pending, sent, delivered, read, replied, bounced, failed
    message_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    replied_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    campaign = relationship("Campaign", back_populates="sends")
    lead = relationship("Lead", back_populates="sends")


# ---------------------------------------------------------------------------
# Bookings
# ---------------------------------------------------------------------------
class Booking(Base):
    """Appointment bookings."""
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(60), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    slot: Mapped[str] = mapped_column(String(5), nullable=False)
    timezone_hint: Mapped[str] = mapped_column(String(40), default="")
    service: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    ref: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)
    ai_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # AI call summary
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint("day", "slot", name="uq_booking_slot"),)


# ---------------------------------------------------------------------------
# Audit reports
# ---------------------------------------------------------------------------
class AuditReport(Base):
    """AI revenue-leak audit reports."""
    __tablename__ = "audit_reports"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    industry: Mapped[str] = mapped_column(String(80), nullable=False)
    leads_band: Mapped[str] = mapped_column(String(40), nullable=False)
    response_time: Mapped[str] = mapped_column(String(40), nullable=False)
    pipeline: Mapped[str] = mapped_column(String(60), nullable=False)
    deal_band: Mapped[str] = mapped_column(String(40), nullable=False)
    annual_leak_usd: Mapped[float] = mapped_column(Float, nullable=False)
    monthly_leak_usd: Mapped[float] = mapped_column(Float, nullable=False)
    ad_waste_usd: Mapped[float] = mapped_column(Float, nullable=False)
    risk_pct: Mapped[int] = mapped_column(Integer, nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    model_version: Mapped[str] = mapped_column(String(20), default="audit-v1")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


# ---------------------------------------------------------------------------
# Careers
# ---------------------------------------------------------------------------
class CareerRole(Base):
    """Job openings."""
    __tablename__ = "career_roles"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    role: Mapped[str] = mapped_column(String(120), nullable=False)
    meta: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    blurb: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    applications = relationship("Application", back_populates="role", cascade="all, delete-orphan")


class Application(Base):
    """Job applications."""
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("career_roles.id", ondelete="CASCADE"), nullable=False, index=True)
    reviewer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    first_response_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    first_response_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(60), nullable=False)
    experience: Mapped[str] = mapped_column(Text, nullable=False)
    answers: Mapped[str] = mapped_column(Text, default="[]")  # JSON list
    flags: Mapped[str] = mapped_column(Text, default="[]")  # JSON list of AI review flags
    status: Mapped[str] = mapped_column(String(20), default="new")  # new, interviewing, hired, rejected
    ai_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # AI-computed 0-100
    ai_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # AI call summarization
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    role = relationship("CareerRole", back_populates="applications")
    reviewer = relationship("AdminUser", back_populates="applications", foreign_keys=[reviewer_id])


# ---------------------------------------------------------------------------
# Chat / AI CSR
# ---------------------------------------------------------------------------
class AiInteraction(Base):
    """AI conversation logs (CSR, support, etc.)."""
    __tablename__ = "ai_interactions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    session_id: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    user_type: Mapped[str] = mapped_column(String(40), default="visitor")  # visitor, client, staff
    user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    channel: Mapped[str] = mapped_column(String(20), default="web")  # web, whatsapp, phone
    messages: Mapped[str] = mapped_column(Text, default="[]")  # JSON list of {role, content}
    ai_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # AI call summarization
    sentiment: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # positive, neutral, negative
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    escalated_to: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# ---------------------------------------------------------------------------
# Escalations & QA
# ---------------------------------------------------------------------------
class Escalation(Base):
    """Flagged conversations needing staff attention — from an existing
    client (e.g. a frustrated WhatsApp reply) or an anonymous website
    visitor (the public CSR chat widget flagging itself). client_id is
    nullable specifically for the visitor case: there's no Client row to
    attach to someone who isn't a customer yet."""
    __tablename__ = "escalations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    client_id: Mapped[Optional[int]] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=True, index=True)
    # Set when a visitor (not yet a lead or client) triggered this via the
    # public CSR widget — links back to the AiInteraction/session for
    # context. Leads intentionally do NOT get escalations of their own:
    # every lead reply going through sentiment detection would flood this
    # queue with low-value noise ("not interested" etc.) in a way an
    # existing client's frustration doesn't.
    lead_id: Mapped[Optional[int]] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), nullable=True, index=True)
    session_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    # Best contact info the visitor volunteered during the conversation
    # that triggered this escalation (parsed from the transcript at
    # creation time) — without this, an anonymous CSR-widget escalation
    # has no way for a human to actually follow up, no matter how fast
    # staff are notified.
    contact_email: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    transcript: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_summary_provider: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    reason: Mapped[str] = mapped_column(String(120), nullable=False)
    sentiment: Mapped[str] = mapped_column(String(20), default="neutral")
    status: Mapped[str] = mapped_column(String(40), default="queued")  # queued, claimed, resolved
    assignee_id: Mapped[Optional[int]] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    resolve_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    client = relationship("Client", back_populates="escalations")
    lead = relationship("Lead")


class QAReview(Base):
    """Quality assurance reviews."""
    __tablename__ = "qa_reviews"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign: Mapped[str] = mapped_column(String(120), nullable=False)
    item: Mapped[str] = mapped_column(String(255), nullable=False)
    agent: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    ref: Mapped[str] = mapped_column(String(60), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    flags: Mapped[str] = mapped_column(Text, default="[]")  # JSON list
    status: Mapped[str] = mapped_column(String(40), default="queued")  # queued, passed, flagged
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    client = relationship("Client", back_populates="qa_reviews")


# ---------------------------------------------------------------------------
# FAQs, templates, niches
# ---------------------------------------------------------------------------
class Faq(Base):
    __tablename__ = "faqs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    question: Mapped[str] = mapped_column(String(300), nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Template(Base):
    """Email/WhatsApp templates."""
    __tablename__ = "templates"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("admin_users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    channel: Mapped[str] = mapped_column(String(20), default="email")  # email, whatsapp
    subject: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    body_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    body_html: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_generated: Mapped[bool] = mapped_column(Boolean, default=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    owner = relationship("AdminUser")


class Niche(Base):
    """Industry verticals."""
    __tablename__ = "niches"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    owner_id: Mapped[Optional[int]] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    owner = relationship("AdminUser")
    __table_args__ = (UniqueConstraint("owner_id", "slug", name="uq_niche_owner_slug"),)


# ---------------------------------------------------------------------------
# Documents / uploads
# ---------------------------------------------------------------------------
class Document(Base):
    """Uploaded documents."""
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    html_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    stored_name: Mapped[str] = mapped_column(String(80), default="")
    mime: Mapped[str] = mapped_column(String(120), default="")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True)
    view_count: Mapped[int] = mapped_column(Integer, default=0)
    last_viewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    client = relationship("Client")
    __table_args__ = (UniqueConstraint("slug", name="uq_document_slug"),)


# ---------------------------------------------------------------------------
# Enquiries
# ---------------------------------------------------------------------------
class Enquiry(Base):
    """Public contact-form enquiries."""
    __tablename__ = "enquiries"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    company: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    service: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="new", index=True)
    assignee_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True, index=True,
    )
    first_response_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    first_response_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("admin_users.id", ondelete="SET NULL"), nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SiteConversionEvent(Base):
    """Consent-based, first-party funnel event; intentionally stores no PII."""
    __tablename__ = "site_conversion_events"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    event_name: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    session_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    path: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class NotificationOutbox(Base):
    """Durable delivery state for intake emails; message bodies are rendered from source records."""
    __tablename__ = "notification_outbox"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    notification_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    source_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    recipient: Mapped[str] = mapped_column(String(255), nullable=False)
    # Delivery lifecycle: pending, sending, sent, blocked_config, dead_letter.
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)
    locked_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    provider_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    sent_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


# ---------------------------------------------------------------------------
# Messaging (email / WhatsApp integrations)
# ---------------------------------------------------------------------------
class MediaAsset(Base):
    """Binary storage for media attached to a WhatsApp message (inbound or
    outbound) — images, voice notes, video, documents. Stored directly in
    Postgres as a BYTEA column (by explicit choice, instead of an external
    object store like Supabase Storage). Uploads are capped at
    MAX_MEDIA_BYTES (see routers/messaging.py and routers/webhooks.py) to
    keep the database from growing unbounded under heavy media traffic."""
    __tablename__ = "media_assets"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    mime_type: Mapped[str] = mapped_column(String(100), default="application/octet-stream")
    filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MessageLog(Base):
    """Audit trail of every outbound email/WhatsApp message the platform sends,
    whether triggered manually by staff or automatically on lead stage changes,
    plus every inbound WhatsApp message/reply received via the webhook."""
    __tablename__ = "message_logs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    channel: Mapped[str] = mapped_column(String(20), nullable=False)  # email, whatsapp
    lead_id: Mapped[Optional[int]] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), nullable=True, index=True)
    client_id: Mapped[Optional[int]] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=True, index=True)
    to_address: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)  # email only
    body: Mapped[str] = mapped_column(Text, nullable=False)
    trigger: Mapped[str] = mapped_column(String(40), default="manual")  # manual, stage_change, inbound
    status: Mapped[str] = mapped_column(String(30), default="sent")  # sent/delivered/read/received/failed or skipped_*
    direction: Mapped[str] = mapped_column(String(10), default="outbound")  # outbound, inbound
    media_id: Mapped[Optional[int]] = mapped_column(ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True)
    media_type: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # image, video, audio, document, sticker
    # The current tap-react emoji (👍, ❤️, etc.) a contact has placed on THIS
    # message, WhatsApp-style — null means no reaction (or it was removed).
    # Only ever set on inbound WhatsApp reaction events targeting a message
    # we have logged (see routers/webhooks.py::_handle_reaction).
    reaction_emoji: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    provider_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # Numeric provider code (e.g. Meta WhatsApp 131049) kept separately
    # from display text so delivery failures can be classified safely.
    error_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sent_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    lead = relationship("Lead")
    client = relationship("Client")
    sent_by = relationship("AdminUser")
    media = relationship("MediaAsset")


# ---------------------------------------------------------------------------
# Meeting invites (Phase 6)
# ---------------------------------------------------------------------------
class MeetingInvite(Base):
    """A Calendar event creation attempt triggered from a lead conversation,
    after staff confirm meeting details. Logged whether calendar_client reached
    Google (`stub=False`) or ran in stub mode because OAuth is not configured
    (`stub=True`, see config.GOOGLE_CALENDAR_* and docs/google-calendar-setup.md).
    This record lets staff verify event creation and inspect invite details; a
    successful Calendar API response does not prove attendee email delivery."""
    __tablename__ = "meeting_invites"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    attendee_email: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    start_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=15)
    timezone: Mapped[str] = mapped_column(String(60), default="UTC")
    add_meet_link: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(20), default="stub")  # stub, sent (event created), failed
    stub: Mapped[bool] = mapped_column(Boolean, default=True)
    google_event_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    google_event_link: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    meet_link: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("admin_users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    lead = relationship("Lead")
    created_by = relationship("AdminUser")
