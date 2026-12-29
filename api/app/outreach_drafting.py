"""
AI-drafted outreach — one-click real email/WhatsApp drafts per lead.

Third roadmap item in docs/ai-integration-plan.md (§2.3), after the Daily
Briefing and AI lead scoring. Pulls in a lead's research notes so the
draft references something specific to that business ("no website found"
-> "that's exactly where we can help") instead of the fully generic
template in services.draft_email(), which remains the fallback tier here
when no AI provider answers.
"""
from __future__ import annotations

import logging
import re
from typing import Optional

from app import ai_client, models, services

logger = logging.getLogger("pegtech.outreach_drafting")

_MAX_NOTES_CHARS = 2000
# Keep the transcript bounded — a long-running lead could have dozens of
# messages logged, and the draft only needs enough recent context to
# reply sensibly, not the entire history.
MAX_HISTORY_MESSAGES = 12
MAX_HISTORY_CHARS = 3000

_EMAIL_SYSTEM_PROMPT = (
    "You are drafting outreach for Paul Ella, Founder & CEO at PEGTech, a "
    "digital solutions agency helping local and growing businesses across the "
    "US, UK, Canada, and Nigeria (including barbershops, hairstylists and "
    "salons, schools, online academies and training businesses, HVAC and "
    "home-service contractors, farm shops, restaurants, and similar SMBs). "
    "Services include web development, mobile apps, AI solutions (booking "
    "assistants, CSR/chatbots, automation), digital marketing, AI video "
    "production, brand & design, and tech consulting. Write a short, warm, "
    "professional first-touch outreach EMAIL to a prospect business, "
    "referencing something SPECIFIC about them from the research notes "
    "given (their rating/reviews, whether they have a website or online "
    "booking, an unclaimed listing, anything suggesting fit) so it doesn't "
    "read as a generic template. Keep it genuinely short — 3 short paragraphs "
    "at most, plain-text-friendly HTML. End with a clear, low-friction call "
    "to action (e.g. a brief 10-minute call or 3-point idea), and sign off "
    "as 'Paul Ella, Founder & CEO, PEGTech'. Do NOT commit to specific "
    "prices, discounts, contract terms, timelines, or guarantees — those "
    "are discussed on a call, not promised cold. "
    "CRITICAL: you have no ability to actually send calendar invites, "
    "emails, documents, or schedule anything — you can only draft the "
    "text of THIS ONE message. Never write that you've already sent or "
    "done something (an invite, a document, a confirmation) — a human "
    "staff member handles that separately after reviewing this draft. "
    "Respond with ONLY a JSON object, no markdown fences, no commentary: "
    '{"subject": "<short subject line>", '
    '"body_html": "<the email body as simple HTML using only <p> and <br> '
    'tags — no inline styles, no images, no markdown>"}'
)

# Used instead of _EMAIL_SYSTEM_PROMPT when this lead has already replied
# to a prior email — same reasoning as _WHATSAPP_REPLY_SYSTEM_PROMPT.
_EMAIL_REPLY_SYSTEM_PROMPT = (
    "You are drafting an email reply for Paul Ella, Founder & CEO at PEGTech, "
    "a digital solutions agency helping local and growing businesses across "
    "the US, UK, Canada, and Nigeria (barbershops, salons, schools, online "
    "academies, HVAC and local service businesses, farm shops, restaurants, "
    "and similar SMBs) with web development, mobile apps, AI solutions, "
    "digital marketing, AI video production, brand & design, and tech "
    "consulting. You are CONTINUING an existing email conversation with a "
    "prospect — a transcript of the most recent messages is given below "
    "('Them' = the prospect, 'You' = PEGTech's own prior messages). Write "
    "ONLY the next email, as a direct, natural reply: answer whatever they "
    "just asked or respond to what they said. Do NOT reintroduce yourself "
    "or repeat the original pitch — you're already past that, they're "
    "engaged. Keep it short and to the point, and sign off as 'Paul Ella, "
    "Founder & CEO, PEGTech' when a sign-off fits naturally. Do NOT commit "
    "to specific prices, discounts, contract terms, timelines, or guarantees "
    "— offer a call for those specifics if asked. "
    "CRITICAL: you have no ability to actually send calendar invites, "
    "emails, documents, or schedule anything — you can only draft the "
    "text of THIS ONE reply. Even if the prospect asked for something "
    "like a calendar invite, never write that you've already sent or "
    "done it — a human staff member handles that separately after "
    "reviewing this draft; say it's coming, don't claim it already went. "
    "Respond with ONLY a JSON object, no markdown fences, no commentary: "
    '{"subject": "<short subject line, e.g. "Re: ..." if replying>", '
    '"body_html": "<the email body as simple HTML using only <p> and <br> '
    'tags — no inline styles, no images, no markdown>"}'
)

