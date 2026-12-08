"""Scheduled retention purge for PEGTech prospecting records.

The retention interval is an explicit deployment setting chosen by PEGTech.
This module never deletes source-permission review records. The local
suppression ledger is purged only when PEGTech explicitly configures a positive
suppression-retention period; `-1` preserves it indefinitely. Audit events
contain only workflow state and changed field names.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import and_, exists, or_, select, text
from sqlalchemy.orm import Session

from app import models
from app.config import PROSPECTING_RETENTION_DAYS, PROSPECTING_SUPPRESSION_RETENTION_DAYS
from app.db import SessionLocal

_BATCH_SIZE = 500
_RETENTION_ADVISORY_LOCK_KEY = 726_341_812


def _delete_in_batches(db: Session, model, predicate) -> int:
    total = 0
    while True:
        ids = select(model.id).where(predicate).order_by(model.id).limit(_BATCH_SIZE)
        deleted = db.query(model).filter(model.id.in_(ids)).delete(synchronize_session=False)
        db.commit()
        total += deleted
        if deleted < _BATCH_SIZE:
            return total


def purge_expired_prospecting_data(
    retention_days: Optional[int] = None,
    *,
    suppression_retention_days: Optional[int] = None,
    now: Optional[datetime] = None,
) -> Optional[dict[str, int]]:
    """Delete expired records under PEGTech-selected retention periods.

    Record age is measured from its most recent update. Companies with linked
    people are retained until those people are erased. Suppression identifiers
    expire only when an explicit positive suppression-retention period is
    selected; `-1` preserves them indefinitely. Source registry and owner-review
    evidence are operational permission records and are not included.
    """
    days = PROSPECTING_RETENTION_DAYS if retention_days is None else retention_days
    suppression_days = (
        PROSPECTING_SUPPRESSION_RETENTION_DAYS
        if suppression_retention_days is None else suppression_retention_days
    )
    if days < 1:
        raise ValueError("A positive, explicitly approved prospecting record-retention period is required.")
    if suppression_days < -1:
        raise ValueError("Suppression retention must be positive, -1 for indefinite, or 0 when unconfigured in development.")

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is not None:
        current = current.astimezone(timezone.utc).replace(tzinfo=None)
    cutoff = current - timedelta(days=days)
    results = {"people": 0, "companies": 0, "activities": 0, "runs": 0, "source_pages": 0, "record_events": 0, "suppressions": 0}

    bind = getattr(SessionLocal, "kw", {}).get("bind")
    if bind is None:
        raise RuntimeError("Prospecting retention requires a bound SQLAlchemy session factory.")
    connection = bind.connect()
    db = Session(bind=connection, autoflush=False, expire_on_commit=False)
    locked = False
    try:
        if db.get_bind().dialect.name == "postgresql":
            locked = bool(
                db.execute(
                    text("SELECT pg_try_advisory_lock(:lock_key)"),
                    {"lock_key": _RETENTION_ADVISORY_LOCK_KEY},
                ).scalar()
            )
            db.commit()
            if not locked:
                return None

        terminal_run_ids = db.query(models.ProspectingDiscoveryRun.id).filter(
            models.ProspectingDiscoveryRun.created_at < cutoff,
            models.ProspectingDiscoveryRun.status.notin_(["queued", "running"]),
        )
        results["source_pages"] = _delete_in_batches(
            db,
            models.ProspectingSourcePage,
            models.ProspectingSourcePage.run_id.in_(terminal_run_ids),
        )
        expired_person_ids = select(models.Prospect.id).where(models.Prospect.updated_at < cutoff)
        results["activities"] = _delete_in_batches(
            db,
            models.ProspectingActivity,
            or_(
                models.ProspectingActivity.created_at < cutoff,
                and_(models.ProspectingActivity.entity_type == "person", models.ProspectingActivity.entity_id.in_(expired_person_ids)),
            ),
        )
        results["people"] = _delete_in_batches(
            db,
            models.Prospect,
            models.Prospect.updated_at < cutoff,
        )
        results["runs"] = _delete_in_batches(
            db,
            models.ProspectingDiscoveryRun,
            (models.ProspectingDiscoveryRun.created_at < cutoff)
            & models.ProspectingDiscoveryRun.status.notin_(["queued", "running"]),
        )

        still_linked_person = exists().where(models.Prospect.company_id == models.ProspectCompany.id)
        expired_company_ids = select(models.ProspectCompany.id).where(
            (models.ProspectCompany.updated_at < cutoff) & ~still_linked_person
        )
        results["activities"] += _delete_in_batches(
            db,
            models.ProspectingActivity,
            and_(models.ProspectingActivity.entity_type == "company", models.ProspectingActivity.entity_id.in_(expired_company_ids)),
        )
        results["companies"] = _delete_in_batches(
            db,
            models.ProspectCompany,
            (models.ProspectCompany.updated_at < cutoff) & ~still_linked_person,
        )
        results["record_events"] = _delete_in_batches(
            db,
            models.ProspectingRecordEvent,
            models.ProspectingRecordEvent.occurred_at < cutoff,
        )
        if suppression_days > 0:
            suppression_cutoff = current - timedelta(days=suppression_days)
            results["suppressions"] = _delete_in_batches(
                db,
                models.ProspectSuppression,
                models.ProspectSuppression.created_at < suppression_cutoff,
            )
        return results
    finally:
        try:
            db.rollback()
            if locked:
                connection.execute(
                    text("SELECT pg_advisory_unlock(:lock_key)"),
                    {"lock_key": _RETENTION_ADVISORY_LOCK_KEY},
                )
                connection.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
            connection.close()
