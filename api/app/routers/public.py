"""
Public routes: services, booking, audit, enquiries, careers, and FAQs.
"""
import json
import logging
import uuid
from hashlib import sha256
from datetime import date as Date, datetime, time
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import config, models, schemas
from app.db import get_db
from app.notification_outbox import attempt_email_notification, queue_email
from app.rate_limit import check_rate_limit
from app.services import availability, compute_audit, flag_answer, slot_is_supported

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/public", tags=["public"])
BUSINESS_TZ = ZoneInfo(config.BUSINESS_TIME_ZONE)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _attempt_queued_notification(notification_id: int, kind: str) -> dict:
    """Try immediate delivery without making intake success depend on email."""
    try:
        return attempt_email_notification(notification_id)
    except Exception:
        logger.exception(
            "%s email notification %s remains queued after an unexpected delivery error",
            kind,
            notification_id,
        )
        return {"status": "queued"}


@router.get("/services")
def list_services():
    return [
        {"name": "Web Development", "description": "Custom websites and web applications", "icon": "globe"},
        {"name": "Mobile Apps", "description": "Mobile applications scoped to customer and business workflows", "icon": "smartphone"},
        {"name": "AI Solutions", "description": "AI agents, automation, and machine learning", "icon": "cpu"},
        {"name": "Digital Marketing", "description": "SEO, content, and campaign management", "icon": "megaphone"},
        {"name": "AI Video Production", "description": "AI-assisted promotional videos, product stories, and social-ready short-form content, scoped to the project brief and approved assets", "icon": "clapperboard"},
        {"name": "Brand & Design", "description": "Visual identity and UI/UX design", "icon": "palette"},
        {"name": "Tech Consulting", "description": "Technology strategy and architecture", "icon": "headset"},
    ]


@router.get("/faqs")
def list_faqs(db: Session = Depends(get_db)):
    return db.query(models.Faq).order_by(models.Faq.sort).all()


@router.post("/analytics/events", status_code=202)
def record_conversion_event(payload: schemas.SiteConversionEventIn, db: Session = Depends(get_db)):
    """Store only consented funnel events with a one-way session identifier."""
    from app.conversion_analytics import delete_expired_events

    delete_expired_events(db)
    session_hash = sha256(str(payload.session_id).encode("utf-8")).hexdigest()
    db.add(models.SiteConversionEvent(
        event_name=payload.event_name,
        session_hash=session_hash,
        path=payload.path,
    ))
    db.commit()
    return {"ok": True}


