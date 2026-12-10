import csv
from hashlib import sha256
import io
from urllib.robotparser import RobotFileParser

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base, get_db
from app.routers import prospecting
from app.security import issue_token
from app.prospecting_crawler import CrawlPolicyError, FetchResponse


@pytest.fixture
def prospecting_app(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(prospecting, "SessionLocal", session_factory)

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app = FastAPI()
    app.include_router(prospecting.router)
    app.dependency_overrides[get_db] = override_get_db
    with session_factory() as db:
        staff = models.AdminUser(email="staff@pegtech.test", password_hash="unused", name="Staff", role="staff", is_active=True)
        owner = models.AdminUser(email="owner@pegtech.test", password_hash="unused", name="Owner", role="owner", is_active=True)
        db.add_all([staff, owner])
        db.commit()
        db.refresh(staff)
        db.refresh(owner)
        staff_id, owner_id = staff.id, owner.id
        segment_specs = [
            ("education-providers", "Education providers", 2),
            ("growing-startups", "Growing startups", 2),
            ("sme-founders", "SME founders", 1),
            ("mobile-first-businesses", "Mobile-first businesses", 2),
            ("smb-saas-founders", "SMB SaaS Founders", 2),
            ("smb-service-firms", "SMB service firms", 1),
        ]
        db.add_all([
            models.ProspectingSegment(
                slug=slug, name=name, description="Test ICP", offer="Test offer", pain_point="Test hypothesis",
                criteria=["Evidence-backed fit"], reference_examples=["Illustrative archetype"],
                target_markets={"pilot": [{"country_code": "NG", "cities": ["Lagos", "Abuja", "Port Harcourt"]}], "future": []},
                priority_rank=priority, status="active",
            )
            for slug, name, priority in segment_specs
        ])
        db.commit()

    staff_headers = {"X-Pegtech-Auth": issue_token("staff@pegtech.test", typ="staff", role="staff")}
    owner_headers = {"X-Pegtech-Auth": issue_token("owner@pegtech.test", typ="staff", role="owner")}
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", False)
    monkeypatch.setattr(prospecting, "check_rate_limit", lambda *_args, **_kwargs: (True, 0))

    with TestClient(app) as client:
        yield client, session_factory, staff_headers, owner_headers, staff_id, owner_id

    Base.metadata.drop_all(engine)
    engine.dispose()


def _source_payload(host="example.com"):
    return {
        "label": "Reviewed directory",
        "origin_url": f"https://{host}",
        "terms_url": f"https://{host}/terms",
        "privacy_policy_url": f"https://{host}/privacy",
    }


def _prospecting_csv(*rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=prospecting.PROSPECTING_CSV_COLUMNS)
    writer.writeheader()
    for row in rows:
        writer.writerow({column: row.get(column, "") for column in prospecting.PROSPECTING_CSV_COLUMNS})
    return stream.getvalue().encode("utf-8")


def _csv_company_row(**overrides):
    return {
        "record_type": "company",
        "company_name": "Acme Digital Ltd",
        "company_domain": "acme.example",
        "website_url": "https://acme.example",
        "industry": "Professional services",
        "city": "Lagos",
        "region": "Lagos",
        "country_code": "NG",
        "source_url": "https://example.com/directory/acme",
        "source_evidence": "The public source lists the company name and website.",
        "segment_slug": "sme-founders",
        **overrides,
    }


def _csv_person_row(**overrides):
    return {
        "record_type": "person",
        "company_name": "Acme Digital Ltd",
        "company_domain": "acme.example",
        "person_name": "Jane Example",
        "job_title": "Founder",
        "email": "jane@acme.example",
        "email_publication_confirmed": "true",
        "email_source_url": "https://example.com/directory/acme",
        "profile_url": "https://example.com/directory/acme/jane",
        "source_url": "https://example.com/directory/acme",
        "source_evidence": "The public page explicitly lists Jane and the email address.",
        **overrides,
    }


def _approval_payload():
    return {
        "public_source_use_permitted": True,
        "terms_reviewed": True,
        "privacy_policy_reviewed": True,
        "permission_basis_evidence": "Terms clause 4 expressly permits this limited directory research use.",
        "terms_review_evidence": "Reviewed the current terms at the recorded terms URL on 2026-10-26.",
        "policy_review_evidence": "Reviewed the privacy notice and documented the permitted processing purpose.",
        "approval_note": "Approved for limited internal review only.",
    }


def _approve_source_policy(client, owner_headers, source_type="public_business_directory"):
    payload = {
        **_approval_payload(),
        "terms_url": "https://example.com/terms",
        "privacy_policy_url": "https://example.com/privacy",
    }
    approved = client.post(
        f"/api/admin/prospecting/source-policies/{source_type}/approve",
        headers=owner_headers,
        json=payload,
    )
    assert approved.status_code == 200, approved.text
    return approved.json()


def _add_approved_source(client, owner_headers, host="example.com"):
    policy = client.get("/api/admin/prospecting/source-policies", headers=owner_headers).json()
    if next(row for row in policy if row["source_type"] == "public_business_directory")["status"] != "approved":
        _approve_source_policy(client, owner_headers)
    created = client.post("/api/admin/prospecting/sources", headers=owner_headers, json=_source_payload(host))
    assert created.status_code == 201, created.text
    source_id = created.json()["id"]
    approved = client.post(
        f"/api/admin/prospecting/sources/{source_id}/approve",
        headers=owner_headers,
        json=_approval_payload(),
    )
    assert approved.status_code == 200, approved.text
    return source_id


def _robots_allow_all():
    parser = RobotFileParser()
    parser.parse(["User-agent: *", "Allow: /"])
    return parser, "available", 0.0


def _record_attempt(db, source, run=None):
    source.last_request_at = prospecting._now()
    if run is not None:
        run.worker_lease_until = prospecting._now() + prospecting.timedelta(seconds=prospecting.SOURCE_LOCK_SECONDS)
        source.crawl_lock_until = run.worker_lease_until
    db.commit()
    db.refresh(source)


def test_native_status_is_internal_and_crawl_is_disabled_by_default(prospecting_app):
    client, _session_factory, staff_headers, *_ = prospecting_app
    response = client.get("/api/admin/prospecting/status", headers=staff_headers)
    assert response.status_code == 200
    assert response.json()["crawl_enabled"] is False
    assert response.json()["provider"] == "PEGTech lead workspace with opt-in company web search"
    assert response.json()["web_search_enabled"] is False
    assert response.json()["web_search_configured"] is False
    assert response.json()["web_search_ready"] is False
    assert response.json()["web_search_supported_providers"] == ["perplexity", "tavily"]
    assert response.json()["automated_outreach"] is False
    assert response.json()["source_count"] == 0
    assert response.json()["suppression_retention_configured"] is False
    assert response.json()["suppression_retention_indefinite"] is False


def test_status_readiness_is_provider_agnostic_but_rejects_unknown_provider(prospecting_app, monkeypatch):
    client, _session_factory, staff_headers, *_ = prospecting_app
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_API_KEY", "unit-test-key")
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_PROVIDER", "tavily")

    tavily_status = client.get("/api/admin/prospecting/status", headers=staff_headers).json()
    assert tavily_status["web_search_ready"] is True
    assert tavily_status["web_search_provider"] == "tavily"

    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_PROVIDER", "unknown-provider")
    unsupported_status = client.get("/api/admin/prospecting/status", headers=staff_headers).json()
    assert unsupported_status["web_search_ready"] is False
    assert "perplexity, tavily" in unsupported_status["web_search_disabled_reason"]


def test_owner_approval_requires_terms_policy_and_permission_evidence(prospecting_app):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    created = client.post("/api/admin/prospecting/sources", headers=staff_headers, json=_source_payload())
    assert created.status_code == 201
    source_id = created.json()["id"]
    assert created.json()["status"] == "pending"

    # Staff may propose a source but cannot approve it.
    denied = client.post(
        f"/api/admin/prospecting/sources/{source_id}/approve",
        headers=staff_headers,
        json=_approval_payload(),
    )
    assert denied.status_code == 403

    missing_confirmation = _approval_payload()
    missing_confirmation["privacy_policy_reviewed"] = False
    rejected = client.post(
        f"/api/admin/prospecting/sources/{source_id}/approve",
        headers=owner_headers,
        json=missing_confirmation,
    )
    assert rejected.status_code == 422
    assert "permission, terms, and privacy/policy" in rejected.text

    policy_payload = {
        **_approval_payload(),
        "terms_url": "https://example.com/terms",
        "privacy_policy_url": "https://example.com/privacy",
    }
    policy_staff_denied = client.post(
        "/api/admin/prospecting/source-policies/public_business_directory/approve",
        headers=staff_headers,
        json=policy_payload,
    )
    assert policy_staff_denied.status_code == 403
    invalid_policy_payload = {**policy_payload, "privacy_policy_reviewed": False}
    invalid_policy = client.post(
        "/api/admin/prospecting/source-policies/public_business_directory/approve",
        headers=owner_headers,
        json=invalid_policy_payload,
    )
    assert invalid_policy.status_code == 422
    assert "source-class approval" in invalid_policy.text.lower()
    policy_approved = client.post(
        "/api/admin/prospecting/source-policies/public_business_directory/approve",
        headers=owner_headers,
        json=policy_payload,
    )
    assert policy_approved.status_code == 200, policy_approved.text
    assert policy_approved.json()["status"] == "approved"
    assert policy_approved.json()["use_permitted"] is True

    approved = client.post(
        f"/api/admin/prospecting/sources/{source_id}/approve",
        headers=owner_headers,
        json=_approval_payload(),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["use_permitted"] is True
    assert approved.json()["approved_by_id"] is not None
    assert [entry["decision"] for entry in approved.json()["review_history"]] == ["approved"]
    approved_record = client.get("/api/admin/prospecting/sources", headers=staff_headers).json()[0]
    assert len(approved_record["review_history"]) == 1
    assert approved_record["review_history"][0]["decision"] == "approved"

    paused = client.post(
        f"/api/admin/prospecting/sources/{source_id}/pause",
        headers=owner_headers,
        json={"note": "Terms changed; pause pending review."},
    )
    assert paused.status_code == 200
    assert paused.json()["status"] == "paused"
    assert paused.json()["use_permitted"] is False
    assert paused.json()["approval_note"] == "Approved for limited internal review only."
    assert paused.json()["decision_note"] == "Terms changed; pause pending review."
    assert [entry["decision"] for entry in paused.json()["review_history"]] == ["paused"]
    history = client.get("/api/admin/prospecting/sources", headers=staff_headers).json()[0]["review_history"]
    assert [entry["decision"] for entry in history] == ["paused", "approved"]


def test_source_registry_rejects_plain_http_private_and_duplicate_hosts(prospecting_app):
    client, _session_factory, staff_headers, *_ = prospecting_app
    http_source = _source_payload()
    http_source["origin_url"] = "http://example.com"
    assert client.post("/api/admin/prospecting/sources", headers=staff_headers, json=http_source).status_code == 422

    private_source = _source_payload("127.0.0.1")
    assert client.post("/api/admin/prospecting/sources", headers=staff_headers, json=private_source).status_code == 422

    created = client.post("/api/admin/prospecting/sources", headers=staff_headers, json=_source_payload())
    assert created.status_code == 201
    duplicate = client.post("/api/admin/prospecting/sources", headers=staff_headers, json=_source_payload())
    assert duplicate.status_code == 409


def test_crawl_stays_disabled_even_for_an_approved_source(prospecting_app, monkeypatch):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    source_id = _add_approved_source(client, owner_headers)
    monkeypatch.setattr(prospecting, "fetch_https", lambda *_args, **_kwargs: pytest.fail("must not fetch when disabled"))
    response = client.post(
        f"/api/admin/prospecting/sources/{source_id}/discover",
        headers=staff_headers,
        json={"page_urls": ["https://example.com/contact"]},
    )
    assert response.status_code == 503
    assert "PEGTECH_PROSPECTING_CRAWL_ENABLED" in response.text


def test_discovery_only_fetches_selected_same_host_pages_and_stages_published_emails(prospecting_app, monkeypatch):
    client, session_factory, staff_headers, owner_headers, *_ = prospecting_app
    source_id = _add_approved_source(client, owner_headers)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    robots_calls = []
    monkeypatch.setattr(prospecting, "load_robots", lambda origin: (robots_calls.append(origin), _robots_allow_all())[1])
    monkeypatch.setattr(prospecting, "wait_between_requests", lambda _delay: None)
    monkeypatch.setattr(prospecting, "_record_request_attempt", _record_attempt)
    page_html = b"""<!doctype html><html><head><title>Acme Directory Page</title>
    <script type="application/ld+json">{"@context":"https://schema.org","@graph":[
    {"@type":"Person","name":"Jane Doe","email":"jane@acme.example","jobTitle":"Founder","worksFor":{"@type":"Organization","name":"Acme Ltd"}},
    {"@type":"Person","name":"Blocked Person","email":"blocked@example.com","jobTitle":"Founder","worksFor":{"@type":"Organization","name":"Acme Ltd"}},
    {"@type":"Organization","name":"Acme Ltd","url":"https://acme.example","description":"Professional services company in Lagos"}
    ]}</script>
    </head><body><a href="mailto:team@example.com">Contact</a>
    <p>blocked@example.com is listed for opt-out testing.</p></body></html>"""
    monkeypatch.setattr(
        prospecting,
        "fetch_https",
        lambda _url, **_kwargs: FetchResponse(
            status=200,
            headers={"content-type": "text/html; charset=utf-8"},
            body=page_html,
        ),
    )

    suppression = client.post(
        "/api/admin/prospecting/suppressions",
        headers=staff_headers,
        json={"email": "blocked@example.com", "reason": "Prior refusal", "evidence": "Contact previously opted out."},
    )
    assert suppression.status_code == 201
    existing_company = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        "company_name": "Acme Ltd",
        "source_urls": ["https://example.com/company/acme"],
        "source_evidence": "The approved directory lists Acme Ltd as a local business.",
    })
    assert existing_company.status_code == 201, existing_company.text
    run_response = client.post(
        f"/api/admin/prospecting/sources/{source_id}/discover",
        headers=staff_headers,
        json={"page_urls": ["https://example.com/contact"]},
    )
    assert run_response.status_code == 202, run_response.text
    queued = run_response.json()
    assert queued["status"] == "queued"
    assert queued["pages_requested"] == 1
    assert queued["pages"] == []
    assert robots_calls == []
    duplicate_run = client.post(
        f"/api/admin/prospecting/sources/{source_id}/discover",
        headers=staff_headers,
        json={"page_urls": ["https://example.com/contact"]},
    )
    assert duplicate_run.status_code == 429
    assert robots_calls == []
    assert prospecting.process_next_discovery_run() is True
    assert robots_calls == ["https://example.com"]
    run = client.get(f"/api/admin/prospecting/runs/{queued['id']}", headers=staff_headers).json()
    assert run["status"] == "complete"
    assert run["pages_requested"] == 1
    assert run["pages_fetched"] == 1
    assert run["companies_staged"] == 0
    assert run["prospects_staged"] == 1
    assert run["suppressed_skipped"] == 1
    assert run["pages"][0]["business_count"] == 1
    assert run["pages"][0]["title"] == "Acme Directory Page"
    assert run["pages"][0]["content_sha256"]
    assert "body" not in run["pages"][0]
    company_history = client.get(
        f"/api/admin/prospecting/events?entity_type=company&entity_id={existing_company.json()['id']}",
        headers=staff_headers,
    ).json()
    assert [event["event_type"] for event in company_history["items"]] == ["source_updated", "created"]

    prospects = client.get("/api/admin/prospecting/prospects", headers=staff_headers).json()
    assert prospects["total"] == 1
    by_email = {item["email"]: item for item in prospects["items"]}
    assert set(by_email) == {"jane@acme.example"}
    assert by_email["jane@acme.example"]["full_name"] == "Jane Doe"
    assert by_email["jane@acme.example"]["job_title"] == "Founder"
    assert by_email["jane@acme.example"]["company_name"] == "Acme Ltd"
    assert by_email["jane@acme.example"]["review_status"] == "pending"
    assert by_email["jane@acme.example"]["email_source_url"] == "https://example.com/contact"
    company_out = client.get("/api/admin/prospecting/companies", headers=staff_headers).json()["items"][0]
    assert company_out["business_email"] == "team@example.com"
    assert company_out["business_email_source_url"] == "https://example.com/contact"
    with session_factory() as db:
        source = db.get(models.ProspectingSource, source_id)
        page = db.query(models.ProspectingSourcePage).filter_by(run_id=run["id"]).one()
        assert source.last_request_at is not None
        assert page.content_sha256 == sha256(page_html).hexdigest()
        assert page.fetch_error is None


