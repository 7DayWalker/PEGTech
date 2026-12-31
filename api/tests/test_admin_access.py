from datetime import datetime, timedelta, timezone
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base, get_db
from app.routers import admin, careers, enquiries
from app import security_routes
from app.security import hash_password, issue_token


@pytest.fixture
def staff_client():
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

    app = FastAPI()
    app.include_router(admin.router)
    app.include_router(enquiries.router)
    app.include_router(careers.router)
    app.include_router(security_routes.router)
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        yield client, session_factory

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_intake_and_career_review_routes_require_staff_and_persist_status(staff_client):
    client, session_factory = staff_client
    with session_factory() as db:
        staff = models.AdminUser(
            email="staff@example.com",
            password_hash="not-used-in-this-test",
            name="PEGTech Staff",
            role="staff",
            is_active=True,
        )
        inactive_staff = models.AdminUser(
            email="inactive@example.com",
            password_hash=hash_password("valid-password"),
            name="Inactive Staff",
            role="staff",
            is_active=False,
        )
        role = models.CareerRole(role="Platform Engineer", active=True)
        db.add_all([staff, inactive_staff, role])
        db.commit()
        db.refresh(staff)
        db.refresh(inactive_staff)
        db.refresh(role)
        staff_id = staff.id
        inactive_staff_id = inactive_staff.id

        submitted_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=2)
        enquiry = models.Enquiry(
            name="Visitor One",
            email="visitor@example.com",
            message="Please follow up.",
            status="new",
            created_at=submitted_at,
        )
        application = models.Application(
            role_id=role.id,
            name="Applicant One",
            email="applicant@example.com",
            phone="+2348000000000",
            experience="Several years of relevant experience.",
            answers="[]",
            flags="[]",
            status="interviewing",
            created_at=submitted_at,
        )
        db.add_all([enquiry, application])
        db.commit()
        db.refresh(enquiry)
        db.refresh(application)
        enquiry_id, application_id = enquiry.id, application.id

    assert client.get("/api/enquiries").status_code == 401
    assert client.get("/api/careers/applications").status_code == 401
    assert client.get("/api/admin/staff").status_code == 401
    assert client.post(f"/api/enquiries/{enquiry_id}/first-response").status_code == 401
    assert client.post(f"/api/careers/applications/{application_id}/first-response").status_code == 401

    inactive_token = issue_token("inactive@example.com", typ="staff", role="staff")
    inactive_headers = {"X-Pegtech-Auth": inactive_token}
    assert client.get("/api/enquiries", headers=inactive_headers).status_code == 401
    assert client.get("/api/auth/whoami", headers=inactive_headers).status_code == 401
    inactive_login = client.post(
        "/api/auth/login",
        json={"email": "inactive@example.com", "password": "valid-password"},
    )
    assert inactive_login.status_code == 401

    client_token = issue_token("client@example.com", typ="client", role="client")
    client_headers = {"X-Pegtech-Auth": client_token}
    assert client.get("/api/enquiries", headers=client_headers).status_code == 403
    assert client.get("/api/careers/applications", headers=client_headers).status_code == 403
    assert client.get("/api/admin/staff", headers=client_headers).status_code == 403
    assert client.post(
        f"/api/enquiries/{enquiry_id}/first-response", headers=client_headers
    ).status_code == 403
    assert client.post(
        f"/api/careers/applications/{application_id}/first-response", headers=client_headers
    ).status_code == 403

    staff_token = issue_token("staff@example.com", typ="staff", role="staff")
    staff_headers = {"X-Pegtech-Auth": staff_token}
    whoami = client.get("/api/auth/whoami", headers=staff_headers)
    assert whoami.status_code == 200
    assert whoami.json()["email"] == "staff@example.com"
    staff_list = client.get("/api/admin/staff", headers=staff_headers)
    assert staff_list.status_code == 200
    assert [item["id"] for item in staff_list.json()] == [staff_id]
    enquiry_list = client.get("/api/enquiries", headers=staff_headers)
    application_list = client.get("/api/careers/applications", headers=staff_headers)
    assert enquiry_list.status_code == 200
    assert enquiry_list.json()[0]["id"] == enquiry_id
    assert enquiry_list.json()[0]["first_response_at"] is None
    assert application_list.status_code == 200
    assert application_list.json()[0]["id"] == application_id
    assert application_list.json()[0]["first_response_at"] is None

    enquiry_update = client.put(
        f"/api/enquiries/{enquiry_id}",
        json={"status": "contacted", "assignee_id": staff_id},
        headers=staff_headers,
    )
    application_update = client.put(
        f"/api/careers/applications/{application_id}",
        json={"status": "rejected", "reviewer_id": staff_id},
        headers=staff_headers,
    )
    assert enquiry_update.status_code == 200
    assert enquiry_update.json()["status"] == "contacted"
    assert enquiry_update.json()["assignee_id"] == staff_id
    assert application_update.status_code == 200
    assert application_update.json()["status"] == "rejected"
    assert application_update.json()["reviewer_id"] == staff_id

    # A status-only change leaves assignment intact; explicit null unassigns it.
    enquiry_update = client.put(
        f"/api/enquiries/{enquiry_id}",
        json={"status": "resolved"},
        headers=staff_headers,
    )
    application_update = client.put(
        f"/api/careers/applications/{application_id}",
        json={"status": "interviewing"},
        headers=staff_headers,
    )
    assert enquiry_update.json()["assignee_id"] == staff_id
    assert application_update.json()["reviewer_id"] == staff_id
    assert enquiry_update.json()["first_response_at"] is None
    assert application_update.json()["first_response_at"] is None

    enquiry_response = client.post(
        f"/api/enquiries/{enquiry_id}/first-response", headers=staff_headers
    )
    application_response = client.post(
        f"/api/careers/applications/{application_id}/first-response", headers=staff_headers
    )
    assert enquiry_response.status_code == 200
    assert application_response.status_code == 200
    enquiry_response_data = enquiry_response.json()
    application_response_data = application_response.json()
    assert enquiry_response_data["first_response_at"] is not None
    assert application_response_data["first_response_at"] is not None
    assert enquiry_response_data["first_response_by_id"] == staff_id
    assert application_response_data["first_response_by_id"] == staff_id

    # Recording is idempotent: accidental repeat clicks do not reset the SLA clock or actor.
    repeat_enquiry_response = client.post(
        f"/api/enquiries/{enquiry_id}/first-response", headers=staff_headers
    )
    repeat_application_response = client.post(
        f"/api/careers/applications/{application_id}/first-response", headers=staff_headers
    )
    assert repeat_enquiry_response.json()["first_response_at"] == enquiry_response_data["first_response_at"]
    assert repeat_enquiry_response.json()["first_response_by_id"] == staff_id
    assert repeat_application_response.json()["first_response_at"] == application_response_data["first_response_at"]
    assert repeat_application_response.json()["first_response_by_id"] == staff_id

    bad_assignment = client.put(
        f"/api/enquiries/{enquiry_id}",
        json={"status": "resolved", "assignee_id": inactive_staff_id},
        headers=staff_headers,
    )
    assert bad_assignment.status_code == 400

    clear_assignment = client.put(
        f"/api/enquiries/{enquiry_id}",
        json={"status": "resolved", "assignee_id": None},
        headers=staff_headers,
    )
    assert clear_assignment.status_code == 200
    assert clear_assignment.json()["assignee_id"] is None

    with session_factory() as db:
        assert db.get(models.Enquiry, enquiry_id).status == "resolved"
        persisted_enquiry = db.get(models.Enquiry, enquiry_id)
        persisted_application = db.get(models.Application, application_id)
        assert persisted_enquiry.assignee_id is None
        assert persisted_enquiry.first_response_at is not None
        assert persisted_enquiry.first_response_by_id == staff_id
        assert persisted_application.status == "interviewing"
        assert persisted_application.reviewer_id == staff_id
        assert persisted_application.first_response_at is not None
        assert persisted_application.first_response_by_id == staff_id