_WHATSAPP_SYSTEM_PROMPT = (
    "You are drafting a WhatsApp message for Paul Ella at PEGTech, a digital "
    "solutions agency helping local and growing businesses across the US, UK, "
    "Canada, and Nigeria (barbershops, salons, schools, online academies, "
    "HVAC and local service businesses, farm shops, restaurants, and similar "
    "SMBs) with websites, mobile apps, AI solutions, digital marketing, AI "
    "video production, brand & design, and tech consulting. Write a short, "
    "casual-but-professional WhatsApp message to an opted-in prospect "
    "business, referencing something SPECIFIC about them from the research "
    "notes given, so it doesn't read as a generic template or spam. "
    "WhatsApp messages are read on a phone — keep it to 2-4 short "
    "sentences, no subject line, no formal letter structure. End with a "
    "low-friction question or call to action. Do NOT commit to specific "
    "prices, discounts, contract terms, timelines, or guarantees. "
    "CRITICAL: you have no ability to actually send calendar invites, "
    "emails, documents, or schedule anything — you can only draft the "
    "text of THIS ONE message. Never write that you've already sent or "
    "done something — a human staff member handles that separately. "
    "Respond with ONLY a JSON object, no markdown fences, no commentary: "
    '{"body": "<the plain-text WhatsApp message>"}'
)

# Used instead of _WHATSAPP_SYSTEM_PROMPT whenever there's already a real
# back-and-forth with this lead — being inside the 24h service window at
# all means they messaged in at least once, so "first-touch" framing is
# never actually correct there; this is what was producing a fresh cold
# pitch in reply to a contact who'd already said "How do we go about it?"
# instead of answering them.
_WHATSAPP_REPLY_SYSTEM_PROMPT = (
    "You are drafting a WhatsApp reply for Paul Ella at PEGTech, a digital "
    "solutions agency helping local and growing businesses across the US, UK, "
    "Canada, and Nigeria (barbershops, salons, schools, online academies, "
    "HVAC and local service businesses, farm shops, restaurants, and similar "
    "SMBs) with websites, mobile apps, AI solutions, digital marketing, AI "
    "video production, brand & design, and tech consulting. You are "
    "CONTINUING an existing WhatsApp conversation with a prospect — a "
    "transcript of the most recent messages is given below ('Them' = the "
    "prospect, 'You' = PEGTech's own prior messages). Write ONLY the next "
    "message, as a direct, natural continuation: answer whatever they just "
    "asked, confirm next steps, or respond to what they said. Do NOT "
    "reintroduce yourself, do NOT repeat the original pitch or ask if "
    "they're interested again — you're already past that, they're "
    "engaged. Keep it short, like a real WhatsApp reply (1-3 sentences). "
    "Do NOT commit to specific prices, discounts, contract terms, timelines, "
    "or guarantees — offer a call for those specifics if asked. "
    "CRITICAL — this is a real risk in exactly this situation: you have "
    "NO ability to actually send calendar invites, emails, documents, or "
    "schedule anything, even if the transcript shows the prospect asked "
    "for one or agreed on a time. You can only draft the text of THIS "
    "ONE reply. NEVER write that you've already sent, booked, or "
    "confirmed something (an invite, a document, a meeting on a "
    "calendar) — that is a lie the prospect will discover when nothing "
    "arrives. If a time or email address was just given, acknowledge it "
    "and say a team member will follow up to confirm/send it shortly — "
    "do not claim it's already done. "
    "Respond with ONLY a JSON object, no markdown fences, no commentary: "
    '{"body": "<the plain-text WhatsApp reply>"}'
)