def test_auto_staging_does_not_merge_a_phone_into_another_email_identity(prospecting_app):
    from types import SimpleNamespace

    _client, session_factory, _staff_headers, _owner_headers, *_ = prospecting_app
    ada_email = "ada@identity.example"
    phone_owner_email = "bea@identity.example"
    shared_phone = "+234 801 234 5678"
    with session_factory() as db:
        ada = models.Prospect(
            dedupe_key=prospecting._hash_key(f"email:{ada_email}"),
            full_name="Ada Example",
            email=ada_email,
            source_urls=["https://example.com/team/ada"],
            source_evidence="The approved page explicitly publishes Ada's work email.",
            review_status="pending",
            fit_status="pending",
            opted_out=False,
        )
        bea = models.Prospect(
            dedupe_key=prospecting._hash_key(f"email:{phone_owner_email}"),
            full_name="Bea Example",
            email=phone_owner_email,
            phone=shared_phone,
            phone_source_url="https://example.com/team/bea",
            source_urls=["https://example.com/team/bea"],
            source_evidence="The approved page explicitly publishes Bea's work phone.",
            review_status="pending",
            fit_status="pending",
            opted_out=False,
        )
        db.add_all([ada, bea])
        db.commit()
        ada_id, bea_id = ada.id, bea.id

        created, suppressed = prospecting._apply_contact(
            db,
            SimpleNamespace(id=None, created_by_id=None),
            "https://example.com/team/ada",
            "public_business_directory",
            SimpleNamespace(
                full_name="Ada Example",
                email=ada_email,
                phone=shared_phone,
                company_domain=None,
                company_name=None,
                job_title=None,
                profile_url=None,
            ),
            {},
        )
        db.commit()

        assert created is False
        assert suppressed is False
        assert db.query(models.Prospect).count() == 2
        assert db.get(models.Prospect, ada_id).phone == shared_phone
        assert db.get(models.Prospect, bea_id).phone == shared_phone

        created_new_identity, suppressed_new_identity = prospecting._apply_contact(
            db,
            SimpleNamespace(id=None, created_by_id=None),
            "https://example.com/team/new-person",
            "public_business_directory",
            SimpleNamespace(
                full_name="Casey Example",
                email="casey@identity.example",
                phone=shared_phone,
                company_domain=None,
                company_name=None,
                job_title=None,
                profile_url=None,
            ),
            {},
        )
        db.commit()
        casey = db.query(models.Prospect).filter_by(email="casey@identity.example").one()
        assert created_new_identity is True
        assert suppressed_new_identity is False
        assert casey.phone == shared_phone
        assert db.query(models.Prospect).count() == 3

        phone_only_created, phone_only_suppressed = prospecting._apply_contact(
            db,
            SimpleNamespace(id=None, created_by_id=None),
            "https://example.com/team/phone-only",
            "public_business_directory",
            SimpleNamespace(
                full_name="Dev Example",
                email=None,
                phone=shared_phone,
                company_domain=None,
                company_name=None,
                job_title=None,
                profile_url=None,
            ),
            {},
        )
        db.commit()
        phone_only = db.query(models.Prospect).filter_by(full_name="Dev Example").one()
        assert phone_only_created is True
        assert phone_only_suppressed is False
        assert phone_only.phone == shared_phone
        assert db.query(models.Prospect).count() == 4

        repeat_created, _repeat_suppressed = prospecting._apply_contact(
            db,
            SimpleNamespace(id=None, created_by_id=None),
            "https://example.com/team/phone-only-duplicate",
            "public_business_directory",
            SimpleNamespace(
                full_name="Dev Example",
                email=None,
                phone=shared_phone,
                company_domain=None,
                company_name=None,
                job_title=None,
                profile_url=None,
            ),
            {},
        )
        db.commit()
        assert repeat_created is False
        assert db.query(models.Prospect).count() == 4


def test_crawler_does_not_create_a_company_from_person_company_text_alone(prospecting_app, monkeypatch):
    client, session_factory, staff_headers, owner_headers, *_ = prospecting_app
    source_id = _add_approved_source(client, owner_headers)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    monkeypatch.setattr(prospecting, "load_robots", lambda _origin: _robots_allow_all())
    monkeypatch.setattr(prospecting, "wait_between_requests", lambda _delay: None)
    monkeypatch.setattr(prospecting, "_record_request_attempt", _record_attempt)
    page_html = b"""<html><head><title>Directory page</title>
    <script type=\"application/ld+json\">{"@context":"https://schema.org","@type":"Person","name":"Jane Doe","email":"jane@acme.example","worksFor":{"@type":"Organization","name":"Acme Ltd"}}</script>
    </head><body></body></html>"""
    monkeypatch.setattr(prospecting, "fetch_https", lambda *_args, **_kwargs: FetchResponse(
        status=200,
        headers={"content-type": "text/html; charset=utf-8"},
        body=page_html,
    ))
    queued = client.post(
        f"/api/admin/prospecting/sources/{source_id}/discover",
        headers=staff_headers,
        json={"page_urls": ["https://example.com/contact"]},
    )
    assert queued.status_code == 202
    assert prospecting.process_next_discovery_run() is True
    run = client.get(f"/api/admin/prospecting/runs/{queued.json()['id']}", headers=staff_headers).json()
    assert run["status"] == "complete" and run["prospects_staged"] == 1
    with session_factory() as db:
        assert db.query(models.ProspectCompany).count() == 0
        person = db.query(models.Prospect).one()
        assert person.company_id is None
        assert person.company_name == "Acme Ltd"


def test_cross_host_urls_are_rejected_before_any_network_call(prospecting_app, monkeypatch):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    source_id = _add_approved_source(client, owner_headers)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    monkeypatch.setattr(prospecting, "fetch_https", lambda *_args, **_kwargs: pytest.fail("no external fetch expected"))
    response = client.post(
        f"/api/admin/prospecting/sources/{source_id}/discover",
        headers=staff_headers,
        json={"page_urls": ["https://not-example.com/contact"]},
    )
    assert response.status_code == 422
    assert "exact HTTPS hostname" in response.text
    secret_url = client.post(
        f"/api/admin/prospecting/sources/{source_id}/discover",
        headers=staff_headers,
        json={"page_urls": ["https://example.com/contact?token=should-not-be-stored"]},
    )
    assert secret_url.status_code == 422
    assert "secret, personal-data, or search query parameters" in secret_url.text


