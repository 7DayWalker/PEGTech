"""
Enquiries routes — staff view and manage enquiries.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.db import get_db
from app import models, schemas
from app.deps import require_staff

router = APIRouter(prefix="/api/enquiries", tags=["enquiries"])


# "" rather than "/" — same latent bug fixed in routers/audit.py: with a
# bare "/" route under a prefix, GET /api/enquiries (no trailing slash,
# the only way anything would ever actually call this) 404s outright
# because this app's SPA catch-all route intercepts it before Starlette's
# own redirect-slash handling can fire.
@router.get("")
def list_enquiries(request: Request, db: Session = Depends(get_db), _=Depends(require_staff())):
    return db.query(models.Enquiry).order_by(models.Enquiry.created_at.desc()).all()


@router.post("/{enquiry_id}/first-response", response_model=schemas.EnquiryOut)
def record_first_response(
    enquiry_id: int,
    request: Request,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    """Record the first human follow-up, once, with its timestamp and owner."""
    enquiry = db.get(models.Enquiry, enquiry_id)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found.")
    if enquiry.first_response_at is None:
        db.query(models.Enquiry).filter(
            models.Enquiry.id == enquiry_id,
            models.Enquiry.first_response_at.is_(None),
        ).update(
            {
                models.Enquiry.first_response_at: datetime.now(timezone.utc).replace(tzinfo=None),
                models.Enquiry.first_response_by_id: staff.id,
            },
            synchronize_session=False,
        )
        db.commit()
        db.refresh(enquiry)
    return enquiry


@router.put("/{enquiry_id}", response_model=schemas.EnquiryOut)
def update_enquiry(enquiry_id: int, payload: schemas.EnquiryStatusUpdate, request: Request,
                   db: Session = Depends(get_db), _=Depends(require_staff())):
    enquiry = db.get(models.Enquiry, enquiry_id)
    if not enquiry:
        raise HTTPException(status_code=404, detail="Enquiry not found.")
    enquiry.status = payload.status
    if "assignee_id" in payload.model_fields_set:
        if payload.assignee_id is not None:
            assignee = db.get(models.AdminUser, payload.assignee_id)
            if not assignee or not assignee.is_active:
                raise HTTPException(status_code=400, detail="Choose an active staff member.")
        enquiry.assignee_id = payload.assignee_id
    db.commit()
    db.refresh(enquiry)
    return enquiry
