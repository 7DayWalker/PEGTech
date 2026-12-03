"""Transactional email outbox for public intake notifications.

Queue rows are committed in the same transaction as their enquiry, booking, or
application. Delivery is at-least-once: a crash after the provider accepts a
message but before the sent state commits can result in a duplicate on retry.
Bodies are rendered from the source record at send time; the outbox stores only
routing and delivery metadata, not a second copy of submitted form contents.
"""
from datetime import datetime, timedelta, timezone
import html
import logging
import re

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app import config, models
from app.db import SessionLocal
from app.integrations.email_client import send_email

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 5
RETRY_DELAYS_SECONDS = (60, 300, 1800, 7200)
STALE_CLAIM_SECONDS = 600


def utc_now() -> datetime:
    """Return UTC as naive datetime to match the existing database columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def queue_email(db: Session, notification_type: str, source_id: int, recipient: str) -> int:
    """Add a delivery record to the caller's transaction; caller commits it."""
    row = models.NotificationOutbox(
        notification_type=notification_type,
        source_id=source_id,
        recipient=str(recipient).strip(),
        status="pending",
        attempts=0,
        next_attempt_at=utc_now(),
    )
    db.add(row)
    db.flush()
    return row.id


def _safe_subject(value: str) -> str:
    return re.sub(r"[\r\n\x00-\x1f\x7f]+", " ", value).strip()[:200]


def _render_email(db: Session, notification: models.NotificationOutbox) -> tuple[str, str]:
    """Render a notification from its durable source record."""
    if notification.notification_type == "enquiry_owner":
        source = db.get(models.Enquiry, notification.source_id)
        if source is None:
            raise LookupError("Source enquiry no longer exists.")
        name = html.escape(source.name)
        email = html.escape(source.email)
        company = html.escape(source.company or "Not provided")
        service = html.escape(source.service or "Not specified")
        message = html.escape(source.message).replace("\n", "<br>")
        subject = _safe_subject(f"New PEGTech enquiry from {source.name}")
        body = (
            f"<h2>New website enquiry</h2><p><strong>Name:</strong> {name}</p>"
            f"<p><strong>Email:</strong> {email}</p><p><strong>Company:</strong> {company}</p>"
            f"<p><strong>Service:</strong> {service}</p><p><strong>Message:</strong><br>{message}</p>"
            f"<p>Enquiry ID: {source.id}</p>"
        )
        return subject, body

    if notification.notification_type in {"booking_owner", "booking_customer"}:
        source = db.get(models.Booking, notification.source_id)
        if source is None:
            raise LookupError("Source booking no longer exists.")
        name = html.escape(source.name)
        email = html.escape(source.email)
        phone = html.escape(source.phone)
        service = html.escape(source.service or "Not specified")
        date_label = source.day.strftime("%A, %d %B %Y")
        slot = html.escape(source.slot)
        timezone_label = html.escape(source.timezone_hint or config.BUSINESS_TIME_ZONE)
        if notification.notification_type == "booking_customer":
            subject = _safe_subject(f"PEGTech discovery call request — {source.ref}")
            body = (
                f"<p>Hi {name},</p><p>We've received your discovery call request.</p>"
                f"<p><strong>Date:</strong> {date_label}<br><strong>Time:</strong> {slot} ({timezone_label})<br>"
                f"<strong>Service:</strong> {service}<br><strong>Reference:</strong> {source.ref}</p>"
                "<p>This is a request, not a confirmed meeting. Please reply to this email or use our Contact page if you need to confirm or change the requested time.</p>"
            )
        else:
            subject = _safe_subject(f"New PEGTech booking request — {source.ref}")
            body = (
                f"<h2>New discovery call request</h2><p><strong>Name:</strong> {name}</p>"
                f"<p><strong>Email:</strong> {email}</p><p><strong>Phone:</strong> {phone}</p>"
                f"<p><strong>Service:</strong> {service}</p><p><strong>Requested:</strong> {date_label}, "
                f"{slot} ({timezone_label})</p><p><strong>Reference:</strong> {source.ref}</p>"
            )
        return subject, body

    if notification.notification_type == "career_application_owner":
        source = db.get(models.Application, notification.source_id)
        if source is None:
            raise LookupError("Source application no longer exists.")
        role = db.get(models.CareerRole, source.role_id)
        name = html.escape(source.name)
        email = html.escape(source.email)
        phone = html.escape(source.phone)
        role_name = html.escape(role.role if role else f"Role #{source.role_id}")
        experience = html.escape(source.experience).replace("\n", "<br>")
        subject = _safe_subject(f"New PEGTech application: {role_name}")
        body = (
            f"<h2>New careers application</h2><p><strong>Role:</strong> {role_name}</p>"
            f"<p><strong>Name:</strong> {name}</p><p><strong>Email:</strong> {email}</p>"
            f"<p><strong>Phone:</strong> {phone}</p><p><strong>Experience:</strong><br>{experience}</p>"
            f"<p>Application ID: {source.id}</p>"
        )
        return subject, body

    raise ValueError(f"Unsupported notification type: {notification.notification_type}")


