from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base
from app import notification_outbox as outbox


@pytest.fixture
def outbox_db(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(outbox, "SessionLocal", session_factory)
    monkeypatch.setattr(outbox.config, "RESEND_API_KEY", "test-resend-key")
    yield session_factory
    Base.metadata.drop_all(engine)
    engine.dispose()


def _new_enquiry(session_factory, recipient="OWNER@EXAMPLE.COM"):
    with session_factory() as db:
        enquiry = models.Enquiry(
            name="Visitor <script>alert(1)</script>",
            email="visitor@example.com",
            company="Example Ltd",
            service="Web Development",
            message="Please <b>call me</b>\nTomorrow.",
        )
        db.add(enquiry)
        db.flush()
        notification_id = outbox.queue_email(db, "enquiry_owner", enquiry.id, recipient)
        db.commit()
        return enquiry.id, notification_id


def test_delivery_persists_success_provider_id_and_escaped_source_content(outbox_db, monkeypatch):
    fixed_now = datetime(2030, 1, 2, 12, 0, 0)
    monkeypatch.setattr(outbox, "utc_now", lambda: fixed_now)
    enquiry_id, notification_id = _new_enquiry(outbox_db)
    captured = {}

    def fake_send(recipient, subject, body):
        captured.update(recipient=recipient, subject=subject, body=body)
        return {"status": "sent", "provider_id": "re_123"}

    monkeypatch.setattr(outbox, "send_email", fake_send)
    result = outbox.attempt_email_notification(notification_id)

    assert result == {"status": "sent", "provider_id": "re_123"}
    assert captured["recipient"] == "OWNER@EXAMPLE.COM"
    assert "\r" not in captured["subject"] and "\n" not in captured["subject"]
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in captured["body"]
    assert "&lt;b&gt;call me&lt;/b&gt;<br>Tomorrow." in captured["body"]
    assert "owner@example.com" not in captured["body"]  # routing address is not copied into the body

    with outbox_db() as db:
        row = db.get(models.NotificationOutbox, notification_id)
        assert row.source_id == enquiry_id
        assert row.status == "sent"
        assert row.attempts == 1
        assert row.provider_id == "re_123"
        assert row.last_error is None
        assert row.next_attempt_at is None
        assert row.sent_at == fixed_now


def test_booking_and_career_notifications_render_from_source(outbox_db, monkeypatch):
    with outbox_db() as db:
        booking = models.Booking(
            name="Call Visitor <One>",
            email="visitor@example.com",
            phone="+2348000000000",
            day=date(2030, 1, 2),
            slot="10:30",
            timezone_hint="Africa/Lagos",
            service="AI & Automation",
            ref="PCABC1234",
        )
        role = models.CareerRole(role="Product Engineer <Hiring>", active=True)
        db.add_all([booking, role])
        db.flush()
        application = models.Application(
            role_id=role.id,
            name="Applicant Two",
            email="applicant@example.com",
            phone="+2348111111111",
            experience="Built <b>reliable systems</b>.",
        )
        db.add(application)
        db.flush()
        booking_id = outbox.queue_email(db, "booking_customer", booking.id, booking.email)
        career_id = outbox.queue_email(db, "career_application_owner", application.id, "owner@example.com")
        db.commit()

    captured = []
    monkeypatch.setattr(
        outbox,
        "send_email",
        lambda recipient, subject, body: (
            captured.append((recipient, subject, body)) or {"status": "sent", "provider_id": "re_rendered"}
        ),
    )
    assert outbox.attempt_email_notification(booking_id)["status"] == "sent"
    assert outbox.attempt_email_notification(career_id)["status"] == "sent"
    assert "Wednesday, 02 January 2030" in captured[0][2]
    assert "Africa/Lagos" in captured[0][2]
    assert "&lt;One&gt;" in captured[0][2]
    assert "PCABC1234" in captured[0][2]
    assert "Product Engineer &lt;Hiring&gt;" in captured[1][2]
    assert "Built &lt;b&gt;reliable systems&lt;/b&gt;." in captured[1][2]


def test_failed_delivery_is_scheduled_and_worker_retries_it(outbox_db, monkeypatch):
    clock = {"now": datetime(2030, 1, 2, 12, 0, 0)}
    monkeypatch.setattr(outbox, "utc_now", lambda: clock["now"])
    _source_id, notification_id = _new_enquiry(outbox_db)
    results = iter([
        {"status": "failed", "error": "temporary provider outage"},
        {"status": "sent", "provider_id": "re_retry"},
    ])
    monkeypatch.setattr(outbox, "send_email", lambda *_args: next(results))

    first = outbox.attempt_email_notification(notification_id)
    with outbox_db() as db:
        row = db.get(models.NotificationOutbox, notification_id)
        assert first["status"] == "pending"
        assert row.attempts == 1
        assert row.next_attempt_at == clock["now"] + timedelta(seconds=60)
        assert row.last_error == "temporary provider outage"

    clock["now"] += timedelta(seconds=60)
    assert outbox.process_due_notifications() == 1
    with outbox_db() as db:
        row = db.get(models.NotificationOutbox, notification_id)
        assert row.status == "sent"
        assert row.attempts == 2
        assert row.provider_id == "re_retry"
        assert row.next_attempt_at is None


def test_missing_provider_configuration_blocks_then_recovers_when_configured(outbox_db, monkeypatch):
    _source_id, notification_id = _new_enquiry(outbox_db)
    monkeypatch.setattr(outbox.config, "RESEND_API_KEY", "")

    assert outbox.attempt_email_notification(notification_id)["status"] == "blocked_config"
    with outbox_db() as db:
        row = db.get(models.NotificationOutbox, notification_id)
        assert row.status == "blocked_config"
        assert row.attempts == 0
        assert row.next_attempt_at is None

    monkeypatch.setattr(outbox.config, "RESEND_API_KEY", "newly-configured-key")
    monkeypatch.setattr(outbox, "send_email", lambda *_args: {"status": "sent", "provider_id": "re_after_config"})
    assert outbox.process_due_notifications() == 1
    with outbox_db() as db:
        row = db.get(models.NotificationOutbox, notification_id)
        assert row.status == "sent"
        assert row.attempts == 1
        assert row.provider_id == "re_after_config"


def test_repeated_provider_failures_end_in_dead_letter(outbox_db, monkeypatch):
    clock = {"now": datetime(2030, 1, 2, 12, 0, 0)}
    monkeypatch.setattr(outbox, "utc_now", lambda: clock["now"])
    _source_id, notification_id = _new_enquiry(outbox_db)
    monkeypatch.setattr(outbox, "send_email", lambda *_args: {"status": "failed", "error": "still unavailable"})

    for expected_attempt in range(1, outbox.MAX_ATTEMPTS + 1):
        result = outbox.attempt_email_notification(notification_id)
        with outbox_db() as db:
            row = db.get(models.NotificationOutbox, notification_id)
            assert row.attempts == expected_attempt
            if expected_attempt < outbox.MAX_ATTEMPTS:
                assert row.status == "pending"
                assert row.next_attempt_at is not None
            else:
                assert result["status"] == "dead_letter"
                assert row.status == "dead_letter"
                assert row.next_attempt_at is None
        clock["now"] += timedelta(days=1)

    assert outbox.attempt_email_notification(notification_id)["status"] == "skipped_not_due_or_claimed"


def test_worker_recovers_stale_claim(outbox_db, monkeypatch):
    now = datetime(2030, 1, 2, 12, 0, 0)
    monkeypatch.setattr(outbox, "utc_now", lambda: now)
    _enquiry_id, notification_id = _new_enquiry(outbox_db)
    with outbox_db() as db:
        pending = db.get(models.NotificationOutbox, notification_id)
        pending.status = "sending"
        pending.attempts = 1
        pending.locked_at = now - timedelta(seconds=outbox.STALE_CLAIM_SECONDS + 1)
        db.commit()

    monkeypatch.setattr(outbox, "send_email", lambda *_args: {"status": "sent", "provider_id": "re_stale"})
    assert outbox.process_due_notifications() == 1
    with outbox_db() as db:
        recovered = db.get(models.NotificationOutbox, notification_id)
        assert recovered.status == "sent"
        assert recovered.attempts == 2


def test_audit_purge_keeps_pending_rows(outbox_db):
    now = datetime(2030, 1, 2, 12, 0, 0)
    _enquiry_id, _notification_id = _new_enquiry(outbox_db)
    with outbox_db() as db:
        source = db.query(models.Enquiry).one()
        old_terminal = []
        for status in ("sent", "dead_letter", "blocked_config"):
            row = models.NotificationOutbox(
                notification_type="enquiry_owner",
                source_id=source.id,
                recipient="owner@example.com",
                status=status,
                attempts=1,
                created_at=now - timedelta(days=outbox.config.NOTIFICATION_AUDIT_RETENTION_DAYS + 1),
            )
            db.add(row)
            old_terminal.append(row)
        old_pending = models.NotificationOutbox(
            notification_type="enquiry_owner",
            source_id=source.id,
            recipient="owner@example.com",
            status="pending",
            attempts=0,
            next_attempt_at=now + timedelta(days=1),
            created_at=now - timedelta(days=outbox.config.NOTIFICATION_AUDIT_RETENTION_DAYS + 1),
        )
        db.add(old_pending)
        db.commit()
        old_ids = [row.id for row in old_terminal]
        pending_id = old_pending.id

    assert outbox.purge_notification_audit(now=now) == 3
    with outbox_db() as db:
        assert all(db.get(models.NotificationOutbox, row_id) is None for row_id in old_ids)
        assert db.get(models.NotificationOutbox, pending_id) is not None