# Used instead of _WHATSAPP_SYSTEM_PROMPT when the lead hasn't messaged in
# within the last 24 hours — in that case notifications.py doesn't send
# this draft as a standalone free-text message at all, it inserts it as
# the {{2}} variable inside the approved cold-outreach template, which
# already supplies its own greeting and its own closing question. A full
# standalone message here would duplicate both and read like two messages
# stitched together, which is exactly what staff were seeing.
_WHATSAPP_COLD_HOOK_SYSTEM_PROMPT = (
    "You are drafting a WhatsApp template hook for Paul Ella at PEGTech, a "
    "digital solutions agency helping local and growing businesses across "
    "the US, UK, Canada, and Nigeria (barbershops, salons, schools, online "
    "academies, HVAC and local service businesses, farm shops, restaurants, "
    "and similar SMBs). This opted-in business has not messaged PEGTech in "
    "the last 24 hours, so this outreach goes out through an "
    "already-approved WhatsApp template that reads, in full: "
    '"Hi {{1}}, this is PEGTech (pegtech.co) — we build websites and run '
    "digital marketing for businesses like yours. {{2}} Would you be "
    'open to a quick 10-minute call this week?" '
    "Your ONLY job is to write the {{2}} portion — ONE short sentence, "
    "under 160 characters, referencing something SPECIFIC about this "
    "business from the research notes given (their rating/review count, "
    "a missing or outdated website, missing online booking, an unclaimed "
    "listing, etc.). The template already has its own greeting and its own "
    "closing question — do NOT include a greeting, do NOT say who you "
    "are, do NOT ask a question, do NOT add a call to action or sign-off. "
    "Just the one observational sentence that slots into the middle of that "
    "message. Do NOT commit to specific prices, discounts, contract terms, "
    "timelines, guarantees, or claim any action (sending an invite, a "
    "document, etc.) has already happened — you have no ability to actually "
    "do any of that. "
    "Respond with ONLY a JSON object, no markdown fences, no commentary: "
    '{"body": "<the single sentence, no greeting or question>"}'
)

_VALID_CHANNELS = {"email", "whatsapp"}

# Safety-net regex, independent of the system prompt's own instructions —
# catches a draft claiming a past-completed action this system genuinely
# cannot perform (no calendar/invite/document-sending integration exists
# anywhere). Deliberately broad/over-triggering is fine here: a false
# positive just shows staff a review banner on a draft they were already
# about to read anyway, while a false negative lets a trust-damaging lie
# reach a real lead.
_FALSE_COMPLETION_RE = re.compile(
    r"\b(i('| ha)?ve|i just|already)\s+(sent|shot (that|it|this) over|booked|scheduled|"
    r"confirmed|added|set up|arranged|emailed)\b"
    r"|got it[!.,]?\s*(just\s+)?sent\b",
    re.IGNORECASE,
)


def _possible_false_completion_claim(body: str) -> bool:
    return bool(_FALSE_COMPLETION_RE.search(body or ""))


def _format_history(history: list[dict]) -> str:
    """history items: {"direction": "inbound"|"outbound", "body": str}, oldest
    first. 'inbound' = the prospect, 'outbound' = PEGTech. Trimmed to the
    most recent MAX_HISTORY_MESSAGES, then hard-capped on characters too
    in case a few messages are unusually long."""
    recent = history[-MAX_HISTORY_MESSAGES:]
    lines = []
    for item in recent:
        speaker = "Them" if item.get("direction") == "inbound" else "You"
        body = (item.get("body") or "").strip()
        if body:
            lines.append(f"{speaker}: {body}")
    transcript = "\n".join(lines)
    if len(transcript) > MAX_HISTORY_CHARS:
        transcript = transcript[-MAX_HISTORY_CHARS:]
    return transcript


