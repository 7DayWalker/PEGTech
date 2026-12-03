from app import models
from app.escalation_notify import _escalation_email_html, extract_contact_info


def test_extract_contact_email_and_nigerian_phone():
    text = "Reach me at visitor@example.com or +234 816 099 1405 after lunch."
    assert extract_contact_info(text) == ("visitor@example.com", "+234 816 099 1405")


def test_escalation_email_escapes_all_visitor_and_model_text():
    escalation = models.Escalation(
        source="csr_widget",
        summary="<script>alert('summary')</script>",
        ai_summary="<img src=x onerror=alert(1)>",
        transcript="visitor: <svg onload=alert(1)>\nassistant: hello",
        reason="<b>reason</b>",
        sentiment="<i>negative</i>",
        contact_email="visitor<test>@example.com",
        contact_phone="<script>1234567</script>",
    )

    body = _escalation_email_html(escalation)

    assert "<script>" not in body
    assert "<img" not in body
    assert "<svg" not in body
    assert "&lt;script&gt;" in body
    assert "&lt;img" in body
    assert "&lt;svg" in body
    assert "&lt;b&gt;reason&lt;/b&gt;" in body
    assert "&lt;i&gt;negative&lt;/i&gt;" in body
