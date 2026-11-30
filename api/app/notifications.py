"""
Notification orchestration: logs every send attempt to MessageLog, and
triggers automatic lead-stage-change notifications (email + WhatsApp) when
a lead is opted in to the relevant channel.
"""
from datetime import datetime
from sqlalchemy.orm import Session
from app import config, models
from app import phone_utils
from app.integrations.email_client import send_email
from app.integrations.whatsapp_client import send_whatsapp_template, send_whatsapp_text
from app.whatsapp_window import is_within_whatsapp_service_window

STAGE_NAMES = ["New", "Contacted", "Qualified", "Proposal", "Won"]

# Simple templates for automatic stage-change notifications. These are sent
# as plain WhatsApp text (only deliverable within the 24h window — i.e. the
# lead messaged in first) and plain email. For cold WhatsApp outreach
# outside that window, use send_whatsapp_template() with an approved
# template instead — see app/integrations/whatsapp_client.py.
STAGE_EMAIL_TEMPLATES = {
    1: ("You're on our radar, {name}!",
        "<p>Hi {name},</p><p>Thanks for your interest in <strong>{service}</strong>! "
        "We've logged your enquiry and someone from PEGTech will be in touch shortly.</p>"),
    2: ("Great news — you're qualified!",
        "<p>Hi {name},</p><p>We've reviewed your details for <strong>{service}</strong> "
        "and you're a great fit. Expect a proposal from us soon.</p>"),
    3: ("Your proposal is on its way",
        "<p>Hi {name},</p><p>We've put together a proposal for <strong>{service}</strong>. "
        "Keep an eye on your inbox!</p>"),
    4: ("Welcome aboard, {name}!",
        "<p>Hi {name},</p><p>Welcome to PEGTech! We're excited to get started on "
        "<strong>{service}</strong>.</p>"),
}

STAGE_WHATSAPP_TEMPLATES = {
    1: "Hi {name}, thanks for reaching out about {service}! We've got your enquiry and will be in touch shortly. — PEGTech",
    2: "Hi {name}, good news — you're qualified for {service}. A proposal is coming your way soon! — PEGTech",
    3: "Hi {name}, your proposal for {service} is ready. Check your email! — PEGTech",
    4: "Welcome aboard, {name}! We're excited to kick off {service} with you. — PEGTech",
}


def _log(db: Session, **kwargs) -> models.MessageLog:
    entry = models.MessageLog(**kwargs)
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def send_lead_email(db: Session, lead: models.Lead, subject: str, body_html: str,
                     trigger: str = "manual", sent_by_id: int | None = None) -> models.MessageLog:
    if not lead.email:
        result = {"status": "failed", "error": "Lead has no email address on file."}
    else:
        result = send_email(lead.email, subject, body_html)
    return _log(
        db, channel="email", lead_id=lead.id, to_address=lead.email or "",
        subject=subject, body=body_html, trigger=trigger,
        status=result["status"], provider_id=result.get("provider_id"),
        error=result.get("error"), sent_by_id=sent_by_id,
    )


def _send_whatsapp_routed(to: str, message: str, is_within_window: bool, contact_name: str) -> dict:
    """Picks the send method Meta will actually accept instead of always
    attempting free text and letting Meta reject it outside the 24h
    window with an opaque API error. Within the window, free text sends
    exactly as before. Outside it: if a cold-outreach template is
    configured (WHATSAPP_COLD_TEMPLATE_NAME), the drafted/typed text is
    sent as that template's free-text variable — transparent to whoever
    is composing, they just type into the same box either way. The
    template's Quick Reply buttons ("Yes, let's talk" / "Not right now")
    are rendered by Meta automatically from the approved template, no
    extra params needed here — a tap on either comes back through the
    webhook as a normal inbound message, which reopens the window for
    the next reply. With no template configured, returns a clear,
    distinct status instead of a doomed send attempt or a cryptic
    failure."""
    if is_within_window:
        return send_whatsapp_text(to, message)

    if not config.WHATSAPP_COLD_TEMPLATE_NAME:
        return {
            "status": "skipped_outside_window",
            "error": (
                "This contact hasn't messaged us within the last 24 hours, so WhatsApp "
                "requires a pre-approved template instead of free text (Meta's rule) — "
                "and no cold-outreach template is configured yet "
                "(WHATSAPP_COLD_TEMPLATE_NAME). Follow up by email instead for now, or "
                "set up and approve a template in Meta Business Manager."
            ),
        }

    return send_whatsapp_template(
        to,
        config.WHATSAPP_COLD_TEMPLATE_NAME,
        config.WHATSAPP_COLD_TEMPLATE_LANGUAGE,
        params=[contact_name, message],
    )


def mark_whatsapp_reachability(lead: models.Lead, result: dict) -> None:
    """Keeps Lead.whatsapp_unreachable in sync with the one real signal
    the Cloud API ever gives for "this number isn't reachable on
    WhatsApp" — there is no pre-send check, so the only way to learn this
    is a real (non-skipped) send attempt coming back with Meta's "Message
    Undeliverable" title (error 131026). Only matches on that specific
    wording, deliberately — other "failed" causes (billing, rate limits,
    a paused template) aren't about this one number and shouldn't flip a
    per-lead flag or silently opt a lead out of future WhatsApp contact.
    Self-heals: a later send that actually goes through clears it, in
    case the original cause was transient or staff fixed the number."""
    status = result.get("status")
    if status in ("sent", "delivered", "read"):
        if lead.whatsapp_unreachable:
            lead.whatsapp_unreachable = False
            lead.whatsapp_unreachable_at = None
        return
    if status == "failed" and "undeliverable" in (result.get("error") or "").lower():
        lead.whatsapp_unreachable = True
        lead.whatsapp_unreachable_at = datetime.utcnow()
        # Stop automatic stage-change notifications from repeatedly
        # retrying a dead number — a manual resend from the Message
        # Center is still always available regardless of this flag.
        lead.whatsapp_opt_in = False


