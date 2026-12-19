"""
Pydantic v2 schemas for PEGTech API.
"""
from datetime import date, datetime
import re
from typing import List, Optional, Literal
from uuid import UUID
from pydantic import BaseModel, Field, EmailStr, ConfigDict, field_validator, model_validator


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
class Token(BaseModel):
    # Production sessions use only the HttpOnly cookie; development/preview
    # may return an in-memory token when the preview proxy strips cookies.
    access_token: Optional[str] = None
    token_type: str = "bearer"
    typ: Optional[str] = None
    role: Optional[str] = None
    name: Optional[str] = None
    client_id: Optional[int] = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=200)


class UserOut(BaseModel):
    id: int
    email: str
    name: Optional[str] = None
    role: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Clients
# ---------------------------------------------------------------------------
class ClientBase(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    contact_name: Optional[str] = Field(None, max_length=160)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=60)
    industry: Optional[str] = Field(None, max_length=80)
    market: Optional[str] = Field(None, max_length=80)
    engagement: Optional[str] = Field(None, max_length=80)
    campaign: Optional[str] = Field(None, max_length=160)
    channels: Optional[str] = Field(None, max_length=200)
    kpi_label: Optional[str] = Field(None, max_length=100)
    status: Optional[str] = Field("active", max_length=40)
    rag: Optional[str] = Field("green", max_length=20)
    week_label: Optional[str] = Field(None, max_length=40)
    progress_pct: Optional[int] = Field(0, ge=0, le=100)
    strategist_id: Optional[int] = None
    delivery_lead_id: Optional[int] = None
    success_lead_id: Optional[int] = None
    start_date: Optional[date] = None


class ClientCreate(ClientBase):
    pass


class ClientUpdate(BaseModel):
    company: Optional[str] = Field(None, max_length=200)
    contact_name: Optional[str] = Field(None, max_length=160)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=60)
    industry: Optional[str] = Field(None, max_length=80)
    market: Optional[str] = Field(None, max_length=80)
    engagement: Optional[str] = Field(None, max_length=80)
    campaign: Optional[str] = Field(None, max_length=160)
    channels: Optional[str] = Field(None, max_length=200)
    kpi_label: Optional[str] = Field(None, max_length=100)
    status: Optional[str] = Field(None, max_length=40)
    rag: Optional[str] = Field(None, max_length=20)
    week_label: Optional[str] = Field(None, max_length=40)
    progress_pct: Optional[int] = Field(None, ge=0, le=100)
    strategist_id: Optional[int] = None
    delivery_lead_id: Optional[int] = None
    success_lead_id: Optional[int] = None
    start_date: Optional[date] = None


class ClientUserMiniOut(BaseModel):
    id: int
    name: str
    email: str

    class Config:
        from_attributes = True


class AdminUserMiniOut(BaseModel):
    id: int
    name: Optional[str] = None
    email: str

    class Config:
        from_attributes = True


class ClientOut(ClientBase):
    id: int
    users: List[ClientUserMiniOut] = []
    strategist: Optional[AdminUserMiniOut] = None
    delivery_lead: Optional[AdminUserMiniOut] = None
    success_lead: Optional[AdminUserMiniOut] = None
    has_unread: bool = False
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------
class ProjectBase(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=1, max_length=100)
    description: Optional[str] = None
    status: Optional[str] = Field("planning", max_length=40)
    budget_usd: Optional[float] = Field(None, ge=0)
    started_at: Optional[date] = None
    due_at: Optional[date] = None


class ProjectCreate(ProjectBase):
    client_id: int
    owner_id: Optional[int] = None


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=200)
    slug: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None
    status: Optional[str] = Field(None, max_length=40)
    budget_usd: Optional[float] = Field(None, ge=0)
    started_at: Optional[date] = None
    due_at: Optional[date] = None
    owner_id: Optional[int] = None


class ProjectOut(ProjectBase):
    id: int
    client_id: int
    owner_id: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Deliverables
# ---------------------------------------------------------------------------
class DeliverableBase(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    project_id: Optional[int] = None
    due_label: Optional[str] = Field(None, max_length=80)
    status: Optional[str] = Field("todo", max_length=40)
    sort: Optional[int] = Field(0)


class DeliverableCreate(DeliverableBase):
    client_id: int


class DeliverableUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=255)
    project_id: Optional[int] = None
    due_label: Optional[str] = Field(None, max_length=80)
    status: Optional[str] = Field(None, max_length=40)
    sort: Optional[int] = None


class DeliverableOut(DeliverableBase):
    id: int
    client_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Weekly Updates
# ---------------------------------------------------------------------------
class WeeklyUpdateBase(BaseModel):
    week_label: str = Field(min_length=1, max_length=40)
    headline: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1)
    kpis: Optional[str] = None
    status: Optional[str] = Field("published", max_length=20)
    entered_by: Optional[str] = Field(None, max_length=120)


class WeeklyUpdateCreate(WeeklyUpdateBase):
    client_id: int


class WeeklyUpdateUpdate(BaseModel):
    week_label: Optional[str] = Field(None, max_length=40)
    headline: Optional[str] = Field(None, max_length=255)
    body: Optional[str] = None
    kpis: Optional[str] = None
    status: Optional[str] = Field(None, max_length=20)
    entered_by: Optional[str] = Field(None, max_length=120)


class WeeklyUpdateOut(WeeklyUpdateBase):
    id: int
    client_id: int
    published_by: Optional[str] = None
    published_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Leads
# ---------------------------------------------------------------------------
class LeadBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    business_name: Optional[str] = Field(None, max_length=255)
    source: Optional[str] = Field(None, max_length=80)
    service: Optional[str] = Field(None, max_length=160)
    score: Optional[str] = Field("WARM", max_length=10)
    ai_score: Optional[int] = Field(None, ge=0, le=100)
    value_usd: Optional[float] = Field(0, ge=0)
    stage: Optional[int] = Field(0, ge=0, le=4)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=60)
    address: Optional[str] = Field(None, max_length=500)
    city: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=50)
    country: Optional[str] = Field("US", max_length=50)
    website: Optional[str] = Field(None, max_length=500)
    email_confidence: Optional[str] = Field("none", max_length=20)
    email_source: Optional[str] = Field(None, max_length=255)
    # Research-time WhatsApp-reachability signal — see Lead model comment.
    # Settable like email_confidence (bulk import's the normal way in),
    # not auto-managed like whatsapp_unreachable below.
    whatsapp_confidence: Optional[str] = Field("none", max_length=20)
    whatsapp_evidence: Optional[str] = Field(None, max_length=255)
    whatsapp_opt_in: Optional[bool] = False
    whatsapp_opt_in_source: Optional[str] = Field(None, max_length=255)
    email_opt_in: Optional[bool] = False
    opt_out: Optional[bool] = False
    notes: Optional[str] = None


class LeadCreate(LeadBase):
    pass


class LeadUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=120)
    business_name: Optional[str] = Field(None, max_length=255)
    source: Optional[str] = Field(None, max_length=80)
    service: Optional[str] = Field(None, max_length=160)
    score: Optional[str] = Field(None, max_length=10)
    ai_score: Optional[int] = Field(None, ge=0, le=100)
    value_usd: Optional[float] = Field(None, ge=0)
    stage: Optional[int] = Field(None, ge=0, le=4)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, max_length=60)
    address: Optional[str] = Field(None, max_length=500)
    city: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=50)
    country: Optional[str] = Field(None, max_length=50)
    website: Optional[str] = Field(None, max_length=500)
    email_confidence: Optional[str] = Field(None, max_length=20)
    email_source: Optional[str] = Field(None, max_length=255)
    whatsapp_confidence: Optional[str] = Field(None, max_length=20)
    whatsapp_evidence: Optional[str] = Field(None, max_length=255)
    whatsapp_opt_in: Optional[bool] = None
    whatsapp_opt_in_source: Optional[str] = Field(None, max_length=255)
    email_opt_in: Optional[bool] = None
    opt_out: Optional[bool] = None
    notes: Optional[str] = None


