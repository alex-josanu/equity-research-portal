from __future__ import annotations

import os
from typing import Any, Dict, Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

load_dotenv()


def is_serverless() -> bool:
    """Detect Vercel serverless runtime."""
    return bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))


def get_database_url() -> str:
    """Resolve DATABASE_URL with postgres:// normalization and SQLite local fallback."""
    raw_url = (os.getenv("DATABASE_URL") or "").strip()
    if not raw_url:
        if is_serverless():
            # Vercel's filesystem is read-only outside /tmp.
            return "sqlite:////tmp/research.db"
        return "sqlite:///./research.db"
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql://", 1)
    return raw_url


def build_engine_kwargs(database_url: str, serverless: bool) -> Dict[str, Any]:
    """Configure SQLAlchemy engine options safely for SQLite, standard Postgres, and serverless."""
    kwargs: Dict[str, Any] = {"pool_pre_ping": True}
    if database_url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    elif serverless:
        # Avoid stale/exhausted connections across frozen serverless invocations.
        kwargs["poolclass"] = NullPool
    else:
        kwargs["pool_size"] = 2
        kwargs["max_overflow"] = 3
        kwargs["pool_recycle"] = 300
    return kwargs


DATABASE_URL = get_database_url()
engine = create_engine(DATABASE_URL, **build_engine_kwargs(DATABASE_URL, is_serverless()))
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    """Create database tables if they do not exist."""
    import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
