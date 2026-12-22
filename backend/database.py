from __future__ import annotations

import logging
import os
import queue
import threading
import time
from typing import Any, Callable, Dict, Generator, Optional, TypeVar
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

load_dotenv()

logger = logging.getLogger(__name__)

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


def should_auto_create_tables() -> bool:
    """
    Control whether get_db() runs Base.metadata.create_all() automatically.
    Defaults to False on Vercel serverless to avoid blocking request paths on Neon DDL/checks,
    and True locally for zero-config SQLite development.
    Override explicitly via AUTO_CREATE_TABLES=true|false.
    """
    raw = (os.getenv("AUTO_CREATE_TABLES") or "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return not is_serverless()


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


def describe_database_target(database_url: Optional[str] = None) -> Dict[str, Any]:
    """Return non-secret connection details (scheme, host, port, db, sslmode) for diagnostics."""
    url = database_url if database_url is not None else get_database_url()
    if url.startswith("sqlite"):
        return {"scheme": "sqlite", "host": "local", "database": url.split("sqlite:///")[-1]}
    try:
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        return {
            "scheme": parsed.scheme,
            "host": parsed.hostname,
            "port": parsed.port,
            "database": parsed.path.lstrip("/") or None,
            "sslmode": query.get("sslmode", [None])[0],
        }
    except Exception:
        return {"scheme": "unknown", "host": "unparseable"}


def attach_db_diagnostics(exc: BaseException, elapsed_ms: Optional[int] = None) -> BaseException:
    """Attach safe connection metadata (no credentials) and elapsed_ms to DB exceptions."""
    target = describe_database_target()
    setattr(exc, "db_target", target)
    if elapsed_ms is not None:
        setattr(exc, "elapsed_ms", elapsed_ms)
    orig = getattr(exc, "orig", None)
    if orig is not None:
        setattr(exc, "orig_type", type(orig).__name__)
    logger.warning(
        "Database error (%s) target=%s elapsed_ms=%s: %s",
        type(exc).__name__,
        target,
        elapsed_ms,
        exc,
    )
    return exc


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


def _is_missing_table_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    orig_name = type(getattr(exc, "orig", exc)).__name__.lower()
    return (
        "undefinedtable" in orig_name
        or "does not exist" in msg
        or "no such table" in msg
    )


def _ensure_tables() -> None:
    import models  # noqa: F401

    engine = get_engine()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1 FROM reports LIMIT 1"))
            return
    except Exception as exc:
        if not _is_missing_table_error(exc):
            # Surface real DNS/SSL/auth/network errors instead of masking them with create_all().
            raise

    is_pg = get_database_url().startswith("postgresql")
    if is_pg:
        with engine.begin() as conn:
            try:
                conn.execute(text("SET LOCAL statement_timeout = 7000"))
                conn.execute(text("SET LOCAL lock_timeout = 5000"))
            except Exception:
                pass
            Base.metadata.create_all(bind=conn)
    else:
        Base.metadata.create_all(bind=engine)


def init_db() -> None:
    """Create database tables once per process/container with a hard timeout."""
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
            attach_db_diagnostics(exc, elapsed_ms=elapsed_ms)
            raise
        _db_initialized = True


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session per request."""
    if should_auto_create_tables():
        init_db()
    db = get_session_local()()
    try:
        yield db
    finally:
        db.close()
