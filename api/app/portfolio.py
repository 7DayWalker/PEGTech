"""Verified project facts shared by the public chat assistant."""
from __future__ import annotations

from typing import TypedDict


class PortfolioProject(TypedDict):
    name: str
    summary: str
    status: str


# Keep these descriptions aligned with site/src/lib/projects.ts. Empty status
# means the public portfolio does not state whether that project is ongoing.
PORTFOLIO_PROJECTS: tuple[PortfolioProject, ...] = (
    {
        "name": "Swift FX",
        "summary": "a forex website and mobile app featuring signals, AI market analysis, and trading education",
        "status": "",
    },
    {
        "name": "The CX Pros",
        "summary": "a website for managed customer and revenue operations, campaigns, revenue audits, and AI-supported workflows",
        "status": "",
    },
    {
        "name": "Kingstarworld",
        "summary": "a website for a music organization and studio, featuring production, promotion, live programming, and training",
        "status": "",
    },
    {
        "name": "Papillo Foods",
        "summary": "brand identity, packaging, and web design for PAPILLŌ Fortified Pap, with packaging shown in 1 kg, 3 kg, and 5 kg formats",
        "status": "online store is in progress",
    },
    {
        "name": "Agro Developers",
        "summary": "a website for an agricultural development company focused on structured farming projects, land development, and investment opportunities",
        "status": "",
    },
    {
        "name": "Royalview Global",
        "summary": "a visual portfolio for residential and commercial interiors, centered on architecture, light, materials, and featured spaces",
        "status": "",
    },
    {
        "name": "AVM Studio",
        "summary": "an AI agent for video, audio, and other media tasks, presented through an interface for creative workflows",
        "status": "",
    },
    {
        "name": "Gold Killer Project",
        "summary": "an agentic AI trading bot project",
        "status": "",
    },
)

PORTFOLIO_CONTEXT = "\n".join(
    f"- {project['name']}: {project['summary']}"
    + (f"; status: {project['status']}" if project["status"] else "")
    + "."
    for project in PORTFOLIO_PROJECTS
)


def portfolio_examples_response() -> str:
    """A concise, factual answer to a general past-work/portfolio question."""
    examples = PORTFOLIO_PROJECTS[:3]
    descriptions = "; ".join(
        f"{project['name']} — {project['summary']}" for project in examples
    )
    return f"Some examples are {descriptions}. Explore the full portfolio at /work."


def ongoing_project_response() -> str:
    """Only report a current status explicitly shown on the public portfolio."""
    project = next(p for p in PORTFOLIO_PROJECTS if p["status"])
    possessive = project["name"] + ("'" if project["name"].endswith("s") else "'s")
    return (
        f"The portfolio shows that {possessive} {project['status']}. "
        f"The project includes {project['summary']}. "
        "See the full portfolio at /work."
    )