def _record_result(notification_id: int, result: dict, now: datetime) -> str:
    """Persist sent, blocked, retryable, or terminal status after a delivery attempt."""
    with SessionLocal() as db:
        row = db.get(models.NotificationOutbox, notification_id)
        if row is None or row.status != "sending":
            return "missing_or_unclaimed"

        result_status = result.get("status")
        row.locked_at = None
        row.updated_at = now
        if result_status == "sent":
            row.status = "sent"
            row.provider_id = str(result.get("provider_id") or "")[:255] or None
            row.last_error = None
            row.next_attempt_at = None
            row.sent_at = now
        elif result_status == "skipped_not_configured":
            row.status = "blocked_config"
            row.last_error = "Email provider is not configured."
            row.next_attempt_at = None
        elif result_status == "invalid_recipient":
            row.status = "dead_letter"
            row.last_error = "Email recipient address is invalid."
            row.next_attempt_at = None
        else:
            raw_error = str(result.get("error") or "Email delivery failed.")
            row.last_error = " ".join(raw_error.split())[:1000]
            if row.attempts >= MAX_ATTEMPTS:
                row.status = "dead_letter"
                row.next_attempt_at = None
            else:
                row.status = "pending"
                delay_index = min(max(row.attempts - 1, 0), len(RETRY_DELAYS_SECONDS) - 1)
                row.next_attempt_at = now + timedelta(seconds=RETRY_DELAYS_SECONDS[delay_index])
        db.commit()
        return row.status


