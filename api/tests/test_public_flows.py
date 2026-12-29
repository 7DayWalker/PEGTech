from datetime import date, datetime
from hashlib import sha256
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base, get_db
from app.routers import public


@pytest.fixture
def public_client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    monkeypatch.setattr(public, "attempt_email_notification", lambda notification_id: {"status": "sent"})
    app = FastAPI()
    app.include_router(public.router)
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client, session_factory
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_public_services_include_mobile_apps_and_ai_video_production(public_client):
    client, _ = public_client
    response = client.get("/api/public/services")

    assert response.status_code == 200
    service_names = {item["name"] for item in response.json()}
    assert "Mobile Apps" in service_names
    assert "AI Video Production" in service_names


def test_contact_enquiry_uses_the_implemented_public_route(public_client):
    client, session_factory = public_client
    response = client.post(
        "/api/public/enquiries",
        json={
            "name": "Visitor One",
            "email": "visitor@example.com",
            "company": "Example Ltd",
            "service": "Web Development",
            "message": "Please tell me about a project estimate.",
        },
    )

    assert response.status_code == 200
    assert response.json()["ok"] is True
    with session_factory() as db:
        enquiry = db.get(models.Enquiry, response.json()["id"])
        assert enquiry is not None
        assert enquiry.name == "Visitor One"
        notification = db.query(models.NotificationOutbox).one()
        assert notification.notification_type == "enquiry_owner"
        assert notification.source_id == enquiry.id
        assert notification.status == "pending"  # mocked immediate delivery does not mutate the durable row


def test_enquiry_and_outbox_survive_an_unexpected_immediate_delivery_error(public_client, monkeypatch):
    client, session_factory = public_client

    def broken_delivery(_notification_id):
        raise RuntimeError("provider temporarily unavailable")

    monkeypatch.setattr(public, "attempt_email_notification", broken_delivery)
    response = client.post(
        "/api/public/enquiries",
        json={
            "name": "Visitor Two",
            "email": "visitor2@example.com",
            "message": "Please follow up.",
        },
    )

    assert response.status_code == 200
    with session_factory() as db:
        enquiry = db.get(models.Enquiry, response.json()["id"])
        notification = db.query(models.NotificationOutbox).one()
        assert enquiry is not None
        assert notification.source_id == enquiry.id
        assert notification.status == "pending"


def test_legacy_contact_path_is_not_a_supported_route(public_client):
    client, _ = public_client
    response = client.post("/api/public/contact", json={})
    assert response.status_code == 404


def test_conversion_event_contract_stores_only_a_hashed_tab_identifier(public_client):
    client, session_factory = public_client
    session_id = str(uuid4())
    response = client.post(
        "/api/public/analytics/events",
        json={"event_name": "service_cta_click", "session_id": session_id, "path": "/services"},
    )

    assert response.status_code == 202
    assert response.json() == {"ok": True}
    with session_factory() as db:
        event = db.query(models.SiteConversionEvent).one()
        assert event.session_hash == sha256(session_id.encode("utf-8")).hexdigest()
        assert session_id not in event.session_hash
        assert event.path == "/services"

    unexpected_pii = client.post(
        "/api/public/analytics/events",
        json={
            "event_name": "contact_success",
            "session_id": str(uuid4()),
            "path": "/contact",
            "email": "visitor@example.com",
        },
    )
    assert unexpected_pii.status_code == 422


def test_careers_page_can_load_current_role_ids_and_submit_application(public_client):
    client, session_factory = public_client
    with session_factory() as db:
        role = models.CareerRole(role="Platform Engineer", meta="Remote", blurb="Build APIs", active=True)
        db.add(role)
        db.commit()
        db.refresh(role)
        role_id = role.id

    roles = client.get("/api/public/careers/roles")
    assert roles.status_code == 200
    assert any(item["id"] == role_id and item["role"] == "Platform Engineer" for item in roles.json())

    response = client.post(
        "/api/public/careers/apply",
        json={
            "role_id": role_id,
            "name": "Applicant One",
            "email": "applicant@example.com",
            "phone": "+2348000000000",
            "experience": "I led delivery for several production projects and coordinated releases.",
        },
    )
    assert response.status_code == 200
    assert "flags" not in response.json()
    with session_factory() as db:
        application = db.get(models.Application, response.json()["id"])
        assert application is not None
        assert application.role_id == role_id
        assert application.status == "new"
        notification = db.query(models.NotificationOutbox).one()
        assert notification.notification_type == "career_application_owner"
        assert notification.source_id == application.id