@router.post("/audit", response_model=schemas.AuditOut)
def run_audit(payload: schemas.AuditIn, db: Session = Depends(get_db)):
    result = compute_audit(payload.industry, payload.leads, payload.response, payload.pipeline, payload.deal)
    report = models.AuditReport(
        industry=payload.industry, leads_band=payload.leads,
        response_time=payload.response, pipeline=payload.pipeline,
        deal_band=payload.deal, annual_leak_usd=result["annual_leak_usd"],
        monthly_leak_usd=result["monthly_leak_usd"],
        ad_waste_usd=result["ad_waste_usd"], risk_pct=result["risk_pct"],
        email=payload.email,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return result


@router.post("/enquiries")
def create_enquiry(payload: schemas.EnquiryIn, db: Session = Depends(get_db)):
    enquiry = models.Enquiry(**payload.model_dump())
    db.add(enquiry)
    db.flush()
    notification_id = queue_email(
        db,
        "enquiry_owner",
        enquiry.id,
        config.INTAKE_NOTIFICATION_EMAIL,
    )
    db.commit()
    db.refresh(enquiry)

    _attempt_queued_notification(notification_id, "enquiry")
    return {"ok": True, "id": enquiry.id}


@router.post("/bookings")
def create_booking(payload: schemas.BookingCreate, db: Session = Depends(get_db)):
    now = datetime.now(BUSINESS_TZ)
    if not slot_is_supported(payload.day, payload.slot):
        raise HTTPException(status_code=400, detail="That date or time is not available.")
    if payload.day < now.date():
        raise HTTPException(status_code=400, detail="Choose today or a future date.")
    if payload.day == now.date():
        requested_time = datetime.combine(payload.day, time.fromisoformat(payload.slot), BUSINESS_TZ)
        if requested_time <= now:
            raise HTTPException(status_code=400, detail="That time has already passed. Choose another slot.")

    existing = db.query(models.Booking).filter_by(day=payload.day, slot=payload.slot).first()
    if existing:
        raise HTTPException(status_code=409, detail="Slot already booked.")

    ref = "PC" + uuid.uuid4().hex[:8].upper()
    booking_data = payload.model_dump()
    # Slots are offered in the configured business timezone, so persist that
    # authoritative zone rather than trusting a caller-supplied hint.
    booking_data["timezone_hint"] = config.BUSINESS_TIME_ZONE
    booking = models.Booking(**booking_data, ref=ref)
    db.add(booking)
    try:
        db.flush()
        customer_notification_id = queue_email(
            db,
            "booking_customer",
            booking.id,
            str(payload.email),
        )
        owner_notification_id = queue_email(
            db,
            "booking_owner",
            booking.id,
            config.INTAKE_NOTIFICATION_EMAIL,
        )
        db.commit()
    except IntegrityError:
        # The unique database constraint is the final guard against two
        # visitors claiming the same slot at the same time.
        db.rollback()
        raise HTTPException(status_code=409, detail="Slot was just taken. Please choose another time.")
    db.refresh(booking)

    customer_result = _attempt_queued_notification(customer_notification_id, "booking confirmation")
    _attempt_queued_notification(owner_notification_id, "booking notification")
    return {
        "id": booking.id,
        "ref": booking.ref,
        "timezone_hint": booking.timezone_hint,
        # Resend accepting the request is not proof that the recipient's inbox received it.
        "request_receipt_email_accepted": customer_result.get("status") == "sent",
    }


@router.get("/bookings/settings")
def booking_settings():
    """Expose the server-authoritative business timezone for booking UI."""
    now = datetime.now(BUSINESS_TZ)
    abbreviation = now.tzname() or config.BUSINESS_TIME_ZONE
    return {
        "timezone": config.BUSINESS_TIME_ZONE,
        "timezone_label": f"{config.BUSINESS_TIME_ZONE} ({abbreviation})",
        "today": now.date().isoformat(),
    }


@router.get("/bookings/availability")
def booking_availability(day: Date, db: Session = Depends(get_db)):
    target = day
    today = datetime.now(BUSINESS_TZ).date()
    if target < today:
        raise HTTPException(status_code=400, detail="Choose today or a future date.")

    open_slots = availability(target)
    target_key = target.isoformat()
    # A weekend is a valid date to ask about, but has no business slots.
    if target_key not in open_slots:
        return {target_key: []}

    rows = (
        db.query(models.Booking.day, models.Booking.slot)
        .filter(models.Booking.day == target)
        .all()
    )
    booked = {slot for _booked_day, slot in rows}
    slots = [slot for slot in open_slots[target_key] if slot not in booked]

    now = datetime.now(BUSINESS_TZ)
    if target == today:
        slots = [
            slot for slot in slots
            if datetime.combine(target, time.fromisoformat(slot), BUSINESS_TZ) > now
        ]
    return {target_key: slots}


@router.get("/careers/roles")
def list_career_roles(db: Session = Depends(get_db)):
    return db.query(models.CareerRole).filter_by(active=True).order_by(models.CareerRole.id).all()


@router.post("/careers/apply")
def apply_career(payload: schemas.ApplicationCreate, db: Session = Depends(get_db)):
    role = db.get(models.CareerRole, payload.role_id)
    if not role or not role.active:
        raise HTTPException(status_code=404, detail="Role not found or no longer open.")
    flags = flag_answer(payload.experience)
    app_ = models.Application(**payload.model_dump(), flags=json.dumps(flags))
    db.add(app_)
    db.flush()
    notification_id = queue_email(
        db,
        "career_application_owner",
        app_.id,
        config.INTAKE_NOTIFICATION_EMAIL,
    )
    db.commit()
    db.refresh(app_)

    _attempt_queued_notification(notification_id, "career application")
    return {"ok": True, "id": app_.id}


@router.post("/unsubscribe/{token}")
def unsubscribe_lead(token: str, request: Request, db: Session = Depends(get_db)):
    """Opt a lead out of future outreach using their unique unsubscribe token.

    POST-only so automated email link scanners prefetching GET links never
    accidentally unsubscribe a recipient. Ignores any request body so RFC 8058
    one-click mail-client form posts work directly.
    """
    allowed, retry_after = check_rate_limit(f"unsub:{_client_ip(request)}", 30, 300)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many requests — please wait a moment and try again.",
            headers={"Retry-After": str(retry_after)},
        )

    cleaned = (token or "").strip()
    if not cleaned:
        raise HTTPException(status_code=404, detail="Invalid or expired unsubscribe link.")

    lead = (
        db.query(models.Lead)
        .filter(models.Lead.unsubscribe_token == cleaned)
        .first()
    )
    if not lead:
        raise HTTPException(status_code=404, detail="Invalid or expired unsubscribe link.")

    if not lead.opt_out:
        lead.opt_out = True
        db.commit()
    return {"status": "unsubscribed"}
