import hashlib
import hmac

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import config
from app.db import Base, get_db
from app.routers import webhooks


@pytest.fixture
def webhook_client():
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
    app.include_router(webhooks.router)
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_production_refuses_whatsapp_webhook_when_app_secret_is_missing(webhook_client, monkeypatch):
    monkeypatch.setattr(config, "WHATSAPP_APP_SECRET", "")
    monkeypatch.setattr(config, "is_production_environment", lambda: True)
    monkeypatch.setattr(
        webhooks,
        "_process_payload",
        lambda *_args: pytest.fail("unsigned production webhook must not be processed"),
    )

    response = webhook_client.post("/api/webhooks/whatsapp", json={"object": "whatsapp_business_account"})

    assert response.status_code == 503
    assert response.json()["detail"] == "Webhook signature verification is not configured."


def test_whatsapp_webhook_rejects_bad_signature(webhook_client, monkeypatch):
    monkeypatch.setattr(config, "WHATSAPP_APP_SECRET", "test-app-secret")
    monkeypatch.setattr(config, "is_production_environment", lambda: True)
    monkeypatch.setattr(
        webhooks,
        "_process_payload",
        lambda *_args: pytest.fail("invalid signature must not be processed"),
    )

    response = webhook_client.post(
        "/api/webhooks/whatsapp",
        content=b'{"object":"whatsapp_business_account"}',
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=invalid"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid signature."


def test_whatsapp_webhook_accepts_only_a_matching_signature(webhook_client, monkeypatch):
    secret = "test-app-secret"
    body = b'{"object":"whatsapp_business_account"}'
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    processed = []
    monkeypatch.setattr(config, "WHATSAPP_APP_SECRET", secret)
    monkeypatch.setattr(config, "is_production_environment", lambda: True)
    monkeypatch.setattr(webhooks, "_process_payload", lambda _db, payload: processed.append(payload))

    response = webhook_client.post(
        "/api/webhooks/whatsapp",
        content=body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": signature},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert processed == [{"object": "whatsapp_business_account"}]
