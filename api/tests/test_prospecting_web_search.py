import pytest
from pydantic import ValidationError

from app import prospecting_web_search as search
from app.schemas import ProspectCompanyCreate


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self.is_success = 200 <= status_code < 300
        self._payload = payload or {"results": []}

    def json(self):
        return self._payload


def test_normalize_results_filters_social_unsafe_and_duplicate_urls_and_redacts_contacts():
    rows = [
        {
            "title": "Acme Services — hello@acme.example",
            "url": "https://www.acme.example/about?ref=directory#team",
            "snippet": "Contact jane@acme.example or call +1 212 555 0199. We serve Lagos businesses.",
            "date": "2026-10-01",
        },
        {"title": "A profile", "url": "https://www.linkedin.com/in/example", "snippet": "profile"},
        {"title": "Plain HTTP", "url": "http://acme.example/about", "snippet": "not secure"},
        {"title": "Token URL", "url": "https://acme.example/about?api_key=secret", "snippet": "sensitive query"},
        {"title": "Personal URL", "url": "https://acme.example/about?ref=jane%40acme.example", "snippet": "personal data in URL"},
        {"title": "Duplicate", "url": "https://www.acme.example/about?ref=directory", "snippet": "duplicate"},
    ]

    results = search.normalize_results(rows, max_results=8)

    assert len(results) == 1
    assert results[0].url == "https://www.acme.example/about?ref=directory"
    assert "[email hidden]" in results[0].title
    assert "[email hidden]" in results[0].snippet
    assert "[phone hidden]" in results[0].snippet
    assert results[0].published_date == "2026-10-01"


def test_company_evidence_urls_reject_embedded_personal_contact_details():
    with pytest.raises(ValidationError, match="cannot expose an email address or phone number"):
        ProspectCompanyCreate(
            company_name="Acme Services",
            source_urls=["https://example.com/listing?ref=jane%40acme.example"],
            source_evidence="A published company listing verified by staff.",
        )


def test_search_request_matches_search_api_shape_and_keeps_key_server_side(monkeypatch):
    monkeypatch.setattr(search, "PROSPECTING_SEARCH_PROVIDER", "perplexity")
    monkeypatch.setattr(search, "PROSPECTING_SEARCH_API_KEY", "unit-test-key")
    captured = {}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse(payload={
            "results": [{"title": "Example Company", "url": "https://example.com/about", "snippet": "A Lagos business."}],
        })

    monkeypatch.setattr(search.httpx, "post", fake_post)
    results = search.search_company_web(["Lagos schools", "private education providers"], "ng", max_results=99)

    assert captured["url"] == "https://api.perplexity.ai/search"
    assert captured["headers"]["Authorization"] == "Bearer unit-test-key"
    assert captured["json"]["query"] == ["Lagos schools", "private education providers"]
    assert captured["json"]["search_type"] == "web"
    assert captured["json"]["max_results"] == 12
    assert captured["json"]["country"] == "NG"
    assert captured["json"]["max_tokens_per_page"] == search.PROSPECTING_MAX_WEB_SEARCH_SNIPPET_TOKENS
    assert any(item == "-linkedin.com" for item in captured["json"]["search_domain_filter"])
    assert len(results) == 1
    assert results[0].title == "Example Company"


def test_tavily_adapter_uses_basic_queries_and_normalizes_provider_results(monkeypatch):
    monkeypatch.setattr(search, "PROSPECTING_SEARCH_PROVIDER", "tavily")
    monkeypatch.setattr(search, "PROSPECTING_SEARCH_API_KEY", "unit-test-tavily-key")
    captured = []

    def fake_post(url, **kwargs):
        captured.append((url, kwargs))
        query = kwargs["json"]["query"]
        slug = "schools" if query == "Lagos schools" else "private-education"
        return FakeResponse(payload={
            "results": [{
                "title": f"{slug} business result",
                "url": f"https://{slug}.example/about",
                "content": "Business listing. Contact jane@school.example or call +1 212 555 0199.",
                "published_date": "Tue, 11 Mar 2025 17:00:00 GMT",
            }],
        })

    monkeypatch.setattr(search.httpx, "post", fake_post)
    results = search.search_company_web(["Lagos schools", "private education providers"], "NG", max_results=8)

    assert len(captured) == 2  # Tavily takes one query per request.
    assert {url for url, _ in captured} == {"https://api.tavily.com/search"}
    bodies = [kwargs["json"] for _, kwargs in captured]
    assert {body["query"] for body in bodies} == {"Lagos schools", "private education providers"}
    assert all(kwargs["headers"]["Authorization"] == "Bearer unit-test-tavily-key" for _, kwargs in captured)
    assert all(body["search_depth"] == "basic" for body in bodies)
    assert all(body["max_results"] == 4 for body in bodies)
    assert all(body["country"] == "nigeria" for body in bodies)
    assert all(body["include_answer"] is False and body["include_raw_content"] is False for body in bodies)
    assert all("linkedin.com" in body["exclude_domains"] for body in bodies)
    assert {result.domain for result in results} == {"schools.example", "private-education.example"}
    assert all("[email hidden]" in result.snippet and "[phone hidden]" in result.snippet for result in results)
    assert all(result.published_date == "Tue, 11 Mar 2025 17:00:00 GMT" for result in results)


