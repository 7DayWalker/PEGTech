from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base
from app import prospecting_retention


def test_retention_removes_expired_records_but_preserves_suppression_and_source_audit(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(prospecting_retention, "SessionLocal", session_factory)
    old = datetime(2026, 8, 1)
    recent = datetime(2026, 10, 1)
    now = datetime(2026, 10, 26)

    with session_factory() as db:
        source = models.ProspectingSource(
            label="Reviewed public source", origin_url="https://example.com", hostname="example.com",
            use_permitted=True, status="approved", created_at=old, updated_at=old,
        )
        db.add(source)
        db.flush()
        source_review = models.ProspectingSourceReview(
            source_id=source.id, decision="approved", decision_note="Permission reviewed.", reviewed_at=old,
        )
        db.add(source_review)

        expired_company = models.ProspectCompany(
            dedupe_key="expired-company", company_name="Expired Company", source_urls=["https://example.com/company/old"],
            source_evidence="Published company listing.", review_status="pending", fit_status="pending",
            created_at=old, updated_at=old,
        )
        expired_parent_company = models.ProspectCompany(
            dedupe_key="expired-parent-company", company_name="Expired Parent Company", source_urls=["https://example.com/company/parent"],
            source_evidence="Published company listing.", review_status="pending", fit_status="pending",
            created_at=old, updated_at=old,
        )
        retained_parent_company = models.ProspectCompany(
            dedupe_key="retained-parent-company", company_name="Retained Parent Company", source_urls=["https://example.com/company/recent"],
            source_evidence="Published company listing.", review_status="pending", fit_status="pending",
            created_at=old, updated_at=recent,
        )
        retained_reviewed_company = models.ProspectCompany(
            dedupe_key="retained-reviewed-company", company_name="Recently Reviewed Company", source_urls=["https://example.com/company/reviewed"],
            source_evidence="Published company listing.", review_status="approved", fit_status="pending",
            created_at=old, updated_at=recent,
        )
        db.add_all([expired_company, expired_parent_company, retained_parent_company, retained_reviewed_company])
        db.flush()

        old_run = models.ProspectingDiscoveryRun(
            source_id=source.id, page_urls=["https://example.com/old"], pages_requested=1,
            status="complete", created_at=old, finished_at=old,
        )
        recent_run = models.ProspectingDiscoveryRun(
            source_id=source.id, page_urls=["https://example.com/recent"], pages_requested=1,
            status="complete", created_at=recent, finished_at=recent,
        )
        db.add_all([old_run, recent_run])
        db.flush()
        db.add_all([
            models.ProspectingSourcePage(run_id=old_run.id, source_id=source.id, url="https://example.com/old", http_status=200, fetched_at=old),
            models.ProspectingSourcePage(run_id=recent_run.id, source_id=source.id, url="https://example.com/recent", http_status=200, fetched_at=recent),
        ])

        expired_person = models.Prospect(
            company_id=expired_company.id, discovery_run_id=old_run.id, dedupe_key="expired-person",
            full_name="Expired Person", email="expired@example.com", source_urls=["https://example.com/old"],
            source_evidence="Published contact listing.", review_status="pending", fit_status="pending",
            created_at=old, updated_at=old,
        )
        expired_child = models.Prospect(
            company_id=expired_parent_company.id, discovery_run_id=old_run.id, dedupe_key="expired-child",
            full_name="Expired Child", source_urls=["https://example.com/parent"],
            source_evidence="Published contact listing.", review_status="pending", fit_status="pending",
            created_at=old, updated_at=old,
        )
        recent_person = models.Prospect(
            company_id=retained_parent_company.id, discovery_run_id=recent_run.id, dedupe_key="recent-person",
            full_name="Recent Person", source_urls=["https://example.com/recent"],
            source_evidence="Published contact listing.", review_status="pending", fit_status="pending",
            created_at=recent, updated_at=recent,
        )
        db.add_all([expired_person, expired_child, recent_person])
        db.flush()
        expired_person_task = models.ProspectingActivity(
            entity_type="person", entity_id=expired_person.id, activity_type="task",
            subject="Old person task", status="open", created_at=old, updated_at=old,
        )
        expired_child_task = models.ProspectingActivity(
            entity_type="person", entity_id=expired_child.id, activity_type="task",
            subject="Task for expired person", status="open", created_at=recent, updated_at=recent,
        )
        retained_person_task = models.ProspectingActivity(
            entity_type="person", entity_id=recent_person.id, activity_type="task",
            subject="Task for retained person", status="open", created_at=recent, updated_at=recent,
        )
        expired_company_task = models.ProspectingActivity(
            entity_type="company", entity_id=expired_company.id, activity_type="task",
            subject="Task for expired company", status="open", created_at=recent, updated_at=recent,
        )
        retained_company_task = models.ProspectingActivity(
            entity_type="company", entity_id=retained_parent_company.id, activity_type="task",
            subject="Task for retained company", status="open", created_at=recent, updated_at=recent,
        )
        db.add_all([
            expired_person_task, expired_child_task, retained_person_task,
            expired_company_task, retained_company_task,
        ])
        db.flush()
        db.add_all([
            models.ProspectSuppression(
                email_normalized="expired@example.com", reason="opt-out", evidence="Do not contact.", created_at=old,
            ),
            models.ProspectingRecordEvent(
                entity_type="person", entity_id=expired_person.id, event_type="created",
                changed_fields=["full_name", "email"], after_state={"review_status": "pending"}, occurred_at=old,
            ),
            models.ProspectingRecordEvent(
                entity_type="person", entity_id=recent_person.id, event_type="review_updated",
                changed_fields=["fit_status"], after_state={"fit_status": "fit"}, occurred_at=recent,
            ),
        ])
        db.commit()
        source_id = source.id
        retained_company_id = retained_parent_company.id
        retained_reviewed_company_id = retained_reviewed_company.id
        recent_person_id = recent_person.id
        retained_person_task_id = retained_person_task.id
        retained_company_task_id = retained_company_task.id

    result = prospecting_retention.purge_expired_prospecting_data(30, now=now)
    assert result == {"people": 2, "companies": 2, "activities": 3, "runs": 1, "source_pages": 1, "record_events": 1, "suppressions": 0}

    with session_factory() as db:
        assert db.query(models.Prospect).count() == 1
        assert db.get(models.Prospect, recent_person_id) is not None
        assert db.get(models.ProspectCompany, retained_company_id) is not None
        assert db.get(models.ProspectCompany, retained_reviewed_company_id) is not None
        assert db.query(models.ProspectSuppression).filter_by(email_normalized="expired@example.com").one()
        assert db.query(models.ProspectingSource).filter_by(id=source_id).one()
        assert db.query(models.ProspectingSourceReview).filter_by(source_id=source_id).one()
        assert db.query(models.ProspectingDiscoveryRun).count() == 1
        assert db.query(models.ProspectingSourcePage).count() == 1
        assert db.query(models.ProspectingRecordEvent).count() == 1
        assert db.query(models.ProspectingActivity).count() == 2
        assert db.get(models.ProspectingActivity, retained_person_task_id) is not None
        assert db.get(models.ProspectingActivity, retained_company_task_id) is not None

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_retention_refuses_to_run_without_an_explicit_positive_period():
    with pytest.raises(ValueError, match="positive, explicitly approved"):
        prospecting_retention.purge_expired_prospecting_data(0, now=datetime(2026, 10, 26))


def test_configured_suppression_retention_expires_only_rows_past_the_approved_period(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(prospecting_retention, "SessionLocal", session_factory)
    old = datetime(2026, 8, 1)
    recent = datetime(2026, 10, 1)
    now = datetime(2026, 10, 26)
    with session_factory() as db:
        db.add_all([
            models.ProspectSuppression(
                email_normalized="expired@example.com", reason="opt-out", evidence="Prior refusal.", created_at=old,
            ),
            models.ProspectSuppression(
                email_normalized="recent@example.com", reason="opt-out", evidence="Recent refusal.", created_at=recent,
            ),
        ])
        db.commit()

    result = prospecting_retention.purge_expired_prospecting_data(
        30, suppression_retention_days=30, now=now,
    )
    assert result is not None
    assert result["suppressions"] == 1
    with session_factory() as db:
        assert db.query(models.ProspectSuppression).count() == 1
        assert db.query(models.ProspectSuppression).filter_by(email_normalized="recent@example.com").one()

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_explicit_indefinite_suppression_retention_preserves_old_identifiers(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(prospecting_retention, "SessionLocal", session_factory)
    old = datetime(2026, 1, 1)
    now = datetime(2026, 10, 26)
    with session_factory() as db:
        db.add(models.ProspectSuppression(
            email_normalized="preserved@example.com", reason="opt-out", evidence="Retain suppression.", created_at=old,
        ))
        db.commit()

    result = prospecting_retention.purge_expired_prospecting_data(
        30, suppression_retention_days=-1, now=now,
    )
    assert result is not None
    assert result["suppressions"] == 0
    with session_factory() as db:
        assert db.query(models.ProspectSuppression).filter_by(email_normalized="preserved@example.com").one()

    Base.metadata.drop_all(engine)
    engine.dispose()