class LeadOut(LeadBase):
    id: int
    last_contacted_at: Optional[datetime] = None
    has_unread: bool = False
    created_at: datetime
    updated_at: datetime
    converted_client_id: Optional[int] = None
    # System-managed AI scoring fields — never settable via LeadCreate/
    # LeadUpdate, only written by the /leads/{id}/score endpoint or the
    # import background task.
    ai_score_reason: Optional[str] = None
    ai_score_provider: Optional[str] = None
    ai_scored_at: Optional[datetime] = None
    # System-managed — set only for Meta WhatsApp error 131026 (recipient
    # cannot be reached), never for 131049 marketing suppression. Not
    # settable via LeadCreate/LeadUpdate. See app/notifications.py.
    whatsapp_unreachable: bool = False
    whatsapp_unreachable_at: Optional[datetime] = None
    whatsapp_opt_in_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class OutreachDraftIn(BaseModel):
    channel: Literal["email", "whatsapp"]
    # Optional staff-provided talking points to weave into the draft
    # (e.g. "mention we can start next month") — the AI prompt, not a
    # literal insertion, so it still reads as one coherent message.
    key_points: Optional[str] = Field(None, max_length=1000)


class OutreachDraftOut(BaseModel):
    subject: Optional[str] = None
    body: str
    ai_provider: Optional[str] = None
    # Heuristic safety-net flag — true when the draft text itself claims
    # an action was already completed (e.g. "I've sent the invite"). The
    # AI draft itself still can never perform or guarantee that action —
    # a real invite only ever goes out through the dedicated meeting flow
    # below, which requires a staff member to review and confirm the
    # date/time first. The system prompt already instructs against this
    # kind of claim, but LLMs don't always follow instructions, and a
    # false "already done" claim reaching a real lead is a trust-damaging
    # mistake — so this is surfaced as a review warning in the Message
    # Center rather than relying on the prompt alone.
    possible_false_completion_claim: bool = False


# ---------------------------------------------------------------------------
# Meeting invites (Phase 6) — Google Calendar event creation
# ---------------------------------------------------------------------------
class MeetingDetectionOut(BaseModel):
    """Result of an AI pass over a lead's conversation looking for a
    mutually-agreed meeting time — always a SUGGESTION for staff to
    review/edit in the scheduling panel, never an auto-send trigger."""
    agreed: bool
    natural_language_datetime: Optional[str] = None
    iso_date_guess: Optional[str] = None
    iso_time_guess: Optional[str] = None
    confidence: str = "low"
    reasoning: str = ""


class MeetingInviteIn(BaseModel):
    date: str = Field(..., description="YYYY-MM-DD, confirmed/edited by staff")
    time: str = Field(..., description="HH:MM 24-hour, confirmed/edited by staff")
    timezone: str = "UTC"
    duration_minutes: int = Field(15, ge=5, le=240)
    # Defaults to the lead's own email on file when omitted — only needed
    # when staff want to send to a different address for this meeting.
    attendee_email: Optional[EmailStr] = None
    summary: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = Field(None, max_length=2000)
    add_meet_link: bool = True


class MeetingInviteOut(BaseModel):
    id: int
    lead_id: int
    attendee_email: str
    summary: str
    description: Optional[str] = None
    start_at: datetime
    duration_minutes: int
    timezone: str
    add_meet_link: bool
    status: str  # stub, sent, failed
    stub: bool
    google_event_id: Optional[str] = None
    google_event_link: Optional[str] = None
    meet_link: Optional[str] = None
    error: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Campaigns
# ---------------------------------------------------------------------------
class CampaignBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    subject: Optional[str] = Field(None, max_length=500)
    body_text: Optional[str] = None
    body_html: Optional[str] = None
    channel: str = Field("email", pattern="^(email|whatsapp)$")
    niche_id: Optional[int] = None


class CampaignCreate(CampaignBase):
    pass


class CampaignUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    subject: Optional[str] = Field(None, max_length=500)
    body_text: Optional[str] = None
    body_html: Optional[str] = None
    channel: Optional[str] = Field(None, pattern="^(email|whatsapp)$")
    status: Optional[str] = Field(None, pattern="^(draft|active|paused|completed)$")
    niche_id: Optional[int] = None


class CampaignOut(CampaignBase):
    id: int
    owner_id: int
    status: str
    total_leads: int
    sent_count: int
    replied_count: int
    opt_out_count: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Campaign Sends
# ---------------------------------------------------------------------------
class SendBase(BaseModel):
    campaign_id: Optional[int] = None
    lead_id: Optional[int] = None
    channel: str = Field(pattern="^(email|whatsapp)$")
    recipient: str
    subject: Optional[str] = Field(None, max_length=500)
    status: str = Field("pending", max_length=40)
    message_id: Optional[str] = Field(None, max_length=255)
    error: Optional[str] = None


class SendOut(SendBase):
    id: int
    user_id: int
    sent_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    read_at: Optional[datetime] = None
    replied_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Bookings
# ---------------------------------------------------------------------------
class BookingBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    phone: str = Field(min_length=6, max_length=60)
    day: date
    slot: str
    timezone_hint: str = Field(default="", max_length=40)
    service: Optional[str] = Field(None, max_length=120)


class BookingCreate(BookingBase):
    pass


class BookingOut(BookingBase):
    id: int
    ref: str
    ai_summary: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Audit Reports
# ---------------------------------------------------------------------------
class AuditIn(BaseModel):
    industry: str = Field(min_length=1, max_length=80)
    leads: str = Field(pattern=r"^(Under 50|50 – 150|150 – 400|400\+)$")
    response: str = Field(pattern=r"^(Under 5 mins|Under 1 hour|Same day|Next day \+)$")
    pipeline: str = Field(pattern=r"^(CRM / system|Spreadsheet|Inbox / DMs only|Nothing structured)$")
    deal: str = Field(pattern=r"^(Under \$250|\$250 – \$1,500|\$1,500 – \$6,000|\$6,000\+)$")
    email: Optional[EmailStr] = None


class AuditOut(BaseModel):
    annual_leak_usd: float
    monthly_leak_usd: float
    ad_waste_usd: float
    risk_pct: int


class AuditReportOut(BaseModel):
    id: int
    industry: str
    leads_band: str
    response_time: str
    pipeline: str
    deal_band: str
    annual_leak_usd: float
    monthly_leak_usd: float
    ad_waste_usd: float
    risk_pct: int
    email: Optional[str] = None
    model_version: str
    created_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Careers
# ---------------------------------------------------------------------------
class CareerRoleBase(BaseModel):
    role: str = Field(min_length=1, max_length=120)
    meta: Optional[str] = Field(None, max_length=160)
    blurb: Optional[str] = None
    active: Optional[bool] = True


class CareerRoleCreate(CareerRoleBase):
    pass


class CareerRoleUpdate(BaseModel):
    role: Optional[str] = Field(None, max_length=120)
    meta: Optional[str] = Field(None, max_length=160)
    blurb: Optional[str] = None
    active: Optional[bool] = None


