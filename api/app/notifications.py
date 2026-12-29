"""
Notification orchestration: logs every send attempt to MessageLog, and
triggers automatic lead-stage-change notifications (email + WhatsApp) when
a lead is opted in to the relevant channel.
"""
from datetime import datetime
from html import escape as html_escape
import secrets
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


def _ensure_unsubscribe_token(db: Session, lead: models.Lead) -> str:
    if not lead.unsubscribe_token:
        lead.unsubscribe_token = secrets.token_urlsafe(32)
        db.flush()
    return lead.unsubscribe_token


def _append_lead_compliance_footer(body_html: str, page_url: str) -> str:
    address = html_escape(config.POSTAL_ADDRESS.strip()) if config.POSTAL_ADDRESS.strip() else ""
    safe_page_url = html_escape(page_url, quote=True)
    safe_policy_url = html_escape(f"{config.PUBLIC_SITE_URL}/privacy#opt-out", quote=True)
    address_line = f"<br />{address}" if address else ""
    footer = (
        '<hr style="border:none;border-top:1px solid #e2e8f0;margin:24px 0 12px;" />'
        '<p style="font-size:12px;color:#64748b;line-height:1.5;margin:0;">'
        "You are receiving this message from <strong>PEGTech</strong> (PAUL EDISON LIMITED, RC 1833166) "
        "regarding a business enquiry or relevant digital services for your business."
        f"{address_line}<br />"
        f'<a href="{safe_page_url}">Unsubscribe</a> &middot; '
        f'<a href="{safe_policy_url}">Opt-out policy</a>'
        "</p>"
    )
    return f"{body_html}\n{footer}"


def send_lead_email(db: Session, lead: models.Lead, subject: str, body_html: str,
                     trigger: str = "manual", sent_by_id: int | None = None) -> models.MessageLog:
    logged_body = body_html
    if lead.opt_out:
        result = {
            "status": "skipped_opted_out",
            "error": "Lead has opted out of outreach — email was not sent.",
        }
    elif not lead.email:
        result = {"status": "failed", "error": "Lead has no email address on file."}
    else:
        token = _ensure_unsubscribe_token(db, lead)
        page_url = config.unsubscribe_page_url(token)
        one_click_url = config.unsubscribe_one_click_url(token)
        logged_body = _append_lead_compliance_footer(body_html, page_url)
        headers = {
            "List-Unsubscribe": f"<{one_click_url}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        }
        result = send_email(
            lead.email,
            subject,
            logged_body,
            headers=headers,
            from_address=config.OUTREACH_EMAIL_FROM or None,
            reply_to=config.OUTREACH_REPLY_TO or None,
        )
    return _log(
        db, channel="email", lead_id=lead.id, to_address=lead.email or "",
        subject=subject, body=logged_body, trigger=trigger,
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


def has_recorded_whatsapp_opt_in(lead: models.Lead) -> bool:
    """A cold/template send needs an explicit flag plus recorded evidence
    and timestamp. A public number, wa.me check, or ordinary inbound message
    alone is not recorded consent for business-initiated follow-ups.
    """
    return bool(
        lead.whatsapp_opt_in
        and (lead.whatsapp_opt_in_source or "").strip()
        and lead.whatsapp_opt_in_at
    )


def mark_whatsapp_reachability(lead: models.Lead, result: dict) -> None:
    """Update recipient state from Meta's numeric error codes, never from
    ambiguous human-readable titles. 131026 is the undeliverable-number
    signal; 131049 is a marketing-delivery suppression, not a bad number.
    131050 means this recipient opted out of marketing and should not be
    contacted with marketing templates again.
    """
    status = result.get("status")
    try:
        error_code = int(result.get("error_code")) if result.get("error_code") is not None else None
    except (TypeError, ValueError):
        error_code = None

    if status in ("sent", "delivered", "read"):
        if lead.whatsapp_unreachable:
            lead.whatsapp_unreachable = False
            lead.whatsapp_unreachable_at = None
        return

    if status != "failed":
        return

    if error_code == 131026:
        lead.whatsapp_unreachable = True
        lead.whatsapp_unreachable_at = datetime.utcnow()
        lead.whatsapp_opt_in = False
        lead.whatsapp_opt_in_source = None
        lead.whatsapp_opt_in_at = None
    elif error_code == 131050:
        # Recipient-level marketing opt-out: revoke the recorded permission
        # but do not mark the phone number unreachable.
        lead.whatsapp_opt_in = False
        lead.whatsapp_opt_in_source = None
        lead.whatsapp_opt_in_at = None


def send_lead_whatsapp(db: Session, lead: models.Lead, message: str,
                        trigger: str = "manual", sent_by_id: int | None = None,
                        allow_cold_template: bool = True) -> models.MessageLog:
    """allow_cold_template=False (used for stage-change notifications,
    below) skips substituting `message` into the cold-outreach template
    outside the window — that template's wording is a first-touch
    prospecting pitch ("Hi {{1}}, this is PEGTech. {{2}}..."), and
    wrapping a "you've been qualified!" stage update inside that pitch
    would read as a mismatched, doubled-up message. Those callers just
    get the plain "needs a template, here's why" status instead. Any
    out-of-window cold template send also requires a recorded opt-in,
    consent source, and timestamp; otherwise it is logged as skipped."""
    formatted_phone = phone_utils.to_e164(lead.phone, lead.country)
    if lead.opt_out:
        result = {
            "status": "skipped_opted_out",
            "error": "Lead has opted out of outreach — WhatsApp message was not sent.",
        }
    elif not lead.phone:
        result = {"status": "failed", "error": "Lead has no phone number on file."}
    else:
        within_window = is_within_whatsapp_service_window(db, lead_id=lead.id)
        name = lead.name or lead.business_name or "there"
        if within_window:
            # A recent inbound message opens the service window for a reply.
            result = _send_whatsapp_routed(formatted_phone, message, True, name)
        elif not allow_cold_template:
            result = {
                "status": "skipped_outside_window",
                "error": (
                    "This lead hasn't messaged us within the last 24 hours, so this "
                    "automatic update couldn't be delivered over WhatsApp (Meta's rule) "
                    "— it was still sent by email if they're opted in there."
                ),
            }
        elif not has_recorded_whatsapp_opt_in(lead):
            result = {
                "status": "skipped_no_opt_in",
                "error": (
                    "No documented WhatsApp opt-in is recorded for this lead. No message "
                    "was sent. Record the lead's explicit permission and its source before "
                    "sending a cold/template message from PEGTech's Cloud API line. A public "
                    "number or wa.me reachability check is not an opt-in."
                ),
            }
        else:
            result = _send_whatsapp_routed(formatted_phone, message, False, name)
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
        error_code=result.get("error_code"), error=result.get("error"), sent_by_id=sent_by_id,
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
        error_code=result.get("error_code"), error=result.get("error"), sent_by_id=sent_by_id,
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

    if has_recorded_whatsapp_opt_in(lead) and lead.phone:
        text = STAGE_WHATSAPP_TEMPLATES[new_stage].format(name=name, service=service)
        send_lead_whatsapp(db, lead, text, trigger="stage_change", allow_cold_template=False)
