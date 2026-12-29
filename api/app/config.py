"""
PEGTech configuration — all settings from environment variables.
"""
import os
import time
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Per-process build tag: bumps on every restart
APP_BUILD = os.getenv("PEGTECH_BUILD", str(int(time.time())))

# Database (Railway PostgreSQL or local SQLite fallback)
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./pegtech.db")

# JWT
JWT_SECRET = os.getenv("PEGTECH_JWT_SECRET", "dev-only-secret-change-in-production")
JWT_ALG = "HS256"
JWT_TTL_MINUTES = int(os.getenv("PEGTECH_JWT_TTL_MINUTES", "720"))

# Admin / staff defaults
ADMIN_EMAIL = os.getenv("PEGTECH_ADMIN_EMAIL", "admin@pegtech.co")
ADMIN_PASSWORD = os.getenv("PEGTECH_ADMIN_PASSWORD", "demo-admin-please-change")
INTAKE_NOTIFICATION_EMAIL = os.getenv("PEGTECH_INTAKE_NOTIFICATION_EMAIL", ADMIN_EMAIL)
BUSINESS_TIME_ZONE = os.getenv("PEGTECH_BUSINESS_TIME_ZONE", "Africa/Lagos")

# Email (Resend or SMTP)
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")  # empty disables email; public intake alerts stay queued
PEGTECH_EMAIL_FROM = os.getenv("PEGTECH_EMAIL_FROM", "PEGTech <noreply@pegtech.co>")
OUTREACH_EMAIL_FROM = os.getenv("PEGTECH_OUTREACH_EMAIL_FROM", "").strip()
OUTREACH_REPLY_TO = os.getenv("PEGTECH_OUTREACH_REPLY_TO", "").strip()

# WhatsApp (Meta Graph API)
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
# Inbound webhook: WHATSAPP_VERIFY_TOKEN must match the "Verify token" you
# set in Meta App Dashboard -> WhatsApp -> Configuration -> Webhook.
# WHATSAPP_APP_SECRET is the app's "App Secret" (Basic Settings), used to
# verify X-Hub-Signature-256 on inbound webhook POSTs. Production refuses
# to process a webhook without it; local development may omit it for tests.
WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "")
WHATSAPP_APP_SECRET = os.getenv("WHATSAPP_APP_SECRET", "")

# Meta only allows a free-form WhatsApp text message (send_whatsapp_text)
# to someone who has messaged this number first, within the last 24
# hours — a genuinely cold lead never has. Reaching a cold lead over
# WhatsApp at all requires a pre-approved message TEMPLATE instead
# (Meta App Dashboard -> WhatsApp -> Message Templates). Leave
# WHATSAPP_COLD_TEMPLATE_NAME empty until you've created and had one
# approved — the send path below detects the empty case and returns a
# clear "no template configured" result instead of attempting (and
# having Meta reject) a free-text send to a lead outside the window.
#
# The template this is built against, submit to Meta exactly as follows
# (Category: Marketing):
#   Header:  "PEGTech — Websites & Growth Marketing"  (static text, no
#            variable — establishes who's messaging before they even
#            read the body, so it doesn't read as an anonymous/scam text)
#   Body:    "Hi {{1}}, this is PEGTech (pegtech.co) — we build websites
#            and run digital marketing for businesses like yours. {{2}}
#            Would you be open to a quick 10-minute call this week?"
#   Buttons: Quick Reply — "Yes, let's talk"  /  "Not right now"
#   Footer:  "Reply STOP to opt out"
# {{1}} = contact/business name, {{2}} = the one-line personalized hook
# the AI or staff drafted (e.g. "I noticed Chen Roofing has 4.3 stars
# across 61 reviews but no website yet").
#
# The header, buttons, and footer need NO extra code anywhere — they're
# static parts of the approved template that Meta renders automatically.
# Only the body's {{1}}/{{2}} are passed at send time (see
# send_whatsapp_template calls in notifications.py). Button taps also
# need no extra receive-side code — a tap sends Meta's standard "button"
# message type, which routers/webhooks.py already logs as a normal
# inbound MessageLog row, which is exactly what reopens the 24h
# free-text window for that lead.
#
# If your approved template uses a different body structure/param count,
# adjust _send_whatsapp_routed() in notifications.py (the `params=[...]`
# list passed to send_whatsapp_template) to match it.
WHATSAPP_COLD_TEMPLATE_NAME = os.getenv("WHATSAPP_COLD_TEMPLATE_NAME", "")
WHATSAPP_COLD_TEMPLATE_LANGUAGE = os.getenv("WHATSAPP_COLD_TEMPLATE_LANGUAGE", "en_US")

