from __future__ import annotations

import logging
import math
import os
import queue
import re
import sys
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, List, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from schemas import (
    AICommentarySchema,
    FinancialDataPayload,
    GenerateReportRequest,
    ReportDetailResponse,
    ReportSummaryResponse,
)

load_dotenv()

logger = logging.getLogger(__name__)

REFRESH_COOLDOWN_SECONDS = 600  # 10 minutes
DB_QUERY_TIMEOUT_SECONDS = 5.0
_TICKER_PATTERN = re.compile(r"^[A-Z0-9.\-\^]{1,12}$")


def _run_with_timeout(fn, timeout_seconds: float, label: str = "operation"):
    result_queue: queue.Queue = queue.Queue(maxsize=1)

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
        raise TimeoutError(f"{label} timed out after {timeout_seconds:.1f}s") from exc

    if ok:
        return payload
    raise payload


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_ticker_fast(raw_ticker: str) -> str:
    clean = (raw_ticker or "").strip().upper()
    if not clean or not _TICKER_PATTERN.match(clean):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid ticker symbol '{raw_ticker}'. Use 1-12 alphanumeric characters.",
        )
    return clean


# Lazy wrappers keep module import lightweight so Vercel cold boots & /api/health
# never touch SQLAlchemy, Postgres, yfinance, pandas, or google-genai.
def init_db() -> None:
    from database import init_db as _init_db

    _init_db()


def get_db():
    from database import get_db as _get_db

    yield from _get_db()


def fetch_and_calculate_financials(ticker: str) -> FinancialDataPayload:
    from financial_engine import fetch_and_calculate_financials as _fetch

    return _fetch(ticker)


def generate_ai_commentary(financial_data: FinancialDataPayload) -> AICommentarySchema:
    from ai_analyst import generate_ai_commentary as _gen

    return _gen(financial_data)


def get_allowed_origins() -> List[str]:
    raw = os.getenv("FRONTEND_URL", "http://localhost:3000")
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    return origins or ["http://localhost:3000"]


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_cooldown_remaining(last_refreshed_at: datetime, now: Optional[datetime] = None) -> int:
    current = now or utc_now()
    elapsed = (current - ensure_utc(last_refreshed_at)).total_seconds()
    remaining = REFRESH_COOLDOWN_SECONDS - elapsed
    if remaining <= 0:
        return 0
    return int(math.ceil(remaining))


def serialize_report_detail(report: Any, cached: bool) -> ReportDetailResponse:
    return ReportDetailResponse(
        ticker=report.ticker,
        company_name=report.company_name,
        exchange=report.exchange,
        sector=report.sector,
        industry=report.industry,
        rating=report.rating,
        conviction=report.conviction,
        current_price=report.current_price,
        target_price=report.target_price,
        implied_upside_pct=report.implied_upside_pct,
        currency=report.currency,
        created_at=ensure_utc(report.created_at),
        updated_at=ensure_utc(report.updated_at),
        last_refreshed_at=ensure_utc(report.last_refreshed_at),
        financial_data=FinancialDataPayload.model_validate(report.financial_data),
        ai_commentary=AICommentarySchema.model_validate(report.ai_commentary),
        cached=cached,
        cooldown_remaining_seconds=compute_cooldown_remaining(report.last_refreshed_at),
    )