def test_search_fails_closed_for_unknown_provider(monkeypatch):
    monkeypatch.setattr(search, "PROSPECTING_SEARCH_PROVIDER", "random-search-vendor")
    monkeypatch.setattr(search, "PROSPECTING_SEARCH_API_KEY", "unit-test-key")
    monkeypatch.setattr(search.httpx, "post", lambda *_args, **_kwargs: pytest.fail("unsupported providers must not receive a request"))

    with pytest.raises(search.WebSearchError, match="Supported providers: perplexity, tavily"):
        search.search_company_web(["Lagos businesses"], "NG", 8)


def test_search_fails_closed_without_a_provider_key(monkeypatch):
    monkeypatch.setattr(search, "PROSPECTING_SEARCH_PROVIDER", "perplexity")
    monkeypatch.setattr(search, "PROSPECTING_SEARCH_API_KEY", "")
    monkeypatch.setattr(search.httpx, "post", lambda *_args, **_kwargs: pytest.fail("must not call provider without a key"))

    with pytest.raises(search.WebSearchError, match="not configured"):
        search.search_company_web(["Lagos companies"], "NG", 8)


def test_query_planner_uses_safe_fallback_when_ai_is_not_ready(monkeypatch):
    monkeypatch.setattr(search.ai_client, "ai_status", lambda: {"ready": False})
    monkeypatch.setattr(search.ai_client, "ai_complete_json", lambda *_args, **_kwargs: pytest.fail("AI should not be called"))

    queries, planned_by_ai = search.plan_company_queries(
        segment_name="SME service firms",
        description="Businesses that provide professional services.",
        offer="PEGTech web and digital services",
        criteria=["Public business website"],
        market="Lagos, Nigeria",
        focus="with a published company site",
    )

    assert not planned_by_ai
    assert len(queries) == 1
    assert "SME service firms" in queries[0]
    assert "Lagos, Nigeria" in queries[0]


def test_query_planner_discards_personal_contact_search_terms(monkeypatch):
    monkeypatch.setattr(search.ai_client, "ai_status", lambda: {"ready": True})
    monkeypatch.setattr(search.ai_client, "ai_complete_json", lambda *_args, **_kwargs: {
        "queries": ["Lagos company profiles email addresses", "private schools in Lagos Nigeria"],
    })

    queries, planned_by_ai = search.plan_company_queries(
        segment_name="Education providers",
        description="Private schools",
        offer="PEGTech services",
        criteria=["Multiple campuses"],
        market="Lagos, Nigeria",
        focus=None,
    )

    assert planned_by_ai
    assert queries == ["private schools in Lagos Nigeria"]


def test_company_and_competitor_research_queries_are_business_level():
    company_queries = search.plan_company_research_queries(
        research_mode="company",
        company_name="Acme Analytics",
        market="Lagos, Nigeria",
        focus="services and pricing",
    )
    competitor_queries = search.plan_company_research_queries(
        research_mode="competitors",
        company_name="Acme Analytics",
        market="Lagos, Nigeria",
    )

    assert len(company_queries) == 3
    assert all("Acme Analytics" in query and "Lagos, Nigeria" in query for query in company_queries)
    assert len(competitor_queries) == 3
    assert all("competitor" in query.lower() or "alternative" in query.lower() or "compared" in query.lower() for query in competitor_queries)
    assert not any("linkedin" in query.lower() or "email" in query.lower() for query in company_queries + competitor_queries)


def test_fit_triage_falls_back_when_ai_is_unavailable(monkeypatch):
    monkeypatch.setattr(search.ai_client, "ai_status", lambda: {"ready": False})
    monkeypatch.setattr(search.ai_client, "ai_complete_json", lambda *_args, **_kwargs: pytest.fail("AI should not be called"))
    result = search.SearchResult(title="Acme", url="https://acme.example", domain="acme.example", snippet="A local business.")

    scores, scored_by_ai = search.score_company_results(
        segment_name="SME service firms",
        market="Lagos, Nigeria",
        criteria=["Public website"],
        results=[result],
    )

    assert scores == {}
    assert scored_by_ai is False
