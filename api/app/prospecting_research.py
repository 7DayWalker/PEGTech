"""Evidence-first offer-fit heuristics for PEGTech's staff prospecting workflow.

The researcher only uses text extracted from the exact public page already
approved for bounded inspection. It stores short quoted evidence and a
citation, not a page dump. A missing website link is recorded only as a gap in
a directory listing, never as proof that the business has no website.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Optional


OFFER_LABELS = {
    "web_development": "Web Development",
    "mobile_apps": "Mobile Apps",
    "digital_marketing": "Digital Marketing",
    "ai_solutions": "AI Solutions",
    "ai_video_production": "AI Video Production",
}

# Higher scores are reserved for explicit requests or an evident service gap.
# Operational signals are only hypotheses and receive lower confidence.
_SIGNAL_RULES: dict[str, list[tuple[re.Pattern[str], int, str]]] = {
    "web_development": [
        (re.compile(r"\b(?:need|needs|seeking|looking for|want|wants|requesting)\b.{0,90}\b(?:a )?(?:new )?(?:website|web site|web app|online store|booking portal|customer portal)\b", re.I), 95, "The public page appears to state a direct web-project need."),
        (re.compile(r"\b(?:website|web site)\b.{0,45}\b(?:under construction|coming soon|being redesigned|being rebuilt|outdated|needs? (?:an? )?(?:update|redesign|rebuild))\b", re.I), 85, "The public page describes a website availability or refresh signal."),
        (re.compile(r"\b(?:online booking|online ordering|e[ -]?commerce|online store|customer portal|digital platform)\b", re.I), 58, "The public page describes an online transaction or customer workflow that could be relevant to web development."),
    ],
    "mobile_apps": [
        (re.compile(r"\b(?:need|needs|seeking|looking for|want|wants|requesting)\b.{0,90}\b(?:a )?(?:mobile|customer|delivery|booking) app(?:lication)?\b", re.I), 95, "The public page appears to state a direct mobile-app need."),
        (re.compile(r"\b(?:mobile app|mobile application|iOS app|Android app|customer app|delivery app)\b", re.I), 55, "The public page mentions a mobile application or app-based customer workflow; this is not proof of buying intent."),
    ],
    "digital_marketing": [
        (re.compile(r"\b(?:need|needs|seeking|looking for|want|wants|requesting)\b.{0,90}\b(?:marketing|SEO|advertising|more customers|lead generation|online visibility)\b", re.I), 95, "The public page appears to state a direct marketing or growth need."),
        (re.compile(r"\b(?:SEO|search engine optimization|social media campaign|marketing campaign|paid advertising|online visibility|lead generation|promotions?)\b", re.I), 57, "The public page mentions a marketing or customer-acquisition activity; this is a possible fit, not confirmed demand."),
    ],
    "ai_solutions": [
        (re.compile(r"\b(?:need|needs|seeking|looking for|want|wants|requesting)\b.{0,90}\b(?:AI|artificial intelligence|automation|automate|chatbot|workflow automation)\b", re.I), 95, "The public page appears to state a direct AI or automation need."),
        (re.compile(r"\b(?:manual|repetitive|high[- ]volume)\b.{0,70}\b(?:process|workflow|enquir(?:y|ies)|booking|customer support|data entry|calls?)\b", re.I), 72, "The public page describes a potentially repetitive business workflow that could merit an automation discussion."),
        (re.compile(r"\b(?:AI assistant|AI agent|artificial intelligence|chatbot|workflow automation|automate customer|automated customer service)\b", re.I), 55, "The public page mentions AI or automation; this is not proof of buying intent."),
    ],
    "ai_video_production": [
        (re.compile(r"\b(?:need|needs|seeking|looking for|want|wants|requesting|commissioning|planning)\b.{0,100}\b(?:videos?|films?|reels?|commercials?|adverts?|advertisements?)\b", re.I), 95, "The public page appears to state a direct video-production need."),
        (re.compile(r"\b(?:video production|promotional video|promo video|product video|brand film|commercial video|video ad(?:s)?|video advert(?:s)?|short[- ]form video|social(?: media)? video|reels?)\b", re.I), 58, "The public page mentions promotional or branded video content; this is a possible fit, not confirmed demand."),
    ],
}

_EMAIL_RE = re.compile(r"(?i)\b[A-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\w)\+?\d[\d\s()./-]{6,}\d(?!\w)")


@dataclass(frozen=True)
class OfferFit:
    recommended_offer: Optional[str]
    confidence: str
    fit_score: Optional[int]
    fit_notes: str
    evidence: list[dict[str, str]]


def _clean_public_text(value: Optional[str], limit: int = 6000) -> str:
    if not isinstance(value, str):
        return ""
    value = _EMAIL_RE.sub("[email redacted]", value)
    value = _PHONE_RE.sub("[phone redacted]", value)
    value = " ".join(value.split())
    return value[:limit].strip()


def _sentences(value: str) -> list[str]:
    # Keep the original words/case for citations while avoiding whole-page
    # quotations. Visible text is transient and capped in the crawler.
    chunks = re.split(r"(?<=[.!?])\s+|\s+[|•·]\s+", value)
    return [" ".join(chunk.split()).strip(" \t\r\n-–—") for chunk in chunks if len(chunk.strip()) >= 18]


def _choose_signal(texts: list[str], offer: str) -> tuple[Optional[str], Optional[int], Optional[str]]:
    best: tuple[Optional[str], Optional[int], Optional[str]] = (None, None, None)
    seen: set[str] = set()
    for text in texts:
        for sentence in _sentences(text):
            normalized = sentence.casefold()
            if normalized in seen:
                continue
            seen.add(normalized)
            for pattern, score, rationale in _SIGNAL_RULES[offer]:
                if pattern.search(sentence) and (best[1] is None or score > best[1]):
                    best = (sentence[:320], score, rationale)
    return best


def research_business_offer_fit(
    *,
    page_url: str,
    source_type: str,
    company_description: Optional[str] = None,
    company_industry: Optional[str] = None,
    page_title: Optional[str] = None,
    page_description: Optional[str] = None,
    page_evidence_text: Optional[str] = None,
    company_website_url: Optional[str] = None,
) -> OfferFit:
    """Rank one service only when a short, citable public signal supports it."""
    texts = [
        _clean_public_text(company_description, 1200),
        _clean_public_text(company_industry, 300),
    ]
    if source_type == "official_business_website":
        texts.extend([
            _clean_public_text(page_title, 500),
            _clean_public_text(page_description, 1200),
            _clean_public_text(page_evidence_text, 6000),
        ])
    texts = [text for text in texts if text]

    candidates: list[tuple[str, str, int, str]] = []
    for offer in OFFER_LABELS:
        quote, score, rationale = _choose_signal(texts, offer)
        if quote and score is not None and rationale:
            candidates.append((offer, quote, score, rationale))

    # A directory's lack of a company-owned URL is useful to review, but it is
    # deliberately weak evidence and is never phrased as "no website".
    if (
        not candidates
        and source_type == "public_business_directory"
        and not company_website_url
    ):
        return OfferFit(
            recommended_offer="web_development",
            confidence="low",
            fit_score=35,
            fit_notes=(
                "Unverified hypothesis: this directory entry did not provide a company-owned website link. "
                "That is a gap in this listing only, not proof the business lacks a website or wants a rebuild; verify before outreach."
            ),
            evidence=[{
                "offer": "web_development",
                "signal": "No company-owned website URL was present in the inspected directory entry; this is not proof that the business lacks a website.",
                "quote": "",
                "source_url": page_url,
                "evidence_type": "directory_listing_gap",
            }],
        )

    if not candidates:
        return OfferFit(
            recommended_offer=None,
            confidence="low",
            fit_score=None,
            fit_notes=(
                "No specific website, mobile-app, marketing, AI-video, or automation signal was found in the inspected business text. "
                "Treat service fit as unknown and gather stronger public evidence before qualifying or drafting."
            ),
            evidence=[],
        )

    # Prefer explicit stated needs, then the strongest workflow/service signal.
    candidates.sort(key=lambda item: (item[2], -list(OFFER_LABELS).index(item[0])), reverse=True)
    offer, quote, score, rationale = candidates[0]
    confidence = "high" if score >= 85 else "medium" if score >= 65 else "low"
    evidence = [{
        "offer": offer,
        "signal": rationale,
        "quote": quote,
        "source_url": page_url,
        "evidence_type": "public_page_quote",
    }]
    fit_notes = (
        f"Unverified {confidence}-confidence {OFFER_LABELS[offer]} hypothesis: {rationale} "
        "The cited statement is a research signal, not confirmation that the business is buying."
    )
    return OfferFit(
        recommended_offer=offer,
        confidence=confidence,
        fit_score=score,
        fit_notes=fit_notes[:2000],
        evidence=evidence,
    )
