"""
Meeting invite routes (Phase 6) — detect an agreed meeting time in a
lead's conversation and let staff send a REAL Google Calendar invite (or,
until Google OAuth is configured, a clearly-labelled stub) instead of
ever just claiming one was sent. See calendar_client.py and
meeting_detection.py for the actual logic; this module is thin glue.
"""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db import get_db
from app import models, schemas, calendar_client, meeting_detection
from app.deps import require_staff

router = APIRouter(prefix="/api/admin", tags=["meetings"])

# Mirrors outreach_drafting.MAX_HISTORY_MESSAGES's reasoning — enough
# recent context to judge agreement without hauling in an entire history.
_HISTORY_CHANNELS = ("email", "whatsapp")


def _lead_history(db: Session, lead_id: int) -> list[dict]:
    rows = (
        db.query(models.MessageLog)
        .filter(
            models.MessageLog.lead_id == lead_id,
            models.MessageLog.channel.in_(_HISTORY_CHANNELS),
        )
        .order_by(models.MessageLog.created_at.desc())
        .limit(meeting_detection.MAX_HISTORY_MESSAGES)
        .all()
    )
    return [{"direction": r.direction, "body": r.body} for r in reversed(rows)]


@router.get("/leads/{lead_id}/meeting/detect", response_model=schemas.MeetingDetectionOut)
def detect_meeting(lead_id: int, db: Session = Depends(get_db), _=Depends(require_staff())):
    """Runs an AI pass over this lead's recent conversation looking for a
    clear, mutual meeting-time agreement. Always returns a result (never
    404s on "nothing found") — the frontend treats agreed=False as simply
    nothing to prefill, and staff can still fill the scheduling panel in
    manually regardless of what this returns."""
    lead = db.get(models.Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found.")
    history = _lead_history(db, lead_id)
    result = meeting_detection.detect_agreed_meeting(history)
    return schemas.MeetingDetectionOut(
        agreed=result.agreed,
        natural_language_datetime=result.natural_language_datetime,
        iso_date_guess=result.iso_date_guess,
        iso_time_guess=result.iso_time_guess,
        confidence=result.confidence,
        reasoning=result.reasoning,
    )


@router.get("/leads/{lead_id}/meeting/invites", response_model=list[schemas.MeetingInviteOut])
def list_meeting_invites(lead_id: int, db: Session = Depends(get_db), _=Depends(require_staff())):
    """History of every invite attempt for this lead — real sends,
    failures, and stubs alike — so staff always have a ground-truth
    record to check instead of trusting what a chat message implies."""
    lead = db.get(models.Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found.")
    return (
        db.query(models.MeetingInvite)
        .filter_by(lead_id=lead_id)
        .order_by(models.MeetingInvite.created_at.desc())
        .all()
    )


@router.post("/leads/{lead_id}/meeting/invite", response_model=schemas.MeetingInviteOut)
def send_meeting_invite(
    lead_id: int, payload: schemas.MeetingInviteIn, request: Request,
    db: Session = Depends(get_db), staff=Depends(require_staff()),
):
    """Staff-confirmed send: creates (or, in stub mode, simulates) a real
    Google Calendar event with the lead invited as an attendee. Always logs a
    MeetingInvite row reflecting what actually happened — including stub
    and failure outcomes — never only the happy path."""
    lead = db.get(models.Lead, lead_id)
    if lead is None:
        raise HTTPException(status_code=404, detail="Lead not found.")

    attendee_email = payload.attendee_email or lead.email
    if not attendee_email:
        raise HTTPException(
            status_code=400,
            detail="No attendee email — this lead has none on file and none was provided.",
        )

    try:
        start_at = datetime.fromisoformat(f"{payload.date}T{payload.time}:00")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date or time format.")

    lead_label = lead.business_name or lead.name
    summary = payload.summary or f"PEGTech <> {lead_label}"
    description = payload.description or (
        f"Meeting between PEGTech and {lead_label}, scheduled via the PEGTech outreach platform."
    )

    result = calendar_client.create_meeting_invite(
        attendee_email=attendee_email,
        attendee_name=lead.name,
        summary=summary,
        description=description,
        start_at=start_at,
        duration_minutes=payload.duration_minutes,
        timezone=payload.timezone,
        add_meet_link=payload.add_meet_link,
    )

    invite = models.MeetingInvite(
        lead_id=lead.id,
        attendee_email=attendee_email,
        summary=summary,
        description=description,
        start_at=start_at,
        duration_minutes=payload.duration_minutes,
        timezone=payload.timezone,
        add_meet_link=payload.add_meet_link,
        status=result.status,
        stub=result.stub,
        google_event_id=result.google_event_id,
        google_event_link=result.google_event_link,
        meet_link=result.meet_link,
        error=result.error,
        created_by_id=staff.id,
    )
    db.add(invite)
    db.commit()
    db.refresh(invite)
    return invite
