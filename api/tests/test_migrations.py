import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

from sqlalchemy.dialects import postgresql


API_ROOT = Path(__file__).resolve().parents[1]
BASELINE_REVISION = "4f3b08cfc37a"


def _database_url(path: Path) -> str:
    return f"sqlite:///{path}"


def _run_migrations(path: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["DATABASE_URL"] = _database_url(path)
    env["PYTHONPATH"] = str(API_ROOT)
    return subprocess.run(
        [sys.executable, "-m", "app.migrate"],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _run_baseline_upgrade(path: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["DATABASE_URL"] = _database_url(path)
    env["PYTHONPATH"] = str(API_ROOT)
    return subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", BASELINE_REVISION],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _upgrade_to_revision(path: Path, revision: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["DATABASE_URL"] = _database_url(path)
    env["PYTHONPATH"] = str(API_ROOT)
    return subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", revision],
        cwd=API_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_migration_rejects_schema_drift_without_stamping_or_repairing(tmp_path):
    db_path = tmp_path / "drifted.sqlite"
    initialized = _run_migrations(db_path)
    assert initialized.returncode == 0, initialized.stderr

    with sqlite3.connect(db_path) as connection:
        connection.execute("DROP TABLE alembic_version")
        connection.execute("DROP TABLE enquiries")
        before = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

    result = _run_migrations(db_path)
    assert result.returncode != 0
    assert "Existing database does not match the frozen Alembic baseline" in result.stderr
    assert "missing table enquiries" in result.stderr

    with sqlite3.connect(db_path) as connection:
        after = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert after == before
    assert "alembic_version" not in after
    assert "enquiries" not in after


def test_migration_rejects_unexpected_unversioned_tables_and_columns(tmp_path):
    db_path = tmp_path / "unexpected-drift.sqlite"
    initialized = _run_baseline_upgrade(db_path)
    assert initialized.returncode == 0, initialized.stderr

    with sqlite3.connect(db_path) as connection:
        connection.execute("ALTER TABLE enquiries ADD COLUMN legacy_required TEXT NOT NULL DEFAULT 'legacy'")
        connection.execute("ALTER TABLE enquiries ADD COLUMN unreviewed_optional TEXT")
        connection.execute("CREATE TABLE unrelated_records (id INTEGER PRIMARY KEY)")
        connection.execute("DROP TABLE alembic_version")
        connection.commit()
        before_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(enquiries)")
        }
        before_tables = {
            row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }

    result = _run_migrations(db_path)
    assert result.returncode != 0
    assert "enquiries has unexpected columns: legacy_required, unreviewed_optional" in result.stderr
    assert "unexpected table unrelated_records" in result.stderr

    with sqlite3.connect(db_path) as connection:
        after_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(enquiries)")
        }
        after_tables = {
            row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    assert after_columns == before_columns
    assert after_tables == before_tables
    assert "alembic_version" not in after_tables


def test_matching_unversioned_schema_is_stamped_without_losing_data(tmp_path):
    db_path = tmp_path / "adoptable.sqlite"
    initialized = _run_baseline_upgrade(db_path)
    assert initialized.returncode == 0, initialized.stderr

    with sqlite3.connect(db_path) as connection:
        connection.execute(
            "INSERT INTO enquiries "
            "(id, name, email, message, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (481, "Preserved Visitor", "preserve@example.com", "Keep this record", "new", "2026-01-01 00:00:00"),
        )
        # Simulate an unversioned database exactly matching the frozen baseline.
        connection.execute("DROP TABLE alembic_version")
        connection.commit()

    adopted = _run_migrations(db_path)
    assert adopted.returncode == 0, adopted.stderr

    with sqlite3.connect(db_path) as connection:
        row = connection.execute(
            "SELECT id, name, email, message, status FROM enquiries WHERE id = ?",
            (481,),
        ).fetchone()
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        table_names = {
            item[0]
            for item in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        enquiry_columns = {item[1] for item in connection.execute("PRAGMA table_info(enquiries)")}
        application_columns = {item[1] for item in connection.execute("PRAGMA table_info(applications)")}
        discovery_run_columns = {item[1] for item in connection.execute("PRAGMA table_info(prospecting_discovery_runs)")}
        discovery_run_indexes = {item[1] for item in connection.execute("PRAGMA index_list(prospecting_discovery_runs)")}
        company_columns = {item[1] for item in connection.execute("PRAGMA table_info(prospect_companies)")}

    assert row == (481, "Preserved Visitor", "preserve@example.com", "Keep this record", "new")
    assert "worker_lease_until" in discovery_run_columns
    assert {
        "ix_prospecting_runs_source_status", "ix_prospecting_runs_staff_created_at",
        "ix_prospecting_runs_status_created", "ix_prospecting_runs_status_lease",
    }.issubset(discovery_run_indexes)
    assert revision == ("8b6c71e4d2af",)
    assert "duplicates_skipped" in discovery_run_columns
    assert {"recommended_offer", "research_confidence", "research_evidence"}.issubset(company_columns)
    assert "site_conversion_events" in table_names
    assert "notification_outbox" in table_names
    native_prospecting_tables = {
        "prospecting_sources", "prospecting_source_reviews", "prospecting_discovery_runs",
        "prospecting_source_pages", "prospects", "prospect_suppressions",
        "prospecting_segments", "prospect_companies", "prospecting_record_events",
    }
    assert native_prospecting_tables.issubset(table_names)
    assert not {"prospecting_search_batches", "prospect_enrichment_batches", "prospect_launches"} & table_names
    assert {"assignee_id", "first_response_at", "first_response_by_id"}.issubset(enquiry_columns)
    assert {"first_response_at", "first_response_by_id"}.issubset(application_columns)


def test_migration_adopts_observed_nullable_legacy_schema_without_mutating_it(tmp_path):
    db_path = tmp_path / "railway-legacy.sqlite"
    initialized = _run_baseline_upgrade(db_path)
    assert initialized.returncode == 0, initialized.stderr

    legacy_columns = {
        "campaigns": ("niche_id", "user_id"),
        "leads": ("niche_id", "preview_slug", "preview_url", "rating", "review_count", "send_status", "user_id"),
        "niches": ("user_id",),
        "templates": ("niche_id", "user_id"),
    }
    legacy_tables = ("preview_sites", "sends", "users")
    with sqlite3.connect(db_path) as connection:
        for table_name, columns in legacy_columns.items():
            for column_name in columns:
                connection.execute(f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" TEXT')
        for table_name in legacy_tables:
            connection.execute(
                f'CREATE TABLE "{table_name}" (id INTEGER PRIMARY KEY, marker TEXT NOT NULL)'
            )
        connection.execute("INSERT INTO users (id, marker) VALUES (73, 'preserve-me')")
        connection.execute("DROP TABLE alembic_version")
        connection.commit()

    adopted = _run_migrations(db_path)
    assert adopted.returncode == 0, adopted.stderr

    with sqlite3.connect(db_path) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        legacy_table_names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        legacy_user = connection.execute(
            "SELECT id, marker FROM users WHERE id = 73"
        ).fetchone()
        for table_name, columns in legacy_columns.items():
            actual_columns = {
                row[1] for row in connection.execute(f'PRAGMA table_info("{table_name}")')
            }
            assert set(columns).issubset(actual_columns)

    assert revision == ("8b6c71e4d2af",)
    native_prospecting_tables = {
        "prospecting_sources", "prospecting_source_reviews", "prospecting_discovery_runs",
        "prospecting_source_pages", "prospects", "prospect_suppressions",
        "prospecting_segments", "prospect_companies", "prospecting_record_events",
    }
    assert native_prospecting_tables.issubset(legacy_table_names)
    assert not {"prospecting_search_batches", "prospect_enrichment_batches", "prospect_launches"} & legacy_table_names
    assert set(legacy_tables).issubset(legacy_table_names)
    assert legacy_user == (73, "preserve-me")


def test_migration_rejects_known_legacy_column_if_it_is_not_nullable(tmp_path):
    db_path = tmp_path / "unsafe-known-legacy.sqlite"
    initialized = _run_baseline_upgrade(db_path)
    assert initialized.returncode == 0, initialized.stderr

    with sqlite3.connect(db_path) as connection:
        connection.execute(
            "ALTER TABLE campaigns ADD COLUMN niche_id TEXT NOT NULL DEFAULT 'legacy'"
        )
        connection.execute("DROP TABLE alembic_version")
        connection.commit()

    result = _run_migrations(db_path)
    assert result.returncode != 0
    assert "campaigns has unexpected columns: niche_id" in result.stderr

    with sqlite3.connect(db_path) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
    assert "alembic_version" not in tables


def test_segment_company_migration_seeds_icps_and_backfills_existing_people(tmp_path):
    db_path = tmp_path / "prospecting-segments.sqlite"
    initialized = _run_baseline_upgrade(db_path)
    assert initialized.returncode == 0, initialized.stderr
    prospecting_ready = _upgrade_to_revision(db_path, "c3f75f1b9a20")
    assert prospecting_ready.returncode == 0, prospecting_ready.stderr

    with sqlite3.connect(db_path) as connection:
        connection.execute(
            "INSERT INTO prospects "
            "(id, dedupe_key, full_name, email, company_name, company_domain, source_urls, source_evidence) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                801, "person-dedupe", "Existing Founder", "founder@legacy.example",
                "Legacy Services Ltd", "legacy.example", '["https://approved.example/directory/legacy"]',
                "The published listing names the business and contact.",
            ),
        )
        connection.commit()

    upgraded = _run_migrations(db_path)
    assert upgraded.returncode == 0, upgraded.stderr
    with sqlite3.connect(db_path) as connection:
        person = connection.execute(
            "SELECT company_id, company_name FROM prospects WHERE id = 801"
        ).fetchone()
        company = connection.execute(
            "SELECT company_name, company_domain, review_status, source_urls FROM prospect_companies WHERE id = ?",
            (person[0],),
        ).fetchone()
        segments = connection.execute(
            "SELECT slug, priority_rank, target_markets FROM prospecting_segments ORDER BY priority_rank, name"
        ).fetchall()
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()

    assert revision == ("8b6c71e4d2af",)
    assert person[0] is not None
    assert company[:3] == ("Legacy Services Ltd", "legacy.example", "pending")
    assert "approved.example/directory/legacy" in company[3]
    assert {row[0] for row in segments} == {
        "education-providers", "growing-startups", "sme-founders",
        "mobile-first-businesses", "smb-saas-founders", "smb-service-firms",
    }
    priority = {row[0]: row[1] for row in segments}
    assert priority["sme-founders"] == priority["smb-service-firms"] == 1
    market_json = {row[0]: row[2] for row in segments}["sme-founders"]
    assert "Port Harcourt" in market_json
    assert "English-speaking Canada" in market_json


def test_prospecting_revision_names_fit_postgresql_identifier_limit():
    migration_path = (
        API_ROOT
        / "migrations"
        / "versions"
        / "4e91ab72c6d0_automated_business_prospecting.py"
    )
    migration = migration_path.read_text(encoding="utf-8")
    names = re.findall(r'name="([^"]+)"', migration)
    names.extend(re.findall(r'(?:create|drop)_foreign_key\(\s*"([^"]+)"', migration))
    names.extend(re.findall(r'(?:create|drop)_(?:check|unique)_constraint\(\s*"([^"]+)"', migration))
    names.extend(re.findall(r'(?:create|drop)_index\(\s*"([^"]+)"', migration))

    assert names
    dialect = postgresql.dialect()
    for name in names:
        dialect.validate_identifier(name)
