"""
Messaging routes — staff manually email/WhatsApp a lead or client, and view
the message history logged for each.
"""
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File, Form
from sqlalchemy.orm import Session
from app.db import get_db
from app import config, models
from app import schemas
from app import phone_utils
from app.deps import require_staff
from app import notifications
from app.integrations import whatsapp_client as wa_client
from app.whatsapp_window import is_within_whatsapp_service_window, last_inbound_whatsapp_at

router = APIRouter(prefix="/api/admin", tags=["messaging"])

# Keep Postgres-stored media bounded — WhatsApp's own caps are higher
# (images 5MB, video/audio 16MB, documents 100MB) but this app stores
# every attachment as a BYTEA row rather than external object storage, by
# explicit choice, so a lower shared ceiling keeps the database healthy.
MAX_MEDIA_BYTES = 16 * 1024 * 1024  # 16MB


def _whatsapp_media_type(mime_type: str) -> str:
    if mime_type.startswith("image/"):
        return "image"
    if mime_type.startswith("video/"):
        return "video"
    if mime_type.startswith("audio/"):
        return "audio"
    return "document"


async def _send_whatsapp_media_common(
    db: Session, to_address: str, file: UploadFile, caption: str,
    lead_id: int | None, client_id: int | None, sent_by_id: int,
) -> models.MessageLog:
    data = await file.read()
    if len(data) > MAX_MEDIA_BYTES:
        raise HTTPException(status_code=413, detail=f"File too large — max {MAX_MEDIA_BYTES // (1024*1024)}MB.")
    if not data:
        raise HTTPException(status_code=400, detail="Empty file.")

    mime_type = file.content_type or "application/octet-stream"
    media_type = _whatsapp_media_type(mime_type)
    filename = file.filename or "attachment"

    upload = wa_client.upload_whatsapp_media(data, mime_type, filename)
    if upload.get("status") != "uploaded":
        status = "skipped_not_configured" if upload.get("status") == "skipped_not_configured" else "failed"
        message_log = models.MessageLog(
            channel="whatsapp", lead_id=lead_id, client_id=client_id, to_address=to_address,
            body=caption or f"[{media_type}: {filename}]", trigger="manual", status=status,
            direction="outbound", error_code=upload.get("error_code"),
            error=upload.get("error"), sent_by_id=sent_by_id,
        )
        db.add(message_log)
        db.commit()
        db.refresh(message_log)
        return message_log

    send_result = wa_client.send_whatsapp_media(
        to_address, upload["media_id"], media_type, caption=caption or None, filename=filename,
    )

    asset = models.MediaAsset(mime_type=mime_type, filename=filename, size_bytes=len(data), data=data)
    db.add(asset)
    db.flush()  # assign asset.id without a full commit yet

    message_log = models.MessageLog(
        channel="whatsapp", lead_id=lead_id, client_id=client_id, to_address=to_address,
        body=caption or f"[{media_type}: {filename}]", trigger="manual",
        status=send_result.get("status", "failed"), direction="outbound",
        media_id=asset.id, media_type=media_type,
        provider_id=send_result.get("provider_id"),
        error_code=send_result.get("error_code"), error=send_result.get("error"),
        sent_by_id=sent_by_id,
    )
    db.add(message_log)
    db.commit()
    db.refresh(message_log)
    return message_log


def _maybe_advance_new_to_contacted(db: Session, lead: models.Lead, message_log: models.MessageLog) -> None:
    """A manually-sent message counts as having contacted the lead: bump a
    brand-new lead (stage 0) to 'Contacted' (stage 1). Never skips stages,
    never moves a lead backward, and only fires on a message that actually
    went out — a failed/unconfigured send doesn't count as contact."""
    if lead.stage != 0 or message_log.status != "sent":
        return
    lead.stage = 1
    db.commit()
    db.refresh(lead)


# ── Leads ──
@router.post("/leads/{lead_id}/email", response_model=schemas.MessageLogOut)
def email_lead(lead_id: int, payload: schemas.EmailSendIn, request: Request,
                db: Session = Depends(get_db), staff=Depends(require_staff())):
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    message_log = notifications.send_lead_email(
        db, lead, payload.subject, payload.body, trigger="manual", sent_by_id=staff.id,
    )
    _maybe_advance_new_to_contacted(db, lead, message_log)
    return message_log


@router.get("/leads/{lead_id}/whatsapp-window", response_model=schemas.WhatsAppWindowOut)
def whatsapp_window_lead(lead_id: int, db: Session = Depends(get_db), staff=Depends(require_staff())):
    """Lets the compose UI warn staff *before* they hit send whether this
    will go out as free text (lead messaged in within 24h) or needs a
    cold-outreach template (and whether one is even configured) — rather
    than staff finding out only after a skipped/failed send."""
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    last_inbound = last_inbound_whatsapp_at(db, lead_id=lead_id)
    return schemas.WhatsAppWindowOut(
        within_window=is_within_whatsapp_service_window(db, lead_id=lead_id),
        last_inbound_at=last_inbound,
        cold_template_configured=bool(config.WHATSAPP_COLD_TEMPLATE_NAME),
        whatsapp_opt_in=notifications.has_recorded_whatsapp_opt_in(lead),
    )


