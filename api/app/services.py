"""
Domain logic — pure and unit-testable, including AI service helpers.
"""
import re
from datetime import date, timedelta, timezone
from typing import List, Tuple, Optional
from app.config import BUSINESS_DAYS, SLOTS
from app.portfolio import (
    PORTFOLIO_PROJECTS,
    ongoing_project_response,
    portfolio_examples_response,
)


# ── Revenue-Leak Estimate model (estimate-v1) ──
LEAD_MID = {"Under 50": 30, "50 – 150": 100, "150 – 400": 265, "400+": 520}
RESPONSE_MULT = {"Under 5 mins": 0.35, "Under 1 hour": 0.6, "Same day": 1.0, "Next day +": 1.6}
PIPE_MULT = {"CRM / system": 0.7, "Spreadsheet": 0.9, "Inbox / DMs only": 1.15, "Nothing structured": 1.4}
DEAL_MID = {"Under $250": 150, "$250 – $1,500": 850, "$1,500 – $6,000": 3600, "$6,000+": 11000}
BASE_LEAK_FRACTION = 0.12


def compute_audit(industry: str, leads: str, response: str, pipeline: str, deal: str) -> dict:
    leads_mid = LEAD_MID[leads]
    resp = RESPONSE_MULT[response]
    pipe = PIPE_MULT[pipeline]
    deal_mid = DEAL_MID[deal]
    leak_fraction = min(0.85, BASE_LEAK_FRACTION * resp * pipe)
    annual = leads_mid * 12 * deal_mid * leak_fraction
    monthly = annual / 12
    ad_waste = annual * 0.18
    risk_pct = min(95, round(leak_fraction / 0.85 * 100))
    return {
        "annual_leak_usd": round(annual, 2),
        "monthly_leak_usd": round(monthly, 2),
        "ad_waste_usd": round(ad_waste, 2),
        "risk_pct": int(risk_pct),
    }


# ── Booking availability engine ──
def availability(today: date, days: int = 21) -> dict[str, list[str]]:
    return {d.isoformat(): list(SLOTS) for d in iter_slot_days(today, days)}


def iter_slot_days(today: date, days: int):
    d = today
    seen = 0
    while seen < days:
        if d.weekday() in BUSINESS_DAYS and d >= today:
            yield d
            seen += 1
        d += timedelta(days=1)


def slot_is_supported(day: date, slot: str) -> bool:
    return day.weekday() in BUSINESS_DAYS and slot in SLOTS


# ── AI: lead scoring (rule-based + LLM-ready) ──
INTERVIEW_QUESTIONS = [
    "Tell us who you are and what customer-facing experience you bring.",
    "Scenario: a customer says they will pay “tomorrow” for the third time. What do you do?",
    "It is 4pm and you are 40 messages behind. How do you triage — and what never waits until tomorrow?",
    "What does “managed” mean to you when a client’s revenue depends on your follow-through?",
    "When can you start, and which hours do you do your best work in?",
]

RELIABILITY_WORDS = ("call", "confirm", "escalat", "log", "record", "deadline", "sla", "promise")


def flag_answer(text: str) -> List[str]:
    flags = []
    words = text.split()
    if len(words) < 8:
        flags.append("thin-answer")
    if not any(w in text.lower() for w in RELIABILITY_WORDS):
        flags.append("no-ownership-language")
    return flags


def score_lead(lead_name: str, business_name: Optional[str] = None,
               industry: Optional[str] = None, website: Optional[str] = None,
               notes: Optional[str] = None) -> dict:
    """Score a lead 0-100 using rule-based signals. LLM can enhance this."""
    score = 50
    reasoning = []

    if business_name:
        score += 10
        reasoning.append("Has a registered business name")
    if industry:
        score += 10
        reasoning.append(f"Industry identified: {industry}")
    if website:
        score += 10
        reasoning.append("Has a website — digital presence established")
    if notes and len(notes) > 50:
        score += 10
        reasoning.append("Detailed notes provided — engaged prospect")
    if phone_has_value := False:
        pass

    # Cap at 100
    score = min(100, max(0, score))

    if score >= 75:
        tier = "HOT"
    elif score >= 45:
        tier = "WARM"
    else:
        tier = "COLD"

    channel_map = {"HOT": "phone", "WARM": "email", "COLD": "email"}
    recommended_channel = channel_map[tier]

    return {
        "score": score,
        "tier": tier,
        "reasoning": "; ".join(reasoning) or "Limited data — recommend initial discovery call",
        "recommended_channel": recommended_channel,
    }


