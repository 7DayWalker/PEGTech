import os
import sqlite3
import subprocess
import sys
from pathlib import Path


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

    assert row == (481, "Preserved Visitor", "preserve@example.com", "Keep this record", "new")
    assert revision == ("1662a4f102f3",)
    assert "site_conversion_events" in table_names
    assert "notification_outbox" in table_names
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

    assert revision == ("1662a4f102f3",)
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