def test_robots_disallow_records_audit_and_never_fetches_page(prospecting_app, monkeypatch):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    source_id = _add_approved_source(client, owner_headers)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    parser = RobotFileParser()
    parser.parse(["User-agent: *", "Disallow: /private"])
    monkeypatch.setattr(prospecting, "load_robots", lambda _origin: (parser, "available", 0.0))
    monkeypatch.setattr(prospecting, "_record_request_attempt", _record_attempt)
    monkeypatch.setattr(prospecting, "fetch_https", lambda *_args, **_kwargs: pytest.fail("robots disallows this page"))
    response = client.post(
        f"/api/admin/prospecting/sources/{source_id}/discover",
        headers=staff_headers,
        json={"page_urls": ["https://example.com/private/contact"]},
    )
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert prospecting.process_next_discovery_run() is True
    run = client.get(f"/api/admin/prospecting/runs/{response.json()['id']}", headers=staff_headers).json()
    assert run["status"] == "blocked_by_robots"
    assert run["pages_fetched"] == 0
    assert "Disallowed" in run["pages"][0]["fetch_error"]


def test_robots_fetch_failure_fails_closed_without_fetching_pages(prospecting_app, monkeypatch):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    source_id = _add_approved_source(client, owner_headers)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    monkeypatch.setattr(prospecting, "_record_request_attempt", _record_attempt)
    monkeypatch.setattr(prospecting, "load_robots", lambda _origin: (_ for _ in ()).throw(CrawlPolicyError("robots denied or unavailable")))
    monkeypatch.setattr(prospecting, "fetch_https", lambda *_args, **_kwargs: pytest.fail("no page fetch after robots failure"))
    response = client.post(
        f"/api/admin/prospecting/sources/{source_id}/discover",
        headers=staff_headers,
        json={"page_urls": ["https://example.com/contact"]},
    )
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert prospecting.process_next_discovery_run() is True
    run = client.get(f"/api/admin/prospecting/runs/{response.json()['id']}", headers=staff_headers).json()
    assert run["status"] == "blocked"
    assert run["robots_status"] == "blocked"
    assert run["pages"] == []


def test_queued_run_is_blocked_if_crawl_gate_is_disabled_before_worker_claim(prospecting_app, monkeypatch):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    source_id = _add_approved_source(client, owner_headers)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    queued = client.post(
        f"/api/admin/prospecting/sources/{source_id}/discover",
        headers=staff_headers,
        json={"page_urls": ["https://example.com/contact"]},
    )
    assert queued.status_code == 202

    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", False)
    monkeypatch.setattr(prospecting, "load_robots", lambda *_args: pytest.fail("must not fetch after the crawl gate is disabled"))
    assert prospecting.process_next_discovery_run() is True
    run = client.get(f"/api/admin/prospecting/runs/{queued.json()['id']}", headers=staff_headers).json()
    assert run["status"] == "blocked"
    assert "crawl gate is disabled" in run["error"]
    assert run["pages"] == []


def test_expired_worker_lease_fails_run_and_releases_source_lock(prospecting_app):
    _client, session_factory, *_ = prospecting_app
    expired = prospecting._now() - prospecting.timedelta(seconds=10)
    with session_factory() as db:
        source = models.ProspectingSource(
            label="Reviewed directory", origin_url="https://example.com", hostname="example.com",
            use_permitted=True, status="approved", crawl_lock_until=expired,
        )
        db.add(source)
        db.flush()
        run = models.ProspectingDiscoveryRun(
            source_id=source.id, page_urls=["https://example.com/contact"], pages_requested=1,
            status="running", worker_lease_until=expired,
        )
        db.add(run)
        db.commit()
        run_id, source_id = run.id, source.id

    assert prospecting.process_next_discovery_run() is True
    with session_factory() as db:
        run = db.get(models.ProspectingDiscoveryRun, run_id)
        source = db.get(models.ProspectingSource, source_id)
        assert run.status == "failed"
        assert run.worker_lease_until is None
        assert "stopped before this run completed" in run.error
        assert source.crawl_lock_until is None


def test_source_pause_blocks_new_runs_and_source_rejection_is_audited(prospecting_app, monkeypatch):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    source_id = _add_approved_source(client, owner_headers)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    paused = client.post(
        f"/api/admin/prospecting/sources/{source_id}/pause",
        headers=owner_headers,
        json={"note": "Policy review update needed."},
    )
    assert paused.status_code == 200
    blocked = client.post(
        f"/api/admin/prospecting/sources/{source_id}/discover",
        headers=staff_headers,
        json={"page_urls": ["https://example.com/contact"]},
    )
    assert blocked.status_code == 409
    reapprove = client.post(
        f"/api/admin/prospecting/sources/{source_id}/approve",
        headers=owner_headers,
        json=_approval_payload(),
    )
    assert reapprove.status_code == 200
    rejected = client.post(
        f"/api/admin/prospecting/sources/{source_id}/reject",
        headers=owner_headers,
        json={"note": "Current terms do not permit the intended use."},
    )
    assert rejected.status_code == 409
    assert client.get("/api/admin/prospecting/sources", headers=staff_headers).json()[0]["status"] == "approved"


def test_review_and_opt_out_create_a_global_local_suppression(prospecting_app):
    client, session_factory, staff_headers, owner_headers, staff_id, _owner_id = prospecting_app
    _add_approved_source(client, owner_headers)
    with session_factory() as db:
        prospect = models.Prospect(
            dedupe_key=sha256(b"email:person@example.com").hexdigest(),
            full_name="Alex Example",
            email="person@example.com",
            email_source_url="https://example.com/contact",
            source_urls=["https://example.com/contact"],
            source_evidence="Email address was published on this source-approved page; human verification is pending.",
            review_status="pending",
            fit_status="pending",
        )
        db.add(prospect)
        db.commit()
        prospect_id = prospect.id

    missing_note = client.put(
        f"/api/admin/prospecting/prospects/{prospect_id}/review",
        headers=staff_headers,
        json={"review_status": "approved"},
    )
    assert missing_note.status_code == 422

    approved = client.put(
        f"/api/admin/prospecting/prospects/{prospect_id}/review",
        headers=staff_headers,
        json={"review_status": "approved", "review_note": "Verified against source page.", "fit_status": "fit", "fit_score": 90},
    )
    assert approved.status_code == 200
    assert approved.json()["reviewed_by_id"] == staff_id
    assert approved.json()["fit_status"] == "fit"

    opted_out = client.put(
        f"/api/admin/prospecting/prospects/{prospect_id}/review",
        headers=staff_headers,
        json={"opted_out": True, "review_note": "Contact asked PEGTech not to contact them."},
    )
    assert opted_out.status_code == 200
    assert opted_out.json()["opted_out"] is True
    cannot_clear = client.put(
        f"/api/admin/prospecting/prospects/{prospect_id}/review",
        headers=staff_headers,
        json={"opted_out": False},
    )
    assert cannot_clear.status_code == 409
    suppressions = client.get("/api/admin/prospecting/suppressions", headers=staff_headers).json()
    assert suppressions["total"] == 1
    assert suppressions["items"][0]["email"] == "person@example.com"

    duplicate = client.post(
        "/api/admin/prospecting/suppressions",
        headers=staff_headers,
        json={"email": "PERSON@example.com", "reason": "Prior refusal", "evidence": "Recorded refusal in review."},
    )
    assert duplicate.status_code == 201
    assert duplicate.json()["already_present"] is True


def test_suppression_requires_exactly_one_identifier_and_nonblank_evidence(prospecting_app):
    client, _session_factory, staff_headers, *_ = prospecting_app
    no_identifier = client.post(
        "/api/admin/prospecting/suppressions",
        headers=staff_headers,
        json={"reason": "Refusal", "evidence": "User requested suppression."},
    )
    assert no_identifier.status_code == 422
    both_identifiers = client.post(
        "/api/admin/prospecting/suppressions",
        headers=staff_headers,
        json={"email": "person@example.com", "company_domain": "example.com", "reason": "Refusal", "evidence": "User requested suppression."},
    )
    assert both_identifiers.status_code == 422
    whitespace = client.post(
        "/api/admin/prospecting/suppressions",
        headers=staff_headers,
        json={"email": "person@example.com", "reason": "   ", "evidence": "   "},
    )
    assert whitespace.status_code == 422


def test_rate_limit_returns_retry_after(prospecting_app, monkeypatch):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    source_id = _add_approved_source(client, owner_headers)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    monkeypatch.setattr(prospecting, "check_rate_limit", lambda *_args, **_kwargs: (False, 17))
    response = client.post(
        f"/api/admin/prospecting/sources/{source_id}/discover",
        headers=staff_headers,
        json={"page_urls": ["https://example.com/contact"]},
    )
    assert response.status_code == 429
    assert response.headers["retry-after"] == "17"


def test_crawler_rejects_private_ip_resolution(monkeypatch):
    from app import prospecting_crawler

    monkeypatch.setattr(
        prospecting_crawler.socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [(None, None, None, None, ("127.0.0.1", 443))],
    )
    with pytest.raises(prospecting_crawler.CrawlPolicyError):
        prospecting_crawler._public_ip_for("example.com")


@pytest.mark.parametrize("profile_url", [
    "javascript:alert(1)",
    "https://user:password@example.com/profile",
    "https://example.com/profile#private-fragment",
    "https://example.com/profile?email=ada@example.com",
])
def test_profile_url_create_and_review_share_the_public_citation_policy(profile_url):
    from app.schemas import ProspectPersonCreate, ProspectReviewIn
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ProspectPersonCreate(
            full_name="Ada Example",
            email="ada@example.com",
            email_source_url="https://example.com/person",
            email_publication_confirmed=True,
            source_urls=["https://example.com/person"],
            source_evidence="The cited source explicitly publishes the work email.",
            profile_url=profile_url,
        )
    with pytest.raises(ValidationError):
        ProspectReviewIn(profile_url=profile_url)


def test_profile_url_create_and_review_accept_the_same_safe_https_link():
    from app.schemas import ProspectPersonCreate, ProspectReviewIn

    profile_url = "https://profiles.example.com/in/ada-example"
    person = ProspectPersonCreate(
        full_name="Ada Example",
        email="ada@example.com",
        email_source_url="https://example.com/person",
        email_publication_confirmed=True,
        source_urls=["https://example.com/person"],
        source_evidence="The cited source explicitly publishes the work email.",
        profile_url=profile_url,
    )
    reviewed = ProspectReviewIn(profile_url=profile_url)
    assert person.profile_url == reviewed.profile_url == profile_url


def test_empty_and_whitespace_source_reviews_do_not_approve(prospecting_app):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    created = client.post("/api/admin/prospecting/sources", headers=staff_headers, json=_source_payload())
    source_id = created.json()["id"]
    payload = _approval_payload()
    payload["terms_review_evidence"] = "         "
    response = client.post(
        f"/api/admin/prospecting/sources/{source_id}/approve",
        headers=owner_headers,
        json=payload,
    )
    assert response.status_code == 422
    source = client.get("/api/admin/prospecting/sources", headers=staff_headers).json()[0]
    assert source["status"] == "pending"


def test_segments_are_staff_only_and_include_all_six_prioritized_icps(prospecting_app):
    client, _session_factory, staff_headers, *_ = prospecting_app
    assert client.get("/api/admin/prospecting/segments").status_code == 401
    response = client.get("/api/admin/prospecting/segments", headers=staff_headers)
    assert response.status_code == 200
    assert {row["name"] for row in response.json()} == {
        "Education providers", "Growing startups", "SME founders",
        "Mobile-first businesses", "SMB SaaS Founders", "SMB service firms",
    }
    priorities = {row["slug"]: row["priority_rank"] for row in response.json()}
    assert priorities["sme-founders"] == priorities["smb-service-firms"] == 1
    pilot = next(row for row in response.json() if row["slug"] == "sme-founders")["target_markets"]["pilot"][0]
    assert pilot["cities"] == ["Lagos", "Abuja", "Port Harcourt"]