def _generate_and_persist_report(
    ticker: str,
    db: Any,
    existing: Optional[Any] = None,
) -> Any:
    try:
        financial_data = fetch_and_calculate_financials(ticker)
    except Exception as exc:
        if type(exc).__name__ == "InvalidTickerError":
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if type(exc).__name__ == "TickerNotFoundError":
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        if type(exc).__name__ == "DataSourceTimeoutError":
            raise HTTPException(status_code=504, detail=str(exc)) from exc
        raise

    try:
        commentary = generate_ai_commentary(financial_data)
    except Exception as exc:
        if type(exc).__name__ == "AIAnalystError":
            status_code = getattr(exc, "status_code", 502)
            raise HTTPException(status_code=status_code, detail=str(exc)) from exc
        raise

    from models import Report

    now = utc_now()
    if existing is None:
        report = Report(
            ticker=financial_data.ticker,
            company_name=financial_data.company_name,
            exchange=financial_data.exchange,
            sector=financial_data.sector,
            industry=financial_data.industry,
            rating=commentary.rating,
            conviction=commentary.conviction,
            current_price=financial_data.metrics.current_price,
            target_price=financial_data.valuation.target_price,
            implied_upside_pct=financial_data.valuation.implied_upside_pct,
            currency=financial_data.metrics.currency,
            financial_data=financial_data.model_dump(mode="json"),
            ai_commentary=commentary.model_dump(mode="json"),
            created_at=now,
            updated_at=now,
            last_refreshed_at=now,
        )
        db.add(report)
    else:
        existing.company_name = financial_data.company_name
        existing.exchange = financial_data.exchange
        existing.sector = financial_data.sector
        existing.industry = financial_data.industry
        existing.rating = commentary.rating
        existing.conviction = commentary.conviction
        existing.current_price = financial_data.metrics.current_price
        existing.target_price = financial_data.valuation.target_price
        existing.implied_upside_pct = financial_data.valuation.implied_upside_pct
        existing.currency = financial_data.metrics.currency
        existing.financial_data = financial_data.model_dump(mode="json")
        existing.ai_commentary = commentary.model_dump(mode="json")
        existing.updated_at = now
        existing.last_refreshed_at = now
        report = existing

    db.commit()
    db.refresh(report)
    return report


def _cooldown_response(remaining: int) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={
            "detail": (
                f"Refresh cooldown active. Please wait {remaining} seconds "
                "before refreshing this report again."
            ),
            "cooldown_remaining_seconds": remaining,
        },
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Do not fail ASGI startup on DB issues; table creation happens lazily on first DB request.
    yield


app = FastAPI(
    title="AI Equity Research Portal API",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request, exc: Exception):
    """Return structured JSON diagnostics instead of an opaque FUNCTION_INVOCATION_FAILED."""
    logger.exception("Unhandled backend exception: %s", exc)
    is_timeout = isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower()
    content: dict[str, Any] = {
        "detail": f"{type(exc).__name__}: {exc}",
        "error_type": type(exc).__name__,
        "message": str(exc),
    }
    for attr in ("elapsed_ms", "db_target", "orig_type"):
        val = getattr(exc, attr, None)
        if val is not None:
            content[attr] = val
    return JSONResponse(
        status_code=503 if is_timeout else 500,
        content=content,
    )


@app.get("/api/health")
def health_check():
    """Lightweight health check that never touches the database, yfinance, or Gemini."""
    return {
        "status": "ok",
        "python": sys.version.split()[0],
        "vercel": bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV")),
        "database_url_configured": bool((os.getenv("DATABASE_URL") or "").strip()),
        "gemini_api_key_configured": bool((os.getenv("GEMINI_API_KEY") or "").strip()),
    }


