"""Notify active staff about visitor conversations that need human follow-up.

Escalations are persisted in the existing staff dashboard and emailed to
active staff. The public chat cannot hand off into a live human chat session;
staff follow up by phone, email, or another contact channel when details are
available. Notification is best-effort and does not guarantee a response time.
"""
from __future__ import annotations

import html
import logging
import re
from typing import Optional

from sqlalchemy.orm import Session

from app import models
from app.integrations.email_client import send_email

logger = logging.getLogger("pegtech.escalation_notify")

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
_PHONE_RE = re.compile(r"(?<!\d)(\+?\d[\d\s\-().]{6,16}\d)(?!\d)")


def extract_contact_info(text: str) -> tuple[Optional[str], Optional[str]]:
    """Return the first email and phone number found in text, if any."""
    email_match = _EMAIL_RE.search(text)
    email = email_match.group(0) if email_match else None

    phone = None
    for candidate in _PHONE_RE.findall(text):
        digits = re.sub(r"\D", "", candidate)
        if 7 <= len(digits) <= 15:
            phone = candidate.strip()
            break

    return email, phone


def _escalation_email_html(esc: models.Escalation) -> str:
    if esc.contact_email or esc.contact_phone:
        parts = [html.escape(p) for p in (esc.contact_email, esc.contact_phone) if p]
        contact_line = f"<p><strong>Visitor contact:</strong> {' · '.join(parts)}</p>"
    else:
        contact_line = (
            "<p><strong>Visitor contact:</strong> not shared — no direct way to "
            "follow up outside the chat widget itself.</p>"
        )

    transcript_html = html.escape(esc.transcript or "").replace("\n", "<br>")
    summary_html = html.escape(esc.ai_summary or esc.summary or "").replace("\n", "<br>")
    reason = html.escape(esc.reason or "")
    sentiment = html.escape(esc.sentiment or "")
    source = html.escape(esc.source or "")

    return (
        "<p>A conversation on the PEGTech site was flagged for a human follow-up.</p>"
        f"<p><strong>Reason:</strong> {reason}</p>"
        f"<p><strong>Sentiment:</strong> {sentiment} &nbsp;|&nbsp; "
        f"<strong>Source:</strong> {source}</p>"
        f"{contact_line}"
        f"<p><strong>AI summary:</strong> {summary_html}</p>"
        "<hr>"
        f"<p style='font-size:13px;color:#555'>{transcript_html}</p>"
        "<hr>"
        "<p style='font-size:12px;color:#888'>Open the Dashboard's Escalations "
        "list to resolve this once handled.</p>"
    )


def notify_staff_of_escalation(escalation_id: int) -> None:
    """Best-effort background notification using its own database session."""
    from app.db import SessionLocal

    db: Session = SessionLocal()
    try:
        esc = db.get(models.Escalation, escalation_id)
        if esc is None:
            logger.warning("notify_staff_of_escalation: escalation %s not found", escalation_id)
            return

        staff = (
            db.query(models.AdminUser)
            .filter(models.AdminUser.is_active.is_(True))
            .all()
        )
        if not staff:
            logger.warning("notify_staff_of_escalation: no active staff accounts to notify")
            return

        subject = f"Chat escalation needs follow-up — {esc.reason}"
        html = _escalation_email_html(esc)
        for user in staff:
            if not user.email:
                continue
            result = send_email(user.email, subject, html)
            if result["status"] == "sent":
                logger.info("notify_staff_of_escalation: alerted %s for escalation %s", user.email, esc.id)
            else:
                logger.warning(
                    "notify_staff_of_escalation: failed to alert %s for escalation %s: %s",
                    user.email, esc.id, result.get("error"),
                )
    finally:
        db.close()