def attempt_email_notification(notification_id: int) -> dict:
    """Claim and deliver one pending notification; safe for concurrent workers."""
    now = utc_now()
    if not config.RESEND_API_KEY:
        with SessionLocal() as db:
            db.query(models.NotificationOutbox).filter(
                models.NotificationOutbox.id == notification_id,
                models.NotificationOutbox.status == "pending",
            ).update(
                {
                    models.NotificationOutbox.status: "blocked_config",
                    models.NotificationOutbox.last_error: "Email provider is not configured.",
                    models.NotificationOutbox.next_attempt_at: None,
                    models.NotificationOutbox.updated_at: now,
                },
                synchronize_session=False,
            )
            db.commit()
        logger.warning("Email notification %s is blocked: provider is not configured", notification_id)
        return {"status": "blocked_config"}

    with SessionLocal() as db:
        claimed = (
            db.query(models.NotificationOutbox)
            .filter(
                models.NotificationOutbox.id == notification_id,
                models.NotificationOutbox.status == "pending",
                or_(
                    models.NotificationOutbox.next_attempt_at.is_(None),
                    models.NotificationOutbox.next_attempt_at <= now,
                ),
            )
            .update(
                {
                    models.NotificationOutbox.status: "sending",
                    models.NotificationOutbox.attempts: models.NotificationOutbox.attempts + 1,
                    models.NotificationOutbox.locked_at: now,
                    models.NotificationOutbox.updated_at: now,
                },
                synchronize_session=False,
            )
        )
        if claimed != 1:
            return {"status": "skipped_not_due_or_claimed"}
        db.commit()

        notification = db.get(models.NotificationOutbox, notification_id)
        render_error = None
        try:
            subject, body = _render_email(db, notification)
            recipient = notification.recipient
        except Exception as exc:
            logger.exception("Could not render intake notification %s", notification_id)
            render_error = f"Notification rendering failed: {exc}"

    if render_error is not None:
        status = _record_result(
            notification_id,
            {"status": "failed", "error": render_error},
            now,
        )
        return {"status": status}

    try:
        result = send_email(recipient, subject, body)
    except Exception:
        logger.exception("Email provider raised while delivering notification %s", notification_id)
        result = {"status": "failed", "error": "Unexpected email provider error."}

    status = _record_result(notification_id, result, utc_now())
    if status not in {"sent", "missing_or_unclaimed"}:
        logger.warning(
            "Email notification %s delivery state is %s (provider result %s)",
            notification_id,
            status,
            result.get("status", "unknown"),
        )
    return {"status": status, "provider_id": result.get("provider_id")}


def process_due_notifications(batch_size: int = 25) -> int:
    """Requeue configured blocked records, recover stale claims, and attempt due work."""
    now = utc_now()
    stale_before = now - timedelta(seconds=STALE_CLAIM_SECONDS)
    with SessionLocal() as db:
        if config.RESEND_API_KEY:
            audit_cutoff = now - timedelta(days=config.NOTIFICATION_AUDIT_RETENTION_DAYS)
            db.query(models.NotificationOutbox).filter(
                models.NotificationOutbox.status == "blocked_config",
                models.NotificationOutbox.created_at >= audit_cutoff,
            ).update(
                {
                    models.NotificationOutbox.status: "pending",
                    models.NotificationOutbox.next_attempt_at: now,
                    models.NotificationOutbox.updated_at: now,
                },
                synchronize_session=False,
            )
        db.query(models.NotificationOutbox).filter(
            models.NotificationOutbox.status == "sending",
            models.NotificationOutbox.locked_at < stale_before,
        ).update(
            {
                models.NotificationOutbox.status: "pending",
                models.NotificationOutbox.next_attempt_at: now,
                models.NotificationOutbox.locked_at: None,
                models.NotificationOutbox.last_error: "Previous worker stopped during delivery; retrying (delivery may have been accepted).",
                models.NotificationOutbox.updated_at: now,
            },
            synchronize_session=False,
        )
        db.commit()
        due_ids = [
            row[0]
            for row in (
                db.query(models.NotificationOutbox.id)
                .filter(
                    models.NotificationOutbox.status == "pending",
                    or_(
                        models.NotificationOutbox.next_attempt_at.is_(None),
                        models.NotificationOutbox.next_attempt_at <= now,
                    ),
                )
                .order_by(models.NotificationOutbox.created_at, models.NotificationOutbox.id)
                .limit(max(1, min(batch_size, 100)))
                .all()
            )
        ]

    for notification_id in due_ids:
        attempt_email_notification(notification_id)
    return len(due_ids)


def purge_notification_audit(now: datetime | None = None) -> int:
    """Expire completed delivery audit rows; pending/sending work is never removed."""
    cutoff = (now or utc_now()) - timedelta(days=config.NOTIFICATION_AUDIT_RETENTION_DAYS)
    with SessionLocal() as db:
        deleted = (
            db.query(models.NotificationOutbox)
            .filter(
                models.NotificationOutbox.created_at < cutoff,
                models.NotificationOutbox.status.in_(("sent", "dead_letter", "blocked_config")),
            )
            .delete(synchronize_session=False)
        )
        db.commit()
        return deleted