@router.post("/leads/{lead_id}/whatsapp", response_model=schemas.MessageLogOut)
def whatsapp_lead(lead_id: int, payload: schemas.WhatsAppSendIn, request: Request,
                   db: Session = Depends(get_db), staff=Depends(require_staff())):
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    message_log = notifications.send_lead_whatsapp(
        db, lead, payload.message, trigger="manual", sent_by_id=staff.id,
    )
    _maybe_advance_new_to_contacted(db, lead, message_log)
    return message_log


@router.post("/leads/{lead_id}/whatsapp-media", response_model=schemas.MessageLogOut)
async def whatsapp_lead_media(lead_id: int, file: UploadFile = File(...), caption: str = Form(""),
                               db: Session = Depends(get_db), staff=Depends(require_staff())):
    lead = db.get(models.Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    if not lead.phone:
        raise HTTPException(status_code=400, detail="This lead has no phone number on file.")
    if not is_within_whatsapp_service_window(db, lead_id=lead.id):
        if not notifications.has_recorded_whatsapp_opt_in(lead):
            status = "skipped_no_opt_in"
            error = (
                "No documented WhatsApp opt-in is recorded for this lead. No media was sent. "
                "Record explicit consent to messages from PEGTech's Cloud API line first."
            )
        else:
            status = "skipped_outside_window"
            error = (
                "This lead has not messaged the Cloud API line within 24 hours. The current "
                "integration cannot send media attachments outside that service window; ask "
                "the lead to message the API line or send a supported text template instead."
            )
        message_log = models.MessageLog(
            channel="whatsapp", lead_id=lead.id,
            to_address=phone_utils.to_e164(lead.phone, lead.country) or "",
            body=caption or "[WhatsApp media attachment]", trigger="manual",
            status=status, direction="outbound", error=error, sent_by_id=staff.id,
        )
        db.add(message_log)
        db.commit()
        db.refresh(message_log)
        return message_log
    message_log = await _send_whatsapp_media_common(
        db, phone_utils.to_e164(lead.phone, lead.country), file, caption,
        lead_id=lead_id, client_id=None, sent_by_id=staff.id,
    )
    # Same undeliverable-number bookkeeping as a text/template send below —
    # a media send is just as real a signal of reachability, and shouldn't
    # leave whatsapp_unreachable stale if this happens to be the first
    # attempt that actually resolves the question either way.
    notifications.mark_whatsapp_reachability(lead, {
        "status": message_log.status,
        "error_code": message_log.error_code,
        "error": message_log.error,
    })
    db.commit()
    _maybe_advance_new_to_contacted(db, lead, message_log)
    return message_log


@router.get("/leads/{lead_id}/messages", response_model=list[schemas.MessageLogOut])
def list_lead_messages(lead_id: int, request: Request,
                        db: Session = Depends(get_db), _=Depends(require_staff())):
    messages = (
        db.query(models.MessageLog)
        .filter_by(lead_id=lead_id)
        .order_by(models.MessageLog.created_at.desc())
        .all()
    )
    # Viewing (or polling) the thread counts as having read it — clears the
    # "unread" badge on the Leads list. Cheap single-column update.
    lead = db.get(models.Lead, lead_id)
    if lead is not None:
        lead.last_read_at = datetime.utcnow()
        db.commit()
    return messages


# ── Clients ──
@router.post("/clients/{client_id}/email", response_model=schemas.MessageLogOut)
def email_client(client_id: int, payload: schemas.EmailSendIn, request: Request,
                  db: Session = Depends(get_db), staff=Depends(require_staff())):
    client = db.get(models.Client, client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found.")
    return notifications.send_client_email(
        db, client, payload.subject, payload.body, trigger="manual", sent_by_id=staff.id,
    )


@router.post("/clients/{client_id}/whatsapp", response_model=schemas.MessageLogOut)
def whatsapp_client(client_id: int, payload: schemas.WhatsAppSendIn, request: Request,
                     db: Session = Depends(get_db), staff=Depends(require_staff())):
    client = db.get(models.Client, client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found.")
    return notifications.send_client_whatsapp(
        db, client, payload.message, trigger="manual", sent_by_id=staff.id,
    )


@router.post("/clients/{client_id}/whatsapp-media", response_model=schemas.MessageLogOut)
async def whatsapp_client_media(client_id: int, file: UploadFile = File(...), caption: str = Form(""),
                                 db: Session = Depends(get_db), staff=Depends(require_staff())):
    client = db.get(models.Client, client_id)
    if not client:
        raise HTTPException(status_code=404, detail="Client not found.")
    if not client.phone:
        raise HTTPException(status_code=400, detail="This client has no phone number on file.")
    return await _send_whatsapp_media_common(
        db, phone_utils.to_e164(client.phone), file, caption,
        lead_id=None, client_id=client_id, sent_by_id=staff.id,
    )


@router.get("/clients/{client_id}/messages", response_model=list[schemas.MessageLogOut])
def list_client_messages(client_id: int, request: Request,
                          db: Session = Depends(get_db), _=Depends(require_staff())):
    messages = (
        db.query(models.MessageLog)
        .filter_by(client_id=client_id)
        .order_by(models.MessageLog.created_at.desc())
        .all()
    )
    # Viewing (or polling) the thread counts as having read it — clears the
    # "unread" badge on the Clients list. Cheap single-column update.
    client = db.get(models.Client, client_id)
    if client is not None:
        client.last_read_at = datetime.utcnow()
        db.commit()
    return messages