# ── AI: email drafting (template-based, LLM-enhanceable) ──
def draft_email(lead_name: str, business_name: Optional[str] = None,
                service: Optional[str] = None, tone: str = "professional",
                key_points: Optional[str] = None) -> dict:
    """Draft an outreach email. LLM can enhance this."""
    tone_openings = {
        "professional": f"Dear {lead_name},",
        "friendly": f"Hi {lead_name},",
        "casual": f"Hey {lead_name},",
    }
    opening = tone_openings.get(tone, tone_openings["professional"])

    service_line = f" our {service} services" if service else " our services"
    # "like at Foo" / "like grow" (when business_name is None, the
    # preceding version left this empty and dropped the object of "like"
    # entirely) were both broken sentences — "like X" needs an object with
    # no preposition, and always needs *some* object.
    business_line = f" {business_name}" if business_name else " yours"

    body = f"""{opening}

I hope you're doing well. I'm reaching out from PEGTech because we specialize in{service_line} that help businesses like{business_line} grow more efficiently.

{f"Key points: {key_points}" if key_points else ""}

Would you be open to a brief 15-minute call next week to explore how we can help?

Best regards,
The PEGTech Team"""

    return {
        "subject": f"Helping {business_name or lead_name} with {service or 'digital services'}",
        "body_text": body,
        "body_html": body.replace("\n", "<br>"),
    }


# ── AI: call summarization (rule-based, LLM-enhanceable) ──
def summarize_call(transcript: str, speaker_names: Optional[str] = None) -> dict:
    """Summarize a call transcript. LLM can enhance this."""
    lines = transcript.split("\n")
    word_count = len(transcript.split())

    # Simple heuristics
    action_keywords = ("will", "going to", "plan to", "need to", "should", "must", "follow up", "send", "call back")
    action_items = []
    for line in lines:
        if any(k in line.lower() for k in action_keywords):
            action_items.append(line.strip()[:200])

    sentiment = "neutral"
    positive_words = ("great", "excited", "happy", "satisfied", "pleased", "thank")
    negative_words = ("angry", "frustrated", "upset", "disappointed", "terrible", "worst")
    pos_count = sum(1 for w in positive_words if w in transcript.lower())
    neg_count = sum(1 for w in negative_words if w in transcript.lower())
    if pos_count > neg_count:
        sentiment = "positive"
    elif neg_count > pos_count:
        sentiment = "negative"

    key_topics = []
    topic_keywords = {
        "pricing": ("price", "cost", "budget", "quote", "fee"),
        "timeline": ("deadline", "schedule", "timeline", "when", "date"),
        "scope": ("scope", "include", "deliverable", "feature", "requirement"),
    }
    for topic, keywords in topic_keywords.items():
        if any(k in transcript.lower() for k in keywords):
            key_topics.append(topic)

    summary = f"Call transcript ({word_count} words) discussed project requirements."
    if speaker_names:
        summary += f" Participants: {speaker_names}."

    return {
        "summary": summary,
        "action_items": action_items[:5],
        "sentiment": sentiment,
        "key_topics": key_topics,
    }


# ── AI: meeting assistant ──
def meeting_assistant(transcript: str, meeting_type: str = "general") -> dict:
    """Extract action items, decisions, and follow-ups from a meeting transcript."""
    result = summarize_call(transcript)
    return {
        "summary": result["summary"],
        "action_items": result["action_items"],
        "decisions": [line for line in transcript.split("\n") if "decided" in line.lower() or "agreed" in line.lower()][:5],
        "follow_ups": [line for line in transcript.split("\n") if "follow up" in line.lower() or "next steps" in line.lower()][:5],
    }


# ── AI: proposal generator (template-based) ──
def generate_proposal(client_name: str, project_name: str, services: str,
                      timeline_weeks: Optional[int] = None,
                      budget_usd: Optional[float] = None) -> dict:
    """Generate a project proposal."""
    timeline = f"{timeline_weeks} weeks" if timeline_weeks else "To be determined"
    budget = f"${budget_usd:,.0f}" if budget_usd else "To be quoted"

    proposal = f"""# Project Proposal: {project_name}

## Prepared for: {client_name}

### Overview
This proposal outlines the {services} project for {client_name}.

### Scope of Work
{services}

### Timeline
Estimated duration: {timeline}

### Investment
Estimated budget: {budget}

### Next Steps
1. Review and approve this proposal
2. Schedule a kickoff call
3. Begin project execution

Prepared by PEGTech — Your partner in digital growth."""

    return {
        "proposal_text": proposal,
        "estimated_timeline": timeline,
        "estimated_budget": budget,
        "key_deliverables": [s.strip() for s in services.split(",") if s.strip()],
    }


