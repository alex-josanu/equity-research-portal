from __future__ import annotations

import os
import queue
import threading
import time
from typing import Any, Callable, Dict, Generator, Optional, TypeVar

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

load_dotenv()

T = TypeVar("T")

DB_CONNECT_TIMEOUT_SECONDS = 8
DB_INIT_TIMEOUT_SECONDS = 8.0
DB_QUERY_TIMEOUT_SECONDS = 10.0

_db_lock = threading.Lock()
_engine: Optional[Engine] = None
_session_local: Optional[sessionmaker[Session]] = None
_db_initialized = False


class DatabaseTimeoutError(TimeoutError):
    """Raised when a database init or query operation exceeds its timeout."""


def run_with_timeout(
    fn: Callable[[], T],
    timeout_seconds: float,
    label: str = "operation",
) -> T:
    """
    Execute fn in a daemon thread and return immediately on timeout.
    Avoids ThreadPoolExecutor context-manager hangs where shutdown(wait=True)
    blocks until a stalled network/DB call exits.
    """
    result_queue: queue.Queue[tuple[bool, Any]] = queue.Queue(maxsize=1)

    def _worker() -> None:
        try:
            result_queue.put((True, fn()))
        except BaseException as exc:  # noqa: BLE001
            result_queue.put((False, exc))

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    try:
        ok, payload = result_queue.get(timeout=timeout_seconds)
    except queue.Empty as exc:
        raise DatabaseTimeoutError(
            f"{label} timed out after {timeout_seconds:.1f}s"
        ) from exc

    if ok:
        return payload
    raise payload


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
        # Keep connect_args free of libpq `options` for Neon PgBouncer compatibility.
        kwargs["poolclass"] = NullPool
        kwargs["connect_args"] = {
            "connect_timeout": DB_CONNECT_TIMEOUT_SECONDS,
            "keepalives": 1,
            "keepalives_idle": 30,
        }
    else:
        kwargs["pool_size"] = 2
        kwargs["max_overflow"] = 3
        kwargs["pool_recycle"] = 300
        kwargs["connect_args"] = {
            "connect_timeout": DB_CONNECT_TIMEOUT_SECONDS,
            "keepalives": 1,
            "keepalives_idle": 30,
        }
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


def _ensure_tables() -> None:
    import models  # noqa: F401

    engine = get_engine()
    # Fast-path: check if the table already exists with a lightweight SELECT to avoid
    # unnecessary pg_catalog introspection and DDL locks on Neon cold starts.
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM reports LIMIT 1"))
            return
    except Exception:
        # Table may not exist yet (or SQLite just initialized); fall back to guarded create_all.
        pass

    is_pg = get_database_url().startswith("postgresql")
    if is_pg:
        with engine.begin() as conn:
            try:
                conn.execute(text("SET LOCAL statement_timeout = 7000"))
                conn.execute(text("SET LOCAL lock_timeout = 5000"))
            except Exception:
                # Some transaction poolers may restrict SET LOCAL; continue safely.
                pass
            Base.metadata.create_all(bind=conn)
    else:
        Base.metadata.create_all(bind=engine)


def init_db() -> None:
    """Lazily verify/create database tables once per process/container with a hard timeout."""
    global _db_initialized
    if _db_initialized:
        return
    with _db_lock:
        if _db_initialized:
            return
        start = time.perf_counter()
        try:
            run_with_timeout(
                _ensure_tables,
                timeout_seconds=DB_INIT_TIMEOUT_SECONDS,
                label="Database initialization (create_all)",
            )
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            setattr(exc, "elapsed_ms", elapsed_ms)
            raise
        _db_initialized = True


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session per request."""
    init_db()
    db = get_session_local()()
    try:
        yield db
    finally:
        db.close()