def test_company_record_accepts_safe_unregistered_source_and_keeps_company_separate(prospecting_app):
    client, _session_factory, staff_headers, _owner_headers, staff_id, _owner_id = prospecting_app
    segment_id = next(row["id"] for row in client.get("/api/admin/prospecting/segments", headers=staff_headers).json() if row["slug"] == "sme-founders")
    payload = {
        "company_name": "Sample Services Ltd",
        "segment_id": segment_id,
        "website_url": "https://sample-services.example",
        "industry": "Professional services",
        "city": "Lagos",
        "region": "Lagos",
        "country_code": "NG",
        "source_urls": ["https://example.com/directory/sample-services"],
        "source_evidence": "The listing names the company and states it provides services in Lagos.",
    }
    created = client.post("/api/admin/prospecting/companies", headers=staff_headers, json=payload)
    assert created.status_code == 201, created.text
    company = created.json()
    assert company["company_name"] == "Sample Services Ltd"
    assert company["company_domain"] == "sample-services.example"
    assert company["segment_id"] == segment_id
    assert company["review_status"] == "pending"
    assert company["people_count"] == 0
    assert company["created_by_id"] == staff_id
    history = client.get(
        f"/api/admin/prospecting/events?entity_type=company&entity_id={company['id']}",
        headers=staff_headers,
    )
    assert history.status_code == 200
    assert history.json()["total"] == 1
    created_event = history.json()["items"][0]
    assert created_event["event_type"] == "created"
    assert created_event["actor_id"] == staff_id
    assert created_event["after_state"] == {
        "review_status": "pending", "fit_status": "pending", "fit_score": None, "opted_out": False,
    }
    assert "company_name" not in created_event["after_state"]
    duplicate = client.post("/api/admin/prospecting/companies", headers=staff_headers, json=payload)
    assert duplicate.status_code == 409

    other_public_page = {
        **payload,
        "company_name": "Another Services Ltd",
        "website_url": "https://another-services.example",
        "source_urls": ["https://other.example/directory/company"],
    }
    created_other = client.post("/api/admin/prospecting/companies", headers=staff_headers, json=other_public_page)
    assert created_other.status_code == 201, created_other.text

    listed = client.get("/api/admin/prospecting/companies?segment_id=" + str(segment_id), headers=staff_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 2
    first_company = next(row for row in listed.json()["items"] if row["company_name"] == "Sample Services Ltd")
    assert first_company["source_urls"] == payload["source_urls"]


def test_crm_duplicates_are_skipped_during_discovery_import_and_manual_record_creation(prospecting_app):
    client, session_factory, staff_headers, *_ = prospecting_app
    with session_factory() as db:
        db.add(models.Lead(
            name="Morgan Contact",
            business_name="Northside Barbers",
            email="morgan@northside.example",
            website="https://northside.example",
            city="Lagos",
            country="NG",
        ))
        db.commit()

    crm_company_payload = {
        "company_name": "Northside Barbers",
        "company_domain": "northside.example",
        "city": "Lagos",
        "country_code": "NG",
        "source_urls": ["https://example.com/directory/northside"],
        "source_evidence": "The public listing names the Northside Barbers business in Lagos.",
    }
    duplicate_company = client.post("/api/admin/prospecting/companies", headers=staff_headers, json=crm_company_payload)
    assert duplicate_company.status_code == 409
    assert "CRM" in duplicate_company.json()["detail"]

    unrelated_company = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        "company_name": "Riverside Services Ltd",
        "company_domain": "riverside.example",
        "city": "Lagos",
        "country_code": "NG",
        "source_urls": ["https://example.com/directory/riverside"],
        "source_evidence": "The public listing describes Riverside Services in Lagos.",
    })
    assert unrelated_company.status_code == 201, unrelated_company.text
    duplicate_person = client.post("/api/admin/prospecting/people", headers=staff_headers, json={
        "company_id": unrelated_company.json()["id"],
        "full_name": "Morgan Contact",
        "job_title": "Operations Manager",
        "email": "morgan@northside.example",
        "email_source_url": "https://example.com/team/morgan",
        "email_publication_confirmed": True,
        "source_urls": ["https://example.com/team/morgan"],
        "source_evidence": "The cited page explicitly names the contact and publishes this work email.",
    })
    assert duplicate_person.status_code == 409
    assert "CRM" in duplicate_person.json()["detail"]

    csv_bytes = _prospecting_csv(
        _csv_company_row(company_name="Northside Barbers", company_domain="northside.example", website_url="https://northside.example", city="Lagos"),
        _csv_person_row(company_name="Northside Barbers", company_domain="northside.example", email="morgan@northside.example"),
    )
    preview = client.post(
        "/api/admin/prospecting/imports/preview", headers=staff_headers,
        files={"file": ("crm-duplicates.csv", csv_bytes, "text/csv")},
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["duplicates_to_skip"] == 2
    assert preview.json()["error_count"] == 0
    assert all(row["status"] == "duplicate" for row in preview.json()["rows"])
    committed = client.post(
        "/api/admin/prospecting/imports/commit", headers=staff_headers,
        files={"file": ("crm-duplicates.csv", csv_bytes, "text/csv")},
        data={"preview_token": preview.json()["preview_token"]},
    )
    assert committed.status_code == 200, committed.text
    assert committed.json()["duplicates_skipped"] == 2
    assert committed.json()["companies_imported"] == 0
    assert committed.json()["people_imported"] == 0
    with session_factory() as db:
        assert db.query(models.Lead).count() == 1
        assert db.query(models.ProspectCompany).count() == 1
        assert db.query(models.Prospect).count() == 0


def test_company_business_channels_require_exact_publication_evidence_on_create_and_review(prospecting_app):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    _add_approved_source(client, owner_headers)
    source_url = "https://example.com/company/contact-details"
    base_payload = {
        "company_name": "Published Contact Services Ltd",
        "company_domain": "sample-services.example",
        "website_url": "https://sample-services.example",
        "source_urls": [source_url],
        "source_evidence": "The approved page lists the company and public contact details.",
    }

    missing_confirmation = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        **base_payload,
        "business_email": "office@sample-services.example",
        "business_email_source_url": source_url,
    })
    assert missing_confirmation.status_code == 422

    uncited_contact = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        **base_payload,
        "business_email": "office@sample-services.example",
        "business_email_source_url": "https://example.com/company/other-page",
        "business_email_publication_confirmed": True,
    })
    assert uncited_contact.status_code == 422

    created = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        **base_payload,
        "business_email": "office@sample-services.example",
        "business_email_source_url": source_url,
        "business_email_publication_confirmed": True,
        "business_phone": "+234 801 234 5678",
        "business_phone_source_url": source_url,
        "business_phone_publication_confirmed": True,
    })
    assert created.status_code == 201, created.text
    company = created.json()
    assert company["business_email"] == "office@sample-services.example"
    assert company["business_email_source_url"] == source_url
    assert company["business_phone"] == "+234 801 234 5678"
    assert company["business_phone_source_url"] == source_url
    created_event = client.get(
        f"/api/admin/prospecting/events?entity_type=company&entity_id={company['id']}",
        headers=staff_headers,
    ).json()["items"][0]
    assert {"business_email", "business_email_source_url", "business_phone", "business_phone_source_url"}.issubset(created_event["changed_fields"])
    assert "business_email_publication_confirmed" not in created_event["changed_fields"]

    changed_without_confirmation = client.put(
        f"/api/admin/prospecting/companies/{company['id']}/review",
        headers=staff_headers,
        json={
            "business_email": "sales@sample-services.example",
            "business_email_source_url": source_url,
            "source_urls": [source_url],
        },
    )
    assert changed_without_confirmation.status_code == 422

    changed_with_unlisted_source = client.put(
        f"/api/admin/prospecting/companies/{company['id']}/review",
        headers=staff_headers,
        json={
            "business_email": "sales@sample-services.example",
            "business_email_source_url": "https://example.com/company/other-page",
            "business_email_publication_confirmed": True,
            "source_urls": [source_url],
        },
    )
    assert changed_with_unlisted_source.status_code == 422

    changed = client.put(
        f"/api/admin/prospecting/companies/{company['id']}/review",
        headers=staff_headers,
        json={
            "business_email": "sales@sample-services.example",
            "business_email_source_url": source_url,
            "business_email_publication_confirmed": True,
        },
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["business_email"] == "sales@sample-services.example"

    cleared = client.put(
        f"/api/admin/prospecting/companies/{company['id']}/review",
        headers=staff_headers,
        json={"business_email": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["business_email"] is None
    assert cleared.json()["business_email_source_url"] is None


def test_company_opt_out_suppresses_business_channels_without_duplicate_pending_suppressions(prospecting_app):
    client, session_factory, staff_headers, owner_headers, *_ = prospecting_app
    _add_approved_source(client, owner_headers)
    source_url = "https://example.com/company/shared-contact-details"
    company_response = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        "company_name": "Shared Contact Services Ltd",
        "company_domain": "shared-services.example",
        "business_email": "info@shared-services.example",
        "business_email_source_url": source_url,
        "business_email_publication_confirmed": True,
        "business_phone": "+234 801 234 5678",
        "business_phone_source_url": source_url,
        "business_phone_publication_confirmed": True,
        "source_urls": [source_url],
        "source_evidence": "The page explicitly lists this company and its business contacts.",
    })
    assert company_response.status_code == 201, company_response.text
    company = company_response.json()

    person_response = client.post("/api/admin/prospecting/people", headers=staff_headers, json={
        "company_id": company["id"],
        "full_name": "Ada Example",
        "email": "ada@shared-services.example",
        "email_source_url": source_url,
        "email_publication_confirmed": True,
        "phone": "+234 801 234 5678",
        "phone_source_url": source_url,
        "phone_publication_confirmed": True,
        "source_urls": [source_url],
        "source_evidence": "The page lists Ada and explicitly publishes her work email and phone.",
    })
    assert person_response.status_code == 201, person_response.text

    opted_out = client.put(
        f"/api/admin/prospecting/companies/{company['id']}/review",
        headers=staff_headers,
        json={"opted_out": True, "review_note": "The company requested no further prospecting contact."},
    )
    assert opted_out.status_code == 200, opted_out.text

    suppressions = client.get("/api/admin/prospecting/suppressions?limit=100", headers=staff_headers).json()["items"]
    assert len(suppressions) == 4
    assert {row["email"] for row in suppressions if row["email"]} == {
        "info@shared-services.example", "ada@shared-services.example",
    }
    assert {row["company_domain"] for row in suppressions if row["company_domain"]} == {"shared-services.example"}
    assert {row["phone"] for row in suppressions if row["phone"]} == {"2348012345678"}

    blocked_new_channel = client.put(
        f"/api/admin/prospecting/companies/{company['id']}/review",
        headers=staff_headers,
        json={
            "business_email": "new@shared-services.example",
            "business_email_source_url": source_url,
            "business_email_publication_confirmed": True,
            "source_urls": [source_url],
            "opted_out": True,
        },
    )
    assert blocked_new_channel.status_code == 409

    with session_factory() as db:
        assert db.query(models.ProspectSuppression).count() == 4


def test_person_email_requires_explicit_publication_evidence_and_company_link(prospecting_app):
    client, _session_factory, staff_headers, owner_headers, staff_id, _owner_id = prospecting_app
    _add_approved_source(client, owner_headers)
    segment_id = next(row["id"] for row in client.get("/api/admin/prospecting/segments", headers=staff_headers).json() if row["slug"] == "smb-service-firms")
    company_response = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        "company_name": "Cited Company",
        "segment_id": segment_id,
        "website_url": "https://cited-company.example",
        "industry": "Technology services",
        "city": "Abuja",
        "country_code": "NG",
        "source_urls": ["https://example.com/company/cited"],
        "source_evidence": "The approved directory lists this company and its Abuja location.",
    })
    assert company_response.status_code == 201, company_response.text
    company = company_response.json()

    no_email_source = client.post("/api/admin/prospecting/people", headers=staff_headers, json={
        "company_id": company["id"],
        "full_name": "Ada Example",
        "job_title": "Founder",
        "email": "ada@cited-company.example",
        "email_source_url": "https://example.com/company/cited/person",
        "source_urls": ["https://example.com/company/cited/person"],
        "source_evidence": "The page lists the person and company contact details.",
    })
    assert no_email_source.status_code == 422
    assert "source page" in no_email_source.text

    missing_company = client.post("/api/admin/prospecting/people", headers=staff_headers, json={
        "company_id": 9999,
        "full_name": "Ada Example",
        "email": "ada.missing@cited-company.example",
        "email_source_url": "https://example.com/company/cited/person",
        "email_publication_confirmed": True,
        "source_urls": ["https://example.com/company/cited/person"],
        "source_evidence": "The page explicitly lists the decision-maker and work email.",
    })
    assert missing_company.status_code == 404

    person_payload = {
        "company_id": company["id"],
        "full_name": "Ada Example",
        "job_title": "Founder",
        "email": "ada@cited-company.example",
        "email_source_url": "https://example.com/company/cited/person",
        "email_publication_confirmed": True,
        "source_urls": ["https://example.com/company/cited/person"],
        "source_evidence": "The page lists the person's name, founder title and email address.",
    }
    created = client.post("/api/admin/prospecting/people", headers=staff_headers, json=person_payload)
    assert created.status_code == 201, created.text
    person = created.json()
    assert person["company_id"] == company["id"]
    assert person["company_name"] == company["company_name"]
    assert person["company_city"] == "Abuja"
    assert person["email_source_url"] == person_payload["email_source_url"]
    assert person["review_status"] == "pending"
    assert person["created_by_id"] == staff_id
    person_history = client.get(
        f"/api/admin/prospecting/events?entity_type=person&entity_id={person['id']}",
        headers=staff_headers,
    ).json()
    assert person_history["total"] == 1
    assert person_history["items"][0]["event_type"] == "created"
    assert person_history["items"][0]["actor_id"] == staff_id
    assert person_history["items"][0]["after_state"]["opted_out"] is False
    assert "email" not in person_history["items"][0]["after_state"]

    changed_email_without_attestation = client.put(f"/api/admin/prospecting/people/{person['id']}/review", headers=staff_headers, json={
        "email": "ada.new@cited-company.example",
        "email_source_url": "https://example.com/company/cited/person",
        "source_urls": ["https://example.com/company/cited/person"],
    })
    assert changed_email_without_attestation.status_code == 422
    changed_email_unregistered_host = client.put(f"/api/admin/prospecting/people/{person['id']}/review", headers=staff_headers, json={
        "email": "ada.new@cited-company.example",
        "email_source_url": "https://other.example/person",
        "email_publication_confirmed": True,
        "source_urls": ["https://other.example/person"],
    })
    assert changed_email_unregistered_host.status_code == 200, changed_email_unregistered_host.text
    assert changed_email_unregistered_host.json()["email_source_url"] == "https://other.example/person"

    reviewed = client.put(f"/api/admin/prospecting/people/{person['id']}/review", headers=staff_headers, json={
        "review_status": "approved",
        "review_note": "Verified the name, title and exact published email citation.",
    })
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["review_status"] == "approved"

    company_optout = client.put(f"/api/admin/prospecting/companies/{company['id']}/review", headers=staff_headers, json={
        "opted_out": True,
        "review_note": "The company requested no further contact.",
    })
    assert company_optout.status_code == 200, company_optout.text
    assert company_optout.json()["opted_out"] is True
    people = client.get(f"/api/admin/prospecting/people?company_id={company['id']}", headers=staff_headers).json()
    assert people["items"][0]["opted_out"] is True
    suppressions = client.get("/api/admin/prospecting/suppressions", headers=staff_headers).json()["items"]
    assert any(row["company_domain"] == "cited-company.example" for row in suppressions)
    assert any(row["email"] == "ada.new@cited-company.example" for row in suppressions)


