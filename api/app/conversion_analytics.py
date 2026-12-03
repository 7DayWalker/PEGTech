"""Consent-based first-party website conversion analytics with bounded retention.

Only event name, a hash of a random per-tab identifier, route, and server
timestamp are stored. The event payload intentionally has no contact details,
referrer, user-agent, or IP fields.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app import config, models
from app.db import SessionLocal


def retention_cutoff(now: datetime | None = None) -> datetime:
    current = now or datetime.now(timezone.utc).replace(tzinfo=None)
    return current - timedelta(days=config.SITE_ANALYTICS_RETENTION_DAYS)


def delete_expired_events(db: Session, now: datetime | None = None) -> int:
    """Delete records older than the configured retention window."""
    cutoff = retention_cutoff(now)
    return db.query(models.SiteConversionEvent).filter(
        models.SiteConversionEvent.created_at < cutoff
    ).delete(synchronize_session=False)


def purge_expired_conversion_events() -> int:
    """Run one standalone retention sweep; called on startup and periodically."""
    with SessionLocal() as db:
        deleted = delete_expired_events(db)
        db.commit()
        return deleted
