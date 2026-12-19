from app import ai_client
from app.prospecting_drafts import generate_cold_email_draft
from app.prospecting_research import research_business_offer_fit


def test_offer_fit_quotes_a_supported_signal_and_cites_the_exact_page():
    fit = research_business_offer_fit(
        page_url="https://northside.example/about",
        source_type="official_business_website",
        company_description="We are looking for a new online booking portal for our customers.",
        company_industry="Barbershop",
        page_title="Northside Barbers",
        company_website_url="https://northside.example",
    )

    assert fit.recommended_offer == "web_development"
    assert fit.confidence == "high"
    assert fit.evidence[0]["quote"] == "We are looking for a new online booking portal for our customers."
    assert fit.evidence[0]["source_url"] == "https://northside.example/about"
    assert fit.evidence[0]["evidence_type"] == "public_page_quote"
    assert "not confirmation" in fit.fit_notes


def test_offer_fit_does_not_infer_a_need_from_a_generic_company_page():
    fit = research_business_offer_fit(
        page_url="https://example.test/about",
        source_type="official_business_website",
        company_description="A family-run professional services firm serving the region.",
        company_industry="Professional services",
        page_title="Example Services",
        company_website_url="https://example.test",
    )

    assert fit.recommended_offer is None
    assert fit.confidence == "low"
    assert fit.evidence == []
    assert "fit as unknown" in fit.fit_notes


def test_directory_gap_is_carefully_labeled_as_a_listing_gap_not_proof():
    fit = research_business_offer_fit(
        page_url="https://directory.example/listing/northside",
        source_type="public_business_directory",
        company_description="A local barbershop serving customers in Port Harcourt.",
        company_industry="Barbershop",
        page_title="Directory listing",
        page_description="Thousands of trusted businesses.",
        page_evidence_text="Try our directory search.",
        company_website_url=None,
    )

    assert fit.recommended_offer == "web_development"
    assert fit.confidence == "low"
    assert fit.evidence[0]["evidence_type"] == "directory_listing_gap"
    assert fit.evidence[0]["quote"] == ""
    assert "not proof" in fit.evidence[0]["signal"]
    assert "not proof" in fit.fit_notes


def test_directory_page_copy_is_not_misattributed_to_a_listed_business():
    fit = research_business_offer_fit(
        page_url="https://directory.example/listing/northside",
        source_type="public_business_directory",
        company_description="A barbershop in Lagos.",
        company_industry="Barbershop",
        page_title="The best marketing campaign for directories",
        page_description="Use our online booking directory and automation tools.",
        page_evidence_text="We need a new mobile app.",
        company_website_url="https://northside.example",
    )

    assert fit.recommended_offer is None
    assert fit.evidence == []


def test_draft_fallback_uses_only_citations_for_the_staff_selected_offer(monkeypatch):
    monkeypatch.setattr(ai_client, "ai_status", lambda: {"ready": False})
    drafted = generate_cold_email_draft(
        company_name="Northside Barbers",
        contact_name=None,
        job_title=None,
        city="Lagos",
        country_code="NG",
        industry="Barbershop",
        description="A Lagos barbershop.",
        source_evidence=None,
        fit_notes=None,
        recommended_offer="web_development",
        research_evidence=[
            {"offer": "ai_solutions", "quote": "We are exploring a customer-service chatbot.", "signal": "AI signal", "source_url": "https://northside.example/contact"},
            {"offer": "web_development", "quote": "We are looking for a new booking portal.", "signal": "Web signal", "source_url": "https://northside.example/about"},
        ],
        source_urls=["https://northside.example/contact", "https://northside.example/about"],
    )

    assert "new booking portal" in drafted["body"]
    assert "customer-service chatbot" not in drafted["body"]
    assert drafted["subject"].startswith("A web development idea")


