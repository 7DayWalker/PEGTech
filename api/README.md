# PEGTech — Backend API

FastAPI backend for PEGTech's agency platform and public website.

## Structure

```text
api/
  app/
    main.py             FastAPI entrypoint, required routers, liveness/readiness, SPA serving
    config.py           Runtime configuration and production checks
    db.py               SQLAlchemy engine, sessions, and schema readiness check
    models.py           SQLAlchemy ORM models
    schemas.py          Pydantic request/response schemas
    security.py         Password hashing and JWT utilities
    security_routes.py  Cookie-based login, session probe, and logout
    notification_outbox.py  Durable public-intake email delivery
    conversion_analytics.py Consent-based event retention
    migrate.py          Alembic upgrade and guarded legacy-database adoption
    services.py         Domain logic, booking availability, and estimate calculation
    routers/            Public flows and staff/client operations
    migrations/         Frozen baseline and versioned schema changes
    seed.py             Optional demo data for non-production use
  requirements.txt
  Dockerfile
  railway.toml
```

## Public and staff flows

- **AI-assisted customer service:** Answers visitor questions and records escalations for offline staff follow-up. The chat does not provide a live human handoff or response-time guarantee.
- **Discovery-call requests:** Availability is checked against the configured business timezone and persisted booking slots. A requested time is not a confirmed appointment; the receipt notes whether the email service accepted a request receipt, not whether it reached the inbox.
- **Intake inbox:** Staff can review enquiries and applications, assign an owner, update status, and manually record the first human response.
- **Revenue-Leak Estimate:** A deterministic, range-based calculator with disclosed assumptions; it is not an AI forecast or measurement of actual business data.
- **Optional conversion analytics:** First-party, consent-based event records with configurable retention.

## Database and deployment

The schema is managed by Alembic. The container entrypoint runs `python -m app.migrate` before Uvicorn starts; application startup verifies the migrated schema and fails if required tables or columns or routers are missing. `/api/health/live` reports process liveness without checking dependencies; `/api/health` reports readiness only while the database answers. For an existing unversioned database, the migration runner validates the frozen baseline before stamping it. Back up and rehearse migrations on a production clone before deployment.

Set a unique `PEGTECH_JWT_SECRET` (at least 32 characters) and a unique `PEGTECH_ADMIN_PASSWORD` (at least 16 characters) in production. Do not enable demo seeding in production. Configure the business timezone with `PEGTECH_BUSINESS_TIME_ZONE` and the intake email destination with `PEGTECH_INTAKE_NOTIFICATION_EMAIL`. If the Meta WhatsApp webhook is enabled with `WHATSAPP_VERIFY_TOKEN`, production also requires `WHATSAPP_APP_SECRET`; unsigned webhook payloads are rejected.
