from __future__ import annotations

import math
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ai_analyst import AIAnalystError, generate_ai_commentary
from database import get_db, init_db
from financial_engine import (
    InvalidTickerError,
    TickerNotFoundError,
    fetch_and_calculate_financials,
    normalize_ticker,
)
from models import Report, utc_now
from schemas import (
    AICommentarySchema,
    FinancialDataPayload,
    GenerateReportRequest,
    ReportDetailResponse,
    ReportSummaryResponse,
)

load_dotenv()

REFRESH_COOLDOWN_SECONDS = 600  # 10 minutes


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


def serialize_report_detail(report: Report, cached: bool) -> ReportDetailResponse:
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
    db: Session,
    existing: Optional[Report] = None,
) -> Report:
    try:
        financial_data = fetch_and_calculate_financials(ticker)
    except InvalidTickerError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TickerNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    try:
        commentary = generate_ai_commentary(financial_data)
    except AIAnalystError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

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
    init_db()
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


@app.get("/api/health")
def health_check():
    return {"status": "ok"}


@app.get("/api/reports", response_model=List[ReportSummaryResponse])
def list_reports(
    q: Optional[str] = Query(default=None, description="Search by ticker or company name"),
    sector: Optional[str] = Query(default=None, description="Filter by sector"),
    rating: Optional[str] = Query(default=None, description="Filter by BUY, HOLD, or SELL"),
    db: Session = Depends(get_db),
):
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

    reports = query.order_by(Report.last_refreshed_at.desc()).all()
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
    db: Session = Depends(get_db),
):
    try:
        clean_ticker = normalize_ticker(ticker)
    except InvalidTickerError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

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
    db: Session = Depends(get_db),
):
    try:
        clean_ticker = normalize_ticker(payload.ticker)
    except InvalidTickerError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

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
    db: Session = Depends(get_db),
):
    try:
        clean_ticker = normalize_ticker(ticker)
    except InvalidTickerError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    existing = db.query(Report).filter(Report.ticker == clean_ticker).first()
    if existing is not None:
        remaining = compute_cooldown_remaining(existing.last_refreshed_at)
        if remaining > 0:
            return _cooldown_response(remaining)

    report = _generate_and_persist_report(clean_ticker, db, existing=existing)
    return serialize_report_detail(report, cached=False)
