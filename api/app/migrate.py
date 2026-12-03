"""Run versioned schema migrations, safely adopting an existing unversioned DB."""
import json
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.db import DATABASE_URL, engine

ROOT = Path(__file__).resolve().parents[1]
BASELINE_REVISION = "4f3b08cfc37a"
BASELINE_SCHEMA_PATH = ROOT / "migrations" / "baseline_schema.json"


def _alembic_config() -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", DATABASE_URL.replace("%", "%%"))
    return cfg


def _validate_existing_baseline(inspector) -> list[str]:
    baseline = json.loads(BASELINE_SCHEMA_PATH.read_text(encoding="utf-8"))
    expected_tables = set(baseline)
    existing_tables = set(inspector.get_table_names()) - {"alembic_version"}
    problems: list[str] = []

    for table_name in sorted(expected_tables - existing_tables):
        problems.append(f"missing table {table_name}")
    for table_name in sorted(existing_tables - expected_tables):
        problems.append(f"unexpected table {table_name}")

    for table_name in sorted(expected_tables & existing_tables):
        expected_columns = set(baseline[table_name])
        actual_columns = {column["name"] for column in inspector.get_columns(table_name)}
        missing_columns = sorted(expected_columns - actual_columns)
        unexpected_columns = sorted(actual_columns - expected_columns)
        if missing_columns:
            problems.append(f"{table_name} missing columns: {', '.join(missing_columns)}")
        if unexpected_columns:
            problems.append(f"{table_name} has unexpected columns: {', '.join(unexpected_columns)}")
    return problems


def run() -> None:
    """Upgrade a fresh database or adopt a verified existing baseline.

    Existing unversioned databases are never altered by this adoption step:
    their tables/columns are checked against the frozen baseline snapshot and
    then stamped. Drift blocks startup with a diagnostic so it can be fixed in
    a reviewed, backed-up migration rather than best-effort DDL.
    """
    cfg = _alembic_config()
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    business_tables = tables - {"alembic_version"}

    if not business_tables:
        command.upgrade(cfg, "head")
        return

    if "alembic_version" not in tables:
        problems = _validate_existing_baseline(inspector)
        if problems:
            detail = "\n  - ".join(problems)
            raise RuntimeError(
                "Existing database does not match the frozen Alembic baseline; no schema was changed. "
                "Back up the database and add a reviewed migration before deploying:\n  - " + detail
            )
        command.stamp(cfg, BASELINE_REVISION)

    command.upgrade(cfg, "head")


if __name__ == "__main__":
    run()
