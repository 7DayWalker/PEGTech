import pytest

from app import config
from app.origin_policy import origin_rejection


@pytest.mark.parametrize(
    ("method", "origin", "host", "scheme", "session", "expected"),
    [
        ("GET", None, "pegtech.co", "https", True, None),
        ("POST", "https://pegtech.co", "pegtech.co", "https", True, None),
        ("POST", "https://pegtech.co:8443", "pegtech.co:8443", "https", True, None),
        ("POST", "https://preview.example", "pegtech.co", "https", True, None),
        ("POST", "https://attacker.example", "pegtech.co", "https", True, "Cross-site request rejected."),
        ("POST", "http://pegtech.co", "pegtech.co", "https", True, "Cross-site request rejected."),
        ("POST", "https://pegtech.co:8443", "pegtech.co", "https", True, "Cross-site request rejected."),
        ("POST", None, "pegtech.co", "https", True, "A valid Origin header is required for session requests."),
        ("POST", "null", "pegtech.co", "https", True, "A valid Origin header is required for session requests."),
        # Public forms and signature-validated webhooks may be server-to-server.
        ("POST", None, "pegtech.co", "https", False, None),
        ("POST", "null", "pegtech.co", "https", False, None),
        ("POST", "https://pegtech.co/path", "pegtech.co", "https", False, "Cross-site request rejected."),
    ],
)
def test_origin_policy(method, origin, host, scheme, session, expected):
    rejection = origin_rejection(
        method=method,
        origin=origin,
        host=host,
        scheme=scheme,
        has_session_cookie=session,
        allowed_origins=["https://preview.example/"],
    )
    assert rejection == expected


def _production_environment(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "")
    monkeypatch.delenv("PEGTECH_SEED_ON_EMPTY", raising=False)


def test_production_rejects_development_jwt_secret(monkeypatch):
    _production_environment(monkeypatch)
    monkeypatch.setattr(config, "JWT_SECRET", "dev-only-secret-change-in-production")
    monkeypatch.setattr(config, "ADMIN_PASSWORD", "a-long-unique-admin-password")

    with pytest.raises(RuntimeError, match="PEGTECH_JWT_SECRET"):
        config.validate_runtime_config()


def test_production_rejects_default_password_and_demo_seeding(monkeypatch):
    _production_environment(monkeypatch)
    monkeypatch.setattr(config, "JWT_SECRET", "s" * 48)
    monkeypatch.setattr(config, "ADMIN_PASSWORD", "demo-admin-please-change")
    with pytest.raises(RuntimeError, match="PEGTECH_ADMIN_PASSWORD"):
        config.validate_runtime_config()

    monkeypatch.setattr(config, "ADMIN_PASSWORD", "unique-password-long-enough")
    monkeypatch.setenv("PEGTECH_SEED_ON_EMPTY", "1")
    with pytest.raises(RuntimeError, match="must not be enabled"):
        config.validate_runtime_config()


def test_production_accepts_configured_secrets_when_demo_seeding_is_off(monkeypatch):
    _production_environment(monkeypatch)
    monkeypatch.setattr(config, "JWT_SECRET", "a-unique-production-jwt-secret-long-enough")
    monkeypatch.setattr(config, "ADMIN_PASSWORD", "a-unique-production-password")
    monkeypatch.setattr(config, "PROSPECTING_RETENTION_DAYS", 180)
    monkeypatch.setattr(config, "PROSPECTING_SUPPRESSION_RETENTION_DAYS", -1)

    assert config.is_production_environment() is True
    config.validate_runtime_config()


def test_production_requires_an_explicit_prospecting_retention_period(monkeypatch):
    _production_environment(monkeypatch)
    monkeypatch.setattr(config, "JWT_SECRET", "a-unique-production-jwt-secret-long-enough")
    monkeypatch.setattr(config, "ADMIN_PASSWORD", "a-unique-production-password")
    monkeypatch.setattr(config, "PROSPECTING_RETENTION_DAYS", 0)

    with pytest.raises(RuntimeError, match="PEGTECH_PROSPECTING_RETENTION_DAYS"):
        config.validate_runtime_config()


def test_production_requires_an_explicit_suppression_retention_decision(monkeypatch):
    _production_environment(monkeypatch)
    monkeypatch.setattr(config, "JWT_SECRET", "a-unique-production-jwt-secret-long-enough")
    monkeypatch.setattr(config, "ADMIN_PASSWORD", "a-unique-production-password")
    monkeypatch.setattr(config, "PROSPECTING_RETENTION_DAYS", 30)
    monkeypatch.setattr(config, "PROSPECTING_SUPPRESSION_RETENTION_DAYS", 0)

    with pytest.raises(RuntimeError, match="PEGTECH_PROSPECTING_SUPPRESSION_RETENTION_DAYS"):
        config.validate_runtime_config()


def test_railway_production_environment_is_detected(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "production")
    assert config.is_production_environment() is True


def test_production_requires_whatsapp_app_secret_when_webhook_verification_is_enabled(monkeypatch):
    _production_environment(monkeypatch)
    monkeypatch.setattr(config, "JWT_SECRET", "a-unique-production-jwt-secret-long-enough")
    monkeypatch.setattr(config, "ADMIN_PASSWORD", "a-unique-production-password")
    monkeypatch.setattr(config, "PROSPECTING_RETENTION_DAYS", 180)
    monkeypatch.setattr(config, "PROSPECTING_SUPPRESSION_RETENTION_DAYS", -1)
    monkeypatch.setattr(config, "WHATSAPP_VERIFY_TOKEN", "configured-webhook-token")
    monkeypatch.setattr(config, "WHATSAPP_APP_SECRET", "")

    with pytest.raises(RuntimeError, match="WHATSAPP_APP_SECRET"):
        config.validate_runtime_config()


def test_development_environment_is_not_production(monkeypatch):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "")
    assert config.is_production_environment() is False
