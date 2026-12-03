"""
Careers routes — staff manage roles and applications.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from app.db import get_db
from app import models
from app import schemas
from app.deps import require_staff, require_admin

router = APIRouter(prefix="/api/careers", tags=["careers"])


@router.get("/roles", response_model=list[schemas.CareerRoleOut])
def list_roles(request: Request, db: Session = Depends(get_db), _=Depends(require_staff())):
    return db.query(models.CareerRole).all()


@router.post("/roles", response_model=schemas.CareerRoleOut)
def create_role(payload: schemas.CareerRoleCreate, request: Request,
                db: Session = Depends(get_db), _=Depends(require_admin)):
    role = models.CareerRole(**payload.model_dump())
    db.add(role)
    db.commit()
    db.refresh(role)
    return role


@router.get("/applications", response_model=list[schemas.ApplicationOut])
def list_applications(request: Request, db: Session = Depends(get_db), _=Depends(require_staff())):
    return db.query(models.Application).all()


@router.post("/applications/{app_id}/first-response", response_model=schemas.ApplicationOut)
def record_application_first_response(
    app_id: int,
    request: Request,
    db: Session = Depends(get_db),
    staff: models.AdminUser = Depends(require_staff()),
):
    """Record the first human follow-up for an application, without overwriting it."""
    app_ = db.get(models.Application, app_id)
    if not app_:
        raise HTTPException(status_code=404, detail="Application not found.")
    if app_.first_response_at is None:
        db.query(models.Application).filter(
            models.Application.id == app_id,
            models.Application.first_response_at.is_(None),
        ).update(
            {
                models.Application.first_response_at: datetime.now(timezone.utc).replace(tzinfo=None),
                models.Application.first_response_by_id: staff.id,
            },
            synchronize_session=False,
        )
        db.commit()
        db.refresh(app_)
    return app_


@router.put("/applications/{app_id}", response_model=schemas.ApplicationOut)
def update_application(app_id: int, payload: schemas.ApplicationStatusUpdate, request: Request,
                       db: Session = Depends(get_db), _=Depends(require_staff())):
    app_ = db.get(models.Application, app_id)
    if not app_:
        raise HTTPException(status_code=404, detail="Application not found.")
    app_.status = payload.status
    if "reviewer_id" in payload.model_fields_set:
        if payload.reviewer_id is not None:
            reviewer = db.get(models.AdminUser, payload.reviewer_id)
            if not reviewer or not reviewer.is_active:
                raise HTTPException(status_code=400, detail="Choose an active staff member.")
        app_.reviewer_id = payload.reviewer_id
    db.commit()
    db.refresh(app_)
    return app_