# ── AI: content generator (template-based) ──
def generate_content(topic: str, content_type: str, tone: str = "professional",
                     target_audience: Optional[str] = None,
                     key_points: Optional[str] = None) -> dict:
    """Generate marketing content."""
    audience = f" for {target_audience}" if target_audience else ""
    points = f"\n\nKey points to cover:\n{key_points}" if key_points else ""

    content = f"""# {topic}

## {tone.title()} {content_type.title()}{audience}

{points}

---

This content was generated by PEGTech AI. Review and customize before publishing."""

    seo_keywords = [topic.lower(), content_type, "pegtech", "digital services"]
    meta_desc = f"Professional {content_type} about {topic} by PEGTech."

    return {
        "title": topic,
        "content": content,
        "seo_keywords": seo_keywords,
        "meta_description": meta_desc,
    }


# ── AI: CSR response ──
def conversation_has_contact_info(message: str, history: List[dict]) -> bool:
    """Check visitor turns for contact details already shared in this chat."""
    from app.escalation_notify import extract_contact_info

    visitor_messages = [
        str(turn.get("content", ""))
        for turn in (history or [])
        if isinstance(turn, dict) and turn.get("role") == "user" and turn.get("content")
    ]
    visitor_messages.append(str(message or ""))
    email, phone = extract_contact_info("\n".join(visitor_messages))
    return bool(email or phone)


def escalation_follow_up_response(message: str, history: List[dict]) -> str:
    """Use accurate offline-follow-up copy and don't ask for shared details twice."""
    if conversation_has_contact_info(message, history):
        return (
            "I've flagged this for our team to review. This chat can't connect you to a live person, "
            "but staff may follow up using the contact details you've shared."
        )
    return (
        "I've flagged this for our team to review. This chat can't connect you to a live person; "
        "what's the best email or phone number to share with them?"
    )


_PROJECT_PATTERNS = (
    r"\bprojects?\b",
    r"\bportfolios?\b",
    r"\bcase stud(?:y|ies)\b",
    r"\b(?:past|previous|recent|ongoing|current)\s+work\b",
    r"\bwhat\s+(?:are|is)\s+(?:you|pegtech)\s+(?:currently\s+)?working\s+on\b",
    r"\bwork\s+(?:that\s+)?(?:you|we|pegtech|your team)\s+(?:(?:have|has)\s+|(?:['’]ve)\s+)(?:done|built|created|developed|delivered|completed|worked on)\b",
    r"\bjobs?\s+(?:you\s+)?(?:(?:have|['’]ve)\s+)?(?:done|built|created|developed|delivered|completed)\b",
    r"\bjobs?\s+(?:you|we|pegtech|your team)\s+(?:did|completed|delivered|built|created)\b",
    r"\bwhat\s+have\s+you\s+(?:built|created|made|developed|delivered|worked on)\b",
    r"\bshow\s+(?:me\s+)?(?:your|some|past|recent)\s+(?:work|projects?)\b",
)

_CAREER_PATTERNS = (
    r"\bcareers?\b",
    r"\bhiring\b",
    r"\brecruit(?:ing|ment)\b",
    r"\b(?:apply|applying|applied|application|applications)\b",
    r"\b(?:open|current)\s+(?:job|jobs|role|roles|position|positions|opening|openings)\b",
    r"\b(?:job|jobs|role|roles|position|positions|opening|openings|vacancy|vacancies)\s+(?:available|open)\b",
    r"\b(?:what|which)\s+(?:job|jobs|role|roles|position|positions)\s+(?:do you have|are available|are open)\b",
    r"\b(?:do you|does pegtech)\s+have\s+(?:any\s+)?(?:job|jobs|role|roles|position|positions)\b",
    r"\bare there\s+(?:any\s+)?(?:job|jobs|role|roles|position|positions)\b",
    r"\b(?:job|jobs|role|roles|position|positions)\s+opportunit(?:y|ies)\b",
    r"\b(?:opening|openings|vacancy|vacancies)\b",
    r"\b(?:looking|searching|seeking)\b.{0,40}\b(?:job|jobs|role|roles|position|positions)\b",
    r"\b(?:need|want)\s+(?:a\s+)?(?:job|role|position)\b",
    r"\bjoin(?:ing)?\s+(?:(?:the|your|pegtech(?:'s)?)\s+)?team\b",
    r"\bjoin(?:ing)?\s+pegtech\b",
    r"\bwork(?:ing)?\s+(?:for|at)\s+(?:you|pegtech)\b",
    r"\bemployment\b",
)

