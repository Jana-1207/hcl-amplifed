"""Minimal forward migrations.

`Base.metadata.create_all` adds new *tables* but never new *columns*, so a
database created before a column existed would fail at query time with a
confusing error. Rather than take on Alembic for a prototype, this applies the
handful of additive column changes idempotently at startup.

Only additive, nullable columns belong here. Anything that needs a backfill or
a type change warrants a real migration tool.
"""

from __future__ import annotations

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

logger = logging.getLogger(__name__)

# (table, column, DDL type) - must be nullable so existing rows stay valid.
ADDITIVE_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("learners", "user_id", "VARCHAR(64)"),
)


def ensure_schema(engine: Engine) -> list[str]:
    """Add any missing additive columns. Returns what was applied."""
    inspector = inspect(engine)
    applied: list[str] = []

    for table, column, ddl_type in ADDITIVE_COLUMNS:
        if not inspector.has_table(table):
            continue  # create_all will build it with the column already present
        existing = {c["name"] for c in inspector.get_columns(table)}
        if column in existing:
            continue
        with engine.begin() as connection:
            connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl_type}"))
        applied.append(f"{table}.{column}")
        logger.info("Schema updated: added %s.%s", table, column)

    return applied
