import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base, get_db
from app.routers import chat


@pytest.fixture
def chat_client(monkeypatch):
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

    monkeypatch.setattr(chat, "csr_response_ai", lambda _message, _history: {
        "response": "I've flagged this for our team to review.",
        "intent": "support_request",
        "escalate": True,
    })
    monkeypatch.setattr(chat.escalation_summary, "summarize_and_save_background", lambda _id: None)
    monkeypatch.setattr(chat.escalation_notify, "notify_staff_of_escalation", lambda _id: None)

    app = FastAPI()
    app.include_router(chat.router)
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, session_factory
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_csr_rejects_invalid_message_and_session_identifiers(chat_client):
    client, _session_factory = chat_client

    empty_message = client.post("/api/chat/csr", json={"message": "   "})
    bad_message = client.post("/api/chat/csr", json={"message": ["not", "text"]})
    missing_session = client.post("/api/chat/csr", json={"message": "Hello"})
    blank_session = client.post(
        "/api/chat/csr",
        json={"message": "Hello", "session_id": "   "},
    )
    oversized_session = client.post(
        "/api/chat/csr",
        json={"message": "Hello", "session_id": "s" * 101},
    )

    assert empty_message.status_code == 422
    assert bad_message.status_code == 422
    assert missing_session.status_code == 422
    assert blank_session.status_code == 422
    assert oversized_session.status_code == 422


def test_escalation_contact_capture_uses_visitor_turns_not_assistant_copy(chat_client):
    client, session_factory = chat_client
    response = client.post(
        "/api/chat/csr",
        json={
            "message": "I'm frustrated about this.",
            "session_id": "contact-source-test",
            "history": [
                {"role": "assistant", "content": "Reach our desk at 555-123-4567 or help@pegtech.co."},
                {"role": "user", "content": "I need support with an issue."},
            ],
        },
    )

    assert response.status_code == 200
    assert response.json()["escalate"] is True
    with session_factory() as db:
        escalation = db.query(models.Escalation).filter_by(session_id="contact-source-test").one()
        assert escalation.contact_email is None
        assert escalation.contact_phone is None
        assert "help@pegtech.co" in escalation.transcript