def test_owner_management_routes_reject_staff_and_allow_owner(staff_client):
    client, session_factory = staff_client
    with session_factory() as db:
        db.add_all([
            models.AdminUser(
                email="standard-staff@example.com",
                password_hash="not-used-in-this-test",
                name="Standard Staff",
                role="staff",
                is_active=True,
            ),
            models.AdminUser(
                email="owner@example.com",
                password_hash="not-used-in-this-test",
                name="PEGTech Owner",
                role="owner",
                is_active=True,
            ),
        ])
        db.commit()

    payload = {"role": "QA Engineer", "meta": "Remote", "blurb": "Test role description."}
    staff_headers = {
        "X-Pegtech-Auth": issue_token("standard-staff@example.com", typ="staff", role="staff")
    }
    owner_headers = {
        "X-Pegtech-Auth": issue_token("owner@example.com", typ="staff", role="owner")
    }

    assert client.post("/api/careers/roles", json=payload, headers=staff_headers).status_code == 403
    assert client.post("/api/admin/careers/roles", json=payload, headers=staff_headers).status_code == 403

    created_public_route = client.post("/api/careers/roles", json=payload, headers=owner_headers)
    created_admin_route = client.post("/api/admin/careers/roles", json=payload, headers=owner_headers)
    assert created_public_route.status_code == 200
    assert created_admin_route.status_code == 200
    with session_factory() as db:
        assert db.query(models.CareerRole).filter_by(role="QA Engineer").count() == 2


