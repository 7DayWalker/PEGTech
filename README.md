# PEGTech — Client Services Platform

A full-stack PEGTech platform with a React/TypeScript/Vite website and a FastAPI backend using SQLAlchemy and PostgreSQL (SQLite is available for local development).

## Repository layout

```text
api/
  app/                 FastAPI application, models, services, auth, and integrations
  migrations/          Alembic baseline and versioned schema changes
  tests/               API, security, intake, outbox, and migration tests
  Dockerfile
  railway.toml
site/
  src/                 React pages, components, and client libraries
  public/              Static SEO and social-sharing assets
  scripts/             Route metadata prerender and verification
Dockerfile             Full-stack image: builds the site and serves it with FastAPI
.github/workflows/     CI for API tests, migrations, and frontend build
```

## Website and platform flows

- Contact and careers forms submit to the public API; careers roles come from the backend.
- Booking requests use the server-configured business timezone and current availability. A requested slot is not a confirmed appointment.
- Staff can assign enquiries and applications and manually record the first human response in the Intake Inbox.
- Public chat provides AI-assisted answers and records escalations for possible offline staff follow-up; it does not offer a live human handoff or response-time guarantee.
- The Revenue-Leak Estimate is a deterministic, range-based calculator—not an AI forecast or a measurement of actual business data.
- Optional conversion analytics are first-party, consent-based, and subject to a configurable retention window.

## Local development

```bash
cd api
python -m pip install -r requirements.txt pytest
PYTHONPATH=. python -m app.migrate
PYTHONPATH=. uvicorn app.main:app --reload

# In a second shell
cd site
npm ci
npm run dev
```

Run backend tests from `api/` with `PYTHONPATH=.`. `npm run build` type-checks and builds the site, then prerenders route metadata; `node scripts/verify-prerender-meta.mjs` validates the generated metadata.

## Migrations and production

Run `python -m app.migrate` before starting the API. The container entrypoints do this automatically, and application startup verifies the schema before serving traffic. For an existing unversioned database, the runner checks table and column names against the frozen baseline before adopting it. Back up the database and rehearse upgrades on a production clone before deployment.

Production startup requires a unique `PEGTECH_JWT_SECRET` (at least 32 characters) and `PEGTECH_ADMIN_PASSWORD` (at least 16 characters). Demo seeding is rejected in production. Set `PEGTECH_BUSINESS_TIME_ZONE` and `PEGTECH_INTAKE_NOTIFICATION_EMAIL` to the intended operational values. If inbound WhatsApp webhooks are enabled with `WHATSAPP_VERIFY_TOKEN`, configure `WHATSAPP_APP_SECRET`; unsigned production webhook payloads are rejected. CI validates API/migration tests and the frontend production build; deployment remains a separate step.
