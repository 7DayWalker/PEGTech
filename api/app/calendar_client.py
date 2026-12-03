"""
Google Calendar event creation (Phase 6).

This module creates a Google Calendar event from staff-confirmed meeting
details and lists the lead as an attendee. The request sets
`sendUpdates=all`, asking Google Calendar to notify attendees. A successful
API response confirms event creation, not inbox delivery or acceptance by
the attendee.

STUB MODE: until a real Google OAuth refresh token is configured (see
config.GOOGLE_CALENDAR_* and docs/google-calendar-setup.md), every call
here returns a clearly-labelled stub result instead of touching Google at
all. It logs exactly what WOULD have been created, but — in keeping with
the Phase 5 principle applied to actual send code, not just AI prompts —
never reports success for an action it didn't perform. The caller
(routers/meetings.py) persists `stub=True` on the MeetingInvite row and
the frontend renders it as a clearly different, non-success state.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

import httpx

from app import config

logger = logging.getLogger("pegtech.calendar")

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"

_TIMEOUT_SECONDS = 15.0


@dataclass
class MeetingInviteResult:
    stub: bool
    status: str  # "sent" means the Google event was created; it does not prove email delivery
    google_event_id: Optional[str] = None
    google_event_link: Optional[str] = None
    meet_link: Optional[str] = None
    error: Optional[str] = None


def calendar_configured() -> bool:
    """True once real Google OAuth credentials are present. See
    docs/google-calendar-setup.md for the one-time setup that supplies
    these — until then every call runs in stub mode."""
    return bool(
        config.GOOGLE_CALENDAR_CLIENT_ID
        and config.GOOGLE_CALENDAR_CLIENT_SECRET
        and config.GOOGLE_CALENDAR_REFRESH_TOKEN
    )


def _get_access_token() -> str:
    """Exchanges the stored refresh token for a short-lived access token.
    Raises on any failure — the caller turns that into a failed
    MeetingInviteResult rather than a 500."""
    resp = httpx.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": config.GOOGLE_CALENDAR_CLIENT_ID,
            "client_secret": config.GOOGLE_CALENDAR_CLIENT_SECRET,
            "refresh_token": config.GOOGLE_CALENDAR_REFRESH_TOKEN,
            "grant_type": "refresh_token",
        },
        timeout=_TIMEOUT_SECONDS,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def create_meeting_invite(
    *,
    attendee_email: str,
    attendee_name: Optional[str],
    summary: str,
    description: str,
    start_at: datetime,
    duration_minutes: int = 15,
    timezone: str = "UTC",
    add_meet_link: bool = True,
) -> MeetingInviteResult:
    """Creates (or, in stub mode, simulates creating) a Google Calendar
    event with the lead invited as a guest. `start_at` is a naive
    datetime interpreted in `timezone`."""
    end_at = start_at + timedelta(minutes=duration_minutes)

    if not calendar_configured():
        # Avoid placing attendee contact details or meeting descriptions in logs.
        logger.info(
            "calendar_client STUB (no Google OAuth configured — see "
            "docs/google-calendar-setup.md): would create a Calendar event "
            "from %s to %s (%s), meet_link=%s",
            start_at.isoformat(), end_at.isoformat(), timezone, add_meet_link,
        )
        return MeetingInviteResult(stub=True, status="stub")

    body: dict = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start_at.isoformat(), "timeZone": timezone},
        "end": {"dateTime": end_at.isoformat(), "timeZone": timezone},
        "attendees": [
            {"email": attendee_email, **({"displayName": attendee_name} if attendee_name else {})}
        ],
    }
    params = {"sendUpdates": "all"}
    if add_meet_link:
        body["conferenceData"] = {
            "createRequest": {
                "requestId": f"pegtech-{int(start_at.timestamp())}",
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        }
        params["conferenceDataVersion"] = 1

    try:
        access_token = _get_access_token()
        resp = httpx.post(
            GOOGLE_EVENTS_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            params=params,
            json=body,
            timeout=_TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
        event = resp.json()
        meet_link = None
        for entry_point in event.get("conferenceData", {}).get("entryPoints", []):
            if entry_point.get("entryPointType") == "video":
                meet_link = entry_point.get("uri")
                break
        return MeetingInviteResult(
            stub=False,
            status="sent",
            google_event_id=event.get("id"),
            google_event_link=event.get("htmlLink"),
            meet_link=meet_link,
        )
    except Exception as e:
        logger.error("calendar_client: failed to create event: %s", e)
        return MeetingInviteResult(stub=False, status="failed", error=str(e))
