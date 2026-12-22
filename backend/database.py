from __future__ import annotations

import os
import threading
from typing import Any, Dict, Generator, Optional

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

load_dotenv()

_db_lock = threading.Lock()
_engine: Optional[Engine] = None
_session_local: Optional[sessionmaker[Session]] = None
_db_initialized = False


def is_serverless() -> bool:
    """Detect Vercel serverless runtime."""
    return bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))


def get_database_url() -> str:
    """Resolve DATABASE_URL with postgres:// normalization and SQLite local fallback."""
    raw_url = (os.getenv("DATABASE_URL") or "").strip().strip('"').strip("'")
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
        kwargs["connect_args"] = {"connect_timeout": 10}
    else:
        kwargs["pool_size"] = 2
        kwargs["max_overflow"] = 3
        kwargs["pool_recycle"] = 300
        kwargs["connect_args"] = {"connect_timeout": 10}
    return kwargs


class Base(DeclarativeBase):
    pass


def get_engine() -> Engine:
    """Lazily create the SQLAlchemy engine so imports never touch Postgres or disk."""
    global _engine
    if _engine is None:
        with _db_lock:
            if _engine is None:
                db_url = get_database_url()
                _engine = create_engine(
                    db_url, **build_engine_kwargs(db_url, is_serverless())
                )
    return _engine


def get_session_local() -> sessionmaker[Session]:
    """Lazily create the sessionmaker bound to the active engine."""
    global _session_local
    if _session_local is None:
        with _db_lock:
            if _session_local is None:
                _session_local = sessionmaker(
                    autocommit=False, autoflush=False, bind=get_engine()
                )
    return _session_local


def init_db() -> None:
    """Lazily create database tables once per process/container."""
    global _db_initialized
    if _db_initialized:
        return
    with _db_lock:
        if _db_initialized:
            return
        import models  # noqa: F401

        Base.metadata.create_all(bind=get_engine())
        _db_initialized = True


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session per request."""
    init_db()
    db = get_session_local()()
    try:
        yield db
    finally:
        db.close()