def test_lead_csv_export_is_staff_only_filtered_and_formula_safe(staff_client):
    import csv
    import io

    client, session_factory = staff_client
    with session_factory() as db:
        db.add(models.AdminUser(
            email="staff@example.com", password_hash="not-used-in-this-test",
            name="PEGTech Staff", role="staff", is_active=True,
        ))
        db.add_all([
            models.Lead(name="=HYPERLINK(\"https://bad\")", business_name="Northside HVAC", email="lead@example.com", phone="+1 555 0100", service="Heating", city="Houston", country="US", stage=0, notes="=1+1"),
            models.Lead(name="Other Business", business_name="Southside", email="other@example.com", stage=1),
        ])
        db.commit()

    assert client.get("/api/admin/leads/export").status_code == 401
    token = issue_token("staff@example.com", typ="staff", role="staff")
    headers = {"X-Pegtech-Auth": token}
    response = client.get("/api/admin/leads/export?stage=0&search=Northside", headers=headers)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment; filename=\"pegtech-leads-stage-0.csv\"" in response.headers["content-disposition"]

    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert len(rows) == 1
    assert rows[0]["business_name"] == "Northside HVAC"
    assert rows[0]["name"].startswith("'=HYPERLINK")
    assert rows[0]["notes"] == "'=1+1"
    assert "unsubscribe_token" not in rows[0]

    invalid_stage = client.get("/api/admin/leads/export?stage=5", headers=headers)
    assert invalid_stage.status_code == 422


def test_conversion_report_is_staff_only_aggregated_and_prunes_expired_events(staff_client):
    client, session_factory = staff_client
    with session_factory() as db:
        db.add(models.AdminUser(
            email="analytics-staff@example.com",
            password_hash="not-used-in-this-test",
            name="PEGTech Staff",
            role="staff",
            is_active=True,
        ))
        db.add_all([
            models.SiteConversionEvent(
                event_name="service_cta_click", session_hash="a" * 64, path="/services"
            ),
            models.SiteConversionEvent(
                event_name="booking_success", session_hash="a" * 64, path="/book"
            ),
            models.SiteConversionEvent(
                event_name="service_cta_click", session_hash="b" * 64, path="/services"
            ),
            models.SiteConversionEvent(
                event_name="contact_success",
                session_hash="c" * 64,
                path="/contact",
                created_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=60),
            ),
        ])
        db.commit()

    assert client.get("/api/admin/analytics/conversions").status_code == 401
    staff_token = issue_token("analytics-staff@example.com", typ="staff", role="staff")
    response = client.get(
        "/api/admin/analytics/conversions",
        headers={"X-Pegtech-Auth": staff_token},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["funnel"] == {
        "service_cta_sessions": 2,
        "converted_sessions": 1,
        "conversion_rate_percent": 50.0,
    }
    assert result["events"]["booking_success"] == {"events": 1, "sessions": 1}
    assert "session_hash" not in response.text

    with session_factory() as db:
        assert db.query(models.SiteConversionEvent).filter_by(event_name="contact_success").count() == 0
