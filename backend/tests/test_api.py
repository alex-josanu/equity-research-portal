from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from database import Base
from financial_engine import TickerNotFoundError
from models import Report, utc_now
from schemas import (
    AICommentarySchema,
    AnnualFinancialRow,
    ChartDataPoint,
    FinancialDataPayload,
    MarketMetrics,
    RiskMitigant,
    ValuationBaseline,
)


def _make_financial_payload(ticker: str = "AAPL", price: float = 200.0) -> FinancialDataPayload:
    return FinancialDataPayload(
        ticker=ticker,
        company_name="Apple Inc.",
        exchange="NMS",
        sector="Technology",
        industry="Consumer Electronics",
        business_summary="Apple designs consumer electronics, software, and services.",
        metrics=MarketMetrics(
            market_cap=3_000_000_000_000.0,
            enterprise_value=3_050_000_000_000.0,
            current_price=price,
            fifty_two_week_high=220.0,
            fifty_two_week_low=165.0,
            trailing_pe=30.0,
            forward_pe=27.0,
            ev_to_ebitda=22.5,
            dividend_yield_pct=0.5,
            beta=1.2,
            currency="USD",
        ),
        valuation=ValuationBaseline(
            method="Analyst Consensus Target Mean (yfinance)",
            target_price=240.0,
            implied_upside_pct=20.0,
        ),
        annual_financials=[
            AnnualFinancialRow(
                year="2024",
                revenue=391_000_000_000.0,
                yoy_revenue_growth_pct=2.0,
                gross_profit=180_000_000_000.0,
                gross_margin_pct=46.04,
                operating_income=123_000_000_000.0,
                operating_margin_pct=31.46,
                net_income=93_700_000_000.0,
                net_margin_pct=23.96,
                diluted_eps=6.08,
                free_cash_flow=108_000_000_000.0,
                fcf_margin_pct=27.62,
                total_debt=106_000_000_000.0,
                cash_and_equivalents=30_000_000_000.0,
            )
        ],
        chart_data=[
            ChartDataPoint(
                year="2024",
                revenue=391_000_000_000.0,
                fcf=108_000_000_000.0,
                operating_margin=31.46,
            )
        ],
        data_source="yfinance",
    )


def _make_commentary(rating: str = "BUY") -> AICommentarySchema:
    return AICommentarySchema(
        rating=rating,
        conviction="High",
        executive_summary="Durable ecosystem economics support steady free cash flow generation. Valuation reflects quality execution with balanced upside.",
        investment_thesis=[
            "Services revenue mix continues expanding margins.",
            "Installed base drives recurring upgrade and attach demand.",
            "Consistent buybacks amplify per-share cash flow growth.",
        ],
        economic_moat="Integrated hardware, silicon, and operating system create high switching costs and strong ecosystem lock-in globally.",
        key_catalysts=[
            "Services ARPU expansion",
            "On-device AI upgrade cycle",
            "Emerging market share gains",
        ],
        risks_and_mitigants=[
            RiskMitigant(
                risk="Regulatory scrutiny on platform fees.",
                mitigant="Diversifying revenue across cloud and hardware.",
            )
        ],
    )


@pytest.fixture()
def client_and_session():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[main.get_db] = override_get_db
    with patch("main.init_db"):
        with TestClient(main.app) as client:
            yield client, TestingSessionLocal
    main.app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)


def test_health_endpoint(client_and_session):
    client, _ = client_and_session
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "python" in body
    assert isinstance(body["database_url_configured"], bool)
    assert isinstance(body["gemini_api_key_configured"], bool)


def test_main_module_imports_lazily():
    import subprocess
    import sys

    code = (
        "import sys; import main; "
        "heavy = [m for m in ('yfinance','pandas','google.genai','sqlalchemy','psycopg2') if m in sys.modules]; "
        "assert not heavy, f'Unexpected eager imports: {heavy}'"
    )
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr


def test_database_first_caching_avoids_duplicate_gemini_calls(client_and_session):
    client, _ = client_and_session
    with (
        patch("main.fetch_and_calculate_financials", return_value=_make_financial_payload("AAPL")) as mock_fin,
        patch("main.generate_ai_commentary", return_value=_make_commentary("BUY")) as mock_ai,
    ):
        first = client.get("/api/reports/AAPL")
        assert first.status_code == 200
        body1 = first.json()
        assert body1["cached"] is False
        assert body1["ticker"] == "AAPL"
        assert mock_fin.call_count == 1
        assert mock_ai.call_count == 1

        # Second call MUST serve from DB cache with zero additional yfinance or Gemini calls
        second = client.get("/api/reports/aapl")
        assert second.status_code == 200
        body2 = second.json()
        assert body2["cached"] is True
        assert body2["financial_data"] == body1["financial_data"]
        assert body2["ai_commentary"] == body1["ai_commentary"]
        assert mock_fin.call_count == 1
        assert mock_ai.call_count == 1

        # POST /api/reports/generate with refresh=false also hits cache
        third = client.post("/api/reports/generate", json={"ticker": "AAPL", "refresh": False})
        assert third.status_code == 200
        assert third.json()["cached"] is True
        assert mock_fin.call_count == 1
        assert mock_ai.call_count == 1


