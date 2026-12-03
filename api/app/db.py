"""
Database engine and sessions for SQLAlchemy 2.x.

Schema changes are managed by Alembic (app.migrate), not performed during
application startup. Startup only validates that the database is at the
expected schema before serving requests.
"""
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import DATABASE_URL as _RAW_DATABASE_URL


def _normalize_database_url(url: str) -> str:
    """Normalize Railway/Heroku postgres URLs to the psycopg2 SQLAlchemy dialect."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


DATABASE_URL = _normalize_database_url(_RAW_DATABASE_URL)
in_memory = DATABASE_URL in ("sqlite:///:memory:", "sqlite://")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {
    "connect_timeout": 10,
    "options": "-c lock_timeout=8000 -c statement_timeout=30000",
}
pool_args = {"poolclass": StaticPool} if in_memory else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True, **pool_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

print(f"db: engine ready on {DATABASE_URL.split('://')[0]}://...", flush=True)


class Base(DeclarativeBase):
    pass


def assert_schema_ready() -> None:
    """Fail startup if Alembic migrations have not prepared the current schema."""
    from app import models  # noqa: F401 — register all model tables in metadata

    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    missing: list[str] = []
    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            missing.append(f"missing table {table.name}")
            continue
        existing_columns = {column["name"] for column in inspector.get_columns(table.name)}
        missing_columns = sorted({column.name for column in table.columns} - existing_columns)
        if missing_columns:
            missing.append(f"{table.name} missing columns: {', '.join(missing_columns)}")
    if missing:
        details = "\n  - ".join(missing)
        raise RuntimeError(
            "Database schema is not ready. Run `python -m app.migrate` before starting the API:\n  - "
            + details
        )


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
