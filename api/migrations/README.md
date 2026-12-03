# Database migrations

The API no longer changes the schema during application startup. Containers run `python -m app.migrate` before Uvicorn; `main.py` then verifies the migrated schema and fails fast if tables or columns are missing.

Revision `7ca5f4cddb99` adds the first-party conversion-event table. Events are sent only after website analytics consent, contain no contact details or message text, and use a hash of a random per-tab identifier. `SITE_ANALYTICS_RETENTION_DAYS` defaults to 30 (allowed range 1–365); expired events are periodically deleted and also pruned when analytics are written or read.

## First rollout to an existing database

The first revision (`4f3b08cfc37a`) is a frozen baseline of the schema represented by the application before Alembic was adopted. The preflight runner behaves as follows:

- **Fresh database:** applies the baseline migration to create tables.
- **Existing unversioned database:** checks for every baseline table/column in `baseline_schema.json`, then stamps the baseline without changing application data and applies newer revisions.
- **Observed legacy extras:** the Railway database also has the historical tables `preview_sites`, `sends`, and `users`, plus extra columns on `campaigns`, `leads`, `niches`, and `templates`. Adoption tolerates only those exact names when extra columns are nullable, have no default, and are not generated/identity columns. These objects are not altered or dropped; other unexpected tables/columns still block adoption.
- **Schema drift:** missing baseline tables/columns or any unapproved differences stop startup before stamping or changing the database. Back up the database, prepare and review a specific migration, then retry. Do not work around this by stamping blindly.
- **Already versioned database:** applies pending revisions normally.

Before the first production rollout, take a database backup and run this migration command against a production clone/snapshot. This repository review did not connect to or inspect the live database.

## Adding a future schema change

1. Change the SQLAlchemy model.
2. Generate a revision against a disposable database, for example:
   `DATABASE_URL=sqlite:////tmp/pegtech-migration-dev.sqlite PYTHONPATH=. .venv/bin/alembic -c alembic.ini revision --autogenerate -m "describe change"`
3. Review and edit the generated migration. Autogeneration is a starting point, not approval.
4. Test `upgrade` on a fresh database and on a copy of a database at the previous revision. Add a downgrade only when it is safe and reversible.
5. Keep `baseline_schema.json` and the initial revision frozen; do not regenerate the baseline for later model changes.

The initial baseline downgrade is intentionally blocked because dropping all application tables would destroy data. Restore a tested backup for a full rollback, or write a forward repair migration.
