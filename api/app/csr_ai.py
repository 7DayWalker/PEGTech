"""
AI-powered public CSR (customer service rep) chat widget.

Phase 2 of docs/ai-integration-plan.md (section 3): replaces the
keyword-matching `services.csr_response()` stub with a real model call
through the fallback-chain client built in Phase 1 (`ai_client.py`).

This is the one AI surface a total stranger can hit directly, with no
login and no cost to them, so it carries two constraints the staff-side
AI features (lead scoring, outreach drafting, escalation summaries)
don't:

1. A guardrailed system prompt — no price commitments, no contract/legal
   promises, no made-up facts about PEGTech, and clear instructions on
   when to hand off to a human (the `escalate` flag, which already wires
   into the real Escalation pipeline from Phase 1 step 4 via
   routers/chat.py).
2. The rule-based `services.csr_response()` stays wired in as the final
   fallback tier — on any AI failure (no provider configured, every
   chain tier down, or an unparseable/invalid response) this quietly
   drops back to keyword matching instead of ever erroring out to a
   visitor or going silent.

Rate limiting against abuse lives separately in rate_limit.py / applied
in routers/chat.py, since that's a transport-layer concern rather than a
response-generation one.
"""
from __future__ import annotations

import logging

from app import services
from app.ai_client import ai_complete_json
from app.portfolio import PORTFOLIO_CONTEXT, PORTFOLIO_PROJECTS

logger = logging.getLogger("pegtech.csr_ai")

_VALID_INTENTS = {
    "pricing_inquiry",
    "booking_request",
    "support_request",
    "career_inquiry",
    "general_inquiry",
}

_MAX_HISTORY_TURNS = 8  # trailing turns of context sent to the model

_SYSTEM_PROMPT = (
    "You are the AI customer service assistant on PEGTech's public "
    "website — pegtech.co. PEGTech is a Nigeria-based digital services "
    "team offering web apps, mobile apps, AI solutions (including this chat "
    "widget, lead-scoring tools, and AI-assisted outreach workflows), "
    "digital marketing, brand and design, and technology consulting. Project "
    "scope and integrations are agreed for each "
    "engagement. The site has a public project portfolio at /work, a "
    "Revenue-Leak Estimate calculator at /audit, a careers page at /careers, "
    "and a booking-request flow at /book.\n\n"
    "Verified portfolio facts (do not add clients, features, or project "
    "statuses beyond these):\n"
    f"{PORTFOLIO_CONTEXT}\n\n"
    "You are talking to an anonymous website visitor, not a logged-in "
    "client, inside an embedded chat widget. Hard rules, no exceptions:\n"
    "- Do not state exact service prices, dollar figures, or quotes; no "
    "approved price list is supplied to this assistant. If asked about cost, "
    "explain that pricing depends on scope and suggest /contact or /book to "
    "discuss a project. You may point to /audit as a directional calculator, "
    "not a quote.\n"
    "- If the visitor wants to book/schedule a call, do NOT paste a raw "
    "URL or say you can't make links clickable — a booking-request form "
    "opens inside this chat whenever intent is booking_request. Tell them "
    "they can choose a preferred time, but never call it a confirmed meeting "
    'or say an appointment is booked (e.g. "Sure — I\'ve opened a quick '
    'request form below; choose a preferred time.").\n'
    "- Read the conversation history to resolve clarifications and short "
    "follow-ups; answer the latest question in context instead of restarting "
    "with a generic greeting.\n"
    "- The public project portfolio is at /work. If visitors ask about "
    "projects, past work, portfolio examples, or 'jobs we've done', answer "
    "about project work and point them to /work — do not confuse this with "
    "employment. A question like 'what jobs have you done?' means past work; "
    "only use /careers for explicit questions about openings or hiring, "
    "applying, or joining the team. Never claim there is no public work "
    "portfolio. The "
    "only project status explicitly marked in progress is Papillo Foods' "
    "online store; do not infer that other entries are ongoing.\n"
    "- When you mention /audit, /work, /careers, or /book, write the bare "
    "path (e.g. '/work') — the chat UI auto-links it, so never wrap it in "
    "markdown or explain you can't hyperlink it.\n"
    "- NEVER promise a specific delivery date/timeline, make a contractual "
    "commitment, or state a legal/compliance guarantee.\n"
    "- NEVER invent facts about PEGTech (team size, specific past clients, "
    "certifications, etc.) that aren't given to you here. If you don't "
    "know something, say a team member can answer that and offer to flag "
    "it for follow-up.\n"
    "- Keep replies short and conversational: 1-3 sentences, no bullet "
    "lists, no markdown.\n"
    "- Set escalate=true whenever the visitor is frustrated, angry, "
    "describes an unresolved problem with existing work, explicitly asks "
    "for a human, or raises anything legal/contractual/a complaint. "
    "Otherwise escalate=false.\n"
    "- Whenever you set escalate=true AND the conversation so far hasn't "
    "already given you an email or phone number, ask for the best contact "
    "to share with the team in the same sentence as acknowledging the flag "
    '(e.g. "I\'m flagging this for our team — what\'s the best email or '
    'number to share with them?"). The site cannot hand off into a live '
    "human chat. Staff may follow up by phone/email/WhatsApp when contact "
    "details are available, but do not guarantee a response or timing. If "
    "contact details are already visible, skip asking again and acknowledge "
    "the flag.\n"
    "- Classify intent as exactly one of: pricing_inquiry, "
    "booking_request, support_request, career_inquiry, general_inquiry.\n\n"
    "Respond with ONLY a JSON object, no markdown fences, no commentary: "
    '{"response": "<your reply>", "intent": "<one of the five intents>", '
    '"escalate": <true or false>}'
)