def test_refresh_cooldown_enforced_and_expires(client_and_session):
    client, SessionLocal = client_and_session
    with (
        patch("main.fetch_and_calculate_financials", return_value=_make_financial_payload("MSFT", price=400.0)) as mock_fin,
        patch("main.generate_ai_commentary", return_value=_make_commentary("BUY")) as mock_ai,
    ):
        gen = client.post("/api/reports/generate", json={"ticker": "MSFT", "refresh": False})
        assert gen.status_code == 200
        assert mock_ai.call_count == 1

        # Immediate refresh must return HTTP 429 with remaining seconds
        blocked = client.post("/api/reports/MSFT/refresh")
        assert blocked.status_code == 429
        payload = blocked.json()
        assert payload["cooldown_remaining_seconds"] > 0
        assert "seconds" in payload["detail"].lower()
        assert mock_fin.call_count == 1
        assert mock_ai.call_count == 1

        # Backdate last_refreshed_at beyond 600s cooldown
        db = SessionLocal()
        report = db.query(Report).filter(Report.ticker == "MSFT").first()
        report.last_refreshed_at = utc_now() - timedelta(seconds=601)
        db.commit()
        db.close()

        mock_fin.return_value = _make_financial_payload("MSFT", price=415.0)
        allowed = client.post("/api/reports/MSFT/refresh")
        assert allowed.status_code == 200
        assert allowed.json()["cached"] is False
        assert allowed.json()["current_price"] == 415.0
        assert mock_fin.call_count == 2
        assert mock_ai.call_count == 2


def test_invalid_ticker_returns_404(client_and_session):
    client, _ = client_and_session
    with patch("main.fetch_and_calculate_financials", side_effect=TickerNotFoundError("Ticker 'ZZZZZ' not found.")):
        resp = client.get("/api/reports/ZZZZZ")
        assert resp.status_code == 404
        assert "ZZZZZ" in resp.json()["detail"]


def test_list_reports_filters(client_and_session):
    client, _ = client_and_session
    with (
        patch("main.fetch_and_calculate_financials") as mock_fin,
        patch("main.generate_ai_commentary") as mock_ai,
    ):
        aapl = _make_financial_payload("AAPL")
        aapl.sector = "Technology"
        mock_fin.return_value = aapl
        mock_ai.return_value = _make_commentary("BUY")
        assert client.get("/api/reports/AAPL").status_code == 200

        unh = _make_financial_payload("UNH")
        unh.company_name = "UnitedHealth Group"
        unh.sector = "Healthcare"
        mock_fin.return_value = unh
        mock_ai.return_value = _make_commentary("HOLD")
        assert client.get("/api/reports/UNH").status_code == 200

    assert len(client.get("/api/reports").json()) == 2
    assert len(client.get("/api/reports?rating=BUY").json()) == 1
    assert client.get("/api/reports?sector=Healthcare").json()[0]["ticker"] == "UNH"
    assert client.get("/api/reports?q=United").json()[0]["ticker"] == "UNH"


def test_serverless_database_config(monkeypatch):
    from sqlalchemy.pool import NullPool
    import database

    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@host/db?sslmode=require")
    assert database.get_database_url() == "postgresql://user:pass@host/db?sslmode=require"

    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("VERCEL", "1")
    assert database.get_database_url() == "sqlite:////tmp/research.db"

    pg_serverless = database.build_engine_kwargs("postgresql://u:p@h/d", serverless=True)
    assert pg_serverless["poolclass"] is NullPool
    assert pg_serverless["pool_pre_ping"] is True

    pg_standard = database.build_engine_kwargs("postgresql://u:p@h/d", serverless=False)
    assert "poolclass" not in pg_standard
    assert pg_standard["pool_size"] == 2
    assert pg_standard["pool_pre_ping"] is True

    sqlite_kwargs = database.build_engine_kwargs("sqlite:///./research.db", serverless=False)
    assert sqlite_kwargs["connect_args"] == {"check_same_thread": False}


def test_list_reports_timeout_returns_fast_503_json(client_and_session):
    client, _ = client_and_session
    with patch("main._run_with_timeout", side_effect=TimeoutError("DB query timed out after 10.0s")):
        resp = client.get("/api/reports")
    assert resp.status_code == 503
    body = resp.json()
    assert body["error_type"] == "TimeoutError"
    assert isinstance(body["elapsed_ms"], int)
    assert "db_target" in body
    assert "timed out" in body["message"].lower()


def test_auto_create_tables_and_safe_target_diagnostics(monkeypatch):
    import database

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("AUTO_CREATE_TABLES", raising=False)
    assert database.should_auto_create_tables() is False

    monkeypatch.setenv("AUTO_CREATE_TABLES", "true")
    assert database.should_auto_create_tables() is True

    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("VERCEL_ENV", raising=False)
    monkeypatch.delenv("AUTO_CREATE_TABLES", raising=False)
    assert database.should_auto_create_tables() is True

    target = database.describe_database_target(
        "postgresql://secretuser:secretpass@ep-cool-pooler.us-east-1.aws.neon.tech:5432/neondb?sslmode=require"
    )
    assert target["host"] == "ep-cool-pooler.us-east-1.aws.neon.tech"
    assert target["port"] == 5432
    assert target["database"] == "neondb"
    assert target["sslmode"] == "require"
    assert "secretuser" not in str(target)
    assert "secretpass" not in str(target)

