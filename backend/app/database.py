"""Database engine and session management.

Defaults to a local SQLite file so the project runs with zero infrastructure,
but any SQLAlchemy URL works (e.g. PostgreSQL via `postgresql+psycopg://...`).
"""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

from pathlib import Path

settings = get_settings()

if settings.is_sqlite:
    # Ensure parent directory exists for file-based SQLite database URLs
    url_str = settings.database_url
    for prefix in ("sqlite:///", "sqlite:////"):
        if url_str.startswith(prefix):
            raw_path = url_str[len(prefix):]
            if raw_path and not raw_path.startswith(":memory:"):
                try:
                    Path(raw_path).parent.mkdir(parents=True, exist_ok=True)
                except Exception:
                    pass
            break

_connect_args = {"check_same_thread": False} if settings.is_sqlite else {}

engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
    future=True,
)

if settings.is_sqlite:

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record):  # pragma: no cover - infra glue
        """WAL + foreign keys make SQLite safe for concurrent request threads."""
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a request-scoped session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