# AI — provider-agnostic, with a priority-ordered fallback chain so one
# vendor's outage/rate-limit/deprecation never takes down an AI feature.
# Each key is independently optional; the chain below only uses the tiers
# whose provider has a key configured, in the order given, finally
# dropping to a rule-based stub (handled in ai_client.py, not here) if
# every provider in the chain fails.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# Comma-separated "provider:model" pairs, tried in order. Kept in an env
# var rather than hardcoded because model IDs get renamed/deprecated by
# vendors every few months — changing the chain should never need a
# deploy. Default favors Gemini (flagship -> mid -> lite) since that's
# the provider actually configured for this project; OpenAI/Anthropic
# tiers are harmless no-ops here until their keys are set, since
# ai_client.py skips any tier whose provider has no key.
AI_FALLBACK_CHAIN = os.getenv(
    "AI_FALLBACK_CHAIN",
    "gemini:gemini-pro-latest,gemini:gemini-flash-latest,gemini:gemini-flash-lite-latest,"
    "openai:gpt-4o-mini,anthropic:claude-3-5-haiku-20241022",
)
# Note on the Gemini tiers above: "-latest" aliases (rather than pinned
# versions like gemini-2.5-pro) are Google's own recommended way to avoid
# hardcoding a model ID that gets deprecated out from under you — Google
# points the alias at a new model generation on their own schedule. Also
# confirmed live: a free-tier Gemini key can have literally zero quota on
# the Pro tier (HTTP 429) while Flash tiers work fine, and any tier can
# return a transient HTTP 503 under high demand — exactly the two failure
# modes this fallback chain exists to route around without the whole
# feature going down.

# Public, unauthenticated AI CSR chat (/api/chat/csr) is the one surface a
# bad actor can hit directly to run up the AI bill — rate-limited per
# client IP. Tunable via env without a deploy; defaults are generous for
# a real visitor conversation (a human can't type 20 messages in under a
# minute) while still capping a scripted abuse loop.
CSR_RATE_LIMIT_MAX = int(os.getenv("CSR_RATE_LIMIT_MAX", "20"))
CSR_RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("CSR_RATE_LIMIT_WINDOW_SECONDS", "300"))

# "Ask your dashboard" (/api/admin/dashboard/query) is staff-only, but
# still a per-question AI call over a context block that gets rebuilt
# every time — rate-limited per staff user so an accidental tight loop
# (or someone holding Enter) can't run up the AI bill either.
DASHBOARD_QUERY_RATE_LIMIT_MAX = int(os.getenv("DASHBOARD_QUERY_RATE_LIMIT_MAX", "20"))
DASHBOARD_QUERY_RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("DASHBOARD_QUERY_RATE_LIMIT_WINDOW_SECONDS", "300"))

# Captcha (Cloudflare Turnstile)
TURNSTILE_SECRET = os.getenv("TURNSTILE_SECRET", "")

# CORS
ALLOWED_ORIGINS = [
    origin for raw_origin in os.getenv("PEGTECH_ALLOWED_ORIGINS", "").split(",")
    if (origin := raw_origin.strip().rstrip("/"))
]

# Business config
BUSINESS_DAYS = [0, 1, 2, 3, 4]  # Mon–Fri
SLOTS = ["09:00", "10:30", "12:00", "13:30", "15:00", "16:30"]

# Conversion analytics. Events are opt-in, first-party, and exclude names, email,
# phone numbers, referrers, and IP addresses; records are pruned after this window.
SITE_ANALYTICS_RETENTION_DAYS = int(os.getenv("SITE_ANALYTICS_RETENTION_DAYS", "30"))
NOTIFICATION_AUDIT_RETENTION_DAYS = int(os.getenv("NOTIFICATION_AUDIT_RETENTION_DAYS", "90"))