def test_unsupported_buying_intent_model_output_falls_back_to_a_safe_draft(monkeypatch):
    monkeypatch.setattr(ai_client, "ai_status", lambda: {"ready": True})
    monkeypatch.setattr(ai_client, "ai_complete_json", lambda *_args, **_kwargs: {
        "subject": "A project idea",
        "body": "We know you are ready to buy. Would a brief introduction be useful? No problem if this is not relevant; tell us and we will not follow up. PEGTech works on mobile apps.",
        "_ai_provider": "test-provider",
    })
    drafted = generate_cold_email_draft(
        company_name="Northside Barbers",
        contact_name=None,
        job_title=None,
        city="Lagos",
        country_code="NG",
        industry="Barbershop",
        description=None,
        source_evidence=None,
        fit_notes=None,
        recommended_offer="mobile_apps",
        research_evidence=[],
        source_urls=[],
    )

    assert drafted["ai_provider"] is None
    assert len(drafted["body"].split()) <= 110
    assert "no problem" in drafted["body"].lower()
    assert "ready to buy" not in drafted["body"]


def test_overlong_model_output_uses_the_bounded_fallback(monkeypatch):
    monkeypatch.setattr(ai_client, "ai_status", lambda: {"ready": True})
    monkeypatch.setattr(ai_client, "ai_complete_json", lambda *_args, **_kwargs: {
        "subject": "A project idea",
        "body": ("PEGTech works on web development. Would a short conversation help? "
                 "No problem if it is not relevant; we will not follow up. " + "More text. " * 70),
        "_ai_provider": "test-provider",
    })
    drafted = generate_cold_email_draft(
        company_name="Northside Barbers",
        contact_name=None,
        job_title=None,
        city="Lagos",
        country_code="NG",
        industry="Barbershop",
        description=None,
        source_evidence=None,
        fit_notes=None,
        recommended_offer="web_development",
        research_evidence=[],
        source_urls=[],
    )

    assert drafted["ai_provider"] is None
    assert len(drafted["body"].split()) <= 110
    assert "More text." not in drafted["body"]


def test_research_quotes_redact_public_contact_details():
    fit = research_business_offer_fit(
        page_url="https://example.test/",
        source_type="official_business_website",
        company_description="Our manual booking process is repetitive; reach us at info@example.test or +1 555 123 4567.",
        company_website_url="https://example.test",
    )

    assert fit.recommended_offer == "ai_solutions"
    assert "info@example.test" not in fit.evidence[0]["quote"]
    assert "555 123 4567" not in fit.evidence[0]["quote"]
    assert fit.evidence[0]["source_url"] == "https://example.test/"


def test_ai_video_fit_requires_and_cites_a_public_video_signal():
    fit = research_business_offer_fit(
        page_url="https://northside.example/news/seasonal-menu",
        source_type="official_business_website",
        company_description="We are looking for a promotional video for our new seasonal menu.",
        company_industry="Restaurant",
        company_website_url="https://northside.example",
    )

    assert fit.recommended_offer == "ai_video_production"
    assert fit.confidence == "high"
    assert fit.evidence[0]["quote"] == "We are looking for a promotional video for our new seasonal menu."
    assert fit.evidence[0]["source_url"] == "https://northside.example/news/seasonal-menu"
    assert "not confirmation" in fit.fit_notes


def test_ai_video_draft_fallback_uses_only_the_selected_offer_citation(monkeypatch):
    monkeypatch.setattr(ai_client, "ai_status", lambda: {"ready": False})
    drafted = generate_cold_email_draft(
        company_name="Northside Bakery",
        contact_name=None,
        job_title=None,
        city="Lagos",
        country_code="NG",
        industry="Bakery",
        description="A Lagos bakery.",
        source_evidence=None,
        fit_notes=None,
        recommended_offer="ai_video_production",
        research_evidence=[{
            "offer": "ai_video_production",
            "quote": "We are looking for a promotional video for our new seasonal menu.",
            "signal": "A cited video project need.",
            "source_url": "https://northside.example/news/seasonal-menu",
        }],
        source_urls=["https://northside.example/news/seasonal-menu"],
    )

    assert drafted["subject"].startswith("An AI video production idea")
    assert "AI-assisted promotional videos" in drafted["body"]
    assert "promotional video for our new seasonal menu" in drafted["body"]
    assert "no problem" in drafted["body"].lower()