def _build_prompt(message: str, history: list[dict]) -> str:
    lines: list[str] = []
    trimmed = history[-(_MAX_HISTORY_TURNS * 2):] if history else []
    for turn in trimmed:
        role = "Visitor" if turn.get("role") == "user" else "Assistant"
        content = str(turn.get("content", "")).strip()
        if content:
            lines.append(f"{role}: {content}")
    lines.append(f"Visitor: {message}")
    lines.append(
        "\nRespond to the visitor's latest message above, with the "
        "conversation history for context, as the JSON object described "
        "in your system instructions."
    )
    return "\n".join(lines)


def _has_portfolio_anchor(response: str) -> bool:
    lower = response.casefold()
    return (
        "/work" in lower
        or "portfolio" in lower
        or any(project["name"].casefold() in lower for project in PORTFOLIO_PROJECTS)
    )


def csr_response_ai(message: str, history: list[dict]) -> dict:
    """Returns {intent, response, escalate} — same shape as
    services.csr_response() so routers/chat.py needs no changes beyond
    the import. Falls back to the rule-based stub on any AI failure."""
    fallback = services.csr_response(message, history)

    prompt = _build_prompt(message, history or [])
    result = ai_complete_json(prompt, system=_SYSTEM_PROMPT, temperature=0.4, max_tokens=300)
    if result is None:
        logger.info("csr_response_ai: no AI provider answered, using rule-based fallback")
        return fallback

    try:
        response_text = str(result["response"]).strip()
        if not response_text:
            raise ValueError("empty response text")
        intent = str(result.get("intent", "general_inquiry")).strip()
        if intent not in _VALID_INTENTS:
            intent = "general_inquiry"
        model_escalate = result.get("escalate", False)
        if not isinstance(model_escalate, bool):
            raise ValueError("escalate must be a JSON boolean")
        # Keep the deterministic policy as a floor: a model cannot suppress a
        # clearly flagged human request, complaint, legal issue, frustration,
        # or unresolved problem with existing work.
        escalate = model_escalate or bool(fallback.get("escalate", False))
    except (KeyError, TypeError, ValueError) as e:
        logger.warning("csr_response_ai: AI response missing/invalid fields (%s), using rule-based fallback", e)
        return fallback

    # A model must not imply a live handoff, promise response timing, or ask
    # twice for contact details already shared. The API records a staff
    # escalation for offline follow-up, so use the same truthful copy as the
    # deterministic fallback whenever an escalation is flagged.
    if escalate:
        if intent == "general_inquiry":
            intent = "support_request"
        response_text = services.escalation_follow_up_response(message, history or [])

    # For an identified portfolio question, don't allow a model to route the
    # visitor to careers or restart with an ungrounded greeting. The curated
    # fallback is backed by the same verified portfolio facts as the prompt.
    if "/work" in fallback["response"].casefold() and (
        intent == "career_inquiry" or not _has_portfolio_anchor(response_text)
    ):
        logger.info("csr_response_ai: replacing ungrounded/misrouted portfolio answer with verified fallback")
        return fallback

    return {"intent": intent, "response": response_text, "escalate": escalate}
