import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import config, models, notifications
from app.db import Base, get_db
from app.routers import public


@pytest.fixture
def unsub_env():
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
    app.include_router(public.router)
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, session_factory
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_unsubscribe_endpoint_opts_out_and_is_idempotent(unsub_env):
    client, session_factory = unsub_env
    with session_factory() as db:
        lead = models.Lead(name="Owner", email="owner@example.com", unsubscribe_token="tok-abc-123")
        db.add(lead)
        db.commit()
        lead_id = lead.id

    r1 = client.post("/api/public/unsubscribe/tok-abc-123", data={"List-Unsubscribe": "One-Click"})
    assert r1.status_code == 200
    assert r1.json() == {"status": "unsubscribed"}

    with session_factory() as db:
        assert db.get(models.Lead, lead_id).opt_out is True

    r2 = client.post("/api/public/unsubscribe/tok-abc-123")
    assert r2.status_code == 200
    assert r2.json() == {"status": "unsubscribed"}


def test_unsubscribe_unknown_token_returns_404(unsub_env):
    client, _ = unsub_env
    r = client.post("/api/public/unsubscribe/does-not-exist")
    assert r.status_code == 404


def test_send_lead_email_skips_opted_out_lead(unsub_env, monkeypatch):
    _, session_factory = unsub_env
    called = []
    monkeypatch.setattr(notifications, "send_email", lambda *a, **kw: called.append((a, kw)) or {"status": "sent"})

    with session_factory() as db:
        lead = models.Lead(name="Opted Out", email="no@example.com", opt_out=True)
        db.add(lead)
        db.commit()
        log = notifications.send_lead_email(db, lead, "Hello", "<p>Hi</p>")

    assert called == []
    assert log.status == "skipped_opted_out"
    assert "opted out" in (log.error or "").lower()


def test_send_lead_email_adds_token_footer_and_headers(unsub_env, monkeypatch):
    _, session_factory = unsub_env
    captured = {}

    def fake_send(to, subject, html, headers=None, from_address=None, reply_to=None):
        captured["to"] = to
        captured["subject"] = subject
        captured["html"] = html
        captured["headers"] = headers
        captured["from_address"] = from_address
        captured["reply_to"] = reply_to
        return {"status": "sent", "provider_id": "re_123"}

    monkeypatch.setattr(notifications, "send_email", fake_send)

    with session_factory() as db:
        lead = models.Lead(name="Prospect", email="prospect@example.com", opt_out=False)
        db.add(lead)
        db.commit()
        log = notifications.send_lead_email(db, lead, "Quick idea", "<p>Hello there</p>")
        db.refresh(lead)
        token = lead.unsubscribe_token

    assert token
    assert log.status == "sent"
    assert captured["to"] == "prospect@example.com"
    assert captured["from_address"] is None
    assert captured["reply_to"] is None
    assert config.POSTAL_ADDRESS in captured["html"]
    assert config.unsubscribe_page_url(token) in captured["html"]
    assert captured["headers"] == {
        "List-Unsubscribe": f"<{config.unsubscribe_one_click_url(token)}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


def test_send_lead_email_uses_outreach_sender_and_reply_to(unsub_env, monkeypatch):
    _, session_factory = unsub_env
    captured = {}

    def fake_send(to, subject, html, headers=None, from_address=None, reply_to=None):
        captured["from_address"] = from_address
        captured["reply_to"] = reply_to
        return {"status": "sent", "provider_id": "re_456"}

    monkeypatch.setattr(notifications, "send_email", fake_send)
    monkeypatch.setattr(config, "OUTREACH_EMAIL_FROM", "Paul Ella — PEGTech <paul@outreach.pegtech.co>")
    monkeypatch.setattr(config, "OUTREACH_REPLY_TO", "paul@pegtech.co")

    with session_factory() as db:
        lead = models.Lead(name="Prospect 2", email="p2@example.com", opt_out=False)
        db.add(lead)
        db.commit()
        log = notifications.send_lead_email(db, lead, "Quick idea", "<p>Hello</p>")

    assert log.status == "sent"
    assert captured["from_address"] == "Paul Ella — PEGTech <paul@outreach.pegtech.co>"
    assert captured["reply_to"] == "paul@pegtech.co"


def test_email_client_forwards_from_address_and_reply_to(monkeypatch):
    from app.integrations import email_client

    posts = []

    class DummyResp:
        status_code = 200
        text = "{}"

        def json(self):
            return {"id": "re_789"}

    def fake_post(url, headers=None, json=None, timeout=None):
        posts.append(json)
        return DummyResp()

    monkeypatch.setattr(config, "RESEND_API_KEY", "test-key")
    monkeypatch.setattr(config, "PEGTECH_EMAIL_FROM", "PEGTech <noreply@pegtech.co>")
    monkeypatch.setattr(email_client.httpx, "post", fake_post)

    res1 = email_client.send_email("a@example.com", "Subj 1", "<p>Hi</p>")
    res2 = email_client.send_email(
        "b@example.com",
        "Subj 2",
        "<p>Hi</p>",
        from_address="Paul Ella — PEGTech <paul@outreach.pegtech.co>",
        reply_to="paul@pegtech.co",
    )

    assert res1["status"] == "sent"
    assert posts[0]["from"] == "PEGTech <noreply@pegtech.co>"
    assert "reply_to" not in posts[0]
    assert res2["status"] == "sent"
    assert posts[1]["from"] == "Paul Ella — PEGTech <paul@outreach.pegtech.co>"
    assert posts[1]["reply_to"] == "paul@pegtech.co"


def test_send_lead_whatsapp_skips_opted_out_lead(unsub_env, monkeypatch):
    _, session_factory = unsub_env
    called = []
    monkeypatch.setattr(notifications, "_send_whatsapp_routed", lambda *a, **kw: called.append(a))

    with session_factory() as db:
        lead = models.Lead(
            name="No WA",
            phone="+2348012345678",
            country="NG",
            opt_out=True,
            whatsapp_opt_in=True,
            whatsapp_opt_in_source="form",
        )
        db.add(lead)
        db.commit()
        log = notifications.send_lead_whatsapp(db, lead, "Hello")

    assert called == []
    assert log.status == "skipped_opted_out"
    assert "opted out" in (log.error or "").lower()