def test_booking_settings_expose_server_timezone_and_current_business_date(public_client):
    client, _ = public_client
    response = client.get("/api/public/bookings/settings")

    assert response.status_code == 200
    settings = response.json()
    assert settings["timezone"] == "Africa/Lagos"
    assert settings["timezone_label"].startswith("Africa/Lagos (")
    assert settings["today"] == datetime.now(public.BUSINESS_TZ).date().isoformat()


def test_booking_availability_excludes_taken_slots_and_weekends(public_client):
    client, session_factory = public_client
    workday = date(2030, 1, 2)  # Wednesday
    with session_factory() as db:
        db.add(models.Booking(
            name="Existing Visitor",
            email="existing@example.com",
            phone="+2348000000000",
            day=workday,
            slot="10:30",
            timezone_hint="Africa/Lagos",
            ref="PCEXISTING1",
        ))
        db.commit()

    response = client.get("/api/public/bookings/availability", params={"day": workday.isoformat()})
    assert response.status_code == 200
    assert "10:30" not in response.json()[workday.isoformat()]

    weekend = client.get("/api/public/bookings/availability", params={"day": "2030-01-05"})
    assert weekend.status_code == 200
    assert weekend.json()["2030-01-05"] == []


def test_booking_availability_hides_elapsed_slots_for_today(public_client, monkeypatch):
    client, _ = public_client

    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            current = cls(2030, 1, 2, 11, 0, tzinfo=public.BUSINESS_TZ)
            return current if tz is not None else current.replace(tzinfo=None)

    monkeypatch.setattr(public, "datetime", FrozenDateTime)
    today = "2030-01-02"  # Wednesday; 09:00 and 10:30 have passed in Lagos.
    response = client.get("/api/public/bookings/availability", params={"day": today})
    assert response.status_code == 200
    assert response.json()[today] == ["12:00", "13:30", "15:00", "16:30"]

    elapsed_slot = client.post(
        "/api/public/bookings",
        json={
            "name": "Visitor One",
            "email": "visitor@example.com",
            "phone": "+2348000000000",
            "day": today,
            "slot": "10:30",
            "timezone_hint": "Africa/Lagos",
        },
    )
    assert elapsed_slot.status_code == 400
    assert "already passed" in elapsed_slot.json()["detail"]


def test_booking_rejects_past_dates_and_reports_conflicts_as_409(public_client):
    client, session_factory = public_client
    past = client.post(
        "/api/public/bookings",
        json={
            "name": "Visitor One",
            "email": "visitor@example.com",
            "phone": "+2348000000000",
            "day": "2020-01-01",
            "slot": "10:30",
            "timezone_hint": "Africa/Lagos",
        },
    )
    assert past.status_code == 400

    workday = date(2030, 1, 2)
    payload = {
        "name": "Visitor One",
        "email": "visitor@example.com",
        "phone": "+2348000000000",
        "day": workday.isoformat(),
        "slot": "10:30",
        "timezone_hint": "UTC",  # caller hints cannot change the business-slot timezone
    }
    first = client.post("/api/public/bookings", json=payload)
    second = client.post("/api/public/bookings", json=payload)
    assert first.status_code == 200
    assert first.json()["timezone_hint"] == "Africa/Lagos"
    assert first.json()["request_receipt_email_accepted"] is True
    with session_factory() as db:
        booking = db.get(models.Booking, first.json()["id"])
        notifications = db.query(models.NotificationOutbox).order_by(models.NotificationOutbox.id).all()
        assert [item.notification_type for item in notifications] == ["booking_customer", "booking_owner"]
        assert all(item.source_id == booking.id for item in notifications)
    assert second.status_code == 409


def test_booking_receipt_flag_is_false_when_email_delivery_is_not_confirmed(public_client, monkeypatch):
    client, session_factory = public_client
    monkeypatch.setattr(
        public,
        "attempt_email_notification",
        lambda _notification_id: {"status": "blocked_config"},
    )
    response = client.post(
        "/api/public/bookings",
        json={
            "name": "Visitor Without Email Receipt",
            "email": "visitor@example.com",
            "phone": "+2348000000000",
            "day": "2030-01-02",
            "slot": "10:30",
            "timezone_hint": "UTC",
        },
    )

    assert response.status_code == 200
    assert response.json()["request_receipt_email_accepted"] is False
    with session_factory() as db:
        booking = db.get(models.Booking, response.json()["id"])
        assert booking.timezone_hint == "Africa/Lagos"
        assert db.query(models.NotificationOutbox).count() == 2