# Compliance
DEFAULT_POSTAL_ADDRESS = (
    "No. 5 Trans Woji Rd, St. Catherine Hospital Street, "
    "Slaughter Road, Port Harcourt 500221, Rivers, Nigeria"
)
POSTAL_ADDRESS = os.getenv("POSTAL_ADDRESS", DEFAULT_POSTAL_ADDRESS)
PUBLIC_SITE_URL = os.getenv("PEGTECH_PUBLIC_SITE_URL", "https://pegtech.co").rstrip("/")
UNSUBSCRIBE_BASE_URL = os.getenv("UNSUBSCRIBE_BASE_URL", "")


def unsubscribe_page_url(token: str) -> str:
    """Browser-facing unsubscribe confirmation page URL for email footers."""
    base = (UNSUBSCRIBE_BASE_URL or f"{PUBLIC_SITE_URL}/unsubscribe").strip().rstrip("/")
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}token={quote(token, safe='')}"


def unsubscribe_one_click_url(token: str) -> str:
    """RFC 8058 one-click POST endpoint URL for List-Unsubscribe headers."""
    return f"{PUBLIC_SITE_URL}/api/public/unsubscribe/{quote(token, safe='')}"


# PEGTech-owned public-web prospecting. Source management and manual review
# are internal database operations; outbound network access is separately
# disabled until deliberately enabled after sources are reviewed.
def _enabled_flag(name: str) -> bool:
    return os.getenv(name, "0").strip().lower() in {"1", "true", "yes"}


PEGTECH_PROSPECTING_CRAWL_ENABLED = _enabled_flag("PEGTECH_PROSPECTING_CRAWL_ENABLED")
# Enables staff-triggered business searches; business discovery may queue safe
# public result pages for the separately gated, bounded crawler. Keep disabled
# until the owner/DPO and provider terms/data flow are reviewed.
PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED = _enabled_flag("PEGTECH_PROSPECTING_WEB_SEARCH_ENABLED")
# Selects the provider-specific API adapter; the generic key must belong to it.
PROSPECTING_SEARCH_PROVIDER = os.getenv("PEGTECH_PROSPECTING_SEARCH_PROVIDER", "perplexity").strip().lower()
PROSPECTING_SEARCH_API_KEY = os.getenv("PEGTECH_PROSPECTING_SEARCH_API_KEY", "")
PROSPECTING_MAX_WEB_SEARCH_RESULTS = 12
PROSPECTING_MAX_WEB_SEARCH_SNIPPET_TOKENS = 512
PROSPECTING_WEB_SEARCH_TIMEOUT_SECONDS = 20
PROSPECTING_MAX_WEB_SEARCHES_PER_STAFF_PER_HOUR = 5
PROSPECTING_MAX_PAGES_PER_RUN = 5
PROSPECTING_MAX_HTML_BYTES = 1_000_000
PROSPECTING_HTTP_TIMEOUT_SECONDS = 5
PROSPECTING_MIN_REQUEST_INTERVAL_SECONDS = 2
PROSPECTING_MAX_ROBOTS_DELAY_SECONDS = 15
# Zero disables prospecting-data purge outside production. Production refuses
# to start until PEGTECH_PROSPECTING_RETENTION_DAYS has an owner-approved value.
PROSPECTING_RETENTION_DAYS = int(os.getenv("PEGTECH_PROSPECTING_RETENTION_DAYS", "0"))
# Positive values expire local suppression identifiers; -1 means explicitly
# retained indefinitely; 0 means no owner/DPO decision has been configured.
PROSPECTING_SUPPRESSION_RETENTION_DAYS = int(os.getenv("PEGTECH_PROSPECTING_SUPPRESSION_RETENTION_DAYS", "0"))

