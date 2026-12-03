from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base, get_db
from app.security import hash_password
from app import security_routes


def test_production_login_uses_only_an_http_only_secure_cookie(monkeypatch):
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
    app.include_router(security_routes.router)
    app.dependency_overrides[get_db] = override_get_db
    with session_factory() as db:
        db.add(models.AdminUser(
            email="owner@example.com",
            password_hash=hash_password("a-long-test-password"),
            name="PEGTech Owner",
            role="owner",
            is_active=True,
        ))
        db.commit()

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "")
    with TestClient(app) as client:
        response = client.post(
            "/api/auth/login",
            json={"email": "owner@example.com", "password": "a-long-test-password"},
            headers={"host": "api.pegtech.co", "x-forwarded-proto": "https"},
        )

    assert response.status_code == 200
    assert response.json()["access_token"] is None
    cookie = response.headers["set-cookie"].lower()
    assert "pegtech_session=" in cookie
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=none" in cookie
    assert "max-age=43200" in cookie
    Base.metadata.drop_all(engine)
    engine.dispose()