@app.get("/api/reports", response_model=List[ReportSummaryResponse])
def list_reports(
    q: Optional[str] = Query(default=None, description="Search by ticker or company name"),
    sector: Optional[str] = Query(default=None, description="Filter by sector"),
    rating: Optional[str] = Query(default=None, description="Filter by BUY, HOLD, or SELL"),
):
    started = time.perf_counter()

    def _query_reports():
        from sqlalchemy import or_
        from models import Report

        db_provider = app.dependency_overrides.get(get_db, get_db)
        db_gen = db_provider()
        db = next(db_gen)
        try:
            query = db.query(Report)
            if q and q.strip():
                pattern = f"%{q.strip()}%"
                query = query.filter(
                    or_(Report.ticker.ilike(pattern), Report.company_name.ilike(pattern))
                )
            if sector and sector.strip() and sector.strip().lower() != "all":
                query = query.filter(Report.sector == sector.strip())
            if rating and rating.strip() and rating.strip().upper() != "ALL":
                query = query.filter(Report.rating == rating.strip().upper())

            return query.order_by(Report.last_refreshed_at.desc()).all()
        finally:
            try:
                next(db_gen)
            except StopIteration:
                pass

    try:
        reports = _run_with_timeout(
            _query_reports,
            timeout_seconds=DB_QUERY_TIMEOUT_SECONDS,
            label="GET /api/reports database query",
        )
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        is_timeout = isinstance(exc, TimeoutError) or "timeout" in type(exc).__name__.lower()
        content: dict[str, Any] = {
            "detail": f"{type(exc).__name__}: {exc}",
            "error_type": type(exc).__name__,
            "message": str(exc),
            "elapsed_ms": elapsed_ms,
        }
        try:
            from database import describe_database_target

            content["db_target"] = describe_database_target()
        except Exception:
            pass
        orig = getattr(exc, "orig", None)
        if orig is not None:
            content["orig_type"] = type(orig).__name__
        return JSONResponse(
            status_code=503 if is_timeout else 500,
            content=content,
        )

    return [
        ReportSummaryResponse(
            ticker=r.ticker,
            company_name=r.company_name,
            exchange=r.exchange,
            sector=r.sector,
            industry=r.industry,
            rating=r.rating,
            conviction=r.conviction,
            current_price=r.current_price,
            target_price=r.target_price,
            implied_upside_pct=r.implied_upside_pct,
            currency=r.currency,
            created_at=ensure_utc(r.created_at),
            updated_at=ensure_utc(r.updated_at),
            last_refreshed_at=ensure_utc(r.last_refreshed_at),
        )
        for r in reports
    ]


@app.get("/api/reports/{ticker}", response_model=ReportDetailResponse)
def get_report(
    ticker: str,
    refresh: bool = Query(default=False),
    db: Any = Depends(get_db),
):
    from models import Report

    clean_ticker = _normalize_ticker_fast(ticker)
    existing = db.query(Report).filter(Report.ticker == clean_ticker).first()

    # Database-first cache hit
    if existing is not None and not refresh:
        return serialize_report_detail(existing, cached=True)

    # Enforce cooldown on explicit refresh
    if existing is not None and refresh:
        remaining = compute_cooldown_remaining(existing.last_refreshed_at)
        if remaining > 0:
            return _cooldown_response(remaining)

    report = _generate_and_persist_report(clean_ticker, db, existing=existing)
    return serialize_report_detail(report, cached=False)


@app.post("/api/reports/generate", response_model=ReportDetailResponse)
def generate_report(
    payload: GenerateReportRequest,
    db: Any = Depends(get_db),
):
    from models import Report

    clean_ticker = _normalize_ticker_fast(payload.ticker)
    existing = db.query(Report).filter(Report.ticker == clean_ticker).first()

    # Database-first check
    if existing is not None and not payload.refresh:
        return serialize_report_detail(existing, cached=True)

    if existing is not None and payload.refresh:
        remaining = compute_cooldown_remaining(existing.last_refreshed_at)
        if remaining > 0:
            return _cooldown_response(remaining)

    report = _generate_and_persist_report(clean_ticker, db, existing=existing)
    return serialize_report_detail(report, cached=False)


@app.post("/api/reports/{ticker}/refresh", response_model=ReportDetailResponse)
def refresh_report(
    ticker: str,
    db: Any = Depends(get_db),
):
    from models import Report

    clean_ticker = _normalize_ticker_fast(ticker)
    existing = db.query(Report).filter(Report.ticker == clean_ticker).first()
    if existing is not None:
        remaining = compute_cooldown_remaining(existing.last_refreshed_at)
        if remaining > 0:
            return _cooldown_response(remaining)

    report = _generate_and_persist_report(clean_ticker, db, existing=existing)
    return serialize_report_detail(report, cached=False)