_CAREER_ACTION_PATTERNS = (
    r"\bhiring\b",
    r"\brecruit(?:ing|ment)\b",
    r"\b(?:apply|applying|applied|application|applications)\b",
    r"\b(?:open|current)\s+(?:job|jobs|role|roles|position|positions|opening|openings)\b",
    r"\b(?:job|jobs|role|roles|position|positions|opening|openings|vacancy|vacancies)\s+(?:available|open)\b",
    r"\b(?:what|which)\s+(?:job|jobs|role|roles|position|positions)\s+(?:do you have|are available|are open)\b",
    r"\b(?:do you|does pegtech)\s+have\s+(?:any\s+)?(?:job|jobs|role|roles|position|positions)\b",
    r"\bare there\s+(?:any\s+)?(?:job|jobs|role|roles|position|positions)\b",
    r"\b(?:job|jobs|role|roles|position|positions)\s+opportunit(?:y|ies)\b",
    r"\b(?:opening|openings|vacancy|vacancies)\b",
    r"\b(?:looking|searching|seeking)\b.{0,40}\b(?:job|jobs|role|roles|position|positions)\b",
    r"\b(?:need|want)\s+(?:a\s+)?(?:job|role|position)\b",
    r"\bjoin(?:ing)?\s+(?:(?:the|your|pegtech(?:'s)?)\s+)?team\b",
    r"\bjoin(?:ing)?\s+pegtech\b",
    r"\bwork(?:ing)?\s+(?:for|at)\s+(?:you|pegtech)\b",
    r"\bemployment\b",
)

_FOLLOW_UP_PATTERNS = (
    r"^(?:tell me\s+)?more\b",
    r"^(?:can|could|would)\s+you\s+(?:tell me\s+)?more\b",
    r"^(?:can|could|would)\s+you\s+(?:explain|elaborate|expand)\b",
    r"^(?:what|how)\s+about\b",
    r"^(?:which|what)\s+(?:one|ones|else|other)\b",
    r"^(?:and\s+)?(?:the\s+)?(?:other|another|rest)\b",
    r"^(?:is|are|was|were|does|do|did|can|could|would)\b.*\b(?:it|that|those|them|one|ones)\b",
    r"^(?:go on|elaborate)\b",
)


def _matches_any(text: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(pattern, text) for pattern in patterns)


def _possessive_name(name: str) -> str:
    return name + ("'" if name.endswith("s") else "'s")


def _is_project_inquiry(text: str) -> bool:
    if _matches_any(text, _PROJECT_PATTERNS) or "/work" in text:
        return True
    return any(project["name"].casefold() in text for project in PORTFOLIO_PROJECTS)


def _is_career_inquiry(text: str) -> bool:
    return _matches_any(text, _CAREER_PATTERNS)


def _recent_conversation_topic(history: List[dict]) -> Optional[str]:
    """Recover the latest clear portfolio/career topic from recent turns."""
    for turn in reversed(list(history or [])[-12:]):
        if not isinstance(turn, dict):
            continue
        content = " ".join(str(turn.get("content", "")).lower().split())
        if not content:
            continue
        if _is_project_inquiry(content):
            return "project"
        if _is_career_inquiry(content):
            return "career"
    return None


def _is_contextual_follow_up(text: str) -> bool:
    if _matches_any(text, _FOLLOW_UP_PATTERNS):
        return True
    tokens = set(re.findall(r"[a-z']+", text))
    return len(tokens) <= 5 and bool(tokens.intersection({"it", "that", "those", "them", "one", "ones", "another", "others"}))


def _is_ongoing_project_question(text: str) -> bool:
    return _matches_any(
        text,
        (
            r"\b(?:ongoing|current|active|in progress)\b",
            r"\bwhat\s+are\s+you\s+(?:currently\s+)?working\s+on\b",
            r"\bwhat(?:'s| is)\s+the\s+(?:current|ongoing|active)\s+project\b",
            r"\bworking\s+on\s+now\b",
        ),
    )


