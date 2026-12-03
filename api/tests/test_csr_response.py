from app import csr_ai
from app.services import csr_response


def test_past_jobs_question_is_treated_as_project_work_not_recruiting():
    result = csr_response("What are the jobs you have done?", [])

    assert result["intent"] == "general_inquiry"
    assert "Swift FX" in result["response"]
    assert "The CX Pros" in result["response"]
    assert "/work" in result["response"]
    assert "/careers" not in result["response"]


def test_project_clarification_recovers_after_a_career_misroute():
    history = [
        {"role": "user", "content": "What are the jobs you have done?"},
        {
            "role": "assistant",
            "content": "For employment information, openings and application details are listed at /careers.",
        },
    ]

    result = csr_response("I mean projects you have done", history)

    assert result["intent"] == "general_inquiry"
    assert "Swift FX" in result["response"]
    assert "Kingstarworld" in result["response"]
    assert "/work" in result["response"]
    assert "/careers" not in result["response"]


def test_ongoing_project_answer_uses_the_published_status():
    result = csr_response("What's your ongoing project?", [])

    assert result["intent"] == "general_inquiry"
    assert "Papillo Foods' online store is in progress" in result["response"]
    assert "brand identity, packaging, and web design" in result["response"]
    assert "/work" in result["response"]


def test_short_follow_up_keeps_portfolio_context():
    history = [
        {"role": "user", "content": "What projects have you done?"},
        {
            "role": "assistant",
            "content": "Some examples are Swift FX and The CX Pros. Explore the full portfolio at /work.",
        },
    ]

    result = csr_response("Which one is ongoing?", history)

    assert "Papillo Foods' online store is in progress" in result["response"]
    assert "/work" in result["response"]


def test_specific_project_answer_uses_only_its_published_facts():
    result = csr_response("Tell me about Swift FX", [])

    assert "forex website and mobile app" in result["response"]
    assert "signals, AI market analysis, and trading education" in result["response"]
    assert "/work" in result["response"]
    assert "ongoing" not in result["response"]


def test_explicit_hiring_question_still_routes_to_careers():
    result = csr_response("Are you hiring for any roles?", [])

    assert result["intent"] == "career_inquiry"
    assert "/careers" in result["response"]
    assert "/work" not in result["response"]


def test_job_opening_questions_are_not_mistaken_for_past_projects():
    result = csr_response("Do you have any job openings?", [])

    assert result["intent"] == "career_inquiry"
    assert "/careers" in result["response"]


def test_ai_failure_keeps_project_context_from_history(monkeypatch):
    monkeypatch.setattr(csr_ai, "ai_complete_json", lambda *args, **kwargs: None)
    history = [
        {"role": "user", "content": "What projects have you done?"},
        {"role": "assistant", "content": "Some work includes Swift FX. See /work."},
    ]

    result = csr_ai.csr_response_ai("Tell me more", history)

    assert result["intent"] == "general_inquiry"
    assert "Swift FX" in result["response"]
    assert "/work" in result["response"]


def test_ai_misroute_or_generic_reset_is_replaced_for_portfolio_questions(monkeypatch):
    wrong_answers = [
        {
            "response": "We're always looking for talented people. Visit /careers.",
            "intent": "career_inquiry",
            "escalate": False,
        },
        {
            "response": "Hello! I'm PEGTech's AI assistant. How can I help you today?",
            "intent": "general_inquiry",
            "escalate": False,
        },
    ]

    for wrong_answer in wrong_answers:
        monkeypatch.setattr(csr_ai, "ai_complete_json", lambda *args, answer=wrong_answer, **kwargs: answer)
        result = csr_ai.csr_response_ai("What are the jobs you have done?", [])
        assert "Swift FX" in result["response"]
        assert "/work" in result["response"]
        assert "/careers" not in result["response"]


