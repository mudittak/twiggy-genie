"""Database connection. Everything that talks to the database starts here."""

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase

# .env lives in the repo root, two levels above backend/app/.
load_dotenv(Path(__file__).resolve().parents[2] / ".env")


class Base(DeclarativeBase):
    """Parent class of every table. SQLAlchemy collects the tables here."""


def normalize_url(url: str) -> str:
    """Neon gives 'postgresql://...'; tell SQLAlchemy to use the psycopg 3 driver."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def make_engine(url: str | None = None) -> Engine:
    url = url or os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")

    # pool_pre_ping: Neon's free tier sleeps when idle, so check a connection before using it.
    engine = create_engine(normalize_url(url), pool_pre_ping=True)

    if engine.dialect.name == "sqlite":
        # SQLite ignores foreign keys unless asked; Postgres always enforces them.
        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(connection, _record):
            connection.execute("PRAGMA foreign_keys=ON")

    return engine
