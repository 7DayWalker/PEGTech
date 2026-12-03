"""
Authentication dependencies: JWT from header or HttpOnly cookie.
"""
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from app.db import get_db
from app.security import decode_token
from app import models


def _candidates(request: Request) -> list[str]:
    out: list[str] = []
    # Custom header name — some reverse-proxy layers in front of this app
    # (e.g. sandboxed live-preview hosting) strip standard `Authorization`
    # and `Cookie` headers outright for every request, regardless of value.
    # A non-standard header name is left untouched, so it's checked first.
    custom = request.headers.get("x-pegtech-auth") or ""
    if custom:
        out.append(custom.strip())
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer ") and len(auth) > 7:
        out.append(auth[7:].strip())
    cookie = request.cookies.get("pegtech_session")
    if cookie:
        out.append(cookie)
    return out


def _payload(request: Request) -> dict:
    """Validate the first usable credential: custom header, bearer token, or cookie."""
    for token in _candidates(request):
        try:
            return decode_token(token)
        except Exception:
            continue
    if _candidates(request):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired or invalid — please sign in again.")
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sign-in required.")


def require_staff(*roles: str):
    """Dependency factory: staff session, optionally role-restricted."""
    def dep(request: Request, db: Session = Depends(get_db)) -> models.AdminUser:
        payload = _payload(request)
        if payload.get("typ") != "staff":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff sign-in required.")
        email = payload.get("sub")
        user = db.query(models.AdminUser).filter_by(email=email).first()
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Staff account is inactive or unknown.")
        if roles and user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Your role does not include this area.")
        return user
    return dep


def require_admin(request: Request, db: Session = Depends(get_db)) -> models.AdminUser:
    """Require an active owner account for owner-level management routes."""
    payload = _payload(request)
    if payload.get("typ") != "staff":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff sign-in required.")
    user = db.query(models.AdminUser).filter_by(email=payload.get("sub")).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Staff account is inactive or unknown.")
    if user.role != "owner":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner access required.")
    return user


def require_client(request: Request, db: Session = Depends(get_db)) -> models.ClientUser:
    payload = _payload(request)
    if payload.get("typ") != "client":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Client sign-in required.")
    user = db.query(models.ClientUser).filter_by(email=payload.get("sub")).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unknown account.")
    return user
