"""
PEGTech configuration — all settings from environment variables.
"""
import os
import time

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

# Email (Resend or SMTP)
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")  # empty = email disabled, logged only
PEGTECH_EMAIL_FROM = os.getenv("PEGTECH_EMAIL_FROM", "PEGTech <noreply@pegtech.co>")

# WhatsApp (Meta Graph API)
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
# Inbound webhook: WHATSAPP_VERIFY_TOKEN must match the "Verify token" you
# set in Meta App Dashboard -> WhatsApp -> Configuration -> Webhook.
# WHATSAPP_APP_SECRET is the app's "App Secret" (Basic Settings) used to
# verify the X-Hub-Signature-256 header on every inbound webhook POST, so
# nobody but Meta can inject fake messages. Signature check is skipped
# (logged as a warning) if left empty, so the webhook still works while
# you're first wiring it up.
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
ALLOWED_ORIGINS = [o for o in os.getenv("PEGTECH_ALLOWED_ORIGINS", "").split(",") if o]

# Business config
BUSINESS_DAYS = [0, 1, 2, 3, 4]  # Mon–Fri
SLOTS = ["09:00", "10:30", "12:00", "13:30", "15:00", "16:30"]

# Compliance
POSTAL_ADDRESS = os.getenv("POSTAL_ADDRESS", "")
UNSUBSCRIBE_BASE_URL = os.getenv("UNSUBSCRIBE_BASE_URL", "")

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
