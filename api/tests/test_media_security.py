from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base, get_db
from app.routers import media
from app.security import issue_token


def test_active_or_unrecognized_mime_types_are_not_served_inline():
    assert media._safe_media_type("image/svg+xml") == "application/octet-stream"
    assert media._safe_media_type("text/html") == "application/octet-stream"
    assert media._safe_media_type("image/png") == "image/png"
    assert media._safe_media_type("application/pdf") == "application/pdf"


def test_media_response_sanitizes_stored_filename_and_mime_type():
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
    app.include_router(media.router)
    app.dependency_overrides[get_db] = override_get_db

    with session_factory() as db:
        staff = models.AdminUser(
            email="media-staff@example.com",
            password_hash="not-used-in-this-test",
            name="Media Staff",
            role="staff",
            is_active=True,
        )
        asset = models.MediaAsset(
            mime_type="text/html\r\nX-Injected: yes",
            filename='../../evil"\r\nX-Injected: yes.html',
            size_bytes=20,
            data=b"<script>alert(1)</script>",
        )
        db.add_all([staff, asset])
        db.commit()
        db.refresh(staff)
        db.refresh(asset)
        staff_id, media_id = staff.id, asset.id

    token = issue_token("media-staff@example.com", typ="staff", role="staff")
    with TestClient(app) as client:
        response = client.get(
            f"/api/media/{media_id}",
            headers={"X-Pegtech-Auth": token},
        )

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/octet-stream"
    assert response.headers["content-disposition"] == 'attachment; filename="evilX-Injected yes.html"'
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "private, no-store"
    assert "X-Injected" not in response.headers

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_known_raster_image_is_inline_with_sanitized_basename():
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
    app.include_router(media.router)
    app.dependency_overrides[get_db] = override_get_db
    with session_factory() as db:
        staff = models.AdminUser(
            email="media-staff@example.com",
            password_hash="not-used-in-this-test",
            name="Media Staff",
            role="staff",
            is_active=True,
        )
        asset = models.MediaAsset(mime_type="image/png", filename="/folder/photo.png", data=b"png")
        db.add_all([staff, asset])
        db.commit()
        db.refresh(staff)
        db.refresh(asset)
        media_id = asset.id

    token = issue_token("media-staff@example.com", typ="staff", role="staff")
    with TestClient(app) as client:
        response = client.get(f"/api/media/{media_id}", headers={"X-Pegtech-Auth": token})

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.headers["content-disposition"] == 'inline; filename="photo.png"'
    assert response.content == b"png"
    Base.metadata.drop_all(engine)
    engine.dispose()