def _portfolio_reply(text: str) -> str:
    ongoing = _is_ongoing_project_question(text)
    project = next(
        (item for item in PORTFOLIO_PROJECTS if item["name"].casefold() in text),
        None,
    )
    if ongoing:
        if project and not project["status"]:
            papillo = next(item for item in PORTFOLIO_PROJECTS if item["status"])
            return (
                f"The portfolio describes {project['name']} as {project['summary']}, "
                f"but doesn't state that it's ongoing. The entry explicitly marked "
                f"in progress is {_possessive_name(papillo['name'])} online store. See /work."
            )
        return ongoing_project_response()
    if project:
        response = f"{project['name']}: {project['summary']}."
        if project["status"]:
            response += f" The portfolio shows that {_possessive_name(project['name'])} {project['status']}."
        return f"{response} See /work."
    return portfolio_examples_response()


def csr_response(message: str, history: List[dict]) -> dict:
    """Rule-based CSR fallback with intent and recent conversation context."""
    greeting = "Hello! I'm PEGTech's AI assistant. How can I help you today?"
    lower = " ".join(str(message or "").lower().split())
    topic = _recent_conversation_topic(history)
    project_inquiry = _is_project_inquiry(lower)
    career_inquiry = _is_career_inquiry(lower)
    career_action = _matches_any(lower, _CAREER_ACTION_PATTERNS)
    visitor_turns = [
        str(turn.get("content", ""))
        for turn in (history or [])
        if isinstance(turn, dict) and turn.get("role") == "user" and turn.get("content")
    ]
    conversation_lower = " ".join(" ".join([*visitor_turns, str(message or "")]).lower().split())
    strong_support = any(
        re.search(rf"\b{word}\b", conversation_lower)
        for word in ("support", "issue", "problem", "bug", "error", "complaint", "broken", "crashing")
    ) or any(phrase in conversation_lower for phrase in ("not working", "doesn't work", "does not work"))

    human_request = any(phrase in conversation_lower for phrase in (
        "talk to a human", "speak to a human", "talk with a human", "speak with a human",
        "talk to a person", "speak to a person", "talk with a person", "speak with a person",
        "talk to someone", "speak to someone", "talk to an agent", "speak to an agent",
        "connect me to a human", "connect me with a human", "connect me to a person",
        "connect me with a person", "need a human", "need an agent", "want a human",
        "chat with a person", "human support", "human agent", "real human", "real person",
        "live agent", "representative", "put me through", "transfer me",
    ))
    legal_or_complaint = any(
        re.search(rf"\b{word}\b", conversation_lower)
        for word in ("legal", "lawyer", "attorney", "court", "contract", "breach", "liability", "lawsuit", "complaint", "complain")
    )
    frustrated = any(
        re.search(rf"\b{word}\b", conversation_lower)
        for word in ("angry", "frustrated", "upset", "furious", "disappointed", "unacceptable")
    )
    existing_work = bool(re.search(
        r"\b(?:our|your|the)\s+(?:(?:current|existing|ongoing)\s+)?"
        r"(?:project|website|site|app|application|software|platform|deliverable|implementation|work)\b"
        r"|\b(?:you|your team)\s+(?:built|delivered|implemented|launched)\b",
        conversation_lower,
    ))
    escalate = human_request or legal_or_complaint or frustrated or (strong_support and existing_work)

    if any(w in lower for w in ("price", "cost", "quote", "pricing")):
        intent = "pricing_inquiry"
        response = "Pricing depends on the agreed scope. Tell me which service you're considering, or use /contact to discuss it with the team."
    elif any(w in lower for w in ("book", "schedule", "appointment", "call")):
        intent = "booking_request"
        response = "I can open a request form so you can choose a preferred time. PEGTech will need to confirm the appointment."
    elif career_action:
        intent = "career_inquiry"
        response = "For employment information, openings and application details are listed at /careers."
    elif strong_support:
        intent = "support_request"
        response = "I'm sorry to hear you're having an issue. For a team member to review it, please use /contact."
    elif project_inquiry or (topic == "project" and (_is_contextual_follow_up(lower) or _is_ongoing_project_question(lower))):
        intent = "general_inquiry"
        response = _portfolio_reply(lower)
    elif career_inquiry or (topic == "career" and _is_contextual_follow_up(lower)):
        intent = "career_inquiry"
        response = "For employment information, openings and application details are listed at /careers."
    elif "help" in lower:
        intent = "support_request"
        response = "I can help with common questions. For a person to review a specific issue, please use /contact."
    else:
        intent = "general_inquiry"
        response = greeting

    if escalate:
        if intent == "general_inquiry":
            intent = "support_request"
        response = escalation_follow_up_response(message, history)

    return {
        "intent": intent,
        "response": response,
        "escalate": escalate,
    }