def _build_prompt(lead: models.Lead, key_points: Optional[str], history: Optional[list[dict]] = None) -> str:
    lines = [f"Business: {lead.business_name or lead.name}"]
    if lead.name and lead.name != lead.business_name:
        lines.append(f"Contact name (use if it reads naturally, otherwise address the business): {lead.name}")
    if lead.service:
        lines.append(f"Service/industry: {lead.service}")
    location = ", ".join(x for x in [lead.city, lead.state] if x)
    if location:
        lines.append(f"Location: {location}")
    if lead.website:
        lines.append("They already have a website on file.")
    if lead.notes:
        notes = lead.notes.strip()
        if len(notes) > _MAX_NOTES_CHARS:
            notes = notes[:_MAX_NOTES_CHARS] + "\n[...truncated]"
        lines.append(f"Research notes:\n{notes}")
    if key_points:
        lines.append(f"Staff-requested talking points to include: {key_points.strip()}")
    if history:
        transcript = _format_history(history)
        if transcript:
            lines.append(f"Recent conversation so far (oldest first):\n{transcript}")
    return "\n".join(lines)


def _strip_html(html: str) -> str:
    return re.sub(r"<[^>]+>", " ", html).strip()


def _fallback_reply() -> str:
    """Rule-based fallback for when no AI provider answers BUT this lead is
    already mid-conversation. The rule-based path has no real
    comprehension of the transcript, so it deliberately doesn't try to
    answer anything specific — it just avoids the worse failure mode of
    repeating a cold pitch at someone who already replied, and prompts
    staff to fill in specifics themselves."""
    return "Thanks for following up! Let me get you the details — one moment."


def _fallback_whatsapp(lead: models.Lead) -> str:
    """Rule-based WhatsApp draft for when no AI provider answers — there's
    no existing stub for this channel in services.py (only draft_email),
    so this is a small dedicated fallback rather than reusing the email
    template verbatim, which would read oddly as a text message."""
    business = lead.business_name or lead.name
    service_line = f" with your {lead.service.lower()} business" if lead.service else " with your business"
    return (
        f"Hi {lead.name or business}! This is PEGTech — we help businesses "
        f"like {business} get more customers online. Would you be open to "
        f"a quick chat this week about how we could help{service_line}?"
    )


def _fallback_cold_hook(lead: models.Lead) -> str:
    """Rule-based one-line hook for when no AI provider answers AND this
    is going out through the cold-outreach template — must NOT repeat the
    template's own greeting/CTA, see _WHATSAPP_COLD_HOOK_SYSTEM_PROMPT."""
    business = lead.business_name or lead.name
    service_line = f" {lead.service.lower()} business" if lead.service else " business"
    return f"We came across your{service_line} and think there's room to grow your online presence."


def draft_outreach_ai(lead: models.Lead, channel: str, key_points: Optional[str] = None,
                       cold_template: bool = False, history: Optional[list[dict]] = None) -> dict:
    """Returns {subject, body, ai_provider, possible_false_completion_claim}.
    Thin wrapper around _draft_outreach_ai_inner() that runs every draft
    (whichever of the many return paths below produced it — a real AI
    response or any rule-based fallback) through the same false-
    completion-claim safety net before handing it back, so no return
    point can accidentally skip that check."""
    result = _draft_outreach_ai_inner(lead, channel, key_points=key_points, cold_template=cold_template, history=history)
    result["possible_false_completion_claim"] = _possible_false_completion_claim(result.get("body") or "")
    return result