def test_paused_source_blocks_new_evidence_and_company_approval(prospecting_app):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    source_id = _add_approved_source(client, owner_headers)
    company_response = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        "company_name": "Paused-source company",
        "source_urls": ["https://example.com/company/paused"],
        "source_evidence": "The page lists this company and a public business description.",
    })
    assert company_response.status_code == 201, company_response.text
    company = company_response.json()
    paused = client.post(f"/api/admin/prospecting/sources/{source_id}/pause", headers=owner_headers, json={"note": "Re-review required before further use."})
    assert paused.status_code == 200
    blocked_new_evidence = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        "company_name": "New paused-source company",
        "source_urls": ["https://example.com/company/new-after-pause"],
        "source_evidence": "A page from the paused host lists another public business.",
    })
    assert blocked_new_evidence.status_code == 409
    review = client.put(f"/api/admin/prospecting/companies/{company['id']}/review", headers=staff_headers, json={
        "review_status": "approved",
        "review_note": "Company data checked.",
    })
    assert review.status_code == 409


def test_company_domain_suppression_blocks_people_and_qualification(prospecting_app):
    client, session_factory, staff_headers, owner_headers, *_ = prospecting_app
    _add_approved_source(client, owner_headers)
    source_url = "https://example.com/company/restricted"
    company_response = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        "company_name": "Restricted Domain Company",
        "company_domain": "restricted.example",
        "source_urls": [source_url],
        "source_evidence": "The approved directory lists this company and its website domain.",
    })
    assert company_response.status_code == 201, company_response.text
    company = company_response.json()

    person_response = client.post("/api/admin/prospecting/people", headers=staff_headers, json={
        "company_id": company["id"],
        "full_name": "Existing Decision Maker",
        "email": "decision-maker@restricted.example",
        "email_source_url": source_url,
        "email_publication_confirmed": True,
        "source_urls": [source_url],
        "source_evidence": "The approved directory lists this person and explicitly publishes the work email.",
    })
    assert person_response.status_code == 201, person_response.text
    person = person_response.json()
    # Exercise the linked-company lookup for older records that lack a copied domain.
    with session_factory() as db:
        stored_person = db.get(models.Prospect, person["id"])
        stored_person.company_domain = None
        db.commit()

    suppression = client.post("/api/admin/prospecting/suppressions", headers=staff_headers, json={
        "company_domain": "restricted.example",
        "reason": "Company-level suppression",
        "evidence": "PEGTech recorded a request not to prospect this company domain.",
    })
    assert suppression.status_code == 201, suppression.text
    existing_person = client.get(
        f"/api/admin/prospecting/people?company_id={company['id']}", headers=staff_headers
    ).json()["items"][0]
    assert existing_person["opted_out"] is True
    assert client.get(
        f"/api/admin/prospecting/events?entity_type=company&entity_id={company['id']}",
        headers=staff_headers,
    ).json()["items"][0]["event_type"] == "suppressed"
    assert client.get(
        f"/api/admin/prospecting/events?entity_type=person&entity_id={person['id']}",
        headers=staff_headers,
    ).json()["items"][0]["event_type"] == "suppressed"

    new_person = client.post("/api/admin/prospecting/people", headers=staff_headers, json={
        "company_id": company["id"],
        "full_name": "New Decision Maker",
        "email": "new.person@restricted.example",
        "email_source_url": source_url,
        "email_publication_confirmed": True,
        "source_urls": [source_url],
        "source_evidence": "The approved directory explicitly publishes this other person's work email.",
    })
    assert new_person.status_code == 409
    assert "opted out" in new_person.text

    company_approval = client.put(f"/api/admin/prospecting/companies/{company['id']}/review", headers=staff_headers, json={
        "review_status": "approved",
        "review_note": "Reviewed the source and company record.",
    })
    assert company_approval.status_code == 409
    assert "suppression ledger" in company_approval.text

    with session_factory() as db:
        unlinked = models.Prospect(
            dedupe_key=sha256(b"person:unlinked:restricted").hexdigest(),
            full_name="Unlinked Decision Maker",
            source_urls=[source_url],
            source_evidence="The approved directory lists this person and company relationship.",
            review_status="pending",
            fit_status="pending",
            opted_out=False,
        )
        db.add(unlinked)
        db.commit()
        unlinked_id = unlinked.id

    company_link = client.put(
        f"/api/admin/prospecting/people/{unlinked_id}/review",
        headers=staff_headers,
        json={"company_id": company["id"]},
    )
    assert company_link.status_code == 409

    stored_domain = client.put(
        f"/api/admin/prospecting/people/{unlinked_id}/review",
        headers=staff_headers,
        json={"company_domain": "restricted.example"},
    )
    assert stored_domain.status_code == 409


def test_csv_import_preview_is_atomic_provenance_checked_and_human_review_only(prospecting_app):
    client, session_factory, staff_headers, _owner_headers, staff_id, _owner_id = prospecting_app
    # A person row may precede the company row in the file; the importer plans
    # companies first, but does not create a company from a person's text alone.
    raw_csv = _prospecting_csv(_csv_person_row(), _csv_company_row())

    template = client.get("/api/admin/prospecting/imports/template", headers=staff_headers)
    assert template.status_code == 200
    assert "record_type" in template.text and "email_publication_confirmed" in template.text
    assert client.get("/api/admin/prospecting/imports/template").status_code == 401

    preview = client.post(
        "/api/admin/prospecting/imports/preview",
        headers=staff_headers,
        files={"file": ("prospects.csv", raw_csv, "text/csv")},
    )
    assert preview.status_code == 200, preview.text
    preview_data = preview.json()
    assert preview_data["total_rows"] == 2
    assert preview_data["companies_to_import"] == 1
    assert preview_data["people_to_import"] == 1
    assert preview_data["error_count"] == 0
    assert preview_data["preview_token"]
    assert all(row["status"] == "ready" for row in preview_data["rows"])
    with session_factory() as db:
        assert db.query(models.ProspectCompany).count() == 0
        assert db.query(models.Prospect).count() == 0

    changed_csv = raw_csv.replace(b"The public source", b"The public source ", 1)
    changed = client.post(
        "/api/admin/prospecting/imports/commit",
        headers=staff_headers,
        files={"file": ("prospects.csv", changed_csv, "text/csv")},
        data={"preview_token": preview_data["preview_token"]},
    )
    assert changed.status_code == 409

    committed = client.post(
        "/api/admin/prospecting/imports/commit",
        headers=staff_headers,
        files={"file": ("prospects.csv", raw_csv, "text/csv")},
        data={"preview_token": preview_data["preview_token"]},
    )
    assert committed.status_code == 200, committed.text
    assert committed.json() == {
        "total_rows": 2,
        "companies_imported": 1,
        "people_imported": 1,
        "duplicates_skipped": 0,
    }
    with session_factory() as db:
        company = db.query(models.ProspectCompany).one()
        person = db.query(models.Prospect).one()
        assert company.review_status == "pending" and company.fit_status == "pending"
        assert person.review_status == "pending" and person.fit_status == "pending"
        assert person.company_id == company.id
        assert person.email == "jane@acme.example"
        assert person.email_source_url == "https://example.com/directory/acme"
        assert company.created_by_id == staff_id and person.created_by_id == staff_id
        events = db.query(models.ProspectingRecordEvent).order_by(models.ProspectingRecordEvent.id).all()
        assert [event.event_type for event in events] == ["created", "created"]
        assert all(event.actor_id == staff_id for event in events)

    repeated_preview = client.post(
        "/api/admin/prospecting/imports/preview",
        headers=staff_headers,
        files={"file": ("prospects.csv", raw_csv, "text/csv")},
    )
    assert repeated_preview.status_code == 200
    assert repeated_preview.json()["duplicates_to_skip"] == 2
    repeated_commit = client.post(
        "/api/admin/prospecting/imports/commit",
        headers=staff_headers,
        files={"file": ("prospects.csv", raw_csv, "text/csv")},
        data={"preview_token": repeated_preview.json()["preview_token"]},
    )
    assert repeated_commit.status_code == 200
    assert repeated_commit.json()["companies_imported"] == 0
    assert repeated_commit.json()["people_imported"] == 0
    assert repeated_commit.json()["duplicates_skipped"] == 2


