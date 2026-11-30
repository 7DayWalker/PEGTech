"""
Detects when a lead conversation has reached a mutually-agreed meeting
time — e.g. "Does Wednesday at 6pm work?" / "Yes that works" — so the
Message Center can offer a one-click real calendar invite (Phase 6)
instead of leaving staff to notice and book it manually themselves, or
(the actual incident that started this whole effort) an AI draft merely
CLAIMING one was already sent.

Deliberately conservative: only fires on a clear, specific, two-sided
agreement — a vague "sometime next week" or a one-sided proposal with no
reply does NOT count. A false negative (missing a real agreement) just
means staff schedule it manually as they always have; a false positive
(prompting an invite nobody actually agreed to) is the worse mistake, so
this is tuned against it. Either way, the result is always a SUGGESTION
for staff to review/edit before anything is sent — never an auto-send.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Optional

from app import ai_client

logger = logging.getLogger("pegtech.meeting_detection")

MAX_HISTORY_MESSAGES = 20
MAX_HISTORY_CHARS = 4000


def _system_prompt(today: date) -> str:
    return (
        "You are reviewing a conversation transcript between a sales rep "
        "('You') and a prospect ('Them') to find whether they have "
        "CLEARLY and MUTUALLY agreed on a specific date and time to meet "
        "or talk (a call, a demo, a meeting — any synchronous meeting). "
        "Only report an agreement when BOTH sides are aligned on the same "
        "specific time — one side proposing a time with no clear "
        "acceptance from the other does NOT count, and a vague reference "
        "like 'sometime next week' or 'let's talk soon' does NOT count "
        f"either. Today's date is {today.isoformat()} ({today.strftime('%A')}) "
        "— use it to resolve relative references like 'Wednesday' or "
        "'tomorrow' into an actual date. Respond with ONLY a JSON object, "
        "no markdown fences, no commentary: "
        '{"agreed": <true/false>, '
        '"natural_language_datetime": "<e.g. \'Wednesday at 6 PM\' exactly '
        "as implied by the transcript, or null>\", "
        '"iso_date_guess": "<YYYY-MM-DD best guess, or null>", '
        '"iso_time_guess": "<HH:MM 24-hour best guess, or null>", '
        '"confidence": "<high/medium/low>", '
        '"reasoning": "<one short sentence>"}'
    )


@dataclass
class MeetingDetectionResult:
    agreed: bool
    natural_language_datetime: Optional[str] = None
    iso_date_guess: Optional[str] = None
    iso_time_guess: Optional[str] = None
    confidence: str = "low"
    reasoning: str = ""
    ai_provider: Optional[str] = None


def detect_agreed_meeting(history: list[dict], today: Optional[date] = None) -> MeetingDetectionResult:
    """`history` is oldest-first [{"direction": "inbound"/"outbound", "body": str}, ...]
    — the same shape outreach_drafting.py already builds from MessageLog rows.
    Always returns a result; never raises. AI unavailability or an empty
    transcript both just mean "no agreement detected", not an error."""
    if not history:
        return MeetingDetectionResult(agreed=False, reasoning="No conversation history yet.")

    lines: list[str] = []
    total_chars = 0
    for row in history[-MAX_HISTORY_MESSAGES:]:
        speaker = "Them" if row.get("direction") == "inbound" else "You"
        body = (row.get("body") or "").replace("\n", " ").strip()
        if not body:
            continue
        line = f"{speaker}: {body}"
        total_chars += len(line)
        if total_chars > MAX_HISTORY_CHARS:
            break
        lines.append(line)
    if not lines:
        return MeetingDetectionResult(agreed=False, reasoning="No conversation history yet.")
    transcript = "\n".join(lines)

    result = ai_client.ai_complete_json(
        f"Transcript:\n{transcript}",
        system=_system_prompt(today or date.today()),
        temperature=0.1,
        max_tokens=300,
    )
    if result is None:
        return MeetingDetectionResult(agreed=False, reasoning="AI unavailable — could not analyze the conversation.")

    return MeetingDetectionResult(
        agreed=bool(result.get("agreed")),
        natural_language_datetime=result.get("natural_language_datetime") or None,
        iso_date_guess=result.get("iso_date_guess") or None,
        iso_time_guess=result.get("iso_time_guess") or None,
        confidence=result.get("confidence") or "low",
        reasoning=result.get("reasoning") or "",
        ai_provider=result.get("_ai_provider"),
    )