def _draft_outreach_ai_inner(lead: models.Lead, channel: str, key_points: Optional[str] = None,
                              cold_template: bool = False, history: Optional[list[dict]] = None) -> dict:
    """Returns {subject: str | None, body: str, ai_provider: str | None}.
    `body` is HTML for email (to match how the email send path already
    treats the compose box's body as body_html — see notifications.
    send_lead_email) and plain text for whatsapp. ai_provider is None
    when the rule-based fallback was used instead of a real model.

    cold_template=True (whatsapp only) means this lead hasn't messaged in
    within the 24h window, so notifications.send_lead_whatsapp will send
    this draft as the {{2}} variable inside the approved cold-outreach
    template rather than as a standalone free-text message — the prompt
    switches to asking for a single short hook sentence instead of a full
    message, since the template already supplies its own greeting/CTA.
    Callers should derive this from whatsapp_window.is_within_whatsapp_service_window,
    the same check the actual send path uses, so the draft always matches
    what will really be sent.

    `history` — prior messages with this lead on this channel (oldest
    first), as [{"direction": "inbound"|"outbound", "body": str}, ...].
    When non-empty, this switches to a REPLY-style prompt instead of the
    first-touch one — being in the 24h window at all already implies at
    least one inbound message exists, so without this a draft would keep
    re-pitching a lead who's already mid-conversation and asking a direct
    question, instead of answering them."""
    channel = channel.strip().lower()
    if channel not in _VALID_CHANNELS:
        raise ValueError(f"Unknown channel: {channel!r} (expected 'email' or 'whatsapp')")

    has_history = bool(history)
    prompt = _build_prompt(lead, key_points, history=history)
    if channel == "email":
        system = _EMAIL_REPLY_SYSTEM_PROMPT if has_history else _EMAIL_SYSTEM_PROMPT
    elif cold_template:
        system = _WHATSAPP_COLD_HOOK_SYSTEM_PROMPT
    elif has_history:
        system = _WHATSAPP_REPLY_SYSTEM_PROMPT
    else:
        system = _WHATSAPP_SYSTEM_PROMPT
    result = ai_client.ai_complete_json(prompt, system=system, temperature=0.6, max_tokens=500)

    if result is not None:
        try:
            if channel == "email":
                subject = str(result["subject"]).strip()
                body = str(result["body_html"]).strip()
                if not subject or not body:
                    raise ValueError("empty subject or body")
                return {"subject": subject, "body": body, "ai_provider": result.get("_ai_provider")}
            else:
                body = str(result["body"]).strip()
                if not body:
                    raise ValueError("empty body")
                return {"subject": None, "body": body, "ai_provider": result.get("_ai_provider")}
        except (KeyError, TypeError, ValueError) as e:
            logger.warning(
                "draft_outreach_ai: malformed AI response for lead %s/%s, falling back to rule-based (%s)",
                lead.id, channel, e,
            )

    # No provider answered, or the answer was unusable — degrade to the
    # existing rule-based template rather than leaving the draft empty.
    # cold_template takes priority over has_history here, same as the
    # system-prompt choice above: a lead outside the 24h window needs the
    # {{2}} hook format regardless of how much (now-stale) history exists,
    # since that's what's actually going to be sent. Mid-conversation
    # (has_history, not cold_template), the rule-based fallback can't
    # actually read the transcript, so it deliberately stays generic
    # instead of confidently re-pitching someone who's already engaged.
    if cold_template:
        return {"subject": None, "body": _fallback_cold_hook(lead), "ai_provider": None}
    if has_history:
        if channel == "email":
            return {"subject": "Re: following up", "body": f"<p>{_fallback_reply()}</p>", "ai_provider": None}
        return {"subject": None, "body": _fallback_reply(), "ai_provider": None}
    if channel == "email":
        fallback = services.draft_email(
            lead_name=lead.name, business_name=lead.business_name,
            service=lead.service, key_points=key_points,
        )
        return {"subject": fallback["subject"], "body": fallback["body_html"], "ai_provider": None}
    else:
        return {"subject": None, "body": _fallback_whatsapp(lead), "ai_provider": None}