def test_csv_import_deduplicates_company_rows_and_links_people_without_domain(prospecting_app):
    client, session_factory, staff_headers, owner_headers, *_ = prospecting_app
    _add_approved_source(client, owner_headers)
    company = _csv_company_row(company_domain="", website_url="")
    person = _csv_person_row(company_domain="", email="", email_publication_confirmed="", email_source_url="")
    raw_csv = _prospecting_csv(company, company, person)
    preview = client.post(
        "/api/admin/prospecting/imports/preview", headers=staff_headers,
        files={"file": ("duplicates.csv", raw_csv, "text/csv")},
    )
    assert preview.status_code == 200, preview.text
    data = preview.json()
    assert data["companies_to_import"] == 1
    assert data["people_to_import"] == 1
    assert data["duplicates_to_skip"] == 1
    assert data["error_count"] == 0

    committed = client.post(
        "/api/admin/prospecting/imports/commit", headers=staff_headers,
        files={"file": ("duplicates.csv", raw_csv, "text/csv")},
        data={"preview_token": data["preview_token"]},
    )
    assert committed.status_code == 200, committed.text
    assert committed.json()["companies_imported"] == 1
    assert committed.json()["people_imported"] == 1
    assert committed.json()["duplicates_skipped"] == 1
    with session_factory() as db:
        company_record = db.query(models.ProspectCompany).one()
        person_record = db.query(models.Prospect).one()
        assert person_record.company_id == company_record.id
        assert person_record.email is None


def test_csv_import_accepts_safe_unregistered_sources_but_checks_attestation_and_company_links(prospecting_app):
    client, session_factory, staff_headers, *_ = prospecting_app

    flexible_source = _prospecting_csv(_csv_company_row(source_url="https://other.example/listing"))
    response = client.post(
        "/api/admin/prospecting/imports/preview", headers=staff_headers,
        files={"file": ("flexible-source.csv", flexible_source, "text/csv")},
    )
    assert response.status_code == 200
    assert response.json()["error_count"] == 0
    assert response.json()["preview_token"] is not None
    assert response.json()["rows"][0]["status"] == "ready"

    bad_attestation = _prospecting_csv(_csv_company_row(), _csv_person_row(email_publication_confirmed="false"))
    response = client.post(
        "/api/admin/prospecting/imports/preview", headers=staff_headers,
        files={"file": ("unattested.csv", bad_attestation, "text/csv")},
    )
    assert response.status_code == 200
    assert response.json()["error_count"] == 1
    assert response.json()["preview_token"] is None

    orphan_person = _prospecting_csv(_csv_person_row(company_name="Unregistered Company", company_domain="unregistered.example"))
    response = client.post(
        "/api/admin/prospecting/imports/preview", headers=staff_headers,
        files={"file": ("orphan.csv", orphan_person, "text/csv")},
    )
    assert response.status_code == 200
    assert response.json()["error_count"] == 1
    assert "does not create one" in response.json()["rows"][0]["messages"][0]
    with session_factory() as db:
        assert db.query(models.ProspectCompany).count() == 0
        assert db.query(models.Prospect).count() == 0


def test_csv_import_suppression_blocks_company_and_person_rows(prospecting_app):
    client, session_factory, staff_headers, owner_headers, *_ = prospecting_app
    _add_approved_source(client, owner_headers)
    suppression = client.post("/api/admin/prospecting/suppressions", headers=staff_headers, json={
        "company_domain": "acme.example",
        "reason": "No prospecting",
        "evidence": "The company asked PEGTech not to prospect this domain.",
    })
    assert suppression.status_code == 201
    raw_csv = _prospecting_csv(_csv_company_row(), _csv_person_row())
    preview = client.post(
        "/api/admin/prospecting/imports/preview", headers=staff_headers,
        files={"file": ("suppressed.csv", raw_csv, "text/csv")},
    )
    assert preview.status_code == 200
    assert preview.json()["error_count"] == 2
    assert preview.json()["preview_token"] is None
    with session_factory() as db:
        assert db.query(models.ProspectCompany).count() == 0
        assert db.query(models.Prospect).count() == 0


def test_prospecting_csv_parser_is_bounded_and_rejects_unknown_columns():
    from app.prospecting_csv import MAX_PROSPECTING_CSV_BYTES, ProspectingCSVFileError, parse_prospecting_csv

    with pytest.raises(ProspectingCSVFileError, match="UTF-8"):
        parse_prospecting_csv(bytes([0xff, 0xfe]))
    with pytest.raises(ProspectingCSVFileError, match="unsupported columns"):
        parse_prospecting_csv(b"record_type,source_url,source_evidence,phone\\n")
    with pytest.raises(ProspectingCSVFileError, match="1 MB"):
        parse_prospecting_csv(b"x" * (MAX_PROSPECTING_CSV_BYTES + 1))


def test_business_discovery_returns_fit_reason_for_approved_catalog_results(prospecting_app, monkeypatch):
    from app.prospecting_web_search import SearchResult

    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    _add_approved_source(client, owner_headers)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_PROVIDER", "tavily")
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_API_KEY", "unit-test-key")
    monkeypatch.setattr(prospecting, "plan_business_queries", lambda **_kwargs: (["Lagos barbershops"], True))
    monkeypatch.setattr(prospecting, "search_company_web", lambda *_args: [
        SearchResult(
            title="Northside Barbers",
            url="https://example.com/business/northside-barbers",
            domain="example.com",
            snippet="A barbershop serving customers in Lagos.",
        ),
    ])
    monkeypatch.setattr(
        prospecting,
        "score_business_results",
        lambda **_kwargs: ({1: {"fit_score": 77, "fit_reason": "The page identifies a barbershop serving Lagos."}}, {1}, True),
    )

    response = client.post("/api/admin/prospecting/businesses/discover", headers=staff_headers, json={
        "business_type": "barbershops",
        "market": "Lagos, Nigeria",
        "country_code": "NG",
        "service_need": "online bookings",
        "max_results": 6,
    })
    assert response.status_code == 202, response.text
    result = response.json()["results"][0]
    assert result["fit_score"] == 77
    assert result["fit_reason"] == "The page identifies a barbershop serving Lagos."
    assert result["queued_for_inspection"] is True
    assert response.json()["queued_page_count"] == 1


def test_flexible_business_discovery_uses_public_results_without_manual_host_approval(prospecting_app, monkeypatch):
    from app.prospecting_web_search import SearchResult

    client, session_factory, staff_headers, *_ = prospecting_app
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_PROVIDER", "tavily")
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_API_KEY", "unit-test-key")
    monkeypatch.setattr(prospecting, "plan_business_queries", lambda **_kwargs: (["Lagos barbershops"], False))
    monkeypatch.setattr(prospecting, "search_company_web", lambda *_args: [
        SearchResult(
            title="Northside Barbers",
            url="https://northside.example/contact",
            domain="northside.example",
            snippet="A barbershop serving customers in Lagos.",
        ),
    ])
    monkeypatch.setattr(
        prospecting,
        "score_business_results",
        lambda **_kwargs: ({1: {"fit_score": 77, "fit_reason": "The result describes a Lagos barbershop."}}, {1}, True),
    )

    response = client.post("/api/admin/prospecting/businesses/discover", headers=staff_headers, json={
        "business_type": "barbershops",
        "market": "Lagos, Nigeria",
        "country_code": "NG",
        "max_results": 6,
    })
    assert response.status_code == 202, response.text
    data = response.json()
    assert data["source_mode"] == "flexible"
    assert data["approved_catalog_result_count"] == 0
    assert data["eligible_result_count"] == 1
    assert data["unapproved_source_result_count"] == 1
    assert data["queued_page_count"] == 1
    assert data["results"][0]["source_status"] == "auto_discovered"
    assert data["results"][0]["queued_for_inspection"] is True
    monkeypatch.setattr(prospecting, "load_robots", lambda _origin: _robots_allow_all())
    monkeypatch.setattr(prospecting, "wait_between_requests", lambda _delay: None)
    monkeypatch.setattr(prospecting, "_record_request_attempt", _record_attempt)
    page_html = b"""<!doctype html><html><head><title>Northside Barbers</title>
    <script type=\"application/ld+json\">{"@context":"https://schema.org","@type":"Barbershop","name":"Northside Barbers","url":"https://northside.example/contact","description":"A barbershop serving Lagos customers."}</script>
    </head><body></body></html>"""
    monkeypatch.setattr(prospecting, "fetch_https", lambda *_args, **_kwargs: FetchResponse(
        status=200,
        headers={"content-type": "text/html; charset=utf-8"},
        body=page_html,
    ))
    assert prospecting.process_next_discovery_run() is True
    run_data = client.get(f"/api/admin/prospecting/runs/{data['runs'][0]['id']}", headers=staff_headers).json()
    assert run_data["status"] == "complete"
    assert run_data["pages_fetched"] == 1
    assert run_data["companies_staged"] == 1
    with session_factory() as db:
        source = db.query(models.ProspectingSource).filter_by(hostname="northside.example").one()
        run = db.query(models.ProspectingDiscoveryRun).one()
        company = db.query(models.ProspectCompany).one()
        assert source.status == "auto_discovered"
        assert source.approved_by_id is None
        assert source.use_permitted is False
        assert run.search_context["source_mode"] == "flexible"
        assert company.review_status == "pending"
        assert company.source_urls == ["https://northside.example/contact"]