class CareerRoleOut(CareerRoleBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class ApplicationBase(BaseModel):
    role_id: int
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    phone: str = Field(min_length=6, max_length=60)
    experience: str = Field(min_length=10, max_length=2000)


class ApplicationCreate(ApplicationBase):
    pass


class ApplicationOut(ApplicationBase):
    id: int
    reviewer_id: Optional[int] = None
    first_response_at: Optional[datetime] = None
    first_response_by_id: Optional[int] = None
    flags: str
    status: str
    ai_score: Optional[int] = None
    ai_summary: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Chat / AI
# ---------------------------------------------------------------------------
class ChatTurn(BaseModel):
    role: Literal["user", "assistant"] = "user"
    content: str = Field(min_length=1, max_length=1200)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1500)
    history: List[ChatTurn] = Field(default_factory=list, max_length=24)


class AiInteractionOut(BaseModel):
    id: int
    session_id: str
    user_type: str
    channel: str
    ai_summary: Optional[str] = None
    sentiment: Optional[str] = None
    escalated: bool
    created_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Escalations
# ---------------------------------------------------------------------------
class ClientMessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    # Explicit "flag for staff" action in the client portal, independent of
    # whatever the automatic sentiment check decides — a client calmly
    # asking for urgent help shouldn't have to sound angry to get noticed.
    flag_for_staff: bool = False


class ClientMessageOut(BaseModel):
    id: int
    client_id: int
    sender: str
    author: Optional[str] = None
    body: str
    created_at: datetime

    class Config:
        from_attributes = True


class ClientMessagePostResult(BaseModel):
    message: ClientMessageOut
    escalated: bool


class EscalationBase(BaseModel):
    source: str = Field(min_length=1, max_length=40)
    summary: str = Field(min_length=1)
    transcript: Optional[str] = None
    reason: str = Field(min_length=1, max_length=120)
    sentiment: Optional[str] = Field("neutral", max_length=20)
    status: Optional[str] = Field("queued", max_length=40)


class EscalationCreate(EscalationBase):
    # Optional — a visitor-sourced (CSR widget) escalation has neither a
    # client nor a lead yet, only a session_id.
    client_id: Optional[int] = None
    lead_id: Optional[int] = None
    session_id: Optional[str] = Field(None, max_length=100)


class EscalationOut(EscalationBase):
    id: int
    client_id: Optional[int] = None
    lead_id: Optional[int] = None
    session_id: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    ai_summary: Optional[str] = None
    ai_summary_provider: Optional[str] = None
    assignee_id: Optional[int] = None
    resolved_at: Optional[datetime] = None
    resolve_note: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class EscalationResolveIn(BaseModel):
    """Body for PUT /escalations/{id} — resolving one doesn't need to
    re-submit the whole escalation record, just an optional closing note."""
    resolve_note: Optional[str] = Field(None, max_length=2000)


# ---------------------------------------------------------------------------
# QA Reviews
# ---------------------------------------------------------------------------
class QAReviewBase(BaseModel):
    campaign: str = Field(min_length=1, max_length=120)
    item: str = Field(min_length=1, max_length=255)
    agent: Optional[str] = Field(None, max_length=120)
    ref: str = Field(min_length=1, max_length=60)
    score: int = Field(ge=0, le=100)
    flags: Optional[str] = Field("[]")
    status: Optional[str] = Field("queued", max_length=40)


class QAReviewCreate(QAReviewBase):
    client_id: int


class QAReviewOut(QAReviewBase):
    id: int
    client_id: int
    created_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# FAQs
# ---------------------------------------------------------------------------
class FaqBase(BaseModel):
    question: str = Field(min_length=1, max_length=300)
    answer: str = Field(min_length=1)
    sort: Optional[int] = Field(0)


class FaqCreate(FaqBase):
    pass


class FaqOut(FaqBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------
class TemplateBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    channel: str = Field("email", pattern="^(email|whatsapp)$")
    subject: Optional[str] = Field(None, max_length=500)
    body_text: Optional[str] = None
    body_html: Optional[str] = None
    is_default: Optional[bool] = False


class TemplateCreate(TemplateBase):
    pass


class TemplateUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    channel: Optional[str] = Field(None, pattern="^(email|whatsapp)$")
    subject: Optional[str] = Field(None, max_length=500)
    body_text: Optional[str] = None
    body_html: Optional[str] = None
    is_default: Optional[bool] = None


class TemplateOut(TemplateBase):
    id: int
    owner_id: int
    ai_generated: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Niches
# ---------------------------------------------------------------------------
class NicheBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    slug: str = Field(min_length=1, max_length=100)
    description: Optional[str] = None
    is_active: Optional[bool] = True


class NicheCreate(NicheBase):
    pass


class NicheUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    slug: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None
    is_active: Optional[bool] = None


class NicheOut(NicheBase):
    id: int
    owner_id: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------
class DocumentBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    slug: str = Field(min_length=1, max_length=100)
    title: Optional[str] = Field(None, max_length=255)
    html_content: Optional[str] = None
    is_public: Optional[bool] = True


class DocumentCreate(DocumentBase):
    client_id: int


class DocumentUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    slug: Optional[str] = Field(None, max_length=100)
    title: Optional[str] = Field(None, max_length=255)
    html_content: Optional[str] = None
    is_public: Optional[bool] = None


class DocumentOut(DocumentBase):
    id: int
    client_id: int
    stored_name: str
    mime: str
    size_bytes: int
    view_count: int
    last_viewed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# AI features
# ---------------------------------------------------------------------------
class AiEmailDraftIn(BaseModel):
    lead_name: str
    business_name: Optional[str] = None
    service: Optional[str] = None
    tone: Optional[str] = Field("professional", max_length=40)
    key_points: Optional[str] = Field(None, max_length=2000)


class AiEmailDraftOut(BaseModel):
    subject: str
    body_text: str
    body_html: Optional[str] = None


class AiCallSummaryIn(BaseModel):
    transcript: str = Field(min_length=10)
    speaker_names: Optional[str] = Field(None, max_length=500)


class AiCallSummaryOut(BaseModel):
    summary: str
    action_items: List[str]
    sentiment: Literal["positive", "neutral", "negative"]
    key_topics: List[str]


class AiLeadScoreIn(BaseModel):
    lead_name: str
    business_name: Optional[str] = None
    industry: Optional[str] = None
    website: Optional[str] = None
    notes: Optional[str] = Field(None, max_length=2000)


class AiLeadScoreOut(BaseModel):
    score: int = Field(ge=0, le=100)
    tier: Literal["HOT", "WARM", "COLD"]
    reasoning: str
    recommended_channel: Literal["email", "whatsapp", "phone", "postal"]
    recommended_message: Optional[str] = None


class AiProposalIn(BaseModel):
    client_name: str
    project_name: str
    services: str = Field(min_length=1)
    timeline_weeks: Optional[int] = Field(None, ge=1, le=52)
    budget_usd: Optional[float] = Field(None, ge=0)


class AiProposalOut(BaseModel):
    proposal_text: str
    estimated_timeline: str
    estimated_budget: Optional[str] = None
    key_deliverables: List[str]


class AiMeetingAssistantIn(BaseModel):
    transcript: str = Field(min_length=10)
    meeting_type: Optional[str] = Field("general", max_length=60)


class AiMeetingAssistantOut(BaseModel):
    summary: str
    action_items: List[str]
    decisions: List[str]
    follow_ups: List[str]


class AiContentGeneratorIn(BaseModel):
    topic: str = Field(min_length=1, max_length=200)
    content_type: Literal["blog", "social", "email", "landing_page"]
    tone: Optional[str] = Field("professional", max_length=40)
    target_audience: Optional[str] = Field(None, max_length=200)
    key_points: Optional[str] = Field(None, max_length=2000)


class AiContentGeneratorOut(BaseModel):
    title: str
    content: str
    seo_keywords: List[str]
    meta_description: Optional[str] = None


# ---------------------------------------------------------------------------
# Enquiries
# ---------------------------------------------------------------------------
class EnquiryIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    phone: Optional[str] = Field(None, max_length=60)
    company: Optional[str] = Field(None, max_length=255)
    service: Optional[str] = Field(None, max_length=160)
    message: str = Field(min_length=1)


class EnquiryOut(BaseModel):
    id: int
    name: str
    email: str
    phone: Optional[str] = None
    company: Optional[str] = None
    service: Optional[str] = None
    message: str
    status: str
    assignee_id: Optional[int] = None
    first_response_at: Optional[datetime] = None
    first_response_by_id: Optional[int] = None
    created_at: datetime

    class Config:
        from_attributes = True


class EnquiryStatusUpdate(BaseModel):
    status: Literal["new", "contacted", "resolved"]
    assignee_id: Optional[int] = None


class ApplicationStatusUpdate(BaseModel):
    status: Literal["new", "interviewing", "hired", "rejected"]
    reviewer_id: Optional[int] = None


class SiteConversionEventIn(BaseModel):
    """Strict, PII-free event contract for optional website funnel analytics."""
    model_config = ConfigDict(extra="forbid")

    event_name: Literal[
        "service_cta_click",
        "contact_page_view",
        "booking_page_view",
        "contact_success",
        "booking_success",
    ]
    session_id: UUID
    path: Literal["/services", "/contact", "/book"]

    @model_validator(mode="after")
    def _path_matches_event(self):
        expected_path = {
            "service_cta_click": "/services",
            "contact_page_view": "/contact",
            "booking_page_view": "/book",
            "contact_success": "/contact",
            "booking_success": "/book",
        }[self.event_name]
        if self.path != expected_path:
            raise ValueError("Analytics event path does not match the event type.")
        return self


# ---------------------------------------------------------------------------
# Messaging (email / WhatsApp)
# ---------------------------------------------------------------------------
class EmailSendIn(BaseModel):
    subject: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1)