def test_ai_prompt_contains_portfolio_facts_and_recent_history(monkeypatch):
    captured = {}

    def fake_ai(prompt, system, **kwargs):
        captured["prompt"] = prompt
        captured["system"] = system
        return {
            "response": "Swift FX is a forex website and mobile app. See /work.",
            "intent": "general_inquiry",
            "escalate": False,
        }

    monkeypatch.setattr(csr_ai, "ai_complete_json", fake_ai)
    history = [
        {"role": "user", "content": "What are the jobs you have done?"},
        {"role": "assistant", "content": "For employment information, see /careers."},
    ]

    result = csr_ai.csr_response_ai("I mean projects you have done", history)

    assert result["intent"] == "general_inquiry"
    assert "Visitor: What are the jobs you have done?" in captured["prompt"]
    assert "Assistant: For employment information, see /careers." in captured["prompt"]
    assert "Visitor: I mean projects you have done" in captured["prompt"]
    assert "Papillo Foods" in captured["system"]
    assert "online store is in progress" in captured["system"]
    assert "Swift FX" in captured["system"]
    assert result["response"].startswith("Swift FX")


def test_escalation_copy_requests_contact_and_disclaims_live_handoff():
    result = csr_response("Can I speak to a human?", [])

    assert result["escalate"] is True
    assert result["intent"] == "support_request"
    assert "can't connect you to a live person" in result["response"]
    assert "email or phone number" in result["response"]


def test_escalation_does_not_ask_again_for_contact_already_shared():
    history = [
        {"role": "user", "content": "My email is visitor@example.com."},
        {"role": "assistant", "content": "Thanks for sharing that."},
    ]

    result = csr_response("I'm frustrated about the bug in your website.", history)

    assert result["escalate"] is True
    assert "contact details you've shared" in result["response"]
    assert "email or phone number" not in result["response"]
    assert "can't connect you to a live person" in result["response"]


def test_unresolved_issue_with_existing_work_is_escalated():
    result = csr_response("The app you built keeps crashing.", [])

    assert result["escalate"] is True
    assert "flagged" in result["response"]


def test_complaints_and_legal_or_contract_issues_are_escalated():
    for message in (
        "I want to make a formal complaint.",
        "This contract issue needs legal review.",
    ):
        result = csr_response(message, [])
        assert result["escalate"] is True
        assert "flagged" in result["response"]


def test_non_escalated_support_does_not_promise_a_human_connection():
    result = csr_response("I need help planning a website.", [])

    assert result["escalate"] is False
    assert "connect you with the right team member" not in result["response"]
    assert "/contact" in result["response"]


def test_ai_string_false_is_not_treated_as_a_true_escalation(monkeypatch):
    monkeypatch.setattr(
        csr_ai,
        "ai_complete_json",
        lambda *args, **kwargs: {
            "response": "This is a regular service question.",
            "intent": "general_inquiry",
            "escalate": "false",
        },
    )

    result = csr_ai.csr_response_ai("What services do you offer?", [])

    assert result["escalate"] is False
    assert result["response"] == csr_response("What services do you offer?", [])["response"]


def test_ai_cannot_suppress_a_deterministic_human_request_escalation(monkeypatch):
    monkeypatch.setattr(
        csr_ai,
        "ai_complete_json",
        lambda *args, **kwargs: {
            "response": "Here are our services.",
            "intent": "general_inquiry",
            "escalate": False,
        },
    )

    result = csr_ai.csr_response_ai("Please let me speak to a human.", [])

    assert result["escalate"] is True
    assert result["intent"] == "support_request"
    assert "can't connect you to a live person" in result["response"]


def test_ai_escalation_uses_safe_copy_even_if_model_promises_live_handoff(monkeypatch):
    monkeypatch.setattr(
        csr_ai,
        "ai_complete_json",
        lambda *args, **kwargs: {
            "response": "A teammate will join this chat shortly. What email can we use?",
            "intent": "support_request",
            "escalate": True,
        },
    )
    history = [{"role": "user", "content": "Please reach me at visitor@example.com."}]

    result = csr_ai.csr_response_ai("I'm upset about an unresolved issue.", history)

    assert result["escalate"] is True
    assert "can't connect you to a live person" in result["response"]
    assert "may follow up using the contact details you've shared" in result["response"]
    assert "shortly" not in result["response"]
    assert "what email" not in result["response"].lower()