def send_lead_whatsapp(db: Session, lead: models.Lead, message: str,
                        trigger: str = "manual", sent_by_id: int | None = None,
                        allow_cold_template: bool = True) -> models.MessageLog:
    """allow_cold_template=False (used for stage-change notifications,
    below) skips substituting `message` into the cold-outreach template
    outside the window — that template's wording is a first-touch
    prospecting pitch ("Hi {{1}}, this is PEGTech. {{2}}..."), and
    wrapping a "you've been qualified!" stage update inside that pitch
    would read as a mismatched, doubled-up message. Those callers just
    get the plain "needs a template, here's why" status instead."""
    formatted_phone = phone_utils.to_e164(lead.phone, lead.country)
    if not lead.phone:
        result = {"status": "failed", "error": "Lead has no phone number on file."}
    else:
        within_window = is_within_whatsapp_service_window(db, lead_id=lead.id)
        name = lead.name or lead.business_name or "there"
        if within_window or allow_cold_template:
            result = _send_whatsapp_routed(formatted_phone, message, within_window, name)
        else:
            result = {
                "status": "skipped_outside_window",
                "error": (
                    "This lead hasn't messaged us within the last 24 hours, so this "
                    "automatic update couldn't be delivered over WhatsApp (Meta's rule) "
                    "— it was still sent by email if they're opted in there."
                ),
            }
    mark_whatsapp_reachability(lead, result)
    return _log(
        # Logged as the actual E.164 value sent (not the raw as-entered
        # string) so a failed send's history shows exactly what Meta was
        # asked to deliver to — important for telling "bad number format"
        # apart from "not a WhatsApp account" when troubleshooting a
        # 131026 failure.
        db, channel="whatsapp", lead_id=lead.id, to_address=formatted_phone or "",
        body=message, trigger=trigger,
        status=result["status"], provider_id=result.get("provider_id"),
        error=result.get("error"), sent_by_id=sent_by_id,
    )


def send_client_email(db: Session, client: models.Client, subject: str, body_html: str,
                       trigger: str = "manual", sent_by_id: int | None = None) -> models.MessageLog:
    if not client.email:
        result = {"status": "failed", "error": "Client has no email address on file."}
    else:
        result = send_email(client.email, subject, body_html)
    return _log(
        db, channel="email", client_id=client.id, to_address=client.email or "",
        subject=subject, body=body_html, trigger=trigger,
        status=result["status"], provider_id=result.get("provider_id"),
        error=result.get("error"), sent_by_id=sent_by_id,
    )


def send_client_whatsapp(db: Session, client: models.Client, message: str,
                          trigger: str = "manual", sent_by_id: int | None = None) -> models.MessageLog:
    # NOTE: deliberately NOT window-checked like send_lead_whatsapp below.
    # Inbound WhatsApp webhooks (routers/webhooks.py) only ever attribute
    # incoming messages to a Lead via _find_or_create_lead — client_id is
    # never set on an inbound MessageLog row. So a window check here would
    # always read "no recent inbound message" and report every client send
    # as outside-window, even right after a client actually replied —
    # silently breaking today's working client communication. Fixing that
    # properly needs inbound messages to also resolve/attribute a Client
    # when the sender matches one, which is a separate piece of work.
    # Left as free-text-always, matching existing (working) behavior.
    formatted_phone = phone_utils.to_e164(client.phone)
    if not client.phone:
        result = {"status": "failed", "error": "Client has no phone number on file."}
    else:
        result = send_whatsapp_text(formatted_phone, message)
    return _log(
        db, channel="whatsapp", client_id=client.id, to_address=formatted_phone or "",
        body=message, trigger=trigger,
        status=result["status"], provider_id=result.get("provider_id"),
        error=result.get("error"), sent_by_id=sent_by_id,
    )


def notify_lead_stage_change(db: Session, lead: models.Lead, old_stage: int, new_stage: int) -> None:
    """Fire-and-log automatic email/WhatsApp notifications when a lead
    advances to a new pipeline stage, respecting their opt-in flags.
    Never raises — failures are recorded on MessageLog, not surfaced to the
    caller, so a notification problem never blocks the stage update itself."""
    if new_stage == old_stage or new_stage not in STAGE_EMAIL_TEMPLATES:
        return
    if lead.opt_out:
        return

    service = lead.service or "your project"
    name = lead.name or "there"

    if lead.email_opt_in and lead.email:
        subject_tpl, body_tpl = STAGE_EMAIL_TEMPLATES[new_stage]
        subject = subject_tpl.format(name=name, service=service)
        body = body_tpl.format(name=name, service=service)
        send_lead_email(db, lead, subject, body, trigger="stage_change")

    if lead.whatsapp_opt_in and lead.phone:
        text = STAGE_WHATSAPP_TEMPLATES[new_stage].format(name=name, service=service)
        send_lead_whatsapp(db, lead, text, trigger="stage_change", allow_cold_template=False)