class WhatsAppSendIn(BaseModel):
    message: str = Field(min_length=1, max_length=4096)


class WhatsAppWindowOut(BaseModel):
    within_window: bool
    last_inbound_at: Optional[datetime] = None
    cold_template_configured: bool
    whatsapp_opt_in: bool = False


class MessageLogOut(BaseModel):
    id: int
    channel: str
    lead_id: Optional[int] = None
    client_id: Optional[int] = None
    to_address: str
    subject: Optional[str] = None
    body: str
    trigger: str
    status: str
    direction: str = "outbound"
    media_id: Optional[int] = None
    media_type: Optional[str] = None
    reaction_emoji: Optional[str] = None
    provider_id: Optional[str] = None
    error_code: Optional[int] = None
    error: Optional[str] = None
    created_at: datetime

    @field_validator("direction", mode="before")
    @classmethod
    def _default_direction(cls, v):
        # Defense-in-depth: a row from before this field existed can still
        # read back NULL from the DB in edge cases outside the normal
        # startup backfill — never let that 500 the endpoint.
        return v or "outbound"

    class Config:
        from_attributes = True


# ---------------------------------------------------------------------------
# PEGTech-owned lead research (staff-only; external web search is opt-in)
# ---------------------------------------------------------------------------
class ProspectingWebSearchIn(BaseModel):
    research_mode: Literal["prospects", "company", "competitors"] = "prospects"
    business_type: Optional[str] = Field(None, max_length=120)
    segment_id: Optional[int] = Field(None, ge=1)
    company_name: Optional[str] = Field(None, max_length=200)
    market: str = Field(min_length=2, max_length=120)
    country_code: str = Field(default="NG", min_length=2, max_length=2)
    focus: Optional[str] = Field(None, max_length=200)
    max_results: int = Field(default=8, ge=3, le=12)

    @field_validator("market", "focus", "company_name", "business_type")
    @classmethod
    def validate_business_search_terms(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = " ".join(value.split())
        if not value:
            return None
        if re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", value, re.I):
            raise ValueError("Search only by business type and location; do not enter personal contact details.")
        if re.search(r"\b(email addresses?|phone numbers?|mobile numbers?|contact details|decision makers?|personal profiles?|people search)\b", value, re.I):
            raise ValueError("Search for businesses, not personal contact details or profiles.")
        return value

    @model_validator(mode="after")
    def validate_search_mode(self):
        if self.research_mode == "prospects" and not (self.business_type or self.segment_id):
            raise ValueError("Enter a business type to search; selecting an ICP is optional.")
        if self.research_mode in {"company", "competitors"} and not self.company_name:
            raise ValueError("Enter a company name for company or competitor research.")
        return self

    @field_validator("country_code")
    @classmethod
    def normalize_search_country(cls, value: str) -> str:
        value = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{2}", value):
            raise ValueError("Country must be a two-letter ISO country code.")
        return value


class ProspectingBusinessDiscoveryIn(BaseModel):
    """One staff-triggered business-category search; campaign/ICP is optional."""
    business_type: str = Field(min_length=2, max_length=120)
    market: str = Field(min_length=2, max_length=120)
    country_code: str = Field(default="NG", min_length=2, max_length=2)
    service_need: Optional[str] = Field(None, max_length=200)
    segment_id: Optional[int] = Field(None, ge=1)
    max_results: int = Field(default=8, ge=3, le=12)
    source_mode: Literal["flexible", "approved_only"] = "flexible"

    @field_validator("business_type", "market", "service_need")
    @classmethod
    def validate_discovery_search_terms(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = " ".join(value.split())
        if not value:
            return None
        if re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", value, re.I):
            raise ValueError("Search using business category and location only; do not enter contact details.")
        if re.search(r"\b(email addresses?|phone numbers?|mobile numbers?|contact details|decision makers?|personal profiles?|people search)\b", value, re.I):
            raise ValueError("Search for businesses, not personal contact details or profiles.")
        return value

    @field_validator("business_type")
    @classmethod
    def require_specific_business_type(cls, value: str) -> str:
        if value.casefold() in {"business", "businesses", "company", "companies", "service", "services", "local business", "all businesses"}:
            raise ValueError("Enter a business category, for example barbers, cleaning, roofing, HVAC or interior decor.")
        return value

    @field_validator("country_code")
    @classmethod
    def normalize_discovery_country(cls, value: str) -> str:
        value = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{2}", value):
            raise ValueError("Country must be a two-letter ISO country code.")
        return value


class ProspectingDraftGenerateIn(BaseModel):
    """Request to save one reviewed, draft-only email; never a send command."""
    entity_type: Literal["company", "person"]
    entity_id: int = Field(ge=1)
    channel: Literal["email"] = "email"


class ProspectingActivityCreate(BaseModel):
    entity_type: Literal["company", "person"]
    entity_id: int = Field(ge=1)
    activity_type: Literal["task", "draft", "contact_attempt", "note"]
    channel: Optional[Literal["email", "phone", "whatsapp", "linkedin", "other"]] = None
    subject: str = Field(min_length=1, max_length=255)
    body_text: Optional[str] = Field(None, max_length=4000)
    outcome: Optional[Literal["attempted", "connected", "no_answer", "replied", "meeting_requested", "declined", "opted_out"]] = None
    due_at: Optional[datetime] = None

    @field_validator("subject")
    @classmethod
    def trim_activity_subject(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A follow-up item must have a title.")
        return value

    @field_validator("body_text")
    @classmethod
    def trim_activity_body(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def validate_activity_fields(self):
        if self.activity_type == "draft" and (not self.body_text or not self.channel):
            raise ValueError("A message draft needs a channel and draft text.")
        if self.activity_type == "contact_attempt" and (not self.channel or not self.outcome):
            raise ValueError("A logged contact attempt needs a channel and outcome.")
        if self.activity_type == "note" and not self.body_text:
            raise ValueError("An internal note cannot be blank.")
        if self.activity_type != "contact_attempt" and self.outcome:
            raise ValueError("Only contact attempts may have an outcome.")
        if self.activity_type != "task" and self.due_at:
            raise ValueError("Only follow-up tasks may have a due date; drafts are never scheduled.")
        return self


class ProspectingActivityUpdate(BaseModel):
    subject: Optional[str] = Field(None, min_length=1, max_length=255)
    body_text: Optional[str] = Field(None, max_length=4000)
    channel: Optional[Literal["email", "phone", "whatsapp", "linkedin", "other"]] = None
    outcome: Optional[Literal["attempted", "connected", "no_answer", "replied", "meeting_requested", "declined", "opted_out"]] = None
    due_at: Optional[datetime] = None
    status: Optional[Literal["open", "done", "cancelled", "draft", "archived"]] = None

    @field_validator("subject")
    @classmethod
    def trim_activity_update_subject(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("A follow-up item must have a title.")
        return value

    @field_validator("body_text")
    @classmethod
    def trim_activity_update_body(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() or None if value is not None else None


class ProspectingSourceCreate(BaseModel):
    label: str = Field(min_length=2, max_length=160)
    source_type: Literal["public_business_directory", "official_business_website"] = "public_business_directory"
    origin_url: str = Field(min_length=8, max_length=500)
    terms_url: Optional[str] = Field(None, max_length=1000)
    privacy_policy_url: Optional[str] = Field(None, max_length=1000)

    @field_validator("label")
    @classmethod
    def trim_label(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Source label must contain at least two non-space characters.")
        return value

    @field_validator("origin_url")
    @classmethod
    def normalize_origin(cls, value: str) -> str:
        from ipaddress import ip_address
        from urllib.parse import urlsplit

        value = value.strip()
        try:
            parts = urlsplit(value)
            host = (parts.hostname or "").strip().rstrip(".").encode("idna").decode("ascii").lower()
            port = parts.port
        except (UnicodeError, ValueError):
            raise ValueError("Enter a valid HTTPS website origin.")
        if parts.scheme.lower() != "https" or not host or parts.username or parts.password:
            raise ValueError("Source origins must use HTTPS and cannot contain credentials.")
        if port not in (None, 443) or parts.path not in ("", "/") or parts.query or parts.fragment:
            raise ValueError("Enter only the source website origin, without a path, query, or non-standard port.")
        try:
            ip_address(host)
        except ValueError:
            pass
        else:
            raise ValueError("IP-address sources are not accepted; use a reviewed public website hostname.")
        if host in {"localhost", "localhost.localdomain"} or host.endswith((".local", ".internal", ".test", ".invalid")):
            raise ValueError("Private and reserved hostnames are not accepted.")
        return f"https://{host}"

    @field_validator("terms_url", "privacy_policy_url")
    @classmethod
    def validate_policy_url(cls, value: Optional[str]) -> Optional[str]:
        from urllib.parse import urlsplit

        if value is None or not value.strip():
            return None
        value = value.strip()
        try:
            parts = urlsplit(value)
            host = (parts.hostname or "").encode("idna").decode("ascii")
            port = parts.port
        except (UnicodeError, ValueError):
            raise ValueError("Policy references must be valid HTTPS URLs.")
        if parts.scheme.lower() != "https" or not host or parts.username or parts.password or port not in (None, 443):
            raise ValueError("Policy references must be HTTPS URLs without credentials or non-standard ports.")
        return value


class ProspectingSourceApprovalIn(BaseModel):
    public_source_use_permitted: bool = False
    terms_reviewed: bool = False
    privacy_policy_reviewed: bool = False
    permission_basis_evidence: str = Field(min_length=10, max_length=4000)
    terms_review_evidence: str = Field(min_length=10, max_length=4000)
    policy_review_evidence: str = Field(min_length=10, max_length=4000)
    approval_note: str = Field(min_length=5, max_length=1000)

    @field_validator("permission_basis_evidence", "terms_review_evidence", "policy_review_evidence", "approval_note")
    @classmethod
    def trim_source_evidence(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Review evidence and notes cannot be blank.")
        return value

    @model_validator(mode="after")
    def require_explicit_reviews(self):
        if not self.public_source_use_permitted or not self.terms_reviewed or not self.privacy_policy_reviewed:
            raise ValueError("Source approval requires explicit permission, terms, and privacy/policy review confirmations.")
        return self


class ProspectingSourcePolicyApprovalIn(BaseModel):
    public_source_use_permitted: bool = False
    terms_reviewed: bool = False
    privacy_policy_reviewed: bool = False
    terms_url: Optional[str] = Field(None, max_length=1000)
    privacy_policy_url: Optional[str] = Field(None, max_length=1000)
    permission_basis_evidence: str = Field(min_length=10, max_length=4000)
    terms_review_evidence: str = Field(min_length=10, max_length=4000)
    policy_review_evidence: str = Field(min_length=10, max_length=4000)
    approval_note: str = Field(min_length=5, max_length=1000)

    @field_validator("permission_basis_evidence", "terms_review_evidence", "policy_review_evidence", "approval_note")
    @classmethod
    def trim_policy_evidence(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Policy review evidence and notes cannot be blank.")
        return value

    @field_validator("terms_url", "privacy_policy_url")
    @classmethod
    def validate_source_policy_urls(cls, value: Optional[str]) -> Optional[str]:
        return _validate_public_evidence_url(value)

    @model_validator(mode="after")
    def require_explicit_policy_reviews(self):
        if not self.public_source_use_permitted or not self.terms_reviewed or not self.privacy_policy_reviewed:
            raise ValueError("Source-class approval requires explicit permission, terms, and privacy/policy review confirmations.")
        return self


class ProspectingSourceDecisionIn(BaseModel):
    note: str = Field(min_length=5, max_length=1000)

    @field_validator("note")
    @classmethod
    def trim_decision_note(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("A decision note must contain at least five non-space characters.")
        return value


class ProspectingDiscoveryRunIn(BaseModel):
    page_urls: List[str] = Field(min_length=1, max_length=5)
    segment_id: Optional[int] = Field(None, ge=1)

    @field_validator("page_urls")
    @classmethod
    def trim_page_urls(cls, values: List[str]) -> List[str]:
        urls = [value.strip() for value in values if isinstance(value, str) and value.strip()]
        if not urls or len(urls) > 5:
            raise ValueError("Provide between one and five explicit page URLs.")
        if len(set(urls)) != len(urls):
            raise ValueError("Duplicate page URLs are not allowed in one run.")
        if any(len(value) > 1000 for value in urls):
            raise ValueError("Each page URL must be no longer than 1000 characters.")
        return urls


_SENSITIVE_EVIDENCE_QUERY_KEYS = {
    "token", "accesstoken", "refreshtoken", "idtoken", "apikey", "clientsecret",
    "password", "passwd", "secret", "session", "sessionid", "signature", "sig",
    "auth", "authorization", "code", "codeverifier", "state", "nonce", "jwt",
    "bearer", "credential", "cookie", "csrf", "key", "email", "phone", "mobile",
    "contact", "q", "query", "search",
}


def _sensitive_evidence_query_key(value: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]", "", value.casefold())
    return normalized in _SENSITIVE_EVIDENCE_QUERY_KEYS


def _validate_public_evidence_url(value: Optional[str]) -> Optional[str]:
    """Validate a public citation without fetching it; explicit source blocks are checked in the route."""
    if value is None:
        return None
    from urllib.parse import parse_qsl, unquote, urlsplit

    value = value.strip()
    try:
        parts = urlsplit(value)
        host = (parts.hostname or "").encode("idna").decode("ascii")
        port = parts.port
    except (UnicodeError, ValueError):
        raise ValueError("Source evidence links must be valid HTTPS URLs.")
    if parts.scheme.lower() != "https" or not host or parts.username or parts.password or parts.fragment or port not in (None, 443):
        raise ValueError("Source evidence links must be HTTPS URLs without credentials, fragments, or non-standard ports.")
    decoded_resource = unquote(f"{parts.path}?{parts.query}")
    if (
        re.search(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", decoded_resource, re.I)
        or re.search(r"(?<![\w])\+?(?!\d{4}-\d{2}-\d{2}\b)\d[\d\s()./-]{7,}\d(?![\w])", decoded_resource)
    ):
        raise ValueError("Source evidence links cannot expose an email address or phone number in the URL.")
    if any(_sensitive_evidence_query_key(key) for key, _ in parse_qsl(parts.query, keep_blank_values=True)):
        raise ValueError("Source evidence links cannot include authentication, personal-data, or search query parameters.")
    return value


def _trim_text_list(values: Optional[List[str]], *, label: str, maximum: int = 30) -> Optional[List[str]]:
    if values is None:
        return None
    if len(values) > maximum:
        raise ValueError(f"{label} can contain at most {maximum} entries.")
    cleaned = [str(value).strip() for value in values if str(value).strip()]
    if len(cleaned) != len(values):
        raise ValueError(f"{label} entries cannot be blank.")
    if any(len(value) > 500 for value in cleaned):
        raise ValueError(f"{label} entries must be no longer than 500 characters.")
    return cleaned


class ProspectingSegmentUpdate(BaseModel):
    description: Optional[str] = Field(None, max_length=4000)
    offer: Optional[str] = Field(None, max_length=4000)
    pain_point: Optional[str] = Field(None, max_length=4000)
    criteria: Optional[List[str]] = Field(None, max_length=30)
    reference_examples: Optional[List[str]] = Field(None, max_length=30)
    target_markets: Optional[dict] = None
    priority_rank: Optional[int] = Field(None, ge=1, le=99)
    status: Optional[Literal["active", "paused", "archived"]] = None

    @field_validator("description", "offer", "pain_point")
    @classmethod
    def trim_segment_text(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() if value is not None and value.strip() else (None if value is not None else None)

    @field_validator("criteria")
    @classmethod
    def trim_segment_criteria(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        return _trim_text_list(value, label="Criteria")

    @field_validator("reference_examples")
    @classmethod
    def trim_segment_examples(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        return _trim_text_list(value, label="Illustrative examples")

    @field_validator("target_markets")
    @classmethod
    def validate_target_markets(cls, value: Optional[dict]) -> Optional[dict]:
        if value is not None and len(str(value)) > 10000:
            raise ValueError("Target-market configuration is too large.")
        return value


class ProspectCompanyCreate(BaseModel):
    company_name: str = Field(min_length=2, max_length=255)
    segment_id: Optional[int] = None
    website_url: Optional[str] = Field(None, max_length=1000)
    company_domain: Optional[str] = Field(None, max_length=255)
    industry: Optional[str] = Field(None, max_length=160)
    description: Optional[str] = Field(None, max_length=4000)
    city: Optional[str] = Field(None, max_length=120)
    region: Optional[str] = Field(None, max_length=120)
    country_code: Optional[str] = Field(None, min_length=2, max_length=2)
    business_email: Optional[EmailStr] = None
    business_email_source_url: Optional[str] = Field(None, max_length=1000)
    business_email_publication_confirmed: bool = False
    business_phone: Optional[str] = Field(None, max_length=40)
    business_phone_source_url: Optional[str] = Field(None, max_length=1000)
    business_phone_publication_confirmed: bool = False
    source_urls: List[str] = Field(min_length=1, max_length=25)
    source_evidence: str = Field(min_length=10, max_length=4000)
    fit_score: Optional[int] = Field(None, ge=0, le=100)
    fit_notes: Optional[str] = Field(None, max_length=4000)

    @field_validator("company_name")
    @classmethod
    def trim_company_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Company name must contain at least two non-space characters.")
        return value

    @field_validator("source_evidence")
    @classmethod
    def trim_company_source_evidence(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Source evidence must contain at least ten non-space characters.")
        return value

    @field_validator("company_domain", "industry", "description", "city", "region", "fit_notes")
    @classmethod
    def trim_company_fields(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return value.strip() or None

    @field_validator("website_url")
    @classmethod
    def validate_company_website(cls, value: Optional[str]) -> Optional[str]:
        return _validate_public_evidence_url(value)

    @field_validator("source_urls")
    @classmethod
    def validate_company_sources(cls, values: List[str]) -> List[str]:
        urls = [_validate_public_evidence_url(value) for value in values]
        if len(set(urls)) != len(urls):
            raise ValueError("Duplicate source-evidence links are not allowed.")
        return urls

    @field_validator("business_email_source_url", "business_phone_source_url")
    @classmethod
    def validate_company_contact_source_urls(cls, value: Optional[str]) -> Optional[str]:
        return _validate_public_evidence_url(value)

    @field_validator("business_phone")
    @classmethod
    def validate_business_phone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        digits = re.sub(r"\D", "", value)
        if not re.fullmatch(r"\+?[0-9()./ -]{7,40}", value) or not 7 <= len(digits) <= 15:
            raise ValueError("Business phone must be an explicitly published number; do not guess or normalize country codes.")
        return value

    @model_validator(mode="after")
    def require_published_company_contact_sources(self):
        if self.business_email and (not self.business_email_source_url or self.business_email_source_url not in self.source_urls or not self.business_email_publication_confirmed):
            raise ValueError("A business email requires its exact source link in source_urls and explicit publication confirmation.")
        if not self.business_email and (self.business_email_source_url or self.business_email_publication_confirmed):
            raise ValueError("Business email source details are allowed only when an explicitly published email is recorded.")
        if self.business_phone and (not self.business_phone_source_url or self.business_phone_source_url not in self.source_urls or not self.business_phone_publication_confirmed):
            raise ValueError("A business phone requires its exact source link in source_urls and explicit publication confirmation.")
        if not self.business_phone and (self.business_phone_source_url or self.business_phone_publication_confirmed):
            raise ValueError("Business phone source details are allowed only when an explicitly published phone is recorded.")
        return self

    @field_validator("country_code")
    @classmethod
    def normalize_country_code(cls, value: Optional[str]) -> Optional[str]:
        return value.strip().upper() if value else value


class ProspectCompanyReviewIn(BaseModel):
    company_name: Optional[str] = Field(None, max_length=255)
    segment_id: Optional[int] = None
    website_url: Optional[str] = Field(None, max_length=1000)
    company_domain: Optional[str] = Field(None, max_length=255)
    industry: Optional[str] = Field(None, max_length=160)
    description: Optional[str] = Field(None, max_length=4000)
    city: Optional[str] = Field(None, max_length=120)
    region: Optional[str] = Field(None, max_length=120)
    country_code: Optional[str] = Field(None, min_length=2, max_length=2)
    business_email: Optional[EmailStr] = None
    business_email_source_url: Optional[str] = Field(None, max_length=1000)
    business_email_publication_confirmed: Optional[bool] = None
    business_phone: Optional[str] = Field(None, max_length=40)
    business_phone_source_url: Optional[str] = Field(None, max_length=1000)
    business_phone_publication_confirmed: Optional[bool] = None
    source_urls: Optional[List[str]] = Field(None, min_length=1, max_length=25)
    source_evidence: Optional[str] = Field(None, max_length=4000)
    review_status: Optional[Literal["pending", "approved", "rejected"]] = None
    review_note: Optional[str] = Field(None, max_length=4000)
    fit_status: Optional[Literal["pending", "fit", "not_fit"]] = None
    fit_score: Optional[int] = Field(None, ge=0, le=100)
    fit_notes: Optional[str] = Field(None, max_length=4000)
    recommended_offer: Optional[Literal["web_development", "mobile_apps", "digital_marketing", "ai_solutions", "ai_video_production"]] = None
    opted_out: Optional[bool] = None

    @field_validator("company_name", "company_domain", "industry", "description", "city", "region", "source_evidence", "review_note", "fit_notes")
    @classmethod
    def trim_company_review_fields(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return value.strip() or None

    @field_validator("website_url")
    @classmethod
    def validate_review_company_website(cls, value: Optional[str]) -> Optional[str]:
        return _validate_public_evidence_url(value)

    @field_validator("business_email_source_url", "business_phone_source_url")
    @classmethod
    def validate_review_company_contact_sources(cls, value: Optional[str]) -> Optional[str]:
        return _validate_public_evidence_url(value)

    @field_validator("business_phone")
    @classmethod
    def validate_review_company_phone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        digits = re.sub(r"\D", "", value)
        if not re.fullmatch(r"\+?[0-9()./ -]{7,40}", value) or not 7 <= len(digits) <= 15:
            raise ValueError("Business phone must be an explicitly published number; do not guess or normalize country codes.")
        return value

    @field_validator("source_urls")
    @classmethod
    def validate_review_company_sources(cls, values: Optional[List[str]]) -> Optional[List[str]]:
        if values is None:
            return None
        urls = [_validate_public_evidence_url(value) for value in values]
        if len(set(urls)) != len(urls):
            raise ValueError("Duplicate source-evidence links are not allowed.")
        return urls

    @field_validator("country_code")
    @classmethod
    def normalize_review_country_code(cls, value: Optional[str]) -> Optional[str]:
        return value.strip().upper() if value else value


class ProspectPersonCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    company_id: Optional[int] = None
    job_title: Optional[str] = Field(None, max_length=255)
    email: Optional[EmailStr] = None
    email_source_url: Optional[str] = Field(None, max_length=1000)
    email_publication_confirmed: bool = False
    phone: Optional[str] = Field(None, max_length=40)
    phone_source_url: Optional[str] = Field(None, max_length=1000)
    phone_publication_confirmed: bool = False
    company_name: Optional[str] = Field(None, max_length=255)
    company_domain: Optional[str] = Field(None, max_length=255)
    profile_url: Optional[str] = Field(None, max_length=1000)
    source_urls: List[str] = Field(min_length=1, max_length=25)
    source_evidence: str = Field(min_length=10, max_length=4000)

    @field_validator("full_name")
    @classmethod
    def trim_person_full_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Person name must contain at least two non-space characters.")
        return value

    @field_validator("source_evidence")
    @classmethod
    def trim_person_source_evidence(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Source evidence must contain at least ten non-space characters.")
        return value

    @field_validator("job_title", "company_name", "company_domain")
    @classmethod
    def trim_person_fields(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return value.strip() or None

    @field_validator("source_urls")
    @classmethod
    def validate_person_sources(cls, values: List[str]) -> List[str]:
        urls = [_validate_public_evidence_url(value) for value in values]
        if len(set(urls)) != len(urls):
            raise ValueError("Duplicate source-evidence links are not allowed.")
        return urls

    @field_validator("email_source_url", "phone_source_url")
    @classmethod
    def validate_person_contact_source_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_public_evidence_url(value)

    @field_validator("phone")
    @classmethod
    def validate_person_business_phone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        digits = re.sub(r"\D", "", value)
        if not re.fullmatch(r"\+?[0-9()./ -]{7,40}", value) or not 7 <= len(digits) <= 15:
            raise ValueError("Phone must be an explicitly published work number; do not guess or normalize country codes.")
        return value

    @field_validator("profile_url")
    @classmethod
    def validate_person_profile_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return _validate_public_evidence_url(value)

    @model_validator(mode="after")
    def require_published_work_contact(self):
        if not self.email and not self.phone:
            raise ValueError("A named contact needs at least one explicitly published business/work email or phone.")
        if self.email and (not self.email_source_url or self.email_source_url not in self.source_urls or not self.email_publication_confirmed):
            raise ValueError("A person email requires its exact cited source page and explicit publication confirmation.")
        if not self.email and (self.email_source_url or self.email_publication_confirmed):
            raise ValueError("Email source details are allowed only when an explicitly published email is recorded.")
        if self.phone and (not self.phone_source_url or self.phone_source_url not in self.source_urls or not self.phone_publication_confirmed):
            raise ValueError("A work phone requires its exact cited source page and explicit publication confirmation.")
        if not self.phone and (self.phone_source_url or self.phone_publication_confirmed):
            raise ValueError("Phone source details are allowed only when an explicitly published work phone is recorded.")
        return self


class ProspectReviewIn(BaseModel):
    full_name: Optional[str] = Field(None, max_length=200)
    job_title: Optional[str] = Field(None, max_length=255)
    email: Optional[EmailStr] = None
    email_source_url: Optional[str] = Field(None, max_length=1000)
    email_publication_confirmed: Optional[bool] = None
    phone: Optional[str] = Field(None, max_length=40)
    phone_source_url: Optional[str] = Field(None, max_length=1000)
    phone_publication_confirmed: Optional[bool] = None
    company_id: Optional[int] = None
    source_urls: Optional[List[str]] = Field(None, min_length=1, max_length=25)
    source_evidence: Optional[str] = Field(None, max_length=4000)
    company_name: Optional[str] = Field(None, max_length=255)
    company_domain: Optional[str] = Field(None, max_length=255)
    profile_url: Optional[str] = Field(None, max_length=1000)
    review_status: Optional[Literal["pending", "approved", "rejected"]] = None
    review_note: Optional[str] = Field(None, max_length=4000)
    fit_status: Optional[Literal["pending", "fit", "not_fit"]] = None
    fit_score: Optional[int] = Field(None, ge=0, le=100)
    fit_notes: Optional[str] = Field(None, max_length=4000)
    opted_out: Optional[bool] = None

    @field_validator("email_source_url", "phone_source_url")
    @classmethod
    def validate_person_contact_source_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_public_evidence_url(value)

    @field_validator("phone")
    @classmethod
    def validate_person_review_phone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        digits = re.sub(r"\D", "", value)
        if not re.fullmatch(r"\+?[0-9()./ -]{7,40}", value) or not 7 <= len(digits) <= 15:
            raise ValueError("Phone must be an explicitly published work number; do not guess or normalize country codes.")
        return value

    @field_validator("source_urls")
    @classmethod
    def validate_person_review_sources(cls, values: Optional[List[str]]) -> Optional[List[str]]:
        if values is None:
            return None
        urls = [_validate_public_evidence_url(value) for value in values]
        if len(set(urls)) != len(urls):
            raise ValueError("Duplicate source-evidence links are not allowed.")
        return urls

    @field_validator("source_evidence")
    @classmethod
    def trim_person_review_evidence(cls, value: Optional[str]) -> Optional[str]:
        return value.strip() if value is not None else None

    @field_validator("full_name", "job_title", "company_name", "company_domain", "profile_url", "review_note", "fit_notes")
    @classmethod
    def trim_optional_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("profile_url")
    @classmethod
    def validate_profile_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_public_evidence_url(value)


class ProspectingCSVImportRow(BaseModel):
    """One explicit company or person record from the staff CSV importer."""
    model_config = ConfigDict(extra="forbid")

    record_type: Literal["company", "person"]
    company_name: Optional[str] = Field(None, min_length=2, max_length=255)
    company_domain: Optional[str] = Field(None, max_length=255)
    website_url: Optional[str] = Field(None, max_length=1000)
    industry: Optional[str] = Field(None, max_length=160)
    description: Optional[str] = Field(None, max_length=4000)
    city: Optional[str] = Field(None, max_length=120)
    region: Optional[str] = Field(None, max_length=120)
    country_code: Optional[str] = Field(None, min_length=2, max_length=2)
    person_name: Optional[str] = Field(None, min_length=2, max_length=200)
    job_title: Optional[str] = Field(None, max_length=255)
    email: Optional[EmailStr] = None
    email_publication_confirmed: bool = False
    email_source_url: Optional[str] = Field(None, max_length=1000)
    profile_url: Optional[str] = Field(None, max_length=1000)
    source_url: str = Field(min_length=8, max_length=1000)
    source_evidence: str = Field(min_length=10, max_length=4000)
    segment_slug: Optional[str] = Field(None, max_length=100)

    @field_validator("*", mode="before")
    @classmethod
    def normalize_csv_cells(cls, value):
        if isinstance(value, str):
            value = value.strip()
            return value or None
        return value

    @field_validator("record_type", mode="before")
    @classmethod
    def normalize_import_record_type(cls, value):
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("company_name", "industry", "description", "city", "region", "person_name", "job_title", "segment_slug", mode="before")
    @classmethod
    def trim_import_text(cls, value):
        if value is None:
            return None
        value = str(value).strip()
        return value or None

    @field_validator("company_domain", mode="before")
    @classmethod
    def normalize_import_domain(cls, value):
        if value is None:
            return None
        value = str(value).strip().lower().removeprefix("www.").rstrip(".")
        if not value:
            return None
        if any(char in value for char in "/:@?#") or any(char.isspace() for char in value):
            raise ValueError("Enter a hostname only, without a scheme or path.")
        try:
            value = value.encode("idna").decode("ascii")
        except UnicodeError:
            raise ValueError("Enter a valid company hostname.")
        if len(value) > 255 or not re.fullmatch(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", value):
            raise ValueError("Enter a valid public company hostname.")
        return value

    @field_validator("website_url", "email_source_url", "profile_url")
    @classmethod
    def validate_import_evidence_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_public_evidence_url(value)

    @field_validator("source_url")
    @classmethod
    def validate_import_source_url(cls, value: str) -> str:
        return _validate_public_evidence_url(value) or ""

    @field_validator("source_evidence")
    @classmethod
    def trim_import_source_evidence(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Source evidence must contain at least ten non-space characters.")
        return value

    @field_validator("email_publication_confirmed", mode="before")
    @classmethod
    def parse_import_email_attestation(cls, value):
        if value is None or value == "":
            return False
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            normalized = value.strip().casefold()
            if normalized in {"true", "1", "yes", "y"}:
                return True
            if normalized in {"false", "0", "no", "n"}:
                return False
        raise ValueError("Use true/false (or yes/no) for email_publication_confirmed.")

    @field_validator("country_code", mode="before")
    @classmethod
    def normalize_import_country_code(cls, value):
        if value is None:
            return None
        return str(value).strip().upper() or None

    @model_validator(mode="after")
    def validate_import_record_shape(self):
        if self.record_type == "company":
            if not self.company_name:
                raise ValueError("company_name is required for company rows.")
            if any((self.person_name, self.job_title, self.email, self.email_publication_confirmed, self.email_source_url, self.profile_url)):
                raise ValueError("Person fields must be blank on company rows.")
        else:
            if not self.person_name:
                raise ValueError("person_name is required for person rows.")
            if not (self.company_name or self.company_domain):
                raise ValueError("Person rows must identify a company that already exists or is also imported as a company row.")
            if any((self.website_url, self.industry, self.description, self.city, self.region, self.country_code, self.segment_slug)):
                raise ValueError("Company detail and segment fields belong on company rows, not person rows.")
            if self.email and (not self.email_source_url or self.email_source_url != self.source_url or not self.email_publication_confirmed):
                raise ValueError("Email requires the exact row source URL and email_publication_confirmed=true; do not infer or enrich addresses.")
            if not self.email and (self.email_source_url or self.email_publication_confirmed):
                raise ValueError("Email publication fields are allowed only when an email is recorded.")
        return self


class ProspectSuppressionIn(BaseModel):
    email: Optional[EmailStr] = None
    company_domain: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=40)
    reason: str = Field(min_length=2, max_length=120)
    evidence: str = Field(min_length=3, max_length=2000)

    @model_validator(mode="after")
    def exactly_one_identifier(self):
        supplied = sum(bool(value) for value in (self.email, self.company_domain, self.phone))
        if supplied != 1:
            raise ValueError("Provide exactly one email address, company domain, or phone number.")
        return self

    @field_validator("company_domain")
    @classmethod
    def normalize_suppression_domain(cls, value: Optional[str]) -> Optional[str]:
        if not value:
            return value
        value = value.strip().lower().removeprefix("www.").rstrip(".")
        if not value or any(char in value for char in "/:@?#") or any(char.isspace() for char in value):
            raise ValueError("Enter a hostname only, without a scheme, path, or whitespace.")
        try:
            value = value.encode("idna").decode("ascii")
        except UnicodeError:
            raise ValueError("Enter a valid company hostname.")
        return value

    @field_validator("phone")
    @classmethod
    def validate_suppression_phone(cls, value: Optional[str]) -> Optional[str]:
        if not value:
            return None
        value = value.strip()
        digits = re.sub(r"\D", "", value)
        if not re.fullmatch(r"\+?[0-9()./ -]{7,40}", value) or not 7 <= len(digits) <= 15:
            raise ValueError("Enter a valid published phone number, including its country code when known.")
        return value

    @field_validator("reason")
    @classmethod
    def trim_suppression_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Suppression reason must contain at least two non-space characters.")
        return value

    @field_validator("evidence")
    @classmethod
    def trim_suppression_evidence(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Suppression evidence must contain at least three non-space characters.")
        return value
