from types import SimpleNamespace

from app import outreach_drafting


def test_outreach_prompts_retargeted_to_pegtech_icp_and_owner():
    prompts = [
        outreach_drafting._EMAIL_SYSTEM_PROMPT,
        outreach_drafting._EMAIL_REPLY_SYSTEM_PROMPT,
        outreach_drafting._WHATSAPP_SYSTEM_PROMPT,
        outreach_drafting._WHATSAPP_REPLY_SYSTEM_PROMPT,
        outreach_drafting._WHATSAPP_COLD_HOOK_SYSTEM_PROMPT,
    ]
    for prompt in prompts:
        lower = prompt.lower()
        assert "roofing" not in lower
        assert "home-services contractors" not in lower
        assert "barbershops" in lower
        assert "online academies" in lower
        assert "hvac" in lower
        assert "restaurants" in lower
        assert "nigeria" in lower
        assert "no ability to actually" in lower

    assert "Paul Ella, Founder & CEO, PEGTech" in outreach_drafting._EMAIL_SYSTEM_PROMPT
    assert "Paul Ella, Founder & CEO, PEGTech" in outreach_drafting._EMAIL_REPLY_SYSTEM_PROMPT
    assert "AI video production" in outreach_drafting._EMAIL_SYSTEM_PROMPT
    assert "Hi {{1}}, this is PEGTech (pegtech.co)" in outreach_drafting._WHATSAPP_COLD_HOOK_SYSTEM_PROMPT


def test_draft_outreach_fallbacks_and_false_completion_flag(monkeypatch):
    lead = SimpleNamespace(
        id=1,
        name="Kayzplace Barbershop",
        business_name="Kayzplace Barbershop",
        service="Barbershop — Booking App & Website",
        city="Lagos",
        state="Lagos",
        website="https://kayzplaceworldwide.com",
        notes="Three branches in Lagos; WhatsApp-only booking.",
    )
    monkeypatch.setattr(outreach_drafting.ai_client, "ai_complete_json", lambda *a, **kw: None)

    email_draft = outreach_drafting.draft_outreach_ai(lead, "email")
    assert email_draft["ai_provider"] is None
    assert email_draft["subject"]
    assert email_draft["body"]
    assert email_draft["possible_false_completion_claim"] is False

    wa_reply = outreach_drafting.draft_outreach_ai(
        lead, "whatsapp", history=[{"direction": "inbound", "body": "How does pricing work?"}]
    )
    assert wa_reply["ai_provider"] is None
    assert wa_reply["subject"] is None
    assert "following up" in wa_reply["body"].lower()

    wa_hook = outreach_drafting.draft_outreach_ai(lead, "whatsapp", cold_template=True)
    assert wa_hook["ai_provider"] is None
    assert wa_hook["subject"] is None
    assert "?" not in wa_hook["body"]

    monkeypatch.setattr(
        outreach_drafting.ai_client,
        "ai_complete_json",
        lambda *a, **kw: {"body": "Great, I already sent you the calendar invite.", "_ai_provider": "gemini"},
    )
    flagged = outreach_drafting.draft_outreach_ai(lead, "whatsapp")
    assert flagged["ai_provider"] == "gemini"
    assert flagged["possible_false_completion_claim"] is True
