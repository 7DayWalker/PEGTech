"""PEGTech-owned, staff-only lead-research workspace.

Flexible business discovery is the default: staff-triggered search results may
queue safe public pages for bounded inspection without pre-approving each host;
approved-host-only mode remains optional. Extracted records stay pending for
human evidence review. Manual tasks and drafts never send or schedule messages.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import hmac
import logging
import re
import time
from typing import Any, Optional
from urllib.parse import urlsplit

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import ai_client, models, schemas
from app.config import (
    JWT_SECRET,
    PEGTECH_PROSPECTING_CRAWL_ENABLED,
    PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED,
    PROSPECTING_MAX_WEB_SEARCHES_PER_STAFF_PER_HOUR,
    PROSPECTING_SEARCH_API_KEY,
    PROSPECTING_SEARCH_PROVIDER,
    PROSPECTING_MAX_HTML_BYTES,
    PROSPECTING_MAX_PAGES_PER_RUN,
    PROSPECTING_MIN_REQUEST_INTERVAL_SECONDS,
    PROSPECTING_RETENTION_DAYS,
    PROSPECTING_SUPPRESSION_RETENTION_DAYS,
)
from app.db import SessionLocal, get_db
from app.deps import require_admin, require_staff
from app.prospecting_csv import (
    MAX_PROSPECTING_CSV_BYTES,
    PROSPECTING_CSV_COLUMNS,
    ProspectingCSVFileError,
    ProspectingCSVParseResult,
    parse_prospecting_csv,
)
from app.prospecting_drafts import generate_cold_email_draft
from app.prospecting_research import OFFER_LABELS, research_business_offer_fit
from app.prospecting_crawler import (
    CrawlError,
    CrawlPolicyError,
    ParsedBusiness,
    fetch_https,
    load_robots,
    parse_html_page,
    robots_allows,
    validate_explicit_page_url,
    wait_between_requests,
)
from app.rate_limit import check_rate_limit
from app.prospecting_web_search import (
    WebSearchError,
    business_category_matches,
    business_exclusion_reason,
    plan_business_queries,
    plan_company_queries,
    plan_company_research_queries,
    score_business_results,
    score_company_results,
    search_company_web,
    is_supported_search_provider,
    SUPPORTED_SEARCH_PROVIDERS,
)


router = APIRouter(prefix="/api/admin/prospecting", tags=["internal prospecting"])
logger = logging.getLogger("pegtech.prospecting")
MAX_LIST_SIZE = 100
MAX_SOURCE_RUNS_PER_STAFF_PER_HOUR = 8
SOURCE_LOCK_SECONDS = 300
IMPORT_PREVIEW_TTL_SECONDS = 15 * 60
MAX_PROSPECTING_IMPORTS_PER_STAFF_PER_HOUR = 10
SOURCE_TYPES = {
    "public_business_directory": "Public business directory",
    "official_business_website": "Official business website",
}


@dataclass
class _ImportRowPlan:
    row_number: int
    payload: schemas.ProspectingCSVImportRow
    status: str = "ready"
    messages: list[str] = field(default_factory=list)
    source_url: Optional[str] = None
    email_source_url: Optional[str] = None
    segment_id: Optional[int] = None
    company_domain: Optional[str] = None
    company_dedupe_key: Optional[str] = None
    company_id: Optional[int] = None
    company_ref_row: Optional[int] = None
    person_dedupe_key: Optional[str] = None
    person_file_identity: Optional[str] = None
    crm_duplicate: bool = False


@dataclass
class _ProspectingImportPlan:
    parse_result: ProspectingCSVParseResult
    items: list[_ImportRowPlan]
    row_issues: list[dict[str, Any]]


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _hash_key(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def _source_text(value: Any, limit: int) -> Optional[str]:
    if not isinstance(value, str):
        return None
    cleaned = " ".join(value.split()).strip()
    return cleaned[:limit] or None


def _normalized_email(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    try:
        return validate_email(str(value).strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError:
        return None


def _normalized_domain(value: Optional[str]) -> Optional[str]:
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip().lower().removeprefix("www.").rstrip(".")
    if any(char in raw for char in "/:@?#") or any(char.isspace() for char in raw):
        return None
    try:
        host = raw.encode("idna").decode("ascii").lower()
    except UnicodeError:
        return None
    if not host or len(host) > 255 or host.startswith(".") or host.endswith("."):
        return None
    return host


def _safe_profile_url(value: Optional[str]) -> Optional[str]:
    if not value or len(value) > 1000:
        return None
    try:
        return schemas._validate_public_evidence_url(value)
    except ValueError:
        return None


def _source_review_out(row: models.ProspectingSourceReview) -> dict[str, Any]:
    return {
        "id": row.id,
        "decision": row.decision,
        "decision_note": row.decision_note,
        "permission_basis_evidence": row.permission_basis_evidence,
        "terms_review_evidence": row.terms_review_evidence,
        "policy_review_evidence": row.policy_review_evidence,
        "reviewed_by_id": row.reviewed_by_id,
        "reviewed_at": _iso(row.reviewed_at),
    }


def _source_policy_review_out(row: models.ProspectingSourcePolicyReview) -> dict[str, Any]:
    return {
        "id": row.id,
        "decision": row.decision,
        "decision_note": row.decision_note,
        "permission_basis_evidence": row.permission_basis_evidence,
        "terms_review_evidence": row.terms_review_evidence,
        "policy_review_evidence": row.policy_review_evidence,
        "reviewed_by_id": row.reviewed_by_id,
        "reviewed_at": _iso(row.reviewed_at),
    }


def _source_policy_out(
    policy: Optional[models.ProspectingSourcePolicy],
    source_type: str,
    reviews: Optional[list[models.ProspectingSourcePolicyReview]] = None,
) -> dict[str, Any]:
    if policy is None:
        return {
            "id": None,
            "source_type": source_type,
            "status": "pending",
            "use_permitted": False,
            "terms_url": None,
            "privacy_policy_url": None,
            "permission_basis_evidence": None,
            "terms_review_evidence": None,
            "policy_review_evidence": None,
            "approval_note": None,
            "approved_by_id": None,
            "approved_at": None,
            "review_history": [],
        }
    return {
        "id": policy.id,
        "source_type": policy.source_type,
        "status": policy.status,
        "use_permitted": policy.use_permitted,
        "terms_url": policy.terms_url,
        "privacy_policy_url": policy.privacy_policy_url,
        "permission_basis_evidence": policy.permission_basis_evidence,
        "terms_review_evidence": policy.terms_review_evidence,
        "policy_review_evidence": policy.policy_review_evidence,
        "approval_note": policy.approval_note,
        "decision_note": policy.decision_note,
        "approved_by_id": policy.approved_by_id,
        "approved_at": _iso(policy.approved_at),
        "last_decided_by_id": policy.last_decided_by_id,
        "last_decided_at": _iso(policy.last_decided_at),
        "review_history": [_source_policy_review_out(row) for row in (reviews or [])],
        "created_at": _iso(policy.created_at),
        "updated_at": _iso(policy.updated_at),
    }


def _source_out(source: models.ProspectingSource, reviews: Optional[list[models.ProspectingSourceReview]] = None) -> dict[str, Any]:
    return {
        "id": source.id,
        "label": source.label,
        "origin_url": source.origin_url,
        "hostname": source.hostname,
        "source_type": source.source_type,
        "catalog_policy_id": source.catalog_policy_id,
        "terms_url": source.terms_url,
        "privacy_policy_url": source.privacy_policy_url,
        "permission_basis_evidence": source.permission_basis_evidence,
        "terms_review_evidence": source.terms_review_evidence,
        "policy_review_evidence": source.policy_review_evidence,
        "use_permitted": source.use_permitted,
        "status": source.status,
        "approval_note": source.approval_note,
        "decision_note": source.decision_note,
        "last_decided_by_id": source.last_decided_by_id,
        "last_decided_at": _iso(source.last_decided_at),
        "approved_by_id": source.approved_by_id,
        "approved_at": _iso(source.approved_at),
        "review_history": [_source_review_out(row) for row in (reviews or [])],
        "robots_status": source.robots_status,
        "robots_checked_at": _iso(source.robots_checked_at),
        "robots_crawl_delay_seconds": source.robots_crawl_delay_seconds,
        "created_by_id": source.created_by_id,
        "created_at": _iso(source.created_at),
        "updated_at": _iso(source.updated_at),
    }


def _prospect_out(
    prospect: models.Prospect,
    company: Optional[models.ProspectCompany] = None,
) -> dict[str, Any]:
    return {
        "id": prospect.id,
        "company_id": prospect.company_id,
        "discovery_run_id": prospect.discovery_run_id,
        "full_name": prospect.full_name,
        "job_title": prospect.job_title,
        "email": prospect.email,
        "email_source_url": prospect.email_source_url,
        "phone": prospect.phone,
        "phone_source_url": prospect.phone_source_url,
        "source_type": prospect.source_type,
        "auto_staged": prospect.auto_staged,
        "follow_up_status": "ready_for_manual_follow_up" if prospect.auto_staged and not prospect.opted_out and prospect.review_status != "rejected" and bool(prospect.email or prospect.phone) else "not_ready",
        "follow_up_label": "Ready for manual follow-up · verify cited business/contact evidence before contacting" if prospect.auto_staged and not prospect.opted_out and prospect.review_status != "rejected" and bool(prospect.email or prospect.phone) else "Manual review required",
        "company_name": company.company_name if company else prospect.company_name,
        "company_domain": company.company_domain if company and company.company_domain else prospect.company_domain,
        "company_city": company.city if company else None,
        "company_country_code": company.country_code if company else None,
        "company_review_status": company.review_status if company else None,
        "company_fit_status": company.fit_status if company else None,
        "company_recommended_offer": company.recommended_offer if company else None,
        "profile_url": prospect.profile_url,
        "source_urls": prospect.source_urls or [],
        "source_evidence": prospect.source_evidence,
        "review_status": prospect.review_status,
        "review_note": prospect.review_note,
        "reviewed_by_id": prospect.reviewed_by_id,
        "reviewed_at": _iso(prospect.reviewed_at),
        "fit_status": prospect.fit_status,
        "fit_score": prospect.fit_score,
        "fit_notes": prospect.fit_notes,
        "fit_reviewed_by_id": prospect.fit_reviewed_by_id,
        "fit_reviewed_at": _iso(prospect.fit_reviewed_at),
        "opted_out": prospect.opted_out,
        "created_by_id": prospect.created_by_id,
        "created_at": _iso(prospect.created_at),
        "updated_at": _iso(prospect.updated_at),
    }


def _segment_out(segment: models.ProspectingSegment) -> dict[str, Any]:
    return {
        "id": segment.id,
        "slug": segment.slug,
        "name": segment.name,
        "description": segment.description,
        "offer": segment.offer,
        "pain_point": segment.pain_point,
        "criteria": segment.criteria or [],
        "reference_examples": segment.reference_examples or [],
        "target_markets": segment.target_markets or {},
        "priority_rank": segment.priority_rank,
        "status": segment.status,
        "created_by_id": segment.created_by_id,
        "updated_by_id": segment.updated_by_id,
        "created_at": _iso(segment.created_at),
        "updated_at": _iso(segment.updated_at),
    }


def _company_out(
    company: models.ProspectCompany,
    *,
    segment: Optional[models.ProspectingSegment] = None,
    people_count: int = 0,
) -> dict[str, Any]:
    return {
        "id": company.id,
        "segment_id": company.segment_id,
        "segment_name": segment.name if segment else None,
        "discovery_run_id": company.discovery_run_id,
        "company_name": company.company_name,
        "website_url": company.website_url,
        "company_domain": company.company_domain,
        "industry": company.industry,
        "business_email": company.business_email,
        "business_email_source_url": company.business_email_source_url,
        "business_phone": company.business_phone,
        "business_phone_source_url": company.business_phone_source_url,
        "source_type": company.source_type,
        "auto_staged": company.auto_staged,
        "follow_up_status": "ready_for_manual_follow_up" if company.auto_staged and not company.opted_out and company.review_status != "rejected" else "not_ready",
        "follow_up_label": "Ready for manual follow-up · verify cited business/contact evidence before contacting" if company.auto_staged and not company.opted_out and company.review_status != "rejected" else "Manual review required",
        "description": company.description,
        "city": company.city,
        "region": company.region,
        "country_code": company.country_code,
        "source_urls": company.source_urls or [],
        "source_evidence": company.source_evidence,
        "review_status": company.review_status,
        "review_note": company.review_note,
        "reviewed_by_id": company.reviewed_by_id,
        "reviewed_at": _iso(company.reviewed_at),
        "fit_status": company.fit_status,
        "fit_score": company.fit_score,
        "fit_notes": company.fit_notes,
        "recommended_offer": company.recommended_offer,
        "research_confidence": company.research_confidence,
        "research_evidence": company.research_evidence or [],
        "fit_reviewed_by_id": company.fit_reviewed_by_id,
        "fit_reviewed_at": _iso(company.fit_reviewed_at),
        "opted_out": company.opted_out,
        "people_count": people_count,
        "created_by_id": company.created_by_id,
        "created_at": _iso(company.created_at),
        "updated_at": _iso(company.updated_at),
    }


def _run_out(run: models.ProspectingDiscoveryRun, source_label: Optional[str] = None) -> dict[str, Any]:
    return {
        "id": run.id,
        "source_id": run.source_id,
        "segment_id": run.segment_id,
        "source_label": source_label,
        "page_urls": run.page_urls or [],
        "pages_requested": run.pages_requested,
        "pages_fetched": run.pages_fetched,
        "companies_staged": run.companies_staged,
        "prospects_staged": run.prospects_staged,
        "suppressed_skipped": run.suppressed_skipped,
        "duplicates_skipped": run.duplicates_skipped,
        "status": run.status,
        "robots_status": run.robots_status,
        "error": run.error,
        "created_by_id": run.created_by_id,
        "created_at": _iso(run.created_at),
        "finished_at": _iso(run.finished_at),
    }


def _page_out(page: models.ProspectingSourcePage) -> dict[str, Any]:
    return {
        "id": page.id,
        "url": page.url,
        "http_status": page.http_status,
        "content_type": page.content_type,
        "title": page.title,
        "content_sha256": page.content_sha256,
        "business_count": page.business_count,
        "contact_count": page.contact_count,
        "fetch_error": page.fetch_error,
        "fetched_at": _iso(page.fetched_at),
    }


def _suppression_out(row: models.ProspectSuppression) -> dict[str, Any]:
    return {
        "id": row.id,
        "email": row.email_normalized,
        "company_domain": row.company_domain,
        "phone": row.phone_normalized,
        "reason": row.reason,
        "evidence": row.evidence,
        "created_by_id": row.created_by_id,
        "created_at": _iso(row.created_at),
    }


def _record_state(record: Any) -> dict[str, Any]:
    """Keep audit snapshots limited to workflow state; never copy prospect PII."""
    return {
        "review_status": record.review_status,
        "fit_status": record.fit_status,
        "fit_score": record.fit_score,
        "opted_out": bool(record.opted_out),
    }


def _add_record_event(
    db: Session,
    *,
    entity_type: str,
    entity_id: int,
    event_type: str,
    actor_id: Optional[int],
    changed_fields: list[str],
    before_state: Optional[dict[str, Any]] = None,
    after_state: Optional[dict[str, Any]] = None,
) -> None:
    db.add(models.ProspectingRecordEvent(
        entity_type=entity_type,
        entity_id=entity_id,
        event_type=event_type,
        actor_id=actor_id,
        changed_fields=sorted(set(changed_fields)),
        before_state=before_state,
        after_state=after_state,
        occurred_at=_now(),
    ))


def _mark_person_suppressed(db: Session, person: models.Prospect, actor_id: Optional[int]) -> None:
    before_state = _record_state(person)
    was_opted_out = bool(person.opted_out)
    person.opted_out = True
    if not was_opted_out:
        _add_record_event(
            db, entity_type="person", entity_id=person.id, event_type="suppressed",
            actor_id=actor_id, changed_fields=["opted_out"],
            before_state=before_state, after_state=_record_state(person),
        )


def _add_suppression_if_missing(
    db: Session,
    *,
    email: Optional[str] = None,
    company_domain: Optional[str] = None,
    phone: Optional[str] = None,
    reason: str,
    evidence: str,
    actor_id: Optional[int],
) -> None:
    normalized_email = _normalized_email(email)
    normalized_domain = _normalized_domain(company_domain)
    normalized_phone = _normalized_phone(phone)

    def suppression_exists(field: str, value: Optional[str]) -> bool:
        if not value:
            return False
        persisted = db.query(models.ProspectSuppression.id).filter_by(**{field: value}).first()
        pending = any(
            isinstance(row, models.ProspectSuppression) and getattr(row, field) == value
            for row in db.new
        )
        return bool(persisted or pending)

    for field, value in (
        ("email_normalized", normalized_email),
        ("company_domain", normalized_domain),
        ("phone_normalized", normalized_phone),
    ):
        if not value or suppression_exists(field, value):
            continue
        db.add(models.ProspectSuppression(
            email_normalized=value if field == "email_normalized" else None,
            company_domain=value if field == "company_domain" else None,
            phone_normalized=value if field == "phone_normalized" else None,
            reason=reason[:120],
            evidence=evidence[:2000],
            created_by_id=actor_id,
        ))


def _record_event_out(row: models.ProspectingRecordEvent) -> dict[str, Any]:
    return {
        "id": row.id,
        "entity_type": row.entity_type,
        "entity_id": row.entity_id,
        "event_type": row.event_type,
        "actor_id": row.actor_id,
        "changed_fields": row.changed_fields or [],
        "before_state": row.before_state,
        "after_state": row.after_state,
        "occurred_at": _iso(row.occurred_at),
    }


def _activity_out(row: models.ProspectingActivity) -> dict[str, Any]:
    return {
        "id": row.id,
        "entity_type": row.entity_type,
        "entity_id": row.entity_id,
        "activity_type": row.activity_type,
        "channel": row.channel,
        "subject": row.subject,
        "body_text": row.body_text,
        "outcome": row.outcome,
        "status": row.status,
        "due_at": _iso(row.due_at),
        "completed_at": _iso(row.completed_at),
        "created_by_id": row.created_by_id,
        "created_at": _iso(row.created_at),
        "updated_at": _iso(row.updated_at),
    }


def _activity_due_at(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _check_activity_target(
    db: Session,
    entity_type: str,
    entity_id: int,
    activity_type: Optional[str] = None,
    channel: Optional[str] = None,
) -> bool:
    """Return whether target is suppressed; reject unknown targets."""
    if entity_type == "company":
        record = db.get(models.ProspectCompany, entity_id)
        if not record:
            raise HTTPException(status_code=404, detail="Company record not found.")
        suppressed = bool(
            record.opted_out
            or _is_suppressed(db, record.business_email, record.company_domain)
            or (channel == "phone" and _is_suppressed(db, None, record.company_domain, record.business_phone))
        )
    else:
        record = db.get(models.Prospect, entity_id)
        if not record:
            raise HTTPException(status_code=404, detail="Person record not found.")
        company = db.get(models.ProspectCompany, record.company_id) if record.company_id else None
        suppressed = bool(
            record.opted_out
            or (company and company.opted_out)
            or _is_suppressed(db, record.email, record.company_domain or (company.company_domain if company else None))
            or (channel == "phone" and _is_suppressed(
                db, None, record.company_domain or (company.company_domain if company else None),
                record.phone or (company.business_phone if company else None),
            ))
        )
    if suppressed and activity_type and activity_type != "note":
        raise HTTPException(status_code=409, detail="This record is opted out or suppressed. PEGTech cannot create a follow-up task, message draft or contact attempt for it.")
    if activity_type == "draft":
        if entity_type == "company":
            reviewed_and_fit = record.review_status == "approved" and record.fit_status == "fit"
        else:
            reviewed_and_fit = bool(
                record.review_status == "approved"
                and record.fit_status == "fit"
                and company
                and company.review_status == "approved"
                and company.fit_status == "fit"
            )
        if not reviewed_and_fit:
            raise HTTPException(status_code=409, detail="A staff member must approve the cited evidence and mark both the record and company as a fit before saving a message draft.")
    return suppressed


def _add_import_error(item: _ImportRowPlan, message: str) -> None:
    if item.status != "error":
        item.status = "error"
    if message not in item.messages:
        item.messages.append(message)


def _company_name_key(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    return " ".join(value.casefold().split())


def _find_import_company(
    db: Session,
    company_name: Optional[str],
    company_domain: Optional[str],
) -> tuple[Optional[models.ProspectCompany], bool]:
    """Resolve a company strictly; never link an unrelated same-name domain."""
    domain = _normalized_domain(company_domain)
    if domain:
        exact = db.query(models.ProspectCompany).filter_by(company_domain=domain).first()
        if exact:
            return exact, False
        name_key = _company_name_key(company_name)
        if name_key:
            named = db.query(models.ProspectCompany).filter(
                func.lower(models.ProspectCompany.company_name) == name_key
            ).limit(2).all()
            if len(named) == 1 and not named[0].company_domain:
                return named[0], False
            if named:
                return None, True
        return None, False
    name_key = _company_name_key(company_name)
    if not name_key:
        return None, False
    named = db.query(models.ProspectCompany).filter(
        func.lower(models.ProspectCompany.company_name) == name_key
    ).limit(2).all()
    if len(named) == 1:
        return named[0], False
    return None, len(named) > 1


def _import_plan_summary(plan: _ProspectingImportPlan) -> dict[str, Any]:
    result_rows = list(plan.row_issues)
    result_rows.extend({
        "row": item.row_number,
        "record_type": item.payload.record_type,
        "status": item.status,
        "messages": item.messages,
    } for item in plan.items)
    result_rows.sort(key=lambda row: row["row"])
    company_ready = sum(item.status == "ready" and item.payload.record_type == "company" for item in plan.items)
    person_ready = sum(item.status == "ready" and item.payload.record_type == "person" for item in plan.items)
    duplicate_count = sum(item.status == "duplicate" for item in plan.items)
    error_count = len(plan.row_issues) + sum(item.status == "error" for item in plan.items)
    return {
        "total_rows": plan.parse_result.total_rows,
        "companies_to_import": company_ready,
        "people_to_import": person_ready,
        "duplicates_to_skip": duplicate_count,
        "error_count": error_count,
        "rows": result_rows,
    }


def _build_prospecting_import_plan(db: Session, raw_csv: bytes) -> _ProspectingImportPlan:
    parsed = parse_prospecting_csv(raw_csv)
    items = [_ImportRowPlan(row_number=row.row_number, payload=row.payload) for row in parsed.rows]
    plan = _ProspectingImportPlan(
        parse_result=parsed,
        items=items,
        row_issues=[
            {"row": issue.row_number, "record_type": None, "status": "error", "messages": issue.messages}
            for issue in parsed.issues
        ],
    )

    # Every row must cite a safe HTTPS page. This validates citations only;
    # import never fetches URLs or stores a copy of the CSV.
    for item in items:
        try:
            source_host = _host_for_evidence_url(db, item.payload.source_url)
            item.source_url = validate_explicit_page_url(item.payload.source_url, source_host)
            if item.payload.email:
                item.email_source_url = validate_explicit_page_url(item.payload.email_source_url or "", source_host)
                if item.email_source_url != item.source_url:
                    _add_import_error(item, "Email source must be the exact source URL cited in this row.")
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, str) else "Source citation is not allowed."
            _add_import_error(item, detail)

        if item.payload.segment_slug:
            segment = db.query(models.ProspectingSegment).filter_by(slug=item.payload.segment_slug).first()
            if not segment or segment.status != "active":
                _add_import_error(item, "segment_slug must name an active campaign segment.")
            else:
                item.segment_id = segment.id

    company_rows_by_dedupe: dict[str, _ImportRowPlan] = {}
    company_rows_by_domain: dict[str, _ImportRowPlan] = {}
    company_rows_by_name: dict[str, list[_ImportRowPlan]] = {}

    # Prepare company records first so person rows may refer to a company row
    # appearing later in the same CSV. A person's company text alone never
    # creates a company: a matching company row or existing company is needed.
    for item in items:
        payload = item.payload
        if payload.record_type != "company":
            continue
        domain = _normalized_domain(payload.company_domain)
        website_host: Optional[str] = None
        if payload.website_url:
            try:
                website_host = _normalized_domain(urlsplit(payload.website_url).hostname)
            except ValueError:
                website_host = None
        if payload.company_domain and not domain:
            _add_import_error(item, "company_domain must be a hostname only.")
        if domain and website_host and domain != website_host:
            _add_import_error(item, "company_domain must match the hostname in website_url.")
        if domain is None:
            domain = website_host
        item.company_domain = domain
        item.company_dedupe_key = _company_dedupe_key(payload.company_name or "", domain)
        if item.status == "error":
            continue
        if _is_suppressed(db, None, domain):
            _add_import_error(item, "This company domain is on the local suppression ledger.")
            continue
        if _find_matching_crm_lead(
            db, company_name=payload.company_name, company_domain=domain, city=payload.city,
        ):
            item.status = "duplicate"
            item.crm_duplicate = True
            item.messages.append("Business already exists in PEGTech's CRM; it will not be imported into prospecting.")
            company_rows_by_dedupe[item.company_dedupe_key] = item
            if domain:
                company_rows_by_domain.setdefault(domain, item)
            name_key = _company_name_key(payload.company_name)
            if name_key:
                company_rows_by_name.setdefault(name_key, []).append(item)
            continue

        identity = item.company_dedupe_key
        prior = company_rows_by_dedupe.get(identity)
        if prior:
            if prior.status == "error":
                _add_import_error(item, "A matching company row earlier in the CSV is invalid; fix that row first.")
                continue
            item.status = "duplicate"
            item.company_ref_row = prior.company_ref_row or prior.row_number
            item.company_id = prior.company_id
            item.messages.append("Duplicate company row; it will not create a second company.")
            company_row = prior
        else:
            existing, ambiguous = _find_import_company(db, payload.company_name, domain)
            if ambiguous:
                _add_import_error(item, "Company name matches more than one existing record; provide its exact domain.")
                continue
            if existing:
                if existing.opted_out or _is_suppressed(db, None, existing.company_domain):
                    _add_import_error(item, "This company is opted out or suppressed and cannot be imported.")
                    continue
                item.status = "duplicate"
                item.company_id = existing.id
                item.messages.append("Company already exists; it will be reused, not overwritten.")
            else:
                item.status = "ready"
            company_rows_by_dedupe[identity] = item
            company_row = item

        if company_row.company_domain:
            company_rows_by_domain.setdefault(company_row.company_domain, company_row)
        name_key = _company_name_key(company_row.payload.company_name)
        if name_key:
            name_matches = company_rows_by_name.setdefault(name_key, [])
            if company_row not in name_matches:
                name_matches.append(company_row)

    seen_people: dict[str, _ImportRowPlan] = {}
    for item in items:
        payload = item.payload
        if payload.record_type != "person" or item.status == "error":
            continue

        person_email = _normalized_email(str(payload.email)) if payload.email else None
        if _find_matching_crm_lead(
            db,
            company_name=payload.company_name,
            company_domain=payload.company_domain,
            city=payload.city,
            email=person_email,
        ):
            item.status = "duplicate"
            item.crm_duplicate = True
            item.messages.append("Business or published contact already exists in PEGTech's CRM; the row will not be imported.")
            continue

        domain = _normalized_domain(payload.company_domain)
        company, ambiguous = _find_import_company(db, payload.company_name, domain)
        company_row: Optional[_ImportRowPlan] = None
        if ambiguous:
            _add_import_error(item, "Company match is ambiguous; include its exact company_domain.")
            continue
        if company is None:
            if domain:
                company_row = company_rows_by_domain.get(domain)
                if company_row is None and payload.company_name:
                    name_matches = company_rows_by_name.get(_company_name_key(payload.company_name) or "", [])
                    if len(name_matches) == 1 and not name_matches[0].company_domain:
                        company_row = name_matches[0]
                    elif name_matches:
                        _add_import_error(item, "The company name does not match the supplied company_domain.")
                        continue
            elif payload.company_name:
                name_matches = company_rows_by_name.get(_company_name_key(payload.company_name) or "", [])
                if len(name_matches) == 1:
                    company_row = name_matches[0]
                elif len(name_matches) > 1:
                    _add_import_error(item, "Company name matches multiple CSV rows; include company_domain.")
                    continue
            if company_row is None:
                _add_import_error(item, "No matching company exists. Add a company row or create the company first; a person's company text alone does not create one.")
                continue
            if company_row.status == "error":
                _add_import_error(item, "The matching company row is invalid; fix it before importing this person.")
                continue
            if company_row.company_id:
                company = db.get(models.ProspectCompany, company_row.company_id)
            else:
                item.company_ref_row = company_row.company_ref_row or company_row.row_number
                domain = company_row.company_domain

        item.company_id = company.id if company else None
        if company and (company.opted_out or _is_suppressed(db, None, company.company_domain)):
            _add_import_error(item, "The matched company is opted out or suppressed.")
            continue
        if domain and _is_suppressed(db, None, domain):
            _add_import_error(item, "The matched company domain is on the local suppression ledger.")
            continue

        email = _normalized_email(str(payload.email)) if payload.email else None
        if payload.email and not email:
            _add_import_error(item, "Email address is invalid.")
            continue
        if _is_suppressed(db, email, company.company_domain if company else domain):
            _add_import_error(item, "This email or company domain is on the local suppression ledger.")
            continue

        if email:
            dedupe_key = _hash_key(f"email:{email}")
            file_identity = dedupe_key
        else:
            company_identity = f"db:{company.id}" if company else f"csv:{company_row.company_dedupe_key if company_row else ''}"
            name_key = " ".join((payload.person_name or "").casefold().split())
            file_identity = f"person:{company_identity}:{name_key}"
            dedupe_key = _hash_key(f"person:{company.id}:{name_key}") if company else None
        item.person_dedupe_key = dedupe_key
        item.person_file_identity = file_identity

        prior_person = seen_people.get(file_identity)
        if prior_person:
            item.status = "duplicate"
            item.messages.append("Duplicate person row in this CSV; only the first row can be imported.")
            continue
        seen_people[file_identity] = item
        if dedupe_key and db.query(models.Prospect.id).filter_by(dedupe_key=dedupe_key).first():
            item.status = "duplicate"
            item.messages.append("Person already exists; it will not be overwritten.")
            continue
        item.status = "ready"

    return plan


def _prospecting_import_preview_token(raw_csv: bytes, staff_id: int) -> tuple[str, int]:
    expires_at = int(time.time()) + IMPORT_PREVIEW_TTL_SECONDS
    digest = sha256(raw_csv).hexdigest()
    signed = f"{staff_id}:{expires_at}:{digest}"
    signature = hmac.new(JWT_SECRET.encode("utf-8"), signed.encode("utf-8"), sha256).hexdigest()
    return f"{expires_at}.{digest}.{signature}", expires_at


def _verify_prospecting_import_preview_token(token: str, raw_csv: bytes, staff_id: int) -> bool:
    try:
        expiry_text, expected_digest, signature = token.split(".", 2)
        expires_at = int(expiry_text)
    except (ValueError, TypeError):
        return False
    if expires_at < int(time.time()) or expires_at > int(time.time()) + IMPORT_PREVIEW_TTL_SECONDS + 5:
        return False
    digest = sha256(raw_csv).hexdigest()
    if not hmac.compare_digest(expected_digest, digest):
        return False
    signed = f"{staff_id}:{expires_at}:{digest}"
    expected_signature = hmac.new(JWT_SECRET.encode("utf-8"), signed.encode("utf-8"), sha256).hexdigest()
    return hmac.compare_digest(signature, expected_signature)


def _commit_prospecting_import(db: Session, staff: models.AdminUser, plan: _ProspectingImportPlan) -> dict[str, int]:
    summary = _import_plan_summary(plan)
    if summary["error_count"]:
        raise HTTPException(status_code=409, detail="The CSV, citation, or record state changed after preview; review the new validation errors before importing.")

    companies_by_row: dict[int, models.ProspectCompany] = {}
    companies_imported = 0
    people_imported = 0
    duplicates_skipped = summary["duplicates_to_skip"]
    now = _now()

    try:
        for item in plan.items:
            if item.payload.record_type != "company":
                continue
            if item.status == "duplicate":
                if item.company_id:
                    company = db.get(models.ProspectCompany, item.company_id)
                    if company:
                        companies_by_row[item.row_number] = company
                elif item.company_ref_row:
                    company = companies_by_row.get(item.company_ref_row)
                    if company:
                        companies_by_row[item.row_number] = company
                continue
            key = item.company_dedupe_key
            if not key:
                raise HTTPException(status_code=409, detail="Company import plan is incomplete; run preview again.")
            existing = db.query(models.ProspectCompany).filter_by(dedupe_key=key).first()
            if existing:
                companies_by_row[item.row_number] = existing
                duplicates_skipped += 1
                continue
            payload = item.payload
            company = models.ProspectCompany(
                segment_id=item.segment_id,
                dedupe_key=key,
                company_name=payload.company_name or "",
                website_url=payload.website_url,
                company_domain=item.company_domain,
                industry=payload.industry,
                description=payload.description,
                city=payload.city,
                region=payload.region,
                country_code=payload.country_code,
                source_urls=[item.source_url or payload.source_url],
                source_evidence=payload.source_evidence,
                review_status="pending",
                fit_status="pending",
                opted_out=False,
                created_by_id=staff.id,
                created_at=now,
                updated_at=now,
            )
            db.add(company)
            db.flush()
            companies_by_row[item.row_number] = company
            _add_record_event(
                db, entity_type="company", entity_id=company.id, event_type="created",
                actor_id=staff.id,
                changed_fields=["company_name", "company_domain", "segment_id", "website_url", "industry", "business_email", "business_email_source_url", "business_phone", "business_phone_source_url", "description", "city", "region", "country_code", "source_urls", "source_evidence"],
                after_state=_record_state(company),
            )
            companies_imported += 1

        # Resolve duplicate company rows that pointed at an earlier row after
        # all first-occurrence records have either been reused or inserted.
        for item in plan.items:
            if item.payload.record_type == "company" and item.status == "duplicate" and item.row_number not in companies_by_row and item.company_ref_row:
                company = companies_by_row.get(item.company_ref_row)
                if company:
                    companies_by_row[item.row_number] = company

        for item in plan.items:
            if item.payload.record_type != "person":
                continue
            if item.status == "duplicate":
                continue
            company = db.get(models.ProspectCompany, item.company_id) if item.company_id else None
            if company is None and item.company_ref_row:
                company = companies_by_row.get(item.company_ref_row)
            if not company:
                raise HTTPException(status_code=409, detail=f"Company reference for CSV row {item.row_number} is no longer available; preview again.")
            payload = item.payload
            email = _normalized_email(str(payload.email)) if payload.email else None
            if company.opted_out or _is_suppressed(db, email, company.company_domain):
                raise HTTPException(status_code=409, detail=f"CSV row {item.row_number} is now suppressed; preview again.")
            person_name = payload.person_name or ""
            name_key = " ".join(person_name.casefold().split())
            key = _hash_key(f"email:{email}") if email else _hash_key(f"person:{company.id}:{name_key}")
            if db.query(models.Prospect.id).filter_by(dedupe_key=key).first():
                duplicates_skipped += 1
                continue
            prospect = models.Prospect(
                company_id=company.id,
                discovery_run_id=None,
                dedupe_key=key,
                full_name=person_name,
                job_title=payload.job_title,
                email=email,
                email_source_url=item.email_source_url if email else None,
                company_name=company.company_name,
                company_domain=company.company_domain,
                profile_url=payload.profile_url,
                source_urls=[item.source_url or payload.source_url],
                source_evidence=payload.source_evidence,
                review_status="pending",
                fit_status="pending",
                opted_out=False,
                created_by_id=staff.id,
                created_at=now,
                updated_at=now,
            )
            db.add(prospect)
            db.flush()
            _add_record_event(
                db, entity_type="person", entity_id=prospect.id, event_type="created",
                actor_id=staff.id,
                changed_fields=["company_id", "full_name", "job_title", "email", "email_source_url", "profile_url", "source_urls", "source_evidence"],
                after_state=_record_state(prospect),
            )
            people_imported += 1

        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A matching record was created concurrently; preview the CSV again before retrying.") from exc

    return {
        "companies_imported": companies_imported,
        "people_imported": people_imported,
        "duplicates_skipped": duplicates_skipped,
    }


@router.get("/imports/template")
def download_prospecting_import_template(
    _staff: models.AdminUser = Depends(require_staff()),
):
    return Response(
        content=",".join(PROSPECTING_CSV_COLUMNS) + "\r\n",
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="prospecting-import-template.csv"'},
    )


@router.post("/imports/preview")
async def preview_prospecting_import(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    _enforce_user_rate_limit("import_preview", staff.id, MAX_PROSPECTING_IMPORTS_PER_STAFF_PER_HOUR)
    raw_csv = await file.read(MAX_PROSPECTING_CSV_BYTES + 1)
    try:
        plan = _build_prospecting_import_plan(db, raw_csv)
    except ProspectingCSVFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result = _import_plan_summary(plan)
    if result["error_count"] == 0:
        token, expires_at = _prospecting_import_preview_token(raw_csv, staff.id)
        result["preview_token"] = token
        result["expires_at"] = expires_at
    else:
        result["preview_token"] = None
        result["expires_at"] = None
    return result


@router.post("/imports/commit")
async def commit_prospecting_import(
    file: UploadFile = File(...),
    preview_token: str = Form(...),
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    _enforce_user_rate_limit("import_commit", staff.id, MAX_PROSPECTING_IMPORTS_PER_STAFF_PER_HOUR)
    raw_csv = await file.read(MAX_PROSPECTING_CSV_BYTES + 1)
    if not _verify_prospecting_import_preview_token(preview_token, raw_csv, staff.id):
        raise HTTPException(status_code=409, detail="CSV changed or preview expired; preview the file again before importing.")
    try:
        plan = _build_prospecting_import_plan(db, raw_csv)
    except ProspectingCSVFileError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result = _import_plan_summary(plan)
    if result["error_count"]:
        raise HTTPException(status_code=409, detail="A citation or record state changed after preview; refresh the preview before importing.")
    imported = _commit_prospecting_import(db, staff, plan)
    return {"total_rows": result["total_rows"], **imported}


def _get_source(db: Session, source_id: int) -> models.ProspectingSource:
    source = db.get(models.ProspectingSource, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Prospecting source not found.")
    return source


def _get_segment(db: Session, segment_id: Optional[int], *, require_active: bool = True) -> Optional[models.ProspectingSegment]:
    if segment_id is None:
        return None
    segment = db.get(models.ProspectingSegment, segment_id)
    if not segment:
        raise HTTPException(status_code=404, detail="Campaign segment not found.")
    if require_active and segment.status != "active":
        raise HTTPException(status_code=409, detail="This campaign segment is paused or archived and cannot receive new records.")
    return segment


def _get_company(db: Session, company_id: Optional[int]) -> Optional[models.ProspectCompany]:
    if company_id is None:
        return None
    company = db.get(models.ProspectCompany, company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company record not found.")
    return company


def _host_for_evidence_url(db: Session, url: str) -> str:
    """Validate a cited public URL without requiring a host to be pre-registered."""
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        port = parts.port
    except (UnicodeError, ValueError):
        raise HTTPException(status_code=422, detail="Source evidence must use a valid HTTPS URL.")
    if parts.scheme.lower() != "https" or not host or port not in (None, 443):
        raise HTTPException(status_code=422, detail="Source evidence must use HTTPS on the standard web port.")
    source = db.query(models.ProspectingSource).filter_by(hostname=host).first()
    if source and not _source_is_usable_for_evidence(db, source):
        raise HTTPException(status_code=409, detail="This source was explicitly paused or rejected and cannot be used for new evidence.")
    try:
        validate_explicit_page_url(url, host)
    except CrawlPolicyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return host


def _validate_evidence_source_urls(db: Session, urls: list[str]) -> list[str]:
    if not urls or len(urls) > 25:
        raise HTTPException(status_code=422, detail="Provide between one and 25 HTTPS evidence links.")
    canonical: list[str] = []
    for url in urls:
        host = _host_for_evidence_url(db, url)
        canonical.append(validate_explicit_page_url(url, host))
    if len(set(canonical)) != len(canonical):
        raise HTTPException(status_code=422, detail="Duplicate source-evidence links are not allowed.")
    return canonical


def _get_prospect(db: Session, prospect_id: int) -> models.Prospect:
    prospect = db.get(models.Prospect, prospect_id)
    if not prospect:
        raise HTTPException(status_code=404, detail="Prospect not found.")
    return prospect


def _enforce_user_rate_limit(action: str, user_id: int, limit: int, window_seconds: int = 3600) -> None:
    allowed, retry_after = check_rate_limit(f"pegtech-prospecting:{action}:{user_id}", limit, window_seconds)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="This staff account has reached the internal prospecting action limit; wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )


def _source_is_currently_approved(db: Session, source: models.ProspectingSource) -> bool:
    if source.status != "approved" or not source.use_permitted or not source.approved_by_id or not source.approved_at:
        return False
    if not source.permission_basis_evidence or not source.terms_review_evidence or not source.policy_review_evidence:
        return False
    policy = (
        db.get(models.ProspectingSourcePolicy, source.catalog_policy_id)
        if source.catalog_policy_id
        else db.query(models.ProspectingSourcePolicy).filter_by(source_type=source.source_type).first()
    )
    if (
        not policy
        or policy.source_type != source.source_type
        or policy.status != "approved"
        or not policy.use_permitted
        or not policy.approved_by_id
        or not policy.approved_at
        or not policy.permission_basis_evidence
        or not policy.terms_review_evidence
        or not policy.policy_review_evidence
    ):
        return False
    return True


def _source_is_usable_for_discovery(
    db: Session,
    source: models.ProspectingSource,
    source_mode: str,
) -> bool:
    """Approved-only is available when desired; flexible mode accepts pending public hosts.

    Explicitly paused/rejected records and paused source classes always remain blocked.
    Auto-discovered records are labeled as such; they are not represented as owner-approved.
    """
    if _source_is_currently_approved(db, source):
        return True
    if source_mode != "flexible" or source.status not in {"pending", "auto_discovered"}:
        return False
    policy = (
        db.get(models.ProspectingSourcePolicy, source.catalog_policy_id)
        if source.catalog_policy_id
        else db.query(models.ProspectingSourcePolicy).filter_by(source_type=source.source_type).first()
    )
    return not policy or policy.status not in {"paused", "rejected"}


def _source_is_usable_for_evidence(db: Session, source: models.ProspectingSource) -> bool:
    """Allow citations from flexible-mode discovery; keep explicit rejects/pauses blocked."""
    return _source_is_usable_for_discovery(db, source, "flexible")


def _search_result_source_type(title: str, snippet: str, domain: str) -> str:
    text = f"{title} {snippet} {domain}".casefold()
    if re.search(r"\b(directory|directories|listing|listings|yellow pages|business index|business register)\b", text):
        return "public_business_directory"
    return "official_business_website"


def _source_for_search_result(
    db: Session,
    *,
    result: Any,
    staff_id: int,
    source_mode: str,
) -> tuple[Optional[models.ProspectingSource], Optional[str]]:
    """Bind a provider result to its exact HTTPS host, creating a transparent auto record in flexible mode."""
    try:
        parts = urlsplit(result.url)
        host = (parts.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        result_domain = (result.domain or "").encode("idna").decode("ascii").lower().rstrip(".")
        if not host or result_domain != host:
            return None, None
        canonical_url = validate_explicit_page_url(result.url, host)
    except (UnicodeError, ValueError, CrawlPolicyError):
        return None, None

    source = db.query(models.ProspectingSource).filter_by(hostname=host).first()
    if source:
        if not _source_is_usable_for_discovery(db, source, source_mode):
            return None, None
        return source, canonical_url
    if source_mode != "flexible":
        return None, None

    source_type = _search_result_source_type(result.title, result.snippet, host)
    policy = db.query(models.ProspectingSourcePolicy).filter_by(source_type=source_type).first()
    if policy and policy.status in {"paused", "rejected"}:
        return None, None
    source = models.ProspectingSource(
        label=_source_text(result.title, 160) or host,
        origin_url=f"https://{host}",
        hostname=host,
        source_type=source_type,
        status="auto_discovered",
        use_permitted=False,
        decision_note="Auto-discovered from a staff-triggered public web search in flexible mode; not individually owner-approved.",
        created_by_id=staff_id,
    )
    db.add(source)
    db.flush()
    return source, canonical_url


def _ensure_source_approved(db: Session, source: models.ProspectingSource) -> None:
    if not _source_is_currently_approved(db, source):
        if source.catalog_policy_id:
            raise HTTPException(status_code=409, detail="This source or its owner-approved source-class policy is no longer approved.")
        raise HTTPException(status_code=409, detail="This source is not owner-approved for public-page research.")


def _normalized_phone(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    raw = " ".join(str(value).strip().split())
    digits = re.sub(r"\D", "", raw)
    if not 7 <= len(digits) <= 15:
        return None
    return digits


def _find_prospect_by_phone(
    db: Session,
    phone: Optional[str],
    *,
    full_name: Optional[str] = None,
    exclude_id: Optional[int] = None,
) -> Optional[models.Prospect]:
    normalized = _normalized_phone(phone)
    if not normalized:
        return None
    normalized_name = " ".join(full_name.casefold().split()) if full_name else None
    query = db.query(models.Prospect).filter(models.Prospect.phone.isnot(None))
    if exclude_id is not None:
        query = query.filter(models.Prospect.id != exclude_id)
    return next((
        row for row in query.order_by(models.Prospect.id).all()
        if _normalized_phone(row.phone) == normalized
        and (normalized_name is None or " ".join((row.full_name or "").casefold().split()) == normalized_name)
    ), None)


def _is_suppressed(
    db: Session,
    email: Optional[str],
    company_domain: Optional[str] = None,
    phone: Optional[str] = None,
) -> bool:
    normalized_email = _normalized_email(email)
    normalized_phone = _normalized_phone(phone)
    if normalized_email and db.query(models.ProspectSuppression.id).filter_by(email_normalized=normalized_email).first():
        return True
    if normalized_phone and db.query(models.ProspectSuppression.id).filter_by(phone_normalized=normalized_phone).first():
        return True
    email_domain = normalized_email.rsplit("@", 1)[-1] if normalized_email and "@" in normalized_email else None
    domains = {value for value in (_normalized_domain(company_domain), _normalized_domain(email_domain)) if value}
    if domains and db.query(models.ProspectSuppression.id).filter(models.ProspectSuppression.company_domain.in_(domains)).first():
        return True
    if normalized_email and db.query(models.Prospect.id).filter_by(email=normalized_email, opted_out=True).first():
        return True
    if normalized_phone:
        opted_out_phones = db.query(models.Prospect.phone).filter(
            models.Prospect.opted_out.is_(True), models.Prospect.phone.isnot(None),
        ).all()
        if any(_normalized_phone(row[0]) == normalized_phone for row in opted_out_phones):
            return True
    return False


def _company_dedupe_key(company_name: str, company_domain: Optional[str] = None) -> str:
    domain = _normalized_domain(company_domain)
    identity = f"domain:{domain}" if domain else f"name:{' '.join(company_name.casefold().split())}"
    return _hash_key(identity)


def _find_company(db: Session, company_name: Optional[str], company_domain: Optional[str] = None) -> Optional[models.ProspectCompany]:
    domain = _normalized_domain(company_domain)
    if domain:
        key = _company_dedupe_key(company_name or domain, domain)
        found = db.query(models.ProspectCompany).filter_by(dedupe_key=key).first()
        if found:
            return found
        found = db.query(models.ProspectCompany).filter_by(company_domain=domain).first()
        if found:
            return found
    if company_name and company_name.strip():
        normalized = " ".join(company_name.casefold().split())
        key = _company_dedupe_key(company_name)
        found = db.query(models.ProspectCompany).filter_by(dedupe_key=key).first()
        if found:
            return found
        return db.query(models.ProspectCompany).filter(
            func.lower(models.ProspectCompany.company_name) == normalized
        ).first()
    return None


def _domains_refer_to_same_business(left: Optional[str], right: Optional[str]) -> bool:
    left_domain = _normalized_domain(left)
    right_domain = _normalized_domain(right)
    if not left_domain or not right_domain:
        return False
    return (
        left_domain == right_domain
        or left_domain.endswith("." + right_domain)
        or right_domain.endswith("." + left_domain)
    )


def _find_matching_crm_lead(
    db: Session,
    *,
    company_name: Optional[str] = None,
    company_domain: Optional[str] = None,
    city: Optional[str] = None,
    email: Optional[str] = None,
    phone: Optional[str] = None,
) -> Optional[models.Lead]:
    """Find a private CRM duplicate by exact email, domain, or unambiguous name.

    Only an internal ID is used by callers; CRM lead details are never copied
    into prospecting records or returned from the discovery API.
    """
    normalized_email = _normalized_email(email)
    if normalized_email:
        match = db.query(models.Lead).filter(func.lower(models.Lead.email) == normalized_email).first()
        if match:
            return match

    normalized_phone = _normalized_phone(phone)
    if normalized_phone:
        for lead in db.query(models.Lead).filter(models.Lead.phone.isnot(None)).all():
            if _normalized_phone(lead.phone) == normalized_phone:
                return lead

    target_domain = _normalized_domain(company_domain)
    personal_email_domains = {
        "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.uk", "outlook.com",
        "hotmail.com", "live.com", "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com",
    }
    if not target_domain and normalized_email and "@" in normalized_email:
        email_domain = _normalized_domain(normalized_email.rsplit("@", 1)[-1])
        if email_domain and email_domain not in personal_email_domains:
            target_domain = email_domain
    if target_domain:
        # Candidate filtering is broad; exact host equivalence is checked in
        # Python so partial-string matches (e.g. example.com.evil) do not merge.
        candidates = db.query(models.Lead).filter(or_(
            models.Lead.website.ilike(f"%{target_domain}%"),
            models.Lead.email.ilike(f"%@{target_domain}"),
        )).limit(100).all()
        for lead in candidates:
            lead_domain = _normalized_domain(lead.website)
            if not lead_domain and lead.email and "@" in lead.email:
                lead_domain = _normalized_domain(lead.email.rsplit("@", 1)[-1])
            if _domains_refer_to_same_business(target_domain, lead_domain):
                return lead

    name_key = " ".join((company_name or "").casefold().split())
    if name_key:
        named = db.query(models.Lead).filter(
            func.lower(models.Lead.business_name) == name_key
        ).limit(2).all()
        target_city = " ".join((city or "").casefold().split())
        if len(named) == 1:
            lead_city = " ".join((named[0].city or "").casefold().split())
            if not target_city or not lead_city or target_city == lead_city:
                return named[0]
        if len(named) > 1 and target_city:
            for lead in named:
                if " ".join((lead.city or "").casefold().split()) == target_city:
                    return lead
    return None


def _upsert_auto_business(
    db: Session,
    run: models.ProspectingDiscoveryRun,
    page_url: str,
    business: ParsedBusiness,
    source_type: str,
    fit_context: Optional[dict[str, Any]] = None,
    research: Optional[Any] = None,
) -> tuple[Optional[models.ProspectCompany], bool, bool, bool]:
    """Stage one structured business; return company/new/suppressed/CRM-duplicate."""
    name = " ".join((business.company_name or "").split())[:255]
    if len(name) < 2:
        return None, False, False, False
    domain = _normalized_domain(business.company_domain)
    if domain and _is_suppressed(db, None, domain):
        return None, False, True, False
    email = _normalized_email(business.business_email)
    phone = business.business_phone.strip()[:40] if business.business_phone else None
    if email and _is_suppressed(db, email, domain):
        email = None
    if phone and _is_suppressed(db, None, domain, phone):
        phone = None
    website_url = _safe_profile_url(business.website_url)
    if _find_matching_crm_lead(
        db, company_name=name, company_domain=domain, city=business.city, email=email, phone=phone,
    ):
        return None, False, False, True
    company = _find_company(db, name, domain)
    result_created = company is None
    if company:
        if company.opted_out or _is_suppressed(db, None, company.company_domain):
            return None, False, True, False
        before_state = _record_state(company)
        changed_fields: list[str] = []
        urls = list(company.source_urls or [])
        if page_url not in urls:
            company.source_urls = (urls + [page_url])[:25]
            changed_fields.append("source_urls")
        for field, value in (
            ("website_url", website_url),
            ("company_domain", domain),
            ("industry", _source_text(business.industry, 160)),
            ("business_email", email),
            ("business_email_source_url", page_url if email else None),
            ("business_phone", phone),
            ("business_phone_source_url", page_url if phone else None),
            ("source_type", source_type),
            ("description", _source_text(business.description, 1000)),
            ("city", _source_text(business.city, 120)),
            ("region", _source_text(business.region, 120)),
            ("country_code", (business.country_code or "").strip().upper() or None),
        ):
            if value and not getattr(company, field):
                setattr(company, field, value)
                changed_fields.append(field)
        if not company.segment_id and run.segment_id:
            company.segment_id = run.segment_id
            changed_fields.append("segment_id")
        if research:
            old_evidence = list(company.research_evidence or [])
            known = {(item.get("source_url"), item.get("quote"), item.get("offer")) for item in old_evidence if isinstance(item, dict)}
            for item in research.evidence:
                identity = (item.get("source_url"), item.get("quote"), item.get("offer"))
                if identity not in known and len(old_evidence) < 25:
                    old_evidence.append(item)
                    known.add(identity)
            if old_evidence != list(company.research_evidence or []):
                company.research_evidence = old_evidence
                changed_fields.append("research_evidence")
            if company.fit_reviewed_at is None:
                confidence_rank = {"low": 1, "medium": 2, "high": 3}
                current_rank = confidence_rank.get(company.research_confidence or "", 0)
                new_rank = confidence_rank.get(research.confidence or "", 0)
                if research.recommended_offer and new_rank > current_rank:
                    if company.recommended_offer != research.recommended_offer:
                        company.recommended_offer = research.recommended_offer
                        changed_fields.append("recommended_offer")
                    company.research_confidence = research.confidence
                    changed_fields.append("research_confidence")
                    if company.fit_notes != research.fit_notes:
                        company.fit_notes = research.fit_notes
                        changed_fields.append("fit_notes")
                elif company.research_confidence is None and research.confidence:
                    company.research_confidence = research.confidence
                    changed_fields.append("research_confidence")
                    if not company.fit_notes and research.fit_notes:
                        company.fit_notes = research.fit_notes
                        changed_fields.append("fit_notes")
                elif not company.fit_notes and research.fit_notes:
                    company.fit_notes = research.fit_notes
                    changed_fields.append("fit_notes")
        if changed_fields:
            _add_record_event(
                db, entity_type="company", entity_id=company.id, event_type="source_updated",
                actor_id=run.created_by_id, changed_fields=changed_fields,
                before_state=before_state, after_state=_record_state(company),
            )
        return company, False, False, False

    context = fit_context or {}
    fit_score = context.get("fit_score")
    fit_reason = context.get("fit_reason")
    evidence = (
        f"Auto-staged from structured business information explicitly published on a {source_type.replace('_', ' ')} page. "
        "Staff must check the cited page and contact details before first follow-up."
    )
    fit_notes_parts = []
    if isinstance(fit_reason, str) and fit_reason.strip():
        fit_notes_parts.append(f"Search-result relevance suggestion (unverified): {fit_reason.strip()}")
    if research and research.fit_notes:
        fit_notes_parts.append(research.fit_notes)
    company = models.ProspectCompany(
        segment_id=run.segment_id,
        discovery_run_id=run.id,
        dedupe_key=_company_dedupe_key(name, domain),
        company_name=name,
        website_url=website_url,
        company_domain=domain,
        industry=_source_text(business.industry, 160),
        business_email=email,
        business_email_source_url=page_url if email else None,
        business_phone=phone,
        business_phone_source_url=page_url if phone else None,
        source_type=source_type,
        auto_staged=True,
        description=_source_text(business.description, 1000),
        city=_source_text(business.city, 120),
        region=_source_text(business.region, 120),
        country_code=(business.country_code or "").strip().upper() or None,
        source_urls=[page_url],
        source_evidence=evidence,
        review_status="pending",
        fit_status="pending",
        fit_score=fit_score if isinstance(fit_score, int) and 0 <= fit_score <= 100 else None,
        fit_notes=" ".join(fit_notes_parts)[:4000] or None,
        recommended_offer=research.recommended_offer if research else None,
        research_confidence=research.confidence if research else None,
        research_evidence=research.evidence if research else [],
        opted_out=False,
        created_by_id=run.created_by_id,
    )
    db.add(company)
    db.flush()
    _add_record_event(
        db, entity_type="company", entity_id=company.id, event_type="created",
        actor_id=run.created_by_id,
        changed_fields=["company_name", "website_url", "company_domain", "business_email", "business_phone", "source_type", "segment_id", "source_urls", "source_evidence", "recommended_offer", "research_confidence", "research_evidence"],
        after_state=_record_state(company),
    )
    return company, result_created, False, False


def _apply_contact(
    db: Session,
    run: models.ProspectingDiscoveryRun,
    page_url: str,
    source_type: str,
    contact: Any,
    seen: dict[str, models.Prospect],
    company: Optional[models.ProspectCompany] = None,
) -> tuple[bool, bool]:
    """Stage only named contacts with an explicitly published work email or phone."""
    full_name = " ".join((contact.full_name or "").split())[:200]
    email = _normalized_email(contact.email)
    phone = _normalized_phone(contact.phone)
    if not full_name or (not email and not phone):
        return False, False
    domain = _normalized_domain(getattr(contact, "company_domain", None))
    if email and _is_suppressed(db, email, domain):
        email = None
    if phone and _is_suppressed(db, None, domain, phone):
        phone = None
    if not email and not phone:
        return False, True

    company = company or _find_company(db, getattr(contact, "company_name", None), domain)
    if company and (company.opted_out or _is_suppressed(db, email, company.company_domain, phone)):
        return False, True
    normalized_name = " ".join(full_name.casefold().split())
    phone_seen_key = f"phone:{phone}:{normalized_name}" if phone else None
    dedupe_key = _hash_key(f"email:{email}") if email else _hash_key(phone_seen_key or "")
    email_match = db.query(models.Prospect).filter(func.lower(models.Prospect.email) == email).first() if email else None
    phone_match = _find_prospect_by_phone(db, phone, full_name=full_name) if phone else None
    email_identity = (seen.get(email) if email else None) or email_match
    phone_identity = (seen.get(phone_seen_key) if phone_seen_key else None) or phone_match
    if email and phone_identity:
        phone_identity_email = _normalized_email(phone_identity.email)
        identity_conflict = bool(phone_identity_email and phone_identity_email != email)
        if identity_conflict or (email_identity and email_identity is not phone_identity):
            # Keep the source-published number, but never merge records because
            # two named contacts happen to share a phone number.
            phone_identity = None
    existing = email_identity or phone_identity or db.query(models.Prospect).filter_by(dedupe_key=dedupe_key).first()
    if existing and (existing.opted_out or _is_suppressed(db, existing.email, existing.company_domain, existing.phone)):
        return False, True
    if existing:
        before_state = _record_state(existing)
        changed_fields: list[str] = []
        urls = list(existing.source_urls or [])
        if page_url not in urls:
            existing.source_urls = (urls + [page_url])[:25]
            changed_fields.append("source_urls")
        if email and not existing.email:
            existing.email = email
            existing.email_source_url = page_url
            changed_fields.extend(["email", "email_source_url"])
        if phone and not existing.phone:
            existing.phone = contact.phone[:40]
            existing.phone_source_url = page_url
            changed_fields.extend(["phone", "phone_source_url"])
        if company and not existing.company_id:
            existing.company_id = company.id
            existing.company_name = company.company_name
            existing.company_domain = company.company_domain
            changed_fields.extend(["company_id", "company_name", "company_domain"])
        if changed_fields:
            _add_record_event(
                db, entity_type="person", entity_id=existing.id, event_type="source_updated",
                actor_id=run.created_by_id, changed_fields=changed_fields,
                before_state=before_state, after_state=_record_state(existing),
            )
        seen[email or phone_seen_key or ""] = existing
        return False, False

    evidence = (
        f"The named contact and a published business/work email or phone were explicitly present on this {source_type.replace('_', ' ')} page. "
        "Staff must check the citation and work-contact context before first follow-up."
    )
    prospect = models.Prospect(
        company_id=company.id if company else None,
        discovery_run_id=run.id,
        dedupe_key=dedupe_key,
        full_name=full_name,
        job_title=_source_text(getattr(contact, "job_title", None), 255),
        email=email,
        email_source_url=page_url if email else None,
        phone=(contact.phone or "")[:40] if phone else None,
        phone_source_url=page_url if phone else None,
        source_type=source_type,
        auto_staged=True,
        company_name=(company.company_name if company else getattr(contact, "company_name", None) or "")[:255] or None,
        company_domain=company.company_domain if company else domain,
        profile_url=_safe_profile_url(getattr(contact, "profile_url", None)),
        source_urls=[page_url],
        source_evidence=evidence,
        review_status="pending",
        fit_status="pending",
        opted_out=False,
        created_by_id=run.created_by_id,
    )
    db.add(prospect)
    db.flush()
    _add_record_event(
        db, entity_type="person", entity_id=prospect.id, event_type="created",
        actor_id=run.created_by_id,
        changed_fields=["full_name", "job_title", "email", "email_source_url", "phone", "phone_source_url", "company_id", "source_urls", "source_evidence"],
        after_state=_record_state(prospect),
    )
    seen[email or phone_seen_key or ""] = prospect
    return True, False


def _business_matches_run(
    business: ParsedBusiness,
    *,
    run_context: dict[str, Any],
    page_url: str,
    source_type: str,
) -> bool:
    requested_type = run_context.get("business_type")
    if not isinstance(requested_type, str) or not requested_type.strip():
        return True
    evidence_text = " ".join(part for part in (business.company_name, business.industry, business.description) if part)
    if business_exclusion_reason(evidence_text):
        return False
    if not business_category_matches(evidence_text, requested_type):
        return False
    requested_country = run_context.get("country_code")
    if isinstance(requested_country, str) and business.country_code and business.country_code.upper() != requested_country.upper():
        return False
    if source_type == "official_business_website":
        page_host = _normalized_domain(urlsplit(page_url).hostname)
        # The source class is only applied to the business's own site; a third-party
        # publisher or directory cannot be relabelled as the prospect's official site.
        if not page_host or _normalized_domain(business.company_domain) != page_host:
            return False
    return True


def _record_request_attempt(
    db: Session,
    source: models.ProspectingSource,
    run: Optional[models.ProspectingDiscoveryRun] = None,
) -> None:
    now = _now()
    source.last_request_at = now
    if run is not None:
        run.worker_lease_until = now + timedelta(seconds=SOURCE_LOCK_SECONDS)
        source.crawl_lock_until = run.worker_lease_until
    db.commit()
    db.refresh(source)
    if run is not None:
        db.refresh(run)


@router.get("/segments")
def list_segments(
    db: Session = Depends(get_db),
    _staff: models.AdminUser = Depends(require_staff()),
):
    rows = db.query(models.ProspectingSegment).order_by(
        models.ProspectingSegment.priority_rank,
        models.ProspectingSegment.name,
    ).all()
    return [_segment_out(row) for row in rows]


@router.put("/segments/{segment_id}")
def update_segment(
    segment_id: int,
    payload: schemas.ProspectingSegmentUpdate,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    segment = db.get(models.ProspectingSegment, segment_id)
    if not segment:
        raise HTTPException(status_code=404, detail="Campaign segment not found.")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="Provide at least one campaign/ICP field to update.")
    for field, value in updates.items():
        setattr(segment, field, value)
    segment.updated_by_id = staff.id
    segment.updated_at = _now()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=422, detail="The campaign segment update violates a data constraint.")
    db.refresh(segment)
    return _segment_out(segment)


@router.get("/companies")
def list_companies(
    review_status: Optional[str] = Query(None, pattern="^(pending|approved|rejected)$"),
    fit_status: Optional[str] = Query(None, pattern="^(pending|fit|not_fit)$"),
    segment_id: Optional[int] = Query(None, ge=1),
    country_code: Optional[str] = Query(None, min_length=2, max_length=2),
    city: Optional[str] = Query(None, max_length=120),
    q: Optional[str] = Query(None, max_length=160),
    limit: int = Query(100, ge=1, le=MAX_LIST_SIZE),
    offset: int = Query(0, ge=0, le=100_000),
    db: Session = Depends(get_db),
    _staff: models.AdminUser = Depends(require_staff()),
):
    query = db.query(models.ProspectCompany)
    if review_status:
        query = query.filter(models.ProspectCompany.review_status == review_status)
    if fit_status:
        query = query.filter(models.ProspectCompany.fit_status == fit_status)
    if segment_id:
        query = query.filter(models.ProspectCompany.segment_id == segment_id)
    if country_code:
        query = query.filter(models.ProspectCompany.country_code == country_code.upper())
    if city and city.strip():
        query = query.filter(models.ProspectCompany.city.ilike(f"%{city.strip()}%"))
    if q and q.strip():
        needle = f"%{q.strip()}%"
        query = query.filter(or_(
            models.ProspectCompany.company_name.ilike(needle),
            models.ProspectCompany.company_domain.ilike(needle),
            models.ProspectCompany.industry.ilike(needle),
            models.ProspectCompany.description.ilike(needle),
        ))
    total = query.count()
    rows = query.order_by(models.ProspectCompany.created_at.desc(), models.ProspectCompany.id.desc()).offset(offset).limit(limit).all()
    ids = [row.id for row in rows]
    people_counts: dict[int, int] = {}
    segment_ids = {row.segment_id for row in rows if row.segment_id}
    segments = {row.id: row for row in db.query(models.ProspectingSegment).filter(models.ProspectingSegment.id.in_(segment_ids)).all()} if segment_ids else {}
    if ids:
        people_counts = dict(
            db.query(models.Prospect.company_id, func.count(models.Prospect.id))
            .filter(models.Prospect.company_id.in_(ids))
            .group_by(models.Prospect.company_id)
            .all()
        )
    return {
        "items": [_company_out(row, segment=segments.get(row.segment_id), people_count=people_counts.get(row.id, 0)) for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.post("/companies", status_code=201)
def create_company(
    payload: schemas.ProspectCompanyCreate,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    segment = _get_segment(db, payload.segment_id)
    source_urls = _validate_evidence_source_urls(db, payload.source_urls)
    domain = _normalized_domain(payload.company_domain)
    if payload.company_domain and not domain:
        raise HTTPException(status_code=422, detail="Enter a company hostname only, without a scheme or path.")
    if not domain and payload.website_url:
        try:
            domain = _normalized_domain(urlsplit(payload.website_url).hostname)
        except ValueError:
            domain = None
    business_email = _normalized_email(str(payload.business_email) if payload.business_email else None)
    business_phone = _normalized_phone(payload.business_phone)
    if payload.business_phone and not business_phone:
        raise HTTPException(status_code=422, detail="The published business phone is invalid.")
    if _is_suppressed(db, business_email, domain, business_phone):
        raise HTTPException(status_code=409, detail="This company domain or business contact is on PEGTech's local suppression ledger.")
    if _find_matching_crm_lead(
        db, company_name=payload.company_name, company_domain=domain, city=payload.city,
        email=business_email, phone=business_phone,
    ):
        raise HTTPException(status_code=409, detail="A matching business already exists in PEGTech's CRM; it will not be added to prospecting.")

    business_email_source_url = None
    if business_email:
        business_email_source_url = _validate_evidence_source_urls(db, [payload.business_email_source_url])[0]
        if business_email_source_url not in set(source_urls) or not payload.business_email_publication_confirmed:
            raise HTTPException(status_code=422, detail="A business email requires its exact cited source page and explicit publication confirmation.")
    elif payload.business_email_source_url:
        raise HTTPException(status_code=422, detail="A business-email source link is allowed only when a published business email is recorded.")

    business_phone_source_url = None
    if business_phone:
        business_phone_source_url = _validate_evidence_source_urls(db, [payload.business_phone_source_url])[0]
        if business_phone_source_url not in set(source_urls) or not payload.business_phone_publication_confirmed:
            raise HTTPException(status_code=422, detail="A business phone requires its exact cited source page and explicit publication confirmation.")
    elif payload.business_phone_source_url:
        raise HTTPException(status_code=422, detail="A business-phone source link is allowed only when a published business phone is recorded.")

    key = _company_dedupe_key(payload.company_name, domain)
    duplicate = db.query(models.ProspectCompany).filter_by(dedupe_key=key).first()
    if duplicate:
        raise HTTPException(status_code=409, detail=f"A company record already exists (ID {duplicate.id}).")
    company = models.ProspectCompany(
        segment_id=segment.id if segment else None,
        dedupe_key=key,
        company_name=payload.company_name,
        website_url=payload.website_url,
        company_domain=domain,
        industry=payload.industry,
        business_email=business_email,
        business_email_source_url=business_email_source_url,
        business_phone=payload.business_phone.strip() if business_phone else None,
        business_phone_source_url=business_phone_source_url,
        description=payload.description,
        city=payload.city,
        region=payload.region,
        country_code=payload.country_code,
        source_urls=source_urls,
        source_evidence=payload.source_evidence,
        review_status="pending",
        fit_status="pending",
        fit_score=payload.fit_score,
        fit_notes=payload.fit_notes,
        opted_out=False,
        created_by_id=staff.id,
    )
    db.add(company)
    try:
        db.flush()
        _add_record_event(
            db, entity_type="company", entity_id=company.id, event_type="created",
            actor_id=staff.id,
            changed_fields=["company_name", "segment_id", "website_url", "company_domain", "industry", "business_email", "business_email_source_url", "business_phone", "business_phone_source_url", "description", "city", "region", "country_code", "source_urls", "source_evidence", "fit_score", "fit_notes"],
            after_state=_record_state(company),
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A matching company record already exists.")
    db.refresh(company)
    return _company_out(company, segment=segment)


@router.put("/companies/{company_id}/review")
def review_company(
    company_id: int,
    payload: schemas.ProspectCompanyReviewIn,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    company = _get_company(db, company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company record not found.")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="Provide at least one company-review field.")
    before_state = _record_state(company)

    if "source_urls" in updates:
        company.source_urls = _validate_evidence_source_urls(db, updates["source_urls"])
    elif updates.get("review_status") == "approved":
        company.source_urls = _validate_evidence_source_urls(db, company.source_urls or [])

    if "segment_id" in updates:
        segment = _get_segment(db, updates["segment_id"])
        company.segment_id = segment.id if segment else None
    else:
        segment = _get_segment(db, company.segment_id, require_active=False)

    if "company_domain" in updates:
        domain = _normalized_domain(updates["company_domain"])
        if updates["company_domain"] and not domain:
            raise HTTPException(status_code=422, detail="Enter a company hostname only, without a scheme or path.")
        if domain and db.query(models.ProspectSuppression.id).filter_by(company_domain=domain).first():
            raise HTTPException(status_code=409, detail="This company domain is on PEGTech's local suppression ledger.")
        company.company_domain = domain

    if "company_name" in updates and updates["company_name"]:
        company.company_name = updates["company_name"]
    if "company_domain" in updates or "company_name" in updates:
        company.dedupe_key = _company_dedupe_key(company.company_name, company.company_domain)
    for field in ("website_url", "industry", "description", "city", "region", "country_code", "source_evidence", "review_note", "fit_notes", "recommended_offer"):
        if field in updates:
            setattr(company, field, updates[field])
    if "country_code" in updates and updates["country_code"]:
        company.country_code = updates["country_code"].upper()

    current_business_email = company.business_email
    current_business_email_source = company.business_email_source_url
    if "business_email" in updates:
        business_email = _normalized_email(str(updates["business_email"]) if updates["business_email"] else None)
        if updates["business_email"] and not business_email:
            raise HTTPException(status_code=422, detail="The business email address is invalid.")
        email_source = updates.get("business_email_source_url", current_business_email_source)
        if business_email:
            email_changed = business_email != current_business_email
            email_source_changed = email_source != current_business_email_source
            if email_changed or email_source_changed:
                if updates.get("business_email_publication_confirmed") is not True:
                    raise HTTPException(status_code=422, detail="Confirm that the exact cited source explicitly publishes this business email.")
                if not email_source:
                    raise HTTPException(status_code=422, detail="A new or changed business email requires its exact cited source page.")
                email_source = _validate_evidence_source_urls(db, [email_source])[0]
                if email_source not in set(company.source_urls or []):
                    raise HTTPException(status_code=422, detail="The business-email source page must also appear in the company's source links.")
            if (company.opted_out or updates.get("opted_out") is True) and email_changed:
                raise HTTPException(status_code=409, detail="An opted-out company cannot be assigned a new business email.")
            if _is_suppressed(db, business_email, company.company_domain):
                raise HTTPException(status_code=409, detail="This business email or company domain is on PEGTech's local suppression ledger.")
            company.business_email = business_email
            company.business_email_source_url = email_source
        else:
            if updates.get("business_email_source_url"):
                raise HTTPException(status_code=422, detail="A business-email source link is allowed only when a business email is recorded.")
            company.business_email = None
            company.business_email_source_url = None
    elif "business_email_source_url" in updates:
        if not company.business_email:
            raise HTTPException(status_code=422, detail="A business-email source link is allowed only when a business email is recorded.")
        email_source = updates["business_email_source_url"]
        if not email_source:
            raise HTTPException(status_code=422, detail="Clear the business email and its source URL together.")
        if email_source != current_business_email_source:
            if updates.get("business_email_publication_confirmed") is not True:
                raise HTTPException(status_code=422, detail="Confirm that the exact cited source explicitly publishes this business email.")
            email_source = _validate_evidence_source_urls(db, [email_source])[0]
        if email_source not in set(company.source_urls or []):
            raise HTTPException(status_code=422, detail="The business-email source page must also appear in the company's source links.")
        company.business_email_source_url = email_source

    current_business_phone = company.business_phone
    current_business_phone_source = company.business_phone_source_url
    if "business_phone" in updates:
        business_phone = _normalized_phone(updates["business_phone"])
        if updates["business_phone"] and not business_phone:
            raise HTTPException(status_code=422, detail="The published business phone is invalid.")
        phone_source = updates.get("business_phone_source_url", current_business_phone_source)
        if business_phone:
            phone_changed = business_phone != _normalized_phone(current_business_phone)
            phone_source_changed = phone_source != current_business_phone_source
            if phone_changed or phone_source_changed:
                if updates.get("business_phone_publication_confirmed") is not True:
                    raise HTTPException(status_code=422, detail="Confirm that the exact cited source explicitly publishes this business phone.")
                if not phone_source:
                    raise HTTPException(status_code=422, detail="A new or changed business phone requires its exact cited source page.")
                phone_source = _validate_evidence_source_urls(db, [phone_source])[0]
                if phone_source not in set(company.source_urls or []):
                    raise HTTPException(status_code=422, detail="The business-phone source page must also appear in the company's source links.")
            if (company.opted_out or updates.get("opted_out") is True) and phone_changed:
                raise HTTPException(status_code=409, detail="An opted-out company cannot be assigned a new business phone.")
            if _is_suppressed(db, None, company.company_domain, business_phone):
                raise HTTPException(status_code=409, detail="This business phone or company domain is on PEGTech's local suppression ledger.")
            company.business_phone = str(updates["business_phone"]).strip()
            company.business_phone_source_url = phone_source
        else:
            if updates.get("business_phone_source_url"):
                raise HTTPException(status_code=422, detail="A business-phone source link is allowed only when a business phone is recorded.")
            company.business_phone = None
            company.business_phone_source_url = None
    elif "business_phone_source_url" in updates:
        if not company.business_phone:
            raise HTTPException(status_code=422, detail="A business-phone source link is allowed only when a business phone is recorded.")
        phone_source = updates["business_phone_source_url"]
        if not phone_source:
            raise HTTPException(status_code=422, detail="Clear the business phone and its source URL together.")
        if phone_source != current_business_phone_source:
            if updates.get("business_phone_publication_confirmed") is not True:
                raise HTTPException(status_code=422, detail="Confirm that the exact cited source explicitly publishes this business phone.")
            phone_source = _validate_evidence_source_urls(db, [phone_source])[0]
        if phone_source not in set(company.source_urls or []):
            raise HTTPException(status_code=422, detail="The business-phone source page must also appear in the company's source links.")
        company.business_phone_source_url = phone_source

    if company.business_email and company.business_email_source_url not in set(company.source_urls or []):
        raise HTTPException(status_code=422, detail="Keep the business email's published source page in the company's recorded source links.")
    if company.business_phone and company.business_phone_source_url not in set(company.source_urls or []):
        raise HTTPException(status_code=422, detail="Keep the business phone's published source page in the company's recorded source links.")

    if (
        updates.get("review_status") == "approved"
        or updates.get("fit_status") == "fit"
    ) and (
        company.opted_out
        or updates.get("opted_out") is True
        or _is_suppressed(db, None, company.company_domain)
    ):
        raise HTTPException(status_code=409, detail="This company or its domain is on PEGTech's local suppression ledger and cannot be approved or qualified.")

    if "review_status" in updates:
        new_status = updates["review_status"]
        if new_status in {"approved", "rejected"} and len((updates.get("review_note") or company.review_note or "").strip()) < 3:
            raise HTTPException(status_code=422, detail="An approval or rejection requires a review note.")
        if new_status == "approved" and (not company.source_urls or not company.source_evidence):
            raise HTTPException(status_code=409, detail="This company has no recorded public-source evidence.")
        company.review_status = new_status
        if new_status == "pending":
            company.reviewed_by_id = None
            company.reviewed_at = None
        else:
            company.reviewed_by_id = staff.id
            company.reviewed_at = _now()

    if "fit_status" in updates or "fit_score" in updates or "fit_notes" in updates:
        if "fit_status" in updates:
            company.fit_status = updates["fit_status"]
        if "fit_score" in updates:
            company.fit_score = updates["fit_score"]
        if "fit_notes" in updates:
            company.fit_notes = updates["fit_notes"]
        company.fit_reviewed_by_id = staff.id
        company.fit_reviewed_at = _now()

    if "opted_out" in updates:
        if company.opted_out and not bool(updates["opted_out"]):
            raise HTTPException(status_code=409, detail="A company opt-out is permanent in this workflow.")
        company.opted_out = bool(updates["opted_out"])
        if company.opted_out:
            evidence = (updates.get("review_note") or company.review_note or "Company requested no further prospecting contact.").strip()[:2000]
            _add_suppression_if_missing(
                db, email=company.business_email, company_domain=company.company_domain,
                phone=company.business_phone, reason="company opted out",
                evidence=evidence, actor_id=staff.id,
            )
            people = db.query(models.Prospect).filter_by(company_id=company.id).all()
            for person in people:
                _mark_person_suppressed(db, person, staff.id)
                _add_suppression_if_missing(
                    db, email=person.email, phone=person.phone, reason="company opted out",
                    evidence=evidence, actor_id=staff.id,
                )

    company.updated_at = _now()
    if not before_state["opted_out"] and company.opted_out:
        event_type = "suppressed"
    elif {"source_urls", "source_evidence", "segment_id", "company_domain", "business_email", "business_email_source_url", "business_phone", "business_phone_source_url"} & set(updates):
        event_type = "source_updated"
    else:
        event_type = "review_updated"
    changed_fields = [field for field in updates if field not in {"business_email_publication_confirmed", "business_phone_publication_confirmed"}]
    _add_record_event(
        db, entity_type="company", entity_id=company.id,
        event_type=event_type, actor_id=staff.id, changed_fields=changed_fields,
        before_state=before_state, after_state=_record_state(company),
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This company update conflicts with an existing record or local suppression.")
    db.refresh(company)
    segment = db.get(models.ProspectingSegment, company.segment_id) if company.segment_id else None
    people_count = db.query(models.Prospect.id).filter_by(company_id=company.id).count()
    return _company_out(company, segment=segment, people_count=people_count)


@router.post("/people", status_code=201)
def create_person(
    payload: schemas.ProspectPersonCreate,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    company = _get_company(db, payload.company_id)
    if not company:
        raise HTTPException(status_code=422, detail="Create and source-review a company record before adding its decision-maker.")
    if company.opted_out:
        raise HTTPException(status_code=409, detail="This company is opted out of further prospecting.")
    source_urls = _validate_evidence_source_urls(db, payload.source_urls)
    email = _normalized_email(str(payload.email)) if payload.email else None
    phone = _normalized_phone(payload.phone)
    if payload.phone and not phone:
        raise HTTPException(status_code=422, detail="The work phone number is invalid.")
    if _is_suppressed(db, email, company.company_domain, phone):
        raise HTTPException(status_code=409, detail="This email, work phone, or company domain is on PEGTech's local suppression ledger.")
    if _find_matching_crm_lead(
        db, company_name=company.company_name, company_domain=company.company_domain,
        city=company.city, email=email, phone=phone,
    ):
        raise HTTPException(status_code=409, detail="A matching business or published contact already exists in PEGTech's CRM; it will not be added to prospecting.")
    email_source_url = None
    if email:
        email_source_url = _validate_evidence_source_urls(db, [payload.email_source_url])[0]
        canonical = set(source_urls)
        if email_source_url not in canonical:
            raise HTTPException(status_code=422, detail="The email-source link must also appear in the person's recorded source links.")
    elif payload.email_source_url:
        raise HTTPException(status_code=422, detail="An email-source link is allowed only when a source explicitly publishes the email.")
    phone_source_url = None
    if phone:
        phone_source_url = _validate_evidence_source_urls(db, [payload.phone_source_url])[0]
        if phone_source_url not in set(source_urls) or not payload.phone_publication_confirmed:
            raise HTTPException(status_code=422, detail="A work phone requires its exact cited source page and explicit publication confirmation.")
    elif payload.phone_source_url:
        raise HTTPException(status_code=422, detail="A phone-source link is allowed only when an explicitly published work phone is recorded.")

    key = _hash_key(f"email:{email}") if email else _hash_key(f"person:{company.id}:{' '.join(payload.full_name.casefold().split())}")
    duplicate = db.query(models.Prospect).filter_by(dedupe_key=key).first()
    if duplicate:
        raise HTTPException(status_code=409, detail=f"A matching person record already exists (ID {duplicate.id}).")
    person = models.Prospect(
        company_id=company.id,
        discovery_run_id=None,
        dedupe_key=key,
        full_name=payload.full_name,
        job_title=payload.job_title,
        email=email,
        email_source_url=email_source_url,
        phone=payload.phone if phone else None,
        phone_source_url=phone_source_url,
        company_name=company.company_name,
        company_domain=company.company_domain,
        profile_url=payload.profile_url,
        source_urls=source_urls,
        source_evidence=payload.source_evidence,
        review_status="pending",
        fit_status="pending",
        opted_out=False,
        created_by_id=staff.id,
    )
    db.add(person)
    try:
        db.flush()
        _add_record_event(
            db, entity_type="person", entity_id=person.id, event_type="created",
            actor_id=staff.id,
            changed_fields=["company_id", "full_name", "job_title", "email", "email_source_url", "phone", "phone_source_url", "profile_url", "source_urls", "source_evidence"],
            after_state=_record_state(person),
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A matching person record already exists.")
    db.refresh(person)
    return _prospect_out(person, company)


@router.get("/events")
def list_record_events(
    entity_type: str = Query(..., pattern="^(company|person)$"),
    entity_id: int = Query(..., ge=1),
    limit: int = Query(50, ge=1, le=MAX_LIST_SIZE),
    offset: int = Query(0, ge=0, le=100_000),
    db: Session = Depends(get_db),
    _staff: models.AdminUser = Depends(require_staff()),
):
    query = db.query(models.ProspectingRecordEvent).filter_by(entity_type=entity_type, entity_id=entity_id)
    total = query.count()
    rows = query.order_by(
        models.ProspectingRecordEvent.occurred_at.desc(),
        models.ProspectingRecordEvent.id.desc(),
    ).offset(offset).limit(limit).all()
    return {"items": [_record_event_out(row) for row in rows], "total": total, "limit": limit, "offset": offset}


@router.post("/research/search")
def search_company_candidates(
    payload: schemas.ProspectingWebSearchIn,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    """Run one staff-triggered, company-only search; results are not persisted."""
    if not PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED:
        raise HTTPException(status_code=503, detail="AI company web search is disabled. It stays off until PEGTech reviews the search-provider terms and the DPO approves the data flow.")
    if not is_supported_search_provider(PROSPECTING_SEARCH_PROVIDER):
        supported = ", ".join(SUPPORTED_SEARCH_PROVIDERS)
        raise HTTPException(status_code=503, detail=f"Search provider '{PROSPECTING_SEARCH_PROVIDER}' is unsupported. Supported providers: {supported}.")
    if not PROSPECTING_SEARCH_API_KEY.strip():
        raise HTTPException(status_code=503, detail="A server-side web-search provider key is not configured. Store the key as a Railway secret; do not send it from the browser or chat.")
    segment = _get_segment(
        db,
        payload.segment_id,
        require_active=payload.research_mode == "prospects",
    ) if payload.segment_id else None
    if payload.segment_id and not segment:
        raise HTTPException(status_code=404, detail="The selected campaign segment was not found or is inactive.")
    if payload.research_mode == "prospects" and not payload.business_type and not segment:
        raise HTTPException(status_code=422, detail="Enter a business type; choosing an ICP is optional.")
    _enforce_user_rate_limit(
        "web-search", staff.id,
        PROSPECTING_MAX_WEB_SEARCHES_PER_STAFF_PER_HOUR,
        window_seconds=3600,
    )
    if payload.research_mode == "prospects" and payload.business_type:
        queries = plan_business_queries(
            business_type=payload.business_type,
            location=payload.market,
            need=payload.focus,
        )
        query_planned_by_ai = False
    elif payload.research_mode == "prospects":
        assert segment is not None
        queries, query_planned_by_ai = plan_company_queries(
            segment_name=segment.name,
            description=segment.description,
            offer=segment.offer,
            criteria=segment.criteria or [],
            market=payload.market,
            focus=payload.focus,
        )
    else:
        queries = plan_company_research_queries(
            research_mode=payload.research_mode,
            company_name=payload.company_name or "",
            market=payload.market,
            focus=payload.focus,
        )
        query_planned_by_ai = False
    try:
        results = search_company_web(queries, payload.country_code, payload.max_results)
    except WebSearchError as exc:
        logger.warning("prospecting web search failed for staff_id=%s provider=%s", staff.id, PROSPECTING_SEARCH_PROVIDER)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    eligible_indexes: set[int] = set()
    catalog_by_host: dict[str, models.ProspectingSource] = {}
    if payload.research_mode == "prospects" and payload.business_type:
        catalog_sources = [
            source for source in db.query(models.ProspectingSource).filter_by(status="approved", use_permitted=True).all()
            if _source_is_currently_approved(db, source)
        ]
        catalog_by_host = {source.hostname.casefold().rstrip("."): source for source in catalog_sources}
        scores, eligible_indexes, results_scored_by_ai = score_business_results(
            business_type=payload.business_type,
            location=payload.market,
            need=payload.focus,
            results=results,
        )
    elif payload.research_mode == "prospects" and segment is not None:
        scores, results_scored_by_ai = score_company_results(
            segment_name=segment.name,
            market=payload.market,
            criteria=segment.criteria or [],
            results=results,
        )
    else:
        scores, results_scored_by_ai = {}, False
    result_items = []
    for index, result in enumerate(results, start=1):
        item = result.as_dict()
        item["result_index"] = index
        item["fit_score"] = scores.get(index, {}).get("fit_score")
        item["fit_reason"] = scores.get(index, {}).get("fit_reason")
        if payload.research_mode == "prospects" and payload.business_type:
            item["suggested_relevant"] = index in eligible_indexes
            source = catalog_by_host.get(result.domain.casefold().rstrip("."))
            item["source_type"] = source.source_type if source else None
            item["source_status"] = source.status if source else "unreviewed"
        result_items.append(item)
    return {
        "research_mode": payload.research_mode,
        "segment_id": segment.id if segment else None,
        "company_name": payload.company_name,
        "provider": PROSPECTING_SEARCH_PROVIDER,
        "queries": queries,
        "query_planned_by_ai": query_planned_by_ai,
        "results_scored_by_ai": results_scored_by_ai,
        "results": result_items,
        "results_saved": False,
        "notice": (
            "Prospect search cards are transient and not saved. Staff can use Flexible discovery to inspect safe public results without pre-approving every host, or choose approved-only mode. Verify cited evidence before manual follow-up."
            if payload.research_mode == "prospects"
            else "Company and competitor research cards are transient and are not saved to PEGTech. Verify information directly at each cited page."
        ),
    }


@router.post("/businesses/discover", status_code=202)
def discover_businesses(
    payload: schemas.ProspectingBusinessDiscoveryIn,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    """Search a business category and inspect results in flexible or approved-only mode."""
    if not PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED:
        raise HTTPException(status_code=503, detail="Business web search is disabled pending the configured provider's terms and data-flow review.")
    if not is_supported_search_provider(PROSPECTING_SEARCH_PROVIDER):
        supported = ", ".join(SUPPORTED_SEARCH_PROVIDERS)
        raise HTTPException(status_code=503, detail=f"Search provider '{PROSPECTING_SEARCH_PROVIDER}' is unsupported. Supported providers: {supported}.")
    if not PROSPECTING_SEARCH_API_KEY.strip():
        raise HTTPException(status_code=503, detail="The server-side web-search key is not configured. Store it as a secret; never send it from the browser or chat.")
    if not PEGTECH_PROSPECTING_CRAWL_ENABLED:
        raise HTTPException(status_code=503, detail="Business search is available, but page inspection is disabled. Enable the bounded crawler to inspect search results.")

    segment = _get_segment(db, payload.segment_id, require_active=True) if payload.segment_id else None
    if payload.segment_id and not segment:
        raise HTTPException(status_code=404, detail="The optional campaign segment was not found or is inactive.")
    _enforce_user_rate_limit(
        "business-discovery", staff.id,
        PROSPECTING_MAX_WEB_SEARCHES_PER_STAFF_PER_HOUR,
        window_seconds=3600,
    )

    queries = plan_business_queries(
        business_type=payload.business_type,
        location=payload.market,
        need=payload.service_need,
    )
    try:
        provider_results = search_company_web(queries, payload.country_code, payload.max_results)
    except WebSearchError as exc:
        logger.warning("business discovery search failed for staff_id=%s provider=%s", staff.id, PROSPECTING_SEARCH_PROVIDER)
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    source_mode = payload.source_mode
    usable_sources: dict[int, models.ProspectingSource] = {}
    allowed_results: list[Any] = []
    result_sources: dict[int, models.ProspectingSource] = {}
    canonical_urls: dict[int, str] = {}
    unapproved_source_count = 0
    approved_catalog_result_count = 0
    unsafe_url_count = 0
    seen_pages: set[str] = set()
    for result in provider_results:
        source, canonical_url = _source_for_search_result(
            db,
            result=result,
            staff_id=staff.id,
            source_mode=source_mode,
        )
        if not source or not canonical_url:
            if source_mode == "approved_only":
                unapproved_source_count += 1
            else:
                unsafe_url_count += 1
            continue
        if canonical_url in seen_pages:
            continue
        seen_pages.add(canonical_url)
        if _source_is_currently_approved(db, source):
            approved_catalog_result_count += 1
        else:
            unapproved_source_count += 1
        allowed_results.append(result)
        result_index = len(allowed_results)
        result_sources[result_index] = source
        canonical_urls[result_index] = canonical_url
        usable_sources[source.id] = source

    try:
        scores, eligible_indexes, results_scored_by_ai = score_business_results(
            business_type=payload.business_type,
            location=payload.market,
            need=payload.service_need,
            results=allowed_results,
        )
    except Exception:
        logger.exception("business result relevance suggestion failed for staff_id=%s", staff.id)
        scores = {}
        eligible_indexes = {
            index for index, result in enumerate(allowed_results, start=1)
            if business_category_matches(f"{result.title} {result.snippet}", payload.business_type)
            and business_exclusion_reason(f"{result.title} {result.snippet}") is None
        }
        results_scored_by_ai = False

    pages_by_source: dict[int, list[tuple[str, int, Optional[int]]]] = {}
    candidate_result_indexes: set[int] = set()
    for result_index in sorted(eligible_indexes):
        if result_index < 1 or result_index > len(allowed_results):
            continue
        result = allowed_results[result_index - 1]
        source = result_sources[result_index]
        candidate_result_indexes.add(result_index)
        pages = pages_by_source.setdefault(source.id, [])
        if len(pages) >= PROSPECTING_MAX_PAGES_PER_RUN:
            continue
        score = scores.get(result_index, {}).get("fit_score")
        score = score if isinstance(score, int) and 0 <= score <= 100 else None
        pages.append((canonical_urls[result_index], result_index, score))

    now = _now()
    run_rows: list[models.ProspectingDiscoveryRun] = []
    skipped_busy_sources = 0
    skipped_source_cooldown = 0
    if pages_by_source:
        # Serialize concurrent discovery launches by this staff account and
        # enforce the same rolling run cap as manually selected pages.
        staff_lock = db.query(models.AdminUser.id).filter_by(id=staff.id).with_for_update().first()
        if not staff_lock:
            raise HTTPException(status_code=401, detail="The staff account is no longer active.")
        rolling_cutoff = now - timedelta(hours=1)
        recent_run_count = db.query(models.ProspectingDiscoveryRun.id).filter(
            models.ProspectingDiscoveryRun.created_by_id == staff.id,
            models.ProspectingDiscoveryRun.created_at >= rolling_cutoff,
        ).count()
        available_slots = max(0, MAX_SOURCE_RUNS_PER_STAFF_PER_HOUR - recent_run_count)
        if available_slots <= 0:
            oldest_run = db.query(func.min(models.ProspectingDiscoveryRun.created_at)).filter(
                models.ProspectingDiscoveryRun.created_by_id == staff.id,
                models.ProspectingDiscoveryRun.created_at >= rolling_cutoff,
            ).scalar()
            retry_after = max(1, int(((oldest_run + timedelta(hours=1)) - now).total_seconds())) if oldest_run else 3600
            raise HTTPException(
                status_code=429,
                detail="This staff account has reached the internal prospecting run limit; wait before trying again.",
                headers={"Retry-After": str(retry_after)},
            )

        sources_by_id = usable_sources
        for source_id, page_candidates in list(pages_by_source.items())[:min(3, available_slots)]:
            source = sources_by_id.get(source_id)
            if not source or not _source_is_usable_for_discovery(db, source, source_mode):
                skipped_busy_sources += 1
                continue
            active_run = db.query(models.ProspectingDiscoveryRun.id).filter(
                models.ProspectingDiscoveryRun.source_id == source.id,
                models.ProspectingDiscoveryRun.status.in_(["queued", "running"]),
            ).first()
            if active_run or (source.crawl_lock_until and source.crawl_lock_until > now):
                skipped_busy_sources += 1
                continue
            if source.last_request_at:
                required_interval = max(PROSPECTING_MIN_REQUEST_INTERVAL_SECONDS, source.robots_crawl_delay_seconds or 0)
                elapsed = (now - source.last_request_at).total_seconds()
                if elapsed < required_interval:
                    skipped_source_cooldown += 1
                    continue
            selected_pages = page_candidates[:PROSPECTING_MAX_PAGES_PER_RUN]
            page_urls = [url for url, _result_index, _score in selected_pages]
            page_score_map = {
                url: {
                    "fit_score": score,
                    "fit_reason": _source_text(scores.get(result_index, {}).get("fit_reason"), 360),
                }
                for url, result_index, score in selected_pages
            }
            allowed_source_statuses = ["approved"] if source_mode == "approved_only" else ["approved", "pending", "auto_discovered"]
            claimed = (
                db.query(models.ProspectingSource)
                .filter(
                    models.ProspectingSource.id == source.id,
                    models.ProspectingSource.status.in_(allowed_source_statuses),
                    or_(
                        models.ProspectingSource.status != "approved",
                        models.ProspectingSource.use_permitted.is_(True),
                    ),
                    or_(models.ProspectingSource.crawl_lock_until.is_(None), models.ProspectingSource.crawl_lock_until <= now),
                )
                .update(
                    {models.ProspectingSource.crawl_lock_until: now + timedelta(seconds=SOURCE_LOCK_SECONDS)},
                    synchronize_session=False,
                )
            )
            if claimed != 1:
                skipped_busy_sources += 1
                continue
            run = models.ProspectingDiscoveryRun(
                source_id=source.id,
                segment_id=segment.id if segment else None,
                page_urls=page_urls,
                pages_requested=len(page_urls),
                search_context={
                    "kind": "business_category_search",
                    "business_type": payload.business_type,
                    "market": payload.market,
                    "country_code": payload.country_code,
                    "service_need": payload.service_need,
                    "provider": PROSPECTING_SEARCH_PROVIDER,
                    "source_mode": source_mode,
                    "pages": page_score_map,
                },
                created_by_id=staff.id,
                status="queued",
            )
            db.add(run)
            run_rows.append(run)
        if run_rows:
            try:
                db.commit()
            except Exception:
                db.rollback()
                raise HTTPException(status_code=409, detail="The source catalog changed while queuing this search. Refresh and try again.")
        else:
            db.rollback()

    queued_urls = {url for run in run_rows for url in (run.page_urls or [])}
    result_items: list[dict[str, Any]] = []
    for index, result in enumerate(allowed_results, start=1):
        source = result_sources[index]
        item = result.as_dict()
        item.update({
            "result_index": index,
            "source_type": source.source_type,
            "source_label": source.label,
            "source_status": source.status,
            "fit_score": scores.get(index, {}).get("fit_score"),
            "fit_reason": _source_text(scores.get(index, {}).get("fit_reason"), 360),
            "suggested_for_inspection": index in candidate_result_indexes,
            "queued_for_inspection": canonical_urls[index] in queued_urls,
        })
        result_items.append(item)

    for run in run_rows:
        db.refresh(run)
    return {
        "business_type": payload.business_type,
        "market": payload.market,
        "country_code": payload.country_code,
        "service_need": payload.service_need,
        "segment_id": segment.id if segment else None,
        "provider": PROSPECTING_SEARCH_PROVIDER,
        "source_mode": source_mode,
        "queries": queries,
        "results_scored_by_ai": results_scored_by_ai,
        "results": result_items,
        "approved_catalog_result_count": approved_catalog_result_count,
        "eligible_result_count": len(allowed_results),
        "unapproved_source_result_count": unapproved_source_count,
        "unsafe_or_blocked_url_count": unsafe_url_count,
        "candidate_page_count": len(candidate_result_indexes),
        "queued_page_count": len(queued_urls),
        "skipped_busy_source_count": skipped_busy_sources,
        "skipped_source_cooldown_count": skipped_source_cooldown,
        "runs": [_run_out(run, usable_sources.get(run.source_id).label if usable_sources.get(run.source_id) else None) for run in run_rows],
        "notice": (
            ("Only exact-host sources already owner-approved were inspected. " if source_mode == "approved_only" else "Flexible mode inspected public search-result hosts after HTTPS, network-safety, and robots checks; auto-discovered hosts are not represented as owner-approved. ")
            + "Extracted businesses and explicitly published business/work contacts remain pending human evidence review. Staff must verify the cited page before contact. No message is sent or scheduled; ranking and fit scores are suggestions, not verification."
        ),
    }


@router.post("/drafts/generate", status_code=201)
def generate_prospecting_draft(
    payload: schemas.ProspectingDraftGenerateIn,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    """Save one evidence-led email draft for a reviewed, qualified record.

    This route only writes a draft activity. It has no sender, queue, scheduler,
    Gmail, SMTP, campaign, or messaging-provider call.
    """
    contact_name: Optional[str] = None
    job_title: Optional[str] = None
    person: Optional[models.Prospect] = None
    company: Optional[models.ProspectCompany]

    if payload.entity_type == "company":
        company = _get_company(db, payload.entity_id)
        if not company:
            raise HTTPException(status_code=404, detail="Company record not found.")
        if company.review_status != "approved" or company.fit_status != "fit":
            raise HTTPException(status_code=409, detail="A staff member must approve the cited company evidence and mark the company as a fit before drafting.")
        if not company.recommended_offer:
            raise HTTPException(status_code=409, detail="A staff member must select the best-fitting PEGTech offer before drafting.")
        _check_activity_target(db, "company", company.id, "draft", "email")
        recipient_email = _normalized_email(company.business_email)
        recipient_source = company.business_email_source_url
        if not recipient_email or not recipient_source or recipient_source not in set(company.source_urls or []):
            raise HTTPException(status_code=409, detail="A cold-email draft needs a business email explicitly published on a cited source page.")
        if _is_suppressed(db, recipient_email, company.company_domain):
            raise HTTPException(status_code=409, detail="This business email or company domain is suppressed; a draft cannot be generated.")
    else:
        person = _get_prospect(db, payload.entity_id)
        if not person:
            raise HTTPException(status_code=404, detail="Person record not found.")
        company = _get_company(db, person.company_id) if person.company_id else None
        if not company:
            raise HTTPException(status_code=409, detail="Link the named contact to a reviewed company before drafting.")
        if person.review_status != "approved" or person.fit_status != "fit":
            raise HTTPException(status_code=409, detail="A staff member must approve the named contact evidence and mark the person as a fit before drafting.")
        if company.review_status != "approved" or company.fit_status != "fit":
            raise HTTPException(status_code=409, detail="The linked company must be approved and marked as a fit before drafting.")
        if not company.recommended_offer:
            raise HTTPException(status_code=409, detail="A staff member must select the best-fitting PEGTech offer before drafting.")
        _check_activity_target(db, "person", person.id, "draft", "email")
        recipient_email = _normalized_email(person.email)
        recipient_source = person.email_source_url
        if not recipient_email or not recipient_source or recipient_source not in set(person.source_urls or []):
            raise HTTPException(status_code=409, detail="A person-level draft needs a work email explicitly published on one of that person's cited source pages.")
        if _is_suppressed(db, recipient_email, company.company_domain, person.phone):
            raise HTTPException(status_code=409, detail="This person, email, or company is suppressed; a draft cannot be generated.")
        contact_name = person.full_name
        job_title = person.job_title

    assert company is not None
    offer_evidence_urls = [
        item.get("source_url")
        for item in (company.research_evidence or [])
        if isinstance(item, dict) and item.get("offer") == company.recommended_offer and isinstance(item.get("source_url"), str)
    ]
    source_candidates = [recipient_source, *offer_evidence_urls, *(company.source_urls or []), *(person.source_urls if person else [])]
    source_urls: list[str] = []
    for source_url in source_candidates:
        if not isinstance(source_url, str) or source_url in source_urls or len(source_urls) >= 25:
            continue
        try:
            _host_for_evidence_url(db, source_url)
        except HTTPException:
            continue
        source_urls.append(source_url)
    if recipient_source not in source_urls:
        raise HTTPException(status_code=409, detail="The published contact email citation is missing, unsafe, or no longer usable as prospecting evidence.")
    try:
        drafted = generate_cold_email_draft(
            company_name=company.company_name,
            contact_name=contact_name,
            job_title=job_title,
            city=company.city,
            country_code=company.country_code,
            industry=company.industry,
            description=company.description,
            source_evidence=" ".join(part for part in (
                company.source_evidence or "",
                person.source_evidence if person else "",
            ) if part),
            fit_notes=company.fit_notes,
            recommended_offer=company.recommended_offer,
            research_evidence=list(company.research_evidence or []),
            source_urls=source_urls,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    now = _now()
    activity = models.ProspectingActivity(
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        activity_type="draft",
        channel="email",
        subject=drafted["subject"] or f"A {OFFER_LABELS[company.recommended_offer].lower()} idea for {company.company_name}"[:255],
        body_text=drafted["body"],
        status="draft",
        due_at=None,
        completed_at=None,
        created_by_id=staff.id,
        created_at=now,
        updated_at=now,
    )
    db.add(activity)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="The draft could not be saved; refresh the record and try again.") from exc
    db.refresh(activity)
    return {**_activity_out(activity), "recipient": recipient_email, "automated_outreach": False}


@router.get("/activities")
def list_prospecting_activities(
    entity_type: str = Query(..., pattern="^(company|person)$"),
    entity_id: int = Query(..., ge=1),
    limit: int = Query(50, ge=1, le=MAX_LIST_SIZE),
    offset: int = Query(0, ge=0, le=100_000),
    db: Session = Depends(get_db),
    _staff: models.AdminUser = Depends(require_staff()),
):
    suppressed = _check_activity_target(db, entity_type, entity_id)
    query = db.query(models.ProspectingActivity).filter_by(entity_type=entity_type, entity_id=entity_id)
    total = query.count()
    rows = query.order_by(models.ProspectingActivity.created_at.desc(), models.ProspectingActivity.id.desc()).offset(offset).limit(limit).all()
    return {"items": [_activity_out(row) for row in rows], "total": total, "limit": limit, "offset": offset, "suppressed": suppressed}


@router.post("/activities", status_code=201)
def create_prospecting_activity(
    payload: schemas.ProspectingActivityCreate,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    _check_activity_target(db, payload.entity_type, payload.entity_id, payload.activity_type, payload.channel)
    status_by_type = {"task": "open", "draft": "draft", "contact_attempt": "logged", "note": "logged"}
    now = _now()
    activity = models.ProspectingActivity(
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        activity_type=payload.activity_type,
        channel=payload.channel,
        subject=payload.subject,
        body_text=payload.body_text,
        outcome=payload.outcome,
        status=status_by_type[payload.activity_type],
        due_at=_activity_due_at(payload.due_at),
        completed_at=now if payload.activity_type in {"contact_attempt", "note"} else None,
        created_by_id=staff.id,
        created_at=now,
        updated_at=now,
    )
    db.add(activity)
    if payload.activity_type == "contact_attempt" and payload.outcome == "opted_out":
        evidence = f"A staff member logged an opted-out outcome on {now.isoformat()} UTC."
        if payload.entity_type == "person":
            person = db.get(models.Prospect, payload.entity_id)
            assert person is not None
            _mark_person_suppressed(db, person, staff.id)
            _add_suppression_if_missing(
                db,
                email=person.email,
                phone=person.phone,
                reason="person opted out",
                evidence=evidence,
                actor_id=staff.id,
            )
            person.updated_at = now
        else:
            company = db.get(models.ProspectCompany, payload.entity_id)
            assert company is not None
            before_state = _record_state(company)
            company.opted_out = True
            company.updated_at = now
            _add_suppression_if_missing(
                db,
                email=company.business_email,
                company_domain=company.company_domain,
                phone=company.business_phone,
                reason="company opted out",
                evidence=evidence,
                actor_id=staff.id,
            )
            for person in db.query(models.Prospect).filter_by(company_id=company.id).all():
                _mark_person_suppressed(db, person, staff.id)
                person.updated_at = now
                _add_suppression_if_missing(
                    db,
                    email=person.email,
                    phone=person.phone,
                    reason="company opted out",
                    evidence=evidence,
                    actor_id=staff.id,
                )
            _add_record_event(
                db,
                entity_type="company",
                entity_id=company.id,
                event_type="suppressed",
                actor_id=staff.id,
                changed_fields=["opted_out"],
                before_state=before_state,
                after_state=_record_state(company),
            )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This contact outcome conflicts with an existing suppression record. Refresh and review the lead state.")
    db.refresh(activity)
    return _activity_out(activity)


@router.put("/activities/{activity_id}")
def update_prospecting_activity(
    activity_id: int,
    payload: schemas.ProspectingActivityUpdate,
    db: Session = Depends(get_db),
    _staff: models.AdminUser = Depends(require_staff()),
):
    activity = db.get(models.ProspectingActivity, activity_id)
    if not activity:
        raise HTTPException(status_code=404, detail="Prospecting activity not found.")
    if activity.activity_type not in {"task", "draft"}:
        raise HTTPException(status_code=409, detail="Contact history and notes are append-only; add a new entry instead of editing history.")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="Provide at least one task or draft field to update.")
    archive_only = activity.activity_type == "draft" and updates == {"status": "archived"}
    target_activity_type = None if archive_only else activity.activity_type
    suppressed = _check_activity_target(db, activity.entity_type, activity.entity_id, target_activity_type, activity.channel)
    allowed_after_opt_out = (
        activity.activity_type == "task" and updates.get("status") == "cancelled"
    ) or (
        activity.activity_type == "draft" and updates.get("status") == "archived"
    )
    if suppressed and not allowed_after_opt_out:
        raise HTTPException(status_code=409, detail="This record is opted out or suppressed; only cancel the task or archive the draft.")
    next_channel = updates.get("channel", activity.channel)
    if next_channel == "phone" and not allowed_after_opt_out:
        _check_activity_target(db, activity.entity_type, activity.entity_id, activity.activity_type, "phone")
    if activity.activity_type == "draft":
        next_subject = updates.get("subject", activity.subject)
        next_body = updates.get("body_text", activity.body_text)
        next_channel = updates.get("channel", activity.channel)
        if not next_subject or not str(next_subject).strip() or not next_body or not str(next_body).strip() or not next_channel:
            raise HTTPException(status_code=422, detail="A message draft must keep a title, channel and non-empty text.")
    if activity.activity_type == "task" and "subject" in updates and not updates["subject"]:
        raise HTTPException(status_code=422, detail="A follow-up task must keep a title.")
    if "status" in updates:
        allowed = {"open", "done", "cancelled"} if activity.activity_type == "task" else {"draft", "archived"}
        if updates["status"] not in allowed:
            raise HTTPException(status_code=422, detail="The requested status does not apply to this activity type.")
        activity.status = updates["status"]
        activity.completed_at = _now() if updates["status"] in {"done", "cancelled", "archived"} else None
    if "due_at" in updates:
        if activity.activity_type != "task":
            raise HTTPException(status_code=422, detail="Only tasks may change a due date.")
        activity.due_at = _activity_due_at(updates["due_at"])
    if "outcome" in updates:
        raise HTTPException(status_code=422, detail="Contact outcomes are append-only; log a new contact attempt instead.")
    for field in ("subject", "body_text", "channel"):
        if field in updates:
            setattr(activity, field, updates[field])
    activity.updated_at = _now()
    db.commit()
    db.refresh(activity)
    return _activity_out(activity)


@router.get("/status")
def prospecting_status(
    db: Session = Depends(get_db),
    _staff: models.AdminUser = Depends(require_staff()),
):
    search_ready = bool(
        PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED
        and is_supported_search_provider(PROSPECTING_SEARCH_PROVIDER)
        and PROSPECTING_SEARCH_API_KEY.strip()
    )
    search_disabled_reason = None
    if not PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED:
        search_disabled_reason = "Company web search is off by default. Owner/DPO and provider terms review are required before enabling it."
    elif not is_supported_search_provider(PROSPECTING_SEARCH_PROVIDER):
        supported = ", ".join(SUPPORTED_SEARCH_PROVIDERS)
        search_disabled_reason = f"Search provider '{PROSPECTING_SEARCH_PROVIDER}' is unsupported. This build supports: {supported}."
    elif not PROSPECTING_SEARCH_API_KEY.strip():
        search_disabled_reason = "A server-side web-search API key is not configured. Add it as a Railway secret; never send it from the browser."
    return {
        "crawl_enabled": bool(PEGTECH_PROSPECTING_CRAWL_ENABLED),
        "web_search_enabled": bool(PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED),
        "web_search_configured": bool(PROSPECTING_SEARCH_API_KEY.strip()),
        "web_search_ready": search_ready,
        "web_search_provider": PROSPECTING_SEARCH_PROVIDER,
        "web_search_supported_providers": list(SUPPORTED_SEARCH_PROVIDERS),
        "web_search_disabled_reason": search_disabled_reason,
        "ai_research_ready": bool(ai_client.ai_status().get("ready")),
        "provider": "PEGTech lead workspace with opt-in company web search",
        "source_count": db.query(models.ProspectingSource.id).count(),
        "approved_source_count": db.query(models.ProspectingSource.id).filter_by(status="approved").count(),
        "auto_discovered_source_count": db.query(models.ProspectingSource.id).filter_by(status="auto_discovered").count(),
        "pending_source_count": db.query(models.ProspectingSource.id).filter_by(status="pending").count(),
        "prospect_count": db.query(models.Prospect.id).count(),
        "pending_review_count": db.query(models.Prospect.id).filter_by(review_status="pending").count(),
        "company_count": db.query(models.ProspectCompany.id).count(),
        "company_pending_review_count": db.query(models.ProspectCompany.id).filter_by(review_status="pending").count(),
        "segment_count": db.query(models.ProspectingSegment.id).count(),
        "suppression_count": db.query(models.ProspectSuppression.id).count(),
        "max_pages_per_run": PROSPECTING_MAX_PAGES_PER_RUN,
        "max_html_bytes": PROSPECTING_MAX_HTML_BYTES,
        "record_retention_days": PROSPECTING_RETENTION_DAYS,
        "retention_enabled": PROSPECTING_RETENTION_DAYS > 0,
        "suppression_retention_days": PROSPECTING_SUPPRESSION_RETENTION_DAYS,
        "suppression_retention_configured": PROSPECTING_SUPPRESSION_RETENTION_DAYS != 0,
        "suppression_retention_indefinite": PROSPECTING_SUPPRESSION_RETENTION_DAYS == -1,
        "crawl_disabled_reason": None if PEGTECH_PROSPECTING_CRAWL_ENABLED else "Outbound page fetching is disabled by the PEGTECH_PROSPECTING_CRAWL_ENABLED setting.",
        "automated_outreach": False,
    }


@router.get("/source-policies")
def list_source_policies(
    db: Session = Depends(get_db),
    _staff: models.AdminUser = Depends(require_staff()),
):
    rows = db.query(models.ProspectingSourcePolicy).all()
    by_type = {row.source_type: row for row in rows}
    histories: dict[int, list[models.ProspectingSourcePolicyReview]] = {}
    if rows:
        reviews = (
            db.query(models.ProspectingSourcePolicyReview)
            .filter(models.ProspectingSourcePolicyReview.policy_id.in_([row.id for row in rows]))
            .order_by(models.ProspectingSourcePolicyReview.reviewed_at.desc(), models.ProspectingSourcePolicyReview.id.desc())
            .all()
        )
        for review in reviews:
            histories.setdefault(review.policy_id, []).append(review)
    return [
        {
            **_source_policy_out(by_type.get(source_type), source_type, histories.get(by_type[source_type].id, []) if source_type in by_type else []),
            "label": label,
        }
        for source_type, label in SOURCE_TYPES.items()
    ]


@router.post("/source-policies/{source_type}/approve")
def approve_source_policy(
    source_type: str,
    payload: schemas.ProspectingSourcePolicyApprovalIn,
    db: Session = Depends(get_db),
    owner: models.AdminUser = Depends(require_admin),
):
    if source_type not in SOURCE_TYPES:
        raise HTTPException(status_code=404, detail="Unknown prospecting source class.")
    policy = db.query(models.ProspectingSourcePolicy).filter_by(source_type=source_type).first()
    if policy and policy.status == "approved":
        raise HTTPException(status_code=409, detail="Pause this source-class policy before recording a fresh owner/DPO review.")
    now = _now()
    if not policy:
        policy = models.ProspectingSourcePolicy(source_type=source_type, status="pending", use_permitted=False)
        db.add(policy)
        db.flush()
    policy.status = "approved"
    policy.use_permitted = True
    policy.terms_url = payload.terms_url
    policy.privacy_policy_url = payload.privacy_policy_url
    policy.permission_basis_evidence = payload.permission_basis_evidence
    policy.terms_review_evidence = payload.terms_review_evidence
    policy.policy_review_evidence = payload.policy_review_evidence
    policy.approval_note = payload.approval_note
    policy.decision_note = payload.approval_note
    policy.approved_by_id = owner.id
    policy.approved_at = now
    policy.last_decided_by_id = owner.id
    policy.last_decided_at = now
    policy.updated_at = now
    review = models.ProspectingSourcePolicyReview(
        policy_id=policy.id,
        decision="approved",
        decision_note=payload.approval_note,
        permission_basis_evidence=payload.permission_basis_evidence,
        terms_review_evidence=payload.terms_review_evidence,
        policy_review_evidence=payload.policy_review_evidence,
        reviewed_by_id=owner.id,
        reviewed_at=now,
    )
    db.add(review)
    db.commit()
    db.refresh(policy)
    db.refresh(review)
    return {**_source_policy_out(policy, source_type, [review]), "label": SOURCE_TYPES[source_type]}


@router.post("/source-policies/{source_type}/pause")
def pause_source_policy(
    source_type: str,
    payload: schemas.ProspectingSourceDecisionIn,
    db: Session = Depends(get_db),
    owner: models.AdminUser = Depends(require_admin),
):
    if source_type not in SOURCE_TYPES:
        raise HTTPException(status_code=404, detail="Unknown prospecting source class.")
    policy = db.query(models.ProspectingSourcePolicy).filter_by(source_type=source_type).first()
    if not policy or policy.status != "approved":
        raise HTTPException(status_code=409, detail="Only an approved source-class policy can be paused.")
    now = _now()
    policy.status = "paused"
    policy.use_permitted = False
    policy.decision_note = payload.note
    policy.last_decided_by_id = owner.id
    policy.last_decided_at = now
    policy.updated_at = now
    review = models.ProspectingSourcePolicyReview(
        policy_id=policy.id,
        decision="paused",
        decision_note=payload.note,
        reviewed_by_id=owner.id,
        reviewed_at=now,
    )
    db.add(review)
    linked_sources = db.query(models.ProspectingSource).filter_by(source_type=source_type, status="approved").all()
    for linked_source in linked_sources:
        linked_source.status = "paused"
        linked_source.use_permitted = False
        linked_source.decision_note = f"Source-class policy paused: {payload.note}"[:2000]
        linked_source.last_decided_by_id = owner.id
        linked_source.last_decided_at = now
        linked_source.updated_at = now
        db.add(models.ProspectingSourceReview(
            source_id=linked_source.id,
            decision="policy_paused",
            decision_note=payload.note,
            reviewed_by_id=owner.id,
            reviewed_at=now,
        ))
    db.commit()
    db.refresh(policy)
    db.refresh(review)
    return {**_source_policy_out(policy, source_type, [review]), "label": SOURCE_TYPES[source_type]}


@router.get("/sources")
def list_sources(
    db: Session = Depends(get_db),
    _staff: models.AdminUser = Depends(require_staff()),
):
    rows = db.query(models.ProspectingSource).order_by(models.ProspectingSource.created_at.desc()).all()
    if not rows:
        return []
    source_ids = [row.id for row in rows]
    review_rows = (
        db.query(models.ProspectingSourceReview)
        .filter(models.ProspectingSourceReview.source_id.in_(source_ids))
        .order_by(models.ProspectingSourceReview.reviewed_at.desc(), models.ProspectingSourceReview.id.desc())
        .all()
    )
    history: dict[int, list[models.ProspectingSourceReview]] = {}
    for review in review_rows:
        history.setdefault(review.source_id, []).append(review)
    return [_source_out(row, history.get(row.id, [])) for row in rows]


@router.post("/sources", status_code=201)
def create_source(
    payload: schemas.ProspectingSourceCreate,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    parsed = urlsplit(payload.origin_url)
    hostname = (parsed.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
    class_policy = db.query(models.ProspectingSourcePolicy).filter_by(source_type=payload.source_type).first()
    source = models.ProspectingSource(
        label=payload.label,
        origin_url=payload.origin_url,
        hostname=hostname,
        source_type=payload.source_type,
        catalog_policy_id=class_policy.id if class_policy and class_policy.status == "approved" and class_policy.use_permitted else None,
        terms_url=payload.terms_url,
        privacy_policy_url=payload.privacy_policy_url,
        status="pending",
        use_permitted=False,
        created_by_id=staff.id,
    )
    db.add(source)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="A source for this hostname is already registered. Review that record instead of creating a duplicate.")
    db.refresh(source)
    return _source_out(source)


@router.post("/sources/{source_id}/approve")
def approve_source(
    source_id: int,
    payload: schemas.ProspectingSourceApprovalIn,
    db: Session = Depends(get_db),
    owner: models.AdminUser = Depends(require_admin),
):
    source = _get_source(db, source_id)
    if source.status == "rejected":
        raise HTTPException(status_code=409, detail="Rejected source records are immutable; submit a new source proposal if the permission evidence changes.")
    if source.status == "approved":
        raise HTTPException(status_code=409, detail="Pause the source before submitting a new approval review.")
    class_policy = db.query(models.ProspectingSourcePolicy).filter_by(source_type=source.source_type).first()
    if not class_policy or class_policy.status != "approved" or not class_policy.use_permitted or not class_policy.approved_by_id or not class_policy.approved_at:
        raise HTTPException(status_code=409, detail="The owner/DPO must approve the source class and its terms/privacy review before approving this exact host.")
    if not class_policy.permission_basis_evidence or not class_policy.terms_review_evidence or not class_policy.policy_review_evidence:
        raise HTTPException(status_code=409, detail="The source-class catalog review is incomplete.")
    source.catalog_policy_id = class_policy.id
    source.permission_basis_evidence = payload.permission_basis_evidence
    source.terms_review_evidence = payload.terms_review_evidence
    source.policy_review_evidence = payload.policy_review_evidence
    now = _now()
    source.use_permitted = True
    source.status = "approved"
    source.approval_note = payload.approval_note
    source.decision_note = payload.approval_note
    source.approved_by_id = owner.id
    source.approved_at = now
    source.last_decided_by_id = owner.id
    source.last_decided_at = now
    source.updated_at = now
    review = models.ProspectingSourceReview(
        source_id=source.id,
        decision="approved",
        decision_note=payload.approval_note,
        permission_basis_evidence=payload.permission_basis_evidence,
        terms_review_evidence=payload.terms_review_evidence,
        policy_review_evidence=payload.policy_review_evidence,
        reviewed_by_id=owner.id,
        reviewed_at=now,
    )
    db.add(review)
    db.commit()
    db.refresh(source)
    db.refresh(review)
    return _source_out(source, [review])


@router.post("/sources/{source_id}/pause")
def pause_source(
    source_id: int,
    payload: schemas.ProspectingSourceDecisionIn,
    db: Session = Depends(get_db),
    owner: models.AdminUser = Depends(require_admin),
):
    source = _get_source(db, source_id)
    if source.status != "approved":
        raise HTTPException(status_code=409, detail="Only an approved source can be paused.")
    now = _now()
    source.status = "paused"
    source.use_permitted = False
    source.decision_note = payload.note
    source.last_decided_by_id = owner.id
    source.last_decided_at = now
    source.updated_at = now
    review = models.ProspectingSourceReview(
        source_id=source.id,
        decision="paused",
        decision_note=payload.note,
        reviewed_by_id=owner.id,
        reviewed_at=now,
    )
    db.add(review)
    db.commit()
    db.refresh(source)
    db.refresh(review)
    return _source_out(source, [review])


@router.post("/sources/{source_id}/reject")
def reject_source(
    source_id: int,
    payload: schemas.ProspectingSourceDecisionIn,
    db: Session = Depends(get_db),
    owner: models.AdminUser = Depends(require_admin),
):
    source = _get_source(db, source_id)
    if source.status == "approved":
        raise HTTPException(status_code=409, detail="Pause an approved source first; this preserves its review history.")
    if source.status == "rejected":
        raise HTTPException(status_code=409, detail="This source is already rejected.")
    now = _now()
    source.status = "rejected"
    source.use_permitted = False
    source.decision_note = payload.note
    source.last_decided_by_id = owner.id
    source.last_decided_at = now
    source.updated_at = now
    review = models.ProspectingSourceReview(
        source_id=source.id,
        decision="rejected",
        decision_note=payload.note,
        reviewed_by_id=owner.id,
        reviewed_at=now,
    )
    db.add(review)
    db.commit()
    db.refresh(source)
    db.refresh(review)
    return _source_out(source, [review])


@router.get("/runs")
def list_runs(
    limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db),
    _staff: models.AdminUser = Depends(require_staff()),
):
    rows = db.query(models.ProspectingDiscoveryRun).order_by(models.ProspectingDiscoveryRun.created_at.desc()).limit(limit).all()
    labels = {row.id: row.label for row in db.query(models.ProspectingSource).all()}
    return [_run_out(row, labels.get(row.source_id)) for row in rows]


@router.get("/runs/{run_id}")
def get_run(
    run_id: int,
    db: Session = Depends(get_db),
    _staff: models.AdminUser = Depends(require_staff()),
):
    run = db.get(models.ProspectingDiscoveryRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Discovery run not found.")
    source = db.get(models.ProspectingSource, run.source_id)
    pages = db.query(models.ProspectingSourcePage).filter_by(run_id=run.id).order_by(models.ProspectingSourcePage.id).all()
    return {**_run_out(run, source.label if source else None), "pages": [_page_out(page) for page in pages]}


@router.post("/sources/{source_id}/discover", status_code=202)
def discover_selected_pages(
    source_id: int,
    payload: schemas.ProspectingDiscoveryRunIn,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    if not PEGTECH_PROSPECTING_CRAWL_ENABLED:
        raise HTTPException(status_code=503, detail="Public-page fetching is disabled. Enable PEGTECH_PROSPECTING_CRAWL_ENABLED only after the selected source and review gates are ready.")
    source = _get_source(db, source_id)
    _ensure_source_approved(db, source)
    segment = _get_segment(db, payload.segment_id)
    if len(payload.page_urls) > PROSPECTING_MAX_PAGES_PER_RUN:
        raise HTTPException(status_code=422, detail=f"At most {PROSPECTING_MAX_PAGES_PER_RUN} explicitly selected pages can be fetched per run.")
    try:
        page_urls = [validate_explicit_page_url(url, source.hostname) for url in payload.page_urls]
    except CrawlPolicyError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if len(set(page_urls)) != len(page_urls):
        raise HTTPException(status_code=422, detail="Page URLs must be unique after normalization.")

    _enforce_user_rate_limit("discover", staff.id, MAX_SOURCE_RUNS_PER_STAFF_PER_HOUR)
    # Serialize per-staff launches across API workers by locking the staff row
    # while checking the shared run history and inserting the new run.
    staff_lock = db.query(models.AdminUser.id).filter_by(id=staff.id).with_for_update().first()
    if not staff_lock:
        raise HTTPException(status_code=401, detail="The staff account is no longer active.")
    now = _now()
    rolling_cutoff = now - timedelta(hours=1)
    recent_runs = db.query(models.ProspectingDiscoveryRun.id).filter(
        models.ProspectingDiscoveryRun.created_by_id == staff.id,
        models.ProspectingDiscoveryRun.created_at >= rolling_cutoff,
    ).count()
    if recent_runs >= MAX_SOURCE_RUNS_PER_STAFF_PER_HOUR:
        oldest_run = db.query(func.min(models.ProspectingDiscoveryRun.created_at)).filter(
            models.ProspectingDiscoveryRun.created_by_id == staff.id,
            models.ProspectingDiscoveryRun.created_at >= rolling_cutoff,
        ).scalar()
        retry_after = max(1, int(((oldest_run + timedelta(hours=1)) - now).total_seconds())) if oldest_run else 3600
        raise HTTPException(
            status_code=429,
            detail="This staff account has reached the internal prospecting run limit; wait before trying again.",
            headers={"Retry-After": str(retry_after)},
        )

    db.refresh(source)
    _ensure_source_approved(db, source)
    if source.crawl_lock_until and source.crawl_lock_until > now:
        retry_after = max(1, int((source.crawl_lock_until - now).total_seconds()))
        raise HTTPException(status_code=429, detail="A fetch run is already in progress for this source.", headers={"Retry-After": str(retry_after)})
    active_run = db.query(models.ProspectingDiscoveryRun.id).filter(
        models.ProspectingDiscoveryRun.source_id == source.id,
        models.ProspectingDiscoveryRun.status.in_(["queued", "running"]),
    ).first()
    if active_run:
        raise HTTPException(status_code=429, detail="A discovery run is already queued or running for this source.")
    if source.last_request_at:
        elapsed = (now - source.last_request_at).total_seconds()
        required_interval = max(PROSPECTING_MIN_REQUEST_INTERVAL_SECONDS, source.robots_crawl_delay_seconds or 0)
        if elapsed < required_interval:
            retry_after = max(1, int(required_interval - elapsed + 0.999))
            raise HTTPException(status_code=429, detail="The source's request interval has not elapsed yet.", headers={"Retry-After": str(retry_after)})

    # Atomic compare-and-set plus run insertion. The row lock and rolling count
    # work across API workers on PostgreSQL; source-lock state is also committed
    # with the run so failed inserts cannot leave an orphaned claim.
    claimed = (
        db.query(models.ProspectingSource)
        .filter(
            models.ProspectingSource.id == source.id,
            models.ProspectingSource.status == "approved",
            models.ProspectingSource.use_permitted.is_(True),
            or_(models.ProspectingSource.crawl_lock_until.is_(None), models.ProspectingSource.crawl_lock_until <= now),
        )
        .update({models.ProspectingSource.crawl_lock_until: now + timedelta(seconds=SOURCE_LOCK_SECONDS)}, synchronize_session=False)
    )
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=429, detail="The source is no longer available for a fetch run.")

    run = models.ProspectingDiscoveryRun(
        source_id=source.id,
        segment_id=segment.id if segment else None,
        page_urls=page_urls,
        pages_requested=len(page_urls),
        created_by_id=staff.id,
        status="queued",
    )
    db.add(run)
    db.commit()
    db.refresh(source)
    db.refresh(run)

    return {**_run_out(run, source.label), "pages": []}


def _process_claimed_discovery_run(
    db: Session,
    run: models.ProspectingDiscoveryRun,
    source: models.ProspectingSource,
) -> dict[str, Any]:
    page_urls = list(run.page_urls or [])
    source_id = source.id
    context = run.search_context if isinstance(run.search_context, dict) else {}
    source_mode = context.get("source_mode", "approved_only")
    if source_mode not in {"approved_only", "flexible"}:
        source_mode = "approved_only"
    seen: dict[str, models.Prospect] = {}
    page_errors = 0
    pages_fetched = 0
    companies_staged = 0
    contacts_staged = 0
    suppressed_skipped = 0
    duplicates_skipped = 0
    denied_by_robots = 0
    try:
        db.refresh(source)
        db.refresh(run)
        if not PEGTECH_PROSPECTING_CRAWL_ENABLED or not _source_is_usable_for_discovery(db, source, source_mode):
            run.status = "blocked"
            run.error = "The crawl gate was disabled or this source was paused/rejected before the run started."
            run.finished_at = _now()
            db.commit()
            return {**_run_out(run, source.label), "pages": []}
        # First network operation for any source is robots.txt; pages are never
        # fetched if robots policy is missing due to an error/blocked response.
        _record_request_attempt(db, source, run)
        try:
            robots, robots_status, crawl_delay = load_robots(source.origin_url)
            source.robots_status = robots_status
            source.robots_checked_at = _now()
            source.robots_crawl_delay_seconds = crawl_delay
            db.commit()
            db.refresh(source)
        except CrawlPolicyError as exc:
            source.robots_status = "blocked"
            source.robots_checked_at = _now()
            db.commit()
            run.status = "blocked"
            run.robots_status = "blocked"
            run.error = str(exc)[:1000]
            run.finished_at = _now()
            db.commit()
            return {**_run_out(run, source.label), "pages": []}
        except CrawlError as exc:
            source.robots_status = "error"
            source.robots_checked_at = _now()
            db.commit()
            run.status = "failed"
            run.robots_status = "error"
            run.error = str(exc)[:1000]
            run.finished_at = _now()
            db.commit()
            return {**_run_out(run, source.label), "pages": []}
        except Exception:
            logger.exception("Unexpected robots.txt inspection failure for source %s", source.id)
            source.robots_status = "error"
            source.robots_checked_at = _now()
            db.commit()
            run.status = "failed"
            run.robots_status = "error"
            run.error = "Unexpected robots.txt inspection failure; no page content was fetched."
            run.finished_at = _now()
            db.commit()
            return {**_run_out(run, source.label), "pages": []}

        run.robots_status = robots_status
        db.commit()
        for page_url in page_urls:
            db.refresh(source)
            if not _source_is_usable_for_discovery(db, source, source_mode):
                page_errors += 1
                page = models.ProspectingSourcePage(
                    run_id=run.id,
                    source_id=source.id,
                    url=page_url,
                    http_status=0,
                    fetch_error="Source was paused/rejected or no longer available before this page was fetched.",
                )
                db.add(page)
                db.commit()
                continue
            if not robots_allows(robots, page_url):
                denied_by_robots += 1
                page = models.ProspectingSourcePage(
                    run_id=run.id,
                    source_id=source.id,
                    url=page_url,
                    http_status=0,
                    fetch_error="Disallowed by the source's robots.txt policy; not fetched.",
                )
                db.add(page)
                db.commit()
                continue

            # Honor a source-provided crawl delay and the conservative minimum
            # between every request (including the first page after robots.txt).
            wait_between_requests(crawl_delay)
            _record_request_attempt(db, source, run)
            try:
                response = fetch_https(page_url, max_bytes=PROSPECTING_MAX_HTML_BYTES)
                if response.status != 200:
                    page_errors += 1
                    page = models.ProspectingSourcePage(
                        run_id=run.id,
                        source_id=source.id,
                        url=page_url,
                        http_status=response.status,
                        content_type=response.headers.get("content-type"),
                        fetch_error=("Redirect not followed." if 300 <= response.status < 400 else f"HTTP {response.status}."),
                    )
                    db.add(page)
                    db.commit()
                    continue
                pages_fetched += 1
                content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if content_type not in {"text/html", "application/xhtml+xml"}:
                    page_errors += 1
                    page = models.ProspectingSourcePage(
                        run_id=run.id,
                        source_id=source.id,
                        url=page_url,
                        http_status=response.status,
                        content_type=response.headers.get("content-type"),
                        fetch_error="Unsupported content type; only HTML pages are inspected.",
                    )
                    db.add(page)
                    db.commit()
                    continue
                parsed = parse_html_page(
                    response.body,
                    response.headers.get("content-type", "text/html"),
                    page_url=page_url,
                    source_type=source.source_type,
                )
                context = run.search_context if isinstance(run.search_context, dict) else {}
                matched_businesses = [
                    business for business in parsed.businesses
                    if _business_matches_run(
                        business, run_context=context, page_url=page_url, source_type=source.source_type,
                    )
                ]
                page = models.ProspectingSourcePage(
                    run_id=run.id,
                    source_id=source.id,
                    url=page_url,
                    http_status=response.status,
                    content_type=response.headers.get("content-type"),
                    title=parsed.title,
                    content_sha256=parsed.content_sha256,
                    business_count=len(matched_businesses),
                    contact_count=len(parsed.contacts),
                )
                db.add(page)
                page_contexts = context.get("pages") if isinstance(context.get("pages"), dict) else {}
                fit_context = page_contexts.get(page_url, {}) if isinstance(page_contexts, dict) else {}
                business_companies: list[models.ProspectCompany] = []
                company_by_domain: dict[str, models.ProspectCompany] = {}
                company_by_name: dict[str, models.ProspectCompany] = {}
                page_domain = _normalized_domain(urlsplit(page_url).hostname)
                for business in matched_businesses:
                    business_domain = _normalized_domain(business.company_domain) or _normalized_domain(business.website_url)
                    use_official_page_text = bool(
                        source.source_type == "official_business_website"
                        and page_domain
                        and business_domain
                        and _domains_refer_to_same_business(page_domain, business_domain)
                    )
                    offer_fit = research_business_offer_fit(
                        page_url=page_url,
                        source_type=source.source_type,
                        company_description=business.description,
                        company_industry=business.industry,
                        page_title=parsed.title if use_official_page_text else None,
                        page_description=parsed.description if use_official_page_text else None,
                        page_evidence_text=parsed.evidence_text if use_official_page_text else None,
                        company_website_url=business.website_url,
                    )
                    company, added, suppressed, duplicate = _upsert_auto_business(
                        db, run, page_url, business, source.source_type,
                        fit_context if isinstance(fit_context, dict) else {},
                        research=offer_fit,
                    )
                    companies_staged += int(added)
                    suppressed_skipped += int(suppressed)
                    duplicates_skipped += int(duplicate)
                    if company:
                        business_companies.append(company)
                        domain = _normalized_domain(business.company_domain)
                        if domain:
                            company_by_domain[domain] = company
                        company_by_name[" ".join(business.company_name.casefold().split())] = company
                for contact in parsed.contacts:
                    if _find_matching_crm_lead(
                        db,
                        company_name=contact.company_name,
                        company_domain=contact.company_domain,
                        email=contact.email,
                        phone=contact.phone,
                    ):
                        duplicates_skipped += 1
                        continue
                    contact_company = None
                    contact_domain = _normalized_domain(contact.company_domain)
                    if contact_domain:
                        contact_company = company_by_domain.get(contact_domain) or _find_company(db, contact.company_name, contact_domain)
                    if not contact_company and contact.company_name:
                        contact_company = company_by_name.get(" ".join(contact.company_name.casefold().split())) or _find_company(db, contact.company_name, contact_domain)
                    if not contact_company and len(business_companies) == 1:
                        contact_company = business_companies[0]
                    if context.get("kind") == "business_category_search" and contact_company is None:
                        continue
                    added, suppressed = _apply_contact(
                        db, run, page_url, source.source_type, contact, seen, company=contact_company,
                    )
                    contacts_staged += int(added)
                    suppressed_skipped += int(suppressed)
                db.commit()
            except CrawlPolicyError as exc:
                page_errors += 1
                db.add(models.ProspectingSourcePage(
                    run_id=run.id,
                    source_id=source.id,
                    url=page_url,
                    http_status=0,
                    fetch_error=str(exc)[:1000],
                ))
                db.commit()
            except CrawlError as exc:
                page_errors += 1
                db.add(models.ProspectingSourcePage(
                    run_id=run.id,
                    source_id=source.id,
                    url=page_url,
                    http_status=0,
                    fetch_error=str(exc)[:1000],
                ))
                db.commit()
            except Exception:
                logger.exception("Unexpected failure during approved public-page run %s", run.id)
                page_errors += 1
                db.rollback()
                db.add(models.ProspectingSourcePage(
                    run_id=run.id,
                    source_id=source.id,
                    url=page_url,
                    http_status=0,
                    fetch_error="Unexpected parser or persistence failure; no further detail is exposed.",
                ))
                db.commit()

        run.pages_fetched = pages_fetched
        run.companies_staged = companies_staged
        run.prospects_staged = contacts_staged
        run.suppressed_skipped = suppressed_skipped
        run.duplicates_skipped = duplicates_skipped
        if denied_by_robots == len(page_urls) and not pages_fetched:
            run.status = "blocked_by_robots"
        elif not pages_fetched:
            run.status = "failed"
        elif page_errors or denied_by_robots:
            run.status = "partial"
        else:
            run.status = "complete"
        run.finished_at = _now()
        db.commit()
    finally:
        # Ensure a failed request cannot leave a permanent per-source lock.
        try:
            source.crawl_lock_until = None
            source.updated_at = _now()
            run.worker_lease_until = None
            db.commit()
            db.refresh(source)
            db.refresh(run)
        except Exception:
            db.rollback()
            logger.exception("Could not clear public-source crawl lock for source %s", source_id)

    pages = db.query(models.ProspectingSourcePage).filter_by(run_id=run.id).order_by(models.ProspectingSourcePage.id).all()
    return {**_run_out(run, source.label), "pages": [_page_out(page) for page in pages]}


def process_next_discovery_run() -> bool:
    """Claim and process one queued run outside the HTTP request lifecycle.

    PostgreSQL row locks plus a conditional status update make claims safe
    across API workers. A worker crash leaves a bounded lease; the next worker
    marks an expired run failed rather than replaying partially committed pages.
    """
    now = _now()
    with SessionLocal() as db:
        stale_runs = (
            db.query(models.ProspectingDiscoveryRun)
            .filter(
                models.ProspectingDiscoveryRun.status == "running",
                or_(
                    models.ProspectingDiscoveryRun.worker_lease_until <= now,
                    and_(
                        models.ProspectingDiscoveryRun.worker_lease_until.is_(None),
                        models.ProspectingDiscoveryRun.created_at <= now - timedelta(seconds=2 * SOURCE_LOCK_SECONDS),
                    ),
                ),
            )
            .order_by(models.ProspectingDiscoveryRun.worker_lease_until, models.ProspectingDiscoveryRun.id)
            .limit(20)
            .with_for_update(skip_locked=True)
            .all()
        )
        if stale_runs:
            for stale in stale_runs:
                stale.status = "failed"
                stale.error = "The discovery worker stopped before this run completed; review recorded pages before retrying."
                stale.finished_at = now
                stale.worker_lease_until = None
                source = db.get(models.ProspectingSource, stale.source_id)
                if source:
                    source.crawl_lock_until = None
                    source.updated_at = now
            db.commit()
            return True

        candidate = (
            db.query(models.ProspectingDiscoveryRun)
            .filter(models.ProspectingDiscoveryRun.status == "queued")
            .order_by(models.ProspectingDiscoveryRun.created_at, models.ProspectingDiscoveryRun.id)
            .with_for_update(skip_locked=True)
            .first()
        )
        if not candidate:
            return False

        lease_until = now + timedelta(seconds=SOURCE_LOCK_SECONDS)
        claimed = (
            db.query(models.ProspectingDiscoveryRun)
            .filter(
                models.ProspectingDiscoveryRun.id == candidate.id,
                models.ProspectingDiscoveryRun.status == "queued",
            )
            .update(
                {
                    models.ProspectingDiscoveryRun.status: "running",
                    models.ProspectingDiscoveryRun.worker_lease_until: lease_until,
                },
                synchronize_session=False,
            )
        )
        if claimed != 1:
            db.rollback()
            return True
        run_id = candidate.id
        db.commit()

        run = db.get(models.ProspectingDiscoveryRun, run_id)
        source = db.get(models.ProspectingSource, run.source_id) if run else None
        if not run:
            return True
        if not PEGTECH_PROSPECTING_CRAWL_ENABLED:
            run.status = "blocked"
            run.error = "The crawl gate is disabled; no page content was fetched."
            run.finished_at = _now()
            run.worker_lease_until = None
            if source:
                source.crawl_lock_until = None
                source.updated_at = _now()
            db.commit()
            return True
        run_context = run.search_context if isinstance(run.search_context, dict) else {}
        source_mode = run_context.get("source_mode", "approved_only")
        if source_mode not in {"approved_only", "flexible"}:
            source_mode = "approved_only"
        if not source or not _source_is_usable_for_discovery(db, source, source_mode):
            run.status = "blocked"
            run.error = "The source is not available in this run mode; no page content was fetched."
            run.finished_at = _now()
            run.worker_lease_until = None
            if source:
                source.crawl_lock_until = None
                source.updated_at = _now()
            db.commit()
            return True

        source.crawl_lock_until = lease_until
        source.updated_at = now
        db.commit()
        try:
            _process_claimed_discovery_run(db, run, source)
        except Exception:
            logger.exception("Unexpected failure while processing queued public-page run %s", run_id)
            db.rollback()
            run = db.get(models.ProspectingDiscoveryRun, run_id)
            source = db.get(models.ProspectingSource, candidate.source_id)
            if run:
                run.status = "failed"
                run.error = "Unexpected worker failure; no further detail is exposed."
                run.finished_at = _now()
                run.worker_lease_until = None
            if source:
                source.crawl_lock_until = None
                source.updated_at = _now()
            db.commit()
        return True


@router.get("/people")
@router.get("/prospects")
def list_prospects(
    review_status: Optional[str] = Query(None, pattern="^(pending|approved|rejected)$"),
    fit_status: Optional[str] = Query(None, pattern="^(pending|fit|not_fit)$"),
    company_id: Optional[int] = Query(None, ge=1),
    segment_id: Optional[int] = Query(None, ge=1),
    q: Optional[str] = Query(None, max_length=160),
    limit: int = Query(50, ge=1, le=MAX_LIST_SIZE),
    offset: int = Query(0, ge=0, le=100_000),
    db: Session = Depends(get_db),
    _staff: models.AdminUser = Depends(require_staff()),
):
    query = db.query(models.Prospect)
    if company_id:
        query = query.filter(models.Prospect.company_id == company_id)
    if segment_id:
        query = query.join(models.ProspectCompany, models.Prospect.company_id == models.ProspectCompany.id).filter(models.ProspectCompany.segment_id == segment_id)
    if review_status:
        query = query.filter(models.Prospect.review_status == review_status)
    if fit_status:
        query = query.filter(models.Prospect.fit_status == fit_status)
    if q and q.strip():
        needle = f"%{q.strip()}%"
        query = query.filter(or_(
            models.Prospect.full_name.ilike(needle),
            models.Prospect.email.ilike(needle),
            models.Prospect.company_name.ilike(needle),
            models.Prospect.job_title.ilike(needle),
        ))
    total = query.count()
    rows = query.order_by(models.Prospect.created_at.desc(), models.Prospect.id.desc()).offset(offset).limit(limit).all()
    company_ids = {row.company_id for row in rows if row.company_id}
    companies = {row.id: row for row in db.query(models.ProspectCompany).filter(models.ProspectCompany.id.in_(company_ids)).all()} if company_ids else {}
    return {"items": [_prospect_out(row, companies.get(row.company_id)) for row in rows], "total": total, "limit": limit, "offset": offset}


@router.put("/people/{prospect_id}/review")
@router.put("/prospects/{prospect_id}/review")
def review_prospect(
    prospect_id: int,
    payload: schemas.ProspectReviewIn,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    prospect = _get_prospect(db, prospect_id)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=422, detail="Provide at least one review field.")
    before_state = _record_state(prospect)
    if updates.get("review_status") in {"approved", "rejected"} and len((updates.get("review_note") or prospect.review_note or "").strip()) < 3:
        raise HTTPException(status_code=422, detail="An approval or rejection requires a review note.")

    if "source_urls" in updates:
        prospect.source_urls = _validate_evidence_source_urls(db, updates["source_urls"])
    elif updates.get("review_status") == "approved":
        prospect.source_urls = _validate_evidence_source_urls(db, prospect.source_urls or [])
    if prospect.email and prospect.email_source_url and prospect.email_source_url not in set(prospect.source_urls or []) and "email_source_url" not in updates:
        raise HTTPException(status_code=422, detail="Keep the email's published source link in the person's recorded source links.")
    if prospect.phone and prospect.phone_source_url and prospect.phone_source_url not in set(prospect.source_urls or []) and "phone_source_url" not in updates:
        raise HTTPException(status_code=422, detail="Keep the work phone's published source link in the person's recorded source links.")
    if "source_evidence" in updates:
        prospect.source_evidence = updates["source_evidence"]

    previous_company_id = prospect.company_id
    previous_company_domain = prospect.company_domain
    linked_company = _get_company(db, updates["company_id"]) if "company_id" in updates else _get_company(db, prospect.company_id)
    if "company_id" in updates:
        if linked_company and linked_company.opted_out:
            raise HTTPException(status_code=409, detail="This company is opted out of further prospecting.")
        prospect.company_id = linked_company.id if linked_company else None
        if linked_company:
            prospect.company_name = linked_company.company_name
            prospect.company_domain = linked_company.company_domain
    elif linked_company and ("company_name" in updates or "company_domain" in updates):
        if updates.get("company_name", linked_company.company_name) != linked_company.company_name:
            raise HTTPException(status_code=409, detail="Update the linked company record separately from its person record.")
        if updates.get("company_domain", linked_company.company_domain) != linked_company.company_domain:
            raise HTTPException(status_code=409, detail="Update the linked company record separately from its person record.")

    if "company_domain" in updates and not linked_company:
        domain = _normalized_domain(updates["company_domain"])
        if updates["company_domain"] and not domain:
            raise HTTPException(status_code=422, detail="Enter a valid company hostname, not a URL or path.")
        prospect.company_domain = domain
    effective_company_domain = linked_company.company_domain if linked_company else prospect.company_domain

    current_email = prospect.email
    current_email_source_url = prospect.email_source_url
    if "email" in updates:
        email = _normalized_email(str(updates["email"]) if updates["email"] else None)
        if (prospect.opted_out or updates.get("opted_out") is True) and email and email != current_email:
            raise HTTPException(status_code=409, detail="An opted-out person cannot be assigned a new email in this workflow.")
        if updates["email"] and not email:
            raise HTTPException(status_code=422, detail="The email address is invalid.")
        if email:
            duplicate = db.query(models.Prospect.id).filter(
                models.Prospect.email == email,
                models.Prospect.id != prospect.id,
            ).first()
            if duplicate:
                raise HTTPException(status_code=409, detail="That email address is already assigned to another person record.")
            email_source = updates.get("email_source_url", prospect.email_source_url)
            if email != current_email or "email_source_url" in updates:
                if updates.get("email_publication_confirmed") is not True:
                    raise HTTPException(status_code=422, detail="Confirm that the cited source explicitly publishes this email; do not infer or enrich it.")
                if not email_source:
                    raise HTTPException(status_code=422, detail="A new or changed email requires the exact reviewed source link that explicitly publishes it.")
                email_source = _validate_evidence_source_urls(db, [email_source])[0]
                source_urls = set(prospect.source_urls or [])
                if email_source not in source_urls:
                    raise HTTPException(status_code=422, detail="The email-source link must also appear in the person's recorded source links.")
            prospect.email_source_url = email_source
        else:
            prospect.email_source_url = None
        prospect.email = email
        prospect.dedupe_key = _hash_key(f"email:{email}") if email else _hash_key(f"prospect:{prospect.id}")
    elif "email_source_url" in updates:
        if not prospect.email:
            raise HTTPException(status_code=422, detail="An email-source link is only allowed when an email is recorded.")
        email_source = _validate_evidence_source_urls(db, [updates["email_source_url"]])[0]
        if email_source not in set(prospect.source_urls or []):
            raise HTTPException(status_code=422, detail="The email-source link must also appear in the person's recorded source links.")
        if updates.get("email_publication_confirmed") is not True:
            raise HTTPException(status_code=422, detail="Confirm that the newly cited source explicitly publishes this email.")
        prospect.email_source_url = email_source

    current_phone = prospect.phone
    current_phone_source_url = prospect.phone_source_url
    if "phone" in updates:
        phone = _normalized_phone(updates["phone"])
        if updates["phone"] and not phone:
            raise HTTPException(status_code=422, detail="The work phone number is invalid.")
        if (prospect.opted_out or updates.get("opted_out") is True) and phone and phone != _normalized_phone(current_phone):
            raise HTTPException(status_code=409, detail="An opted-out person cannot be assigned a new work phone in this workflow.")
        phone_source = updates.get("phone_source_url", prospect.phone_source_url)
        if phone:
            if phone != _normalized_phone(current_phone) or "phone_source_url" in updates:
                if updates.get("phone_publication_confirmed") is not True:
                    raise HTTPException(status_code=422, detail="Confirm that the cited source explicitly publishes this work phone; do not infer or enrich it.")
                if not phone_source:
                    raise HTTPException(status_code=422, detail="A new or changed work phone requires its exact cited source page.")
                phone_source = _validate_evidence_source_urls(db, [phone_source])[0]
                if phone_source not in set(prospect.source_urls or []):
                    raise HTTPException(status_code=422, detail="The phone-source link must also appear in the person's recorded source links.")
            if _is_suppressed(db, None, effective_company_domain, phone):
                raise HTTPException(status_code=409, detail="This work phone or company domain is on PEGTech's local suppression ledger.")
            prospect.phone = str(updates["phone"]).strip()
            prospect.phone_source_url = phone_source
        else:
            if updates.get("phone_source_url"):
                raise HTTPException(status_code=422, detail="A phone-source link is allowed only when a work phone is recorded.")
            prospect.phone = None
            prospect.phone_source_url = None
    elif "phone_source_url" in updates:
        if not prospect.phone:
            raise HTTPException(status_code=422, detail="A phone-source link is only allowed when a work phone is recorded.")
        if updates.get("phone_publication_confirmed") is not True:
            raise HTTPException(status_code=422, detail="Confirm that the newly cited source explicitly publishes this work phone.")
        phone_source = _validate_evidence_source_urls(db, [updates["phone_source_url"]])[0]
        if phone_source not in set(prospect.source_urls or []):
            raise HTTPException(status_code=422, detail="The phone-source link must also appear in the person's recorded source links.")
        prospect.phone_source_url = phone_source

    email_changed = prospect.email != current_email
    email_source_changed = prospect.email_source_url != current_email_source_url
    phone_changed = _normalized_phone(prospect.phone) != _normalized_phone(current_phone)
    phone_source_changed = prospect.phone_source_url != current_phone_source_url
    company_link_changed = prospect.company_id != previous_company_id
    company_domain_changed = effective_company_domain != previous_company_domain
    approval_or_fit = updates.get("review_status") == "approved" or updates.get("fit_status") == "fit"
    if approval_or_fit and (prospect.opted_out or updates.get("opted_out") is True):
        raise HTTPException(status_code=409, detail="An opted-out person cannot be approved or qualified as a fit.")
    if (
        (email_changed and bool(prospect.email))
        or (email_source_changed and bool(prospect.email))
        or (phone_changed and bool(prospect.phone))
        or (phone_source_changed and bool(prospect.phone))
        or (company_link_changed and linked_company is not None)
        or (company_domain_changed and bool(effective_company_domain))
        or approval_or_fit
    ) and _is_suppressed(db, prospect.email, effective_company_domain, prospect.phone):
        raise HTTPException(status_code=409, detail="This email or company domain is on PEGTech's local suppression ledger.")

    if "review_status" in updates:
        new_status = updates["review_status"]
        if new_status in {"approved", "rejected"} and len((updates.get("review_note") or prospect.review_note or "").strip()) < 3:
            raise HTTPException(status_code=422, detail="An approval or rejection requires a review note.")
        if new_status == "approved" and (not prospect.source_urls or not prospect.source_evidence):
            raise HTTPException(status_code=409, detail="This candidate has no recorded public-source evidence and cannot be approved.")
        if new_status == "approved" and prospect.email and (not prospect.email_source_url or prospect.email_source_url not in set(prospect.source_urls or [])):
            raise HTTPException(status_code=409, detail="This person email has no matching source link explicitly publishing it and cannot be approved.")
        if new_status == "approved" and prospect.phone and (not prospect.phone_source_url or prospect.phone_source_url not in set(prospect.source_urls or [])):
            raise HTTPException(status_code=409, detail="This work phone has no matching source link explicitly publishing it and cannot be approved.")
        prospect.review_status = new_status
        if new_status == "pending":
            prospect.reviewed_by_id = None
            prospect.reviewed_at = None
        else:
            prospect.reviewed_by_id = staff.id
            prospect.reviewed_at = _now()

    if "fit_status" in updates or "fit_score" in updates or "fit_notes" in updates:
        if "fit_status" in updates:
            prospect.fit_status = updates["fit_status"]
        if "fit_score" in updates:
            prospect.fit_score = updates["fit_score"]
        if "fit_notes" in updates:
            prospect.fit_notes = updates["fit_notes"]
        prospect.fit_reviewed_by_id = staff.id
        prospect.fit_reviewed_at = _now()

    for field in ("full_name", "job_title", "company_name", "profile_url", "review_note"):
        if field in updates:
            setattr(prospect, field, updates[field])

    if "opted_out" in updates:
        if prospect.opted_out and not bool(updates["opted_out"]):
            raise HTTPException(status_code=409, detail="Opt-out is permanent in this workflow; the local suppression record cannot be reversed here.")
        prospect.opted_out = bool(updates["opted_out"])
        if prospect.opted_out:
            note = (updates.get("review_note") or prospect.review_note or "Staff marked this contact as opted out.").strip()
            _add_suppression_if_missing(
                db, email=prospect.email, phone=prospect.phone,
                reason="contact opted out", evidence=note[:2000], actor_id=staff.id,
            )

    prospect.updated_at = _now()
    changed_fields = [field for field in updates if field not in {"email_publication_confirmed", "phone_publication_confirmed"}]
    if not before_state["opted_out"] and prospect.opted_out:
        event_type = "suppressed"
    elif {"source_urls", "source_evidence", "email_source_url", "phone_source_url", "phone", "company_id", "company_domain"} & set(updates):
        event_type = "source_updated"
    else:
        event_type = "review_updated"
    _add_record_event(
        db, entity_type="person", entity_id=prospect.id, event_type=event_type,
        actor_id=staff.id, changed_fields=changed_fields,
        before_state=before_state, after_state=_record_state(prospect),
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This prospect conflicts with an existing record.")
    db.refresh(prospect)
    refreshed_company = db.get(models.ProspectCompany, prospect.company_id) if prospect.company_id else None
    return _prospect_out(prospect, refreshed_company)


@router.get("/suppressions")
def list_suppressions(
    limit: int = Query(100, ge=1, le=MAX_LIST_SIZE),
    offset: int = Query(0, ge=0, le=100_000),
    db: Session = Depends(get_db),
    _staff: models.AdminUser = Depends(require_staff()),
):
    query = db.query(models.ProspectSuppression)
    total = query.count()
    rows = query.order_by(models.ProspectSuppression.created_at.desc()).offset(offset).limit(limit).all()
    return {"items": [_suppression_out(row) for row in rows], "total": total, "limit": limit, "offset": offset}


@router.post("/suppressions", status_code=201)
def create_suppression(
    payload: schemas.ProspectSuppressionIn,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    email = _normalized_email(str(payload.email) if payload.email else None)
    domain = _normalized_domain(payload.company_domain)
    phone = _normalized_phone(payload.phone)
    if payload.phone and not phone:
        raise HTTPException(status_code=422, detail="Enter a valid phone number to suppress.")
    if sum(bool(value) for value in (email, domain, phone)) != 1:
        raise HTTPException(status_code=422, detail="Provide exactly one valid email address, company domain, or phone number.")

    if email:
        existing = db.query(models.ProspectSuppression).filter_by(email_normalized=email).first()
    elif domain:
        existing = db.query(models.ProspectSuppression).filter_by(company_domain=domain).first()
    else:
        existing = db.query(models.ProspectSuppression).filter_by(phone_normalized=phone).first()
    if existing:
        return {**_suppression_out(existing), "already_present": True}

    row = models.ProspectSuppression(
        email_normalized=email,
        company_domain=domain,
        phone_normalized=phone,
        reason=payload.reason,
        evidence=payload.evidence,
        created_by_id=staff.id,
    )
    db.add(row)
    if email:
        for prospect in db.query(models.Prospect).filter(func.lower(models.Prospect.email) == email).all():
            _mark_person_suppressed(db, prospect, staff.id)
        for company in db.query(models.ProspectCompany).filter(func.lower(models.ProspectCompany.business_email) == email).all():
            before_state = _record_state(company)
            company.business_email = None
            company.business_email_source_url = None
            company.updated_at = _now()
            _add_record_event(
                db, entity_type="company", entity_id=company.id, event_type="source_updated",
                actor_id=staff.id, changed_fields=["business_email", "business_email_source_url"],
                before_state=before_state, after_state=_record_state(company),
            )
    elif domain:
        matching_companies = db.query(models.ProspectCompany).filter(
            func.lower(models.ProspectCompany.company_domain) == domain
        ).all()
        for company in matching_companies:
            before_state = _record_state(company)
            if not company.opted_out:
                company.opted_out = True
                company.updated_at = _now()
                _add_record_event(
                    db, entity_type="company", entity_id=company.id, event_type="suppressed",
                    actor_id=staff.id, changed_fields=["opted_out", "company_domain"],
                    before_state=before_state, after_state=_record_state(company),
                )
        matching_company_ids = db.query(models.ProspectCompany.id).filter(
            func.lower(models.ProspectCompany.company_domain) == domain
        )
        matching_prospects = db.query(models.Prospect).filter(or_(
            func.lower(models.Prospect.company_domain) == domain,
            func.lower(models.Prospect.email).endswith(f"@{domain}"),
            models.Prospect.company_id.in_(matching_company_ids),
        )).all()
        for prospect in matching_prospects:
            _mark_person_suppressed(db, prospect, staff.id)
    else:
        for prospect in db.query(models.Prospect).filter(models.Prospect.phone.isnot(None)).all():
            if _normalized_phone(prospect.phone) == phone:
                before_state = _record_state(prospect)
                prospect.phone = None
                prospect.phone_source_url = None
                prospect.updated_at = _now()
                _add_record_event(
                    db, entity_type="person", entity_id=prospect.id, event_type="source_updated",
                    actor_id=staff.id, changed_fields=["phone", "phone_source_url"],
                    before_state=before_state, after_state=_record_state(prospect),
                )
        for company in db.query(models.ProspectCompany).filter(models.ProspectCompany.business_phone.isnot(None)).all():
            if _normalized_phone(company.business_phone) == phone:
                before_state = _record_state(company)
                company.business_phone = None
                company.business_phone_source_url = None
                company.updated_at = _now()
                _add_record_event(
                    db, entity_type="company", entity_id=company.id, event_type="source_updated",
                    actor_id=staff.id, changed_fields=["business_phone", "business_phone_source_url"],
                    before_state=before_state, after_state=_record_state(company),
                )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if email:
            existing = db.query(models.ProspectSuppression).filter_by(email_normalized=email).first()
        elif domain:
            existing = db.query(models.ProspectSuppression).filter_by(company_domain=domain).first()
        else:
            existing = db.query(models.ProspectSuppression).filter_by(phone_normalized=phone).first()
        if existing:
            return {**_suppression_out(existing), "already_present": True}
        raise HTTPException(status_code=409, detail="The suppression could not be recorded due to a conflicting update.")
    db.refresh(row)
    return {**_suppression_out(row), "already_present": False}