def test_business_discovery_deduplicates_against_the_existing_crm(prospecting_app, monkeypatch):
    from app.prospecting_web_search import SearchResult

    client, session_factory, staff_headers, *_ = prospecting_app
    with session_factory() as db:
        db.add(models.Lead(
            name="Morgan Contact",
            business_name="Northside Barbers",
            email="morgan@northside.example",
            website="https://northside.example",
            city="Lagos",
            country="NG",
        ))
        db.commit()

    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_PROVIDER", "tavily")
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_API_KEY", "unit-test-key")
    monkeypatch.setattr(prospecting, "plan_business_queries", lambda **_kwargs: (["Lagos barbershops"], False))
    monkeypatch.setattr(prospecting, "search_company_web", lambda *_args: [SearchResult(
        title="Northside Barbers",
        url="https://northside.example/about",
        domain="northside.example",
        snippet="A barbershop serving customers in Lagos.",
    )])
    monkeypatch.setattr(prospecting, "score_business_results", lambda **_kwargs: ({}, {1}, False))
    response = client.post("/api/admin/prospecting/businesses/discover", headers=staff_headers, json={
        "business_type": "barbershops", "market": "Lagos", "country_code": "NG", "max_results": 6,
    })
    assert response.status_code == 202, response.text
    run_id = response.json()["runs"][0]["id"]

    monkeypatch.setattr(prospecting, "load_robots", lambda _origin: _robots_allow_all())
    monkeypatch.setattr(prospecting, "wait_between_requests", lambda _delay: None)
    monkeypatch.setattr(prospecting, "_record_request_attempt", _record_attempt)
    page_html = b'''<!doctype html><html><head><title>Northside Barbers</title>
    <script type="application/ld+json">{"@context":"https://schema.org","@type":"Barbershop","name":"Northside Barbers","url":"https://northside.example","description":"A Lagos barbershop offering walk-in services."}</script>
    </head><body></body></html>'''
    monkeypatch.setattr(prospecting, "fetch_https", lambda *_args, **_kwargs: FetchResponse(
        status=200, headers={"content-type": "text/html; charset=utf-8"}, body=page_html,
    ))
    assert prospecting.process_next_discovery_run() is True
    run = client.get(f"/api/admin/prospecting/runs/{run_id}", headers=staff_headers).json()
    assert run["status"] == "complete"
    assert run["companies_staged"] == 0
    assert run["duplicates_skipped"] == 1
    with session_factory() as db:
        assert db.query(models.ProspectCompany).count() == 0
        assert db.query(models.Prospect).count() == 0
        assert db.query(models.Lead).count() == 1


def test_approved_only_business_discovery_keeps_host_allowlist_optional_mode(prospecting_app, monkeypatch):
    from app.prospecting_web_search import SearchResult

    client, session_factory, staff_headers, *_ = prospecting_app
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_PROVIDER", "tavily")
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_API_KEY", "unit-test-key")
    monkeypatch.setattr(prospecting, "plan_business_queries", lambda **_kwargs: (["Lagos barbershops"], False))
    monkeypatch.setattr(prospecting, "search_company_web", lambda *_args: [
        SearchResult(
            title="Northside Barbers",
            url="https://northside.example/contact",
            domain="northside.example",
            snippet="A barbershop serving customers in Lagos.",
        ),
    ])
    monkeypatch.setattr(prospecting, "score_business_results", lambda **_kwargs: ({}, set(), False))

    response = client.post("/api/admin/prospecting/businesses/discover", headers=staff_headers, json={
        "business_type": "barbershops",
        "market": "Lagos, Nigeria",
        "country_code": "NG",
        "source_mode": "approved_only",
        "max_results": 6,
    })
    assert response.status_code == 202, response.text
    data = response.json()
    assert data["source_mode"] == "approved_only"
    assert data["eligible_result_count"] == 0
    assert data["unapproved_source_result_count"] == 1
    assert data["queued_page_count"] == 0
    with session_factory() as db:
        assert db.query(models.ProspectingSource).count() == 0
        assert db.query(models.ProspectingDiscoveryRun).count() == 0


def test_flexible_discovery_still_blocks_an_explicitly_paused_source_class(prospecting_app, monkeypatch):
    from app.prospecting_web_search import SearchResult

    client, session_factory, staff_headers, owner_headers, *_ = prospecting_app
    _approve_source_policy(client, owner_headers, "public_business_directory")
    paused = client.post(
        "/api/admin/prospecting/source-policies/public_business_directory/pause",
        headers=owner_headers,
        json={"note": "Explicitly paused pending a source-class policy review."},
    )
    assert paused.status_code == 200, paused.text

    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_CRAWL_ENABLED", True)
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_PROVIDER", "tavily")
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_API_KEY", "unit-test-key")
    monkeypatch.setattr(prospecting, "plan_business_queries", lambda **_kwargs: (["Lagos barbershops"], False))
    monkeypatch.setattr(prospecting, "search_company_web", lambda *_args: [
        SearchResult(
            title="Lagos Business Directory",
            url="https://directory.example/barbershops",
            domain="directory.example",
            snippet="Public directory listings of barbershops serving Lagos.",
        ),
    ])
    monkeypatch.setattr(prospecting, "score_business_results", lambda **_kwargs: ({}, set(), False))

    response = client.post("/api/admin/prospecting/businesses/discover", headers=staff_headers, json={
        "business_type": "barbershops",
        "market": "Lagos, Nigeria",
        "country_code": "NG",
        "max_results": 6,
    })
    assert response.status_code == 202, response.text
    data = response.json()
    assert data["source_mode"] == "flexible"
    assert data["queued_page_count"] == 0
    assert data["unsafe_or_blocked_url_count"] == 1
    with session_factory() as db:
        assert db.query(models.ProspectingSource).filter_by(hostname="directory.example").count() == 0
        assert db.query(models.ProspectingDiscoveryRun).count() == 0


def test_web_search_is_staff_only_opt_in_and_results_are_transient(prospecting_app, monkeypatch):
    from app.prospecting_web_search import SearchResult

    client, session_factory, staff_headers, _owner_headers, *_ = prospecting_app
    segment_id = next(
        row["id"] for row in client.get("/api/admin/prospecting/segments", headers=staff_headers).json()
        if row["slug"] == "sme-founders"
    )
    payload = {
        "research_mode": "prospects",
        "segment_id": segment_id,
        "market": "Lagos, Nigeria",
        "country_code": "NG",
        "focus": "professional service firms",
        "max_results": 8,
    }
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED", False)
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_API_KEY", "")
    denied = client.post("/api/admin/prospecting/research/search", headers=staff_headers, json=payload)
    assert denied.status_code == 503

    no_auth = client.post("/api/admin/prospecting/research/search", json=payload)
    assert no_auth.status_code == 401

    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_API_KEY", "unit-test-key")
    monkeypatch.setattr(prospecting, "plan_company_queries", lambda **_kwargs: (["Lagos service companies"], True))
    monkeypatch.setattr(prospecting, "search_company_web", lambda *_args: [
        SearchResult(
            title="Example Services Ltd",
            url="https://example.com/about",
            domain="example.com",
            snippet="A business services company in Lagos.",
        ),
    ])
    monkeypatch.setattr(prospecting, "score_company_results", lambda **_kwargs: ({1: {"fit_score": 82, "fit_reason": "The page describes business services."}}, True))

    response = client.post("/api/admin/prospecting/research/search", headers=staff_headers, json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["research_mode"] == "prospects"
    assert response.json()["results_saved"] is False
    assert response.json()["results"][0]["fit_score"] == 82
    with session_factory() as db:
        assert db.query(models.ProspectCompany).count() == 0
        assert db.query(models.Prospect).count() == 0


def test_company_and_competitor_research_does_not_require_an_icp_or_stage_results(prospecting_app, monkeypatch):
    from app.prospecting_web_search import SearchResult

    client, session_factory, staff_headers, *_ = prospecting_app
    monkeypatch.setattr(prospecting, "PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED", True)
    monkeypatch.setattr(prospecting, "PROSPECTING_SEARCH_API_KEY", "unit-test-key")
    monkeypatch.setattr(prospecting, "plan_company_research_queries", lambda **kwargs: [f"{kwargs['company_name']} competitors in Lagos"])
    monkeypatch.setattr(prospecting, "plan_company_queries", lambda **_kwargs: pytest.fail("ICP planning is not used for competitor research"))
    monkeypatch.setattr(prospecting, "search_company_web", lambda *_args: [
        SearchResult(
            title="Market Alternatives",
            url="https://example.com/alternatives",
            domain="example.com",
            snippet="A company comparison page.",
        ),
    ])
    monkeypatch.setattr(prospecting, "score_company_results", lambda **_kwargs: pytest.fail("Prospect fit triage is not used for competitor research"))

    response = client.post("/api/admin/prospecting/research/search", headers=staff_headers, json={
        "research_mode": "competitors",
        "company_name": "Example Analytics",
        "market": "Lagos, Nigeria",
        "country_code": "NG",
        "max_results": 8,
    })
    assert response.status_code == 200, response.text
    assert response.json()["research_mode"] == "competitors"
    assert response.json()["segment_id"] is None
    assert response.json()["query_planned_by_ai"] is False
    assert response.json()["results_scored_by_ai"] is False
    assert response.json()["results_saved"] is False
    assert "transient" in response.json()["notice"].lower()
    with session_factory() as db:
        assert db.query(models.ProspectCompany).count() == 0

    invalid_person_lookup = client.post("/api/admin/prospecting/research/search", headers=staff_headers, json={
        "research_mode": "competitors",
        "company_name": "Example Analytics",
        "market": "Lagos, Nigeria",
        "focus": "find decision makers and email addresses",
    })
    assert invalid_person_lookup.status_code == 422


def test_generated_drafts_require_review_and_only_save_an_unscheduled_local_draft(prospecting_app, monkeypatch):
    client, session_factory, staff_headers, owner_headers, *_ = prospecting_app
    _add_approved_source(client, owner_headers)
    source_url = "https://example.com/draft/company"
    created = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        "company_name": "Draft Ready Services Ltd",
        "company_domain": "draft-ready.example",
        "website_url": "https://draft-ready.example",
        "business_email": "hello@draft-ready.example",
        "business_email_source_url": source_url,
        "business_email_publication_confirmed": True,
        "source_urls": [source_url],
        "source_evidence": "The cited page lists the business, its booking workflow, and the published business inbox.",
    })
    assert created.status_code == 201, created.text
    company = created.json()

    premature = client.post("/api/admin/prospecting/drafts/generate", headers=staff_headers, json={
        "entity_type": "company", "entity_id": company["id"], "channel": "email",
    })
    assert premature.status_code == 409

    reviewed = client.put(f"/api/admin/prospecting/companies/{company['id']}/review", headers=staff_headers, json={
        "review_status": "approved",
        "review_note": "Verified the cited business page and published work inbox.",
        "fit_status": "fit",
        "fit_score": 82,
        "fit_notes": "The public page describes online appointments; web development is a hypothesis to validate.",
        "recommended_offer": "web_development",
    })
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["recommended_offer"] == "web_development"
    assert reviewed.json()["research_evidence"] == []

    calls = []
    def fake_generate(**kwargs):
        calls.append(kwargs)
        return {"subject": "An idea for Draft Ready Services", "body": "A reviewed draft only.", "ai_provider": None}
    monkeypatch.setattr(prospecting, "generate_cold_email_draft", fake_generate)

    response = client.post("/api/admin/prospecting/drafts/generate", headers=staff_headers, json={
        "entity_type": "company", "entity_id": company["id"], "channel": "email",
    })
    assert response.status_code == 201, response.text
    draft = response.json()
    assert draft["activity_type"] == "draft"
    assert draft["status"] == "draft"
    assert draft["channel"] == "email"
    assert draft["due_at"] is None
    assert draft["recipient"] == "hello@draft-ready.example"
    assert draft["automated_outreach"] is False
    assert draft["body_text"] == "A reviewed draft only."
    assert calls[0]["recommended_offer"] == "web_development"
    assert calls[0]["source_urls"] == [source_url]
    history = client.get(
        f"/api/admin/prospecting/activities?entity_type=company&entity_id={company['id']}",
        headers=staff_headers,
    )
    assert history.status_code == 200
    assert [item["id"] for item in history.json()["items"]] == [draft["id"]]
    with session_factory() as db:
        assert db.query(models.CampaignSend).count() == 0
        saved = db.get(models.ProspectingActivity, draft["id"])
        assert saved.status == "draft"
        assert saved.due_at is None

    unqualified = client.put(f"/api/admin/prospecting/companies/{company['id']}/review", headers=staff_headers, json={
        "review_status": "pending", "fit_status": "pending",
    })
    assert unqualified.status_code == 200, unqualified.text
    archived = client.put(f"/api/admin/prospecting/activities/{draft['id']}", headers=staff_headers, json={"status": "archived"})
    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "archived"
    with session_factory() as db:
        assert db.get(models.ProspectingActivity, draft["id"]).status == "archived"


