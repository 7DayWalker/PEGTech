"""
Serves binary media (images, voice notes, documents) attached to WhatsApp
messages — stored directly in Postgres as MediaAsset rows.

Media is fetched through the authenticated API client so credentials stay
in request headers/cookies instead of leaking into query strings. The route
is private and should not be stored in shared caches.
"""
import re
import unicodedata

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app import models
from app.deps import require_staff

router = APIRouter(prefix="/api/media", tags=["media"])

_MIME_TYPE_RE = re.compile(r"^[A-Za-z0-9!#$&^_.+-]+/[A-Za-z0-9!#$&^_.+-]+$")
_SAFE_INLINE_MIME_TYPES = {
    "image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp",
    "audio/mpeg", "audio/mp4", "audio/aac", "audio/ogg", "audio/wav",
    "audio/webm", "audio/3gpp", "audio/opus",
    "video/mp4", "video/webm", "video/quicktime", "video/3gpp",
}
_SAFE_ATTACHMENT_MIME_TYPES = {
    "application/octet-stream", "application/pdf", "application/rtf",
    "application/msword", "application/vnd.ms-excel", "application/vnd.ms-powerpoint",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/zip", "application/x-zip-compressed", "text/plain", "text/csv",
}


def _safe_media_type(value: str | None) -> str:
    """Allow known media/document types; never serve active HTML or SVG."""
    candidate = (value or "").strip().lower()
    if not _MIME_TYPE_RE.fullmatch(candidate):
        return "application/octet-stream"
    if candidate not in _SAFE_INLINE_MIME_TYPES and candidate not in _SAFE_ATTACHMENT_MIME_TYPES:
        return "application/octet-stream"
    return candidate


def _safe_filename(value: str | None) -> str:
    """Return a short ASCII basename safe for a Content-Disposition header."""
    raw = unicodedata.normalize("NFKC", value or "attachment").replace("\\", "/")
    raw = raw.rsplit("/", 1)[-1]
    safe = "".join(
        character for character in raw
        if character.isascii() and (character.isalnum() or character in " ._-")
    )
    safe = safe.strip(" .")[:120]
    return safe or "attachment"


@router.get("/{media_id}")
def get_media(media_id: int, request: Request, db: Session = Depends(get_db), _=Depends(require_staff())):
    asset = db.get(models.MediaAsset, media_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Media not found.")

    media_type = _safe_media_type(asset.mime_type)
    disposition = "inline" if media_type in _SAFE_INLINE_MIME_TYPES else "attachment"
    filename = _safe_filename(asset.filename)
    headers = {
        "Cache-Control": "private, no-store",
        "Content-Disposition": f'{disposition}; filename="{filename}"',
        "X-Content-Type-Options": "nosniff",
    }
    return Response(content=asset.data, media_type=media_type, headers=headers)