# Google Calendar real invite-sending (Phase 6) — closes the gap Phase 5
# only defended against (an AI draft merely *claiming* an invite was sent).
# Empty GOOGLE_CALENDAR_REFRESH_TOKEN means the feature runs in STUB mode:
# calendar_client.create_meeting_invite() logs exactly what would be sent
# and returns a clearly-labelled stub result, but never calls Google and
# never reports success. See docs/google-calendar-setup.md for the
# one-time OAuth setup (Google Cloud project + consent screen + this
# account authorizing Calendar access) that supplies these three values
# and flips real sending on — no code change needed, just env vars.
GOOGLE_CALENDAR_CLIENT_ID = os.getenv("GOOGLE_CALENDAR_CLIENT_ID", "")
GOOGLE_CALENDAR_CLIENT_SECRET = os.getenv("GOOGLE_CALENDAR_CLIENT_SECRET", "")
GOOGLE_CALENDAR_REFRESH_TOKEN = os.getenv("GOOGLE_CALENDAR_REFRESH_TOKEN", "")
GOOGLE_CALENDAR_DEFAULT_DURATION_MINUTES = int(os.getenv("GOOGLE_CALENDAR_DEFAULT_DURATION_MINUTES", "15"))


def is_production_environment() -> bool:
    """Return whether this process is explicitly configured for production."""
    app_env = os.getenv("APP_ENV", os.getenv("ENVIRONMENT", "development")).strip().lower()
    railway_env = os.getenv("RAILWAY_ENVIRONMENT", os.getenv("RAILWAY_ENVIRONMENT_NAME", "")).strip().lower()
    return app_env in {"production", "prod"} or railway_env in {"production", "prod"}


def validate_runtime_config() -> None:
    """Fail closed on unsafe production defaults and invalid business timezone."""
    try:
        ZoneInfo(BUSINESS_TIME_ZONE)
    except ZoneInfoNotFoundError as exc:
        raise RuntimeError(f"Unknown PEGTECH_BUSINESS_TIME_ZONE: {BUSINESS_TIME_ZONE}") from exc

    if not 1 <= SITE_ANALYTICS_RETENTION_DAYS <= 365:
        raise RuntimeError("SITE_ANALYTICS_RETENTION_DAYS must be between 1 and 365.")
    if not 1 <= NOTIFICATION_AUDIT_RETENTION_DAYS <= 365:
        raise RuntimeError("NOTIFICATION_AUDIT_RETENTION_DAYS must be between 1 and 365.")
    if PROSPECTING_RETENTION_DAYS < 0:
        raise RuntimeError("PEGTECH_PROSPECTING_RETENTION_DAYS cannot be negative.")
    if PROSPECTING_SUPPRESSION_RETENTION_DAYS < -1:
        raise RuntimeError("PEGTECH_PROSPECTING_SUPPRESSION_RETENTION_DAYS must be positive, -1 for explicitly indefinite retention, or 0 while unconfigured in development.")

    if not is_production_environment():
        return

    if JWT_SECRET == "dev-only-secret-change-in-production" or len(JWT_SECRET) < 32:
        raise RuntimeError("Production requires PEGTECH_JWT_SECRET to be a unique secret of at least 32 characters.")
    if ADMIN_PASSWORD == "demo-admin-please-change" or len(ADMIN_PASSWORD) < 16:
        raise RuntimeError("Production requires PEGTECH_ADMIN_PASSWORD to be a unique password of at least 16 characters.")
    if os.getenv("PEGTECH_SEED_ON_EMPTY", "") == "1":
        raise RuntimeError("PEGTECH_SEED_ON_EMPTY must not be enabled in production.")
    if PROSPECTING_RETENTION_DAYS < 1:
        raise RuntimeError(
            "Production requires PEGTECH_PROSPECTING_RETENTION_DAYS to be explicitly set to PEGTech's approved record-retention period before prospecting can be used."
        )
    if PROSPECTING_SUPPRESSION_RETENTION_DAYS == 0:
        raise RuntimeError(
            "Production requires PEGTECH_PROSPECTING_SUPPRESSION_RETENTION_DAYS to be explicitly set to an approved positive period or -1 for explicitly indefinite suppression retention."
        )
    if WHATSAPP_VERIFY_TOKEN and not WHATSAPP_APP_SECRET:
        raise RuntimeError("Production WhatsApp webhooks require WHATSAPP_APP_SECRET when WHATSAPP_VERIFY_TOKEN is configured.")