def test_draft_generation_rechecks_source_eligibility_before_saving(prospecting_app):
    client, session_factory, staff_headers, owner_headers, *_ = prospecting_app
    source_id = _add_approved_source(client, owner_headers)
    source_url = "https://example.com/draft/source-check"
    company_response = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        "company_name": "Source Check Services Ltd",
        "company_domain": "source-check.example",
        "business_email": "hello@source-check.example",
        "business_email_source_url": source_url,
        "business_email_publication_confirmed": True,
        "source_urls": [source_url],
        "source_evidence": "The cited business page explicitly lists its name and public business inbox.",
    })
    assert company_response.status_code == 201, company_response.text
    company = company_response.json()
    review = client.put(f"/api/admin/prospecting/companies/{company['id']}/review", headers=staff_headers, json={
        "review_status": "approved", "review_note": "Verified the company page and published inbox.",
        "fit_status": "fit", "fit_score": 70, "fit_notes": "Staff-approved offer hypothesis.",
        "recommended_offer": "web_development",
    })
    assert review.status_code == 200, review.text
    paused = client.post(f"/api/admin/prospecting/sources/{source_id}/pause", headers=owner_headers, json={
        "note": "Pause pending a fresh terms and policy review.",
    })
    assert paused.status_code == 200, paused.text

    response = client.post("/api/admin/prospecting/drafts/generate", headers=staff_headers, json={
        "entity_type": "company", "entity_id": company["id"], "channel": "email",
    })
    assert response.status_code == 409
    assert "no longer usable" in response.json()["detail"]
    history = client.get(
        f"/api/admin/prospecting/activities?entity_type=company&entity_id={company['id']}",
        headers=staff_headers,
    )
    assert history.status_code == 200
    assert history.json()["total"] == 0
    with session_factory() as db:
        assert db.query(models.ProspectingActivity).count() == 0


def test_person_draft_requires_the_person_and_company_to_be_human_reviewed(prospecting_app, monkeypatch):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    _add_approved_source(client, owner_headers)
    source_url = "https://example.com/draft/person"
    company_response = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        "company_name": "Person Draft Services Ltd",
        "company_domain": "person-draft.example",
        "source_urls": [source_url],
        "source_evidence": "The public business page describes its customer support operation.",
    })
    assert company_response.status_code == 201, company_response.text
    company = company_response.json()
    person_response = client.post("/api/admin/prospecting/people", headers=staff_headers, json={
        "company_id": company["id"],
        "full_name": "Avery Example",
        "job_title": "Operations Director",
        "email": "avery@person-draft.example",
        "email_source_url": source_url,
        "email_publication_confirmed": True,
        "source_urls": [source_url],
        "source_evidence": "The cited company page explicitly names Avery and lists this work email.",
    })
    assert person_response.status_code == 201, person_response.text
    person = person_response.json()

    monkeypatch.setattr(prospecting, "generate_cold_email_draft", lambda **_kwargs: {
        "subject": "Automation idea", "body": "Draft for human review only.", "ai_provider": None,
    })
    payload = {"entity_type": "person", "entity_id": person["id"], "channel": "email"}
    assert client.post("/api/admin/prospecting/drafts/generate", headers=staff_headers, json=payload).status_code == 409

    reviewed_company = client.put(f"/api/admin/prospecting/companies/{company['id']}/review", headers=staff_headers, json={
        "review_status": "approved", "review_note": "Verified cited company evidence.",
        "fit_status": "fit", "fit_score": 70, "fit_notes": "Manual workflow may be relevant.",
        "recommended_offer": "ai_solutions",
    })
    assert reviewed_company.status_code == 200, reviewed_company.text
    assert client.post("/api/admin/prospecting/drafts/generate", headers=staff_headers, json=payload).status_code == 409

    reviewed_person = client.put(f"/api/admin/prospecting/people/{person['id']}/review", headers=staff_headers, json={
        "review_status": "approved", "review_note": "Verified name, role, and published work email.",
        "fit_status": "fit", "fit_score": 72, "fit_notes": "Relevant company contact.",
    })
    assert reviewed_person.status_code == 200, reviewed_person.text
    response = client.post("/api/admin/prospecting/drafts/generate", headers=staff_headers, json=payload)
    assert response.status_code == 201, response.text
    assert response.json()["entity_type"] == "person"
    assert response.json()["recipient"] == "avery@person-draft.example"
    assert response.json()["status"] == "draft"
    assert response.json()["due_at"] is None


def test_company_opted_out_activity_suppresses_business_email_domain_and_phone(prospecting_app):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    _add_approved_source(client, owner_headers)
    source_url = "https://example.com/company/activity-contact"
    company_response = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        "company_name": "Activity Opt-out Services Ltd",
        "company_domain": "activity-services.example",
        "business_email": "hello@activity-services.example",
        "business_email_source_url": source_url,
        "business_email_publication_confirmed": True,
        "business_phone": "+234 801 234 5678",
        "business_phone_source_url": source_url,
        "business_phone_publication_confirmed": True,
        "source_urls": [source_url],
        "source_evidence": "The page publishes the company and its business email and phone.",
    })
    assert company_response.status_code == 201, company_response.text
    company = company_response.json()

    activity = client.post("/api/admin/prospecting/activities", headers=staff_headers, json={
        "entity_type": "company",
        "entity_id": company["id"],
        "activity_type": "contact_attempt",
        "channel": "phone",
        "subject": "Opt-out received",
        "outcome": "opted_out",
        "body_text": "The company asked for no further prospecting contact.",
    })
    assert activity.status_code == 201, activity.text
    assert activity.json()["status"] == "logged"

    suppressions = client.get("/api/admin/prospecting/suppressions?limit=100", headers=staff_headers).json()["items"]
    assert len(suppressions) == 3
    assert {row["email"] for row in suppressions if row["email"]} == {"hello@activity-services.example"}
    assert {row["company_domain"] for row in suppressions if row["company_domain"]} == {"activity-services.example"}
    assert {row["phone"] for row in suppressions if row["phone"]} == {"2348012345678"}
    company_activities = client.get(
        f"/api/admin/prospecting/activities?entity_type=company&entity_id={company['id']}",
        headers=staff_headers,
    )
    assert company_activities.status_code == 200
    assert company_activities.json()["suppressed"] is True


def test_manual_activity_history_and_opt_out_enforcement(prospecting_app):
    client, _session_factory, staff_headers, owner_headers, *_ = prospecting_app
    _add_approved_source(client, owner_headers)
    segment_id = next(
        row["id"] for row in client.get("/api/admin/prospecting/segments", headers=staff_headers).json()
        if row["slug"] == "smb-service-firms"
    )
    source_url = "https://example.com/listing/sample-services"
    company_response = client.post("/api/admin/prospecting/companies", headers=staff_headers, json={
        "company_name": "Sample Services Ltd",
        "segment_id": segment_id,
        "website_url": "https://sample-services.example",
        "source_urls": [source_url],
        "source_evidence": "The listing describes Sample Services as a Lagos business.",
    })
    assert company_response.status_code == 201, company_response.text
    company = company_response.json()
    person_response = client.post("/api/admin/prospecting/people", headers=staff_headers, json={
        "company_id": company["id"],
        "full_name": "Avery Example",
        "job_title": "Operations lead",
        "email": "avery@sample-services.example",
        "email_source_url": source_url,
        "email_publication_confirmed": True,
        "source_urls": [source_url],
        "source_evidence": "The reviewed page lists Avery and explicitly publishes this email.",
    })
    assert person_response.status_code == 201, person_response.text
    person = person_response.json()

    task = client.post("/api/admin/prospecting/activities", headers=staff_headers, json={
        "entity_type": "person",
        "entity_id": person["id"],
        "activity_type": "task",
        "subject": "Follow up next week",
        "due_at": "2026-11-02T09:00:00Z",
    })
    assert task.status_code == 201, task.text
    assert task.json()["status"] == "open"
    completed = client.put(f"/api/admin/prospecting/activities/{task.json()['id']}", headers=staff_headers, json={"status": "done"})
    assert completed.status_code == 200
    assert completed.json()["status"] == "done"

    reviewed_company = client.put(f"/api/admin/prospecting/companies/{company['id']}/review", headers=staff_headers, json={
        "review_status": "approved", "review_note": "Verified the cited company evidence.",
        "fit_status": "fit", "fit_score": 65, "fit_notes": "Relevant service-business fit.",
        "recommended_offer": "web_development",
    })
    assert reviewed_company.status_code == 200, reviewed_company.text
    reviewed_person = client.put(f"/api/admin/prospecting/people/{person['id']}/review", headers=staff_headers, json={
        "review_status": "approved", "review_note": "Verified the named contact and published work email.",
        "fit_status": "fit", "fit_score": 65, "fit_notes": "Relevant role.",
    })
    assert reviewed_person.status_code == 200, reviewed_person.text

    draft = client.post("/api/admin/prospecting/activities", headers=staff_headers, json={
        "entity_type": "person",
        "entity_id": person["id"],
        "activity_type": "draft",
        "channel": "email",
        "subject": "Introductory message",
        "body_text": "A manually reviewed draft; PEGTech does not send it.",
    })
    assert draft.status_code == 201, draft.text
    invalid_draft = client.put(f"/api/admin/prospecting/activities/{draft.json()['id']}", headers=staff_headers, json={"body_text": "   "})
    assert invalid_draft.status_code == 422

    attempt = client.post("/api/admin/prospecting/activities", headers=staff_headers, json={
        "entity_type": "person",
        "entity_id": person["id"],
        "activity_type": "contact_attempt",
        "channel": "email",
        "subject": "Manual contact attempt",
        "outcome": "opted_out",
        "body_text": "The contact requested no further outreach.",
    })
    assert attempt.status_code == 201, attempt.text
    assert attempt.json()["status"] == "logged"
    history = client.get(
        f"/api/admin/prospecting/activities?entity_type=person&entity_id={person['id']}",
        headers=staff_headers,
    )
    assert history.status_code == 200
    assert history.json()["suppressed"] is True

    people = client.get("/api/admin/prospecting/people?limit=100", headers=staff_headers).json()["items"]
    stored_person = next(row for row in people if row["id"] == person["id"])
    assert stored_person["opted_out"] is True
    suppressions = client.get("/api/admin/prospecting/suppressions?limit=100", headers=staff_headers).json()["items"]
    assert any(row["email"] == "avery@sample-services.example" for row in suppressions)

    blocked_task = client.post("/api/admin/prospecting/activities", headers=staff_headers, json={
        "entity_type": "person",
        "entity_id": person["id"],
        "activity_type": "task",
        "subject": "Do not permit this follow-up",
    })
    assert blocked_task.status_code == 409
    append_only = client.put(f"/api/admin/prospecting/activities/{attempt.json()['id']}", headers=staff_headers, json={"outcome": "replied"})
    assert append_only.status_code == 409
    note = client.post("/api/admin/prospecting/activities", headers=staff_headers, json={
        "entity_type": "person",
        "entity_id": person["id"],
        "activity_type": "note",
        "subject": "Internal note",
        "body_text": "Opt-out confirmed and future contact is blocked.",
    })
    assert note.status_code == 201, note.text
