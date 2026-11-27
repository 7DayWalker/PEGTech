"""
Meta's WhatsApp "24-hour customer service window" check.

A free-form WhatsApp text message is only deliverable to a contact who
has messaged this business number first, within the last 24 hours —
Meta's rule, not ours. Outside that window, only a pre-approved message
template is deliverable. This module answers the one question
notifications.py needs to route correctly: has this lead messaged us
recently enough that free text will actually go through?
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app import models

WINDOW_HOURS = 24


def last_inbound_whatsapp_at(db: Session, *, lead_id: int | None = None, client_id: int | None = None) -> datetime | None:
    if not lead_id and not client_id:
        return None
    query = db.query(models.MessageLog.created_at).filter(
        models.MessageLog.channel == "whatsapp",
        models.MessageLog.direction == "inbound",
    )
    query = query.filter(models.MessageLog.lead_id == lead_id) if lead_id else query.filter(models.MessageLog.client_id == client_id)
    row = query.order_by(models.MessageLog.created_at.desc()).first()
    return row[0] if row else None


def is_within_whatsapp_service_window(db: Session, lead_id: int | None = None, client_id: int | None = None) -> bool:
    last_inbound = last_inbound_whatsapp_at(db, lead_id=lead_id, client_id=client_id)
    if last_inbound is None:
        return False
    return datetime.utcnow() - last_inbound < timedelta(hours=WINDOW_HOURS)
