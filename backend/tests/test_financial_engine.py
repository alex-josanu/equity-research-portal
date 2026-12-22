from __future__ import annotations

import math

import pandas as pd
import pytest

from financial_engine import (
    InvalidTickerError,
    build_financial_payload,
    normalize_ticker,
    trim_summary,
)


def _sample_fixtures():
    cols = [
        pd.Timestamp("2024-09-28"),
        pd.Timestamp("2023-09-30"),
        pd.Timestamp("2022-09-24"),
        pd.Timestamp("2021-09-25"),
    ]
    income_stmt = pd.DataFrame(
        {
            cols[0]: [400.0, 180.0, 120.0, 100.0, 6.5],
            cols[1]: [380.0, 168.0, 110.0, 95.0, 6.1],
            cols[2]: [360.0, 155.0, 102.0, 90.0, 5.8],
            cols[3]: [300.0, 125.0, 80.0, 70.0, 4.5],
        },
        index=[
            "Total Revenue",
            "Gross Profit",
            "Operating Income",
            "Net Income",
            "Diluted EPS",
        ],
    )
    balance_sheet = pd.DataFrame(
        {
            cols[0]: [100.0, 50.0],
            cols[1]: [105.0, 45.0],
            cols[2]: [110.0, 40.0],
            cols[3]: [115.0, 35.0],
        },
        index=["Total Debt", "Cash And Cash Equivalents"],
    )
    cash_flow = pd.DataFrame(
        {
            cols[0]: [115.0, -15.0],
            cols[1]: [110.0, -12.0],
            cols[2]: [105.0, -10.0],
            cols[3]: [95.0, -9.0],
        },
        index=["Operating Cash Flow", "Capital Expenditure"],
    )
    info = {
        "longName": "Acme Corp",
        "exchange": "NMS",
        "sector": "Technology",
        "industry": "Consumer Electronics",
        "currentPrice": 200.0,
        "targetMeanPrice": 240.0,
        "marketCap": 3_000_000_000_000.0,
        "enterpriseValue": 3_050_000_000_000.0,
        "fiftyTwoWeekHigh": 215.0,
        "fiftyTwoWeekLow": 160.0,
        "trailingPE": 30.77,
        "forwardPE": 27.5,
        "enterpriseToEbitda": 23.1,
        "dividendRate": 1.0,
        "beta": 1.24,
        "currency": "USD",
        "longBusinessSummary": "Acme designs and sells hardware and services globally.",
    }
    return info, income_stmt, balance_sheet, cash_flow


def test_deterministic_calculations():
    info, inc, bs, cf = _sample_fixtures()
    first = build_financial_payload("aapl", info, inc, bs, cf)
    second = build_financial_payload("AAPL", info, inc, bs, cf)

    assert first.model_dump() == second.model_dump()
    assert first.ticker == "AAPL"
    assert len(first.annual_financials) == 3
    assert [r.year for r in first.annual_financials] == ["2022", "2023", "2024"]

    # 2022 YoY growth uses 2021 (360 vs 300 => +20.0%)
    y2022 = first.annual_financials[0]
    assert y2022.yoy_revenue_growth_pct == 20.0

    # 2024 ratios
    y2024 = first.annual_financials[2]
    assert y2024.revenue == 400.0
    assert y2024.gross_margin_pct == 45.0
    assert y2024.operating_margin_pct == 30.0
    assert y2024.net_margin_pct == 25.0
    # OCF 115 - abs(-15) = 100
    assert y2024.free_cash_flow == 100.0
    assert y2024.fcf_margin_pct == 25.0
    assert y2024.total_debt == 100.0
    assert y2024.cash_and_equivalents == 50.0

    # Valuation baseline (240 vs 200 => +20.0%)
    assert first.valuation.target_price == 240.0
    assert first.valuation.implied_upside_pct == 20.0
    assert first.metrics.dividend_yield_pct == 0.5

    # Chart data matches annual financials strictly
    assert len(first.chart_data) == 3
    assert first.chart_data[-1].year == "2024"
    assert first.chart_data[-1].revenue == 400.0
    assert first.chart_data[-1].fcf == 100.0
    assert first.chart_data[-1].operating_margin == 30.0


def test_capex_sign_normalization():
    info, inc, bs, cf = _sample_fixtures()
    # Supply positive CapEx instead of negative
    cf_pos = cf.copy()
    cf_pos.loc["Capital Expenditure"] = cf_pos.loc["Capital Expenditure"].abs()
    p_neg = build_financial_payload("TEST", info, inc, bs, cf)
    p_pos = build_financial_payload("TEST", info, inc, bs, cf_pos)
    assert p_neg.annual_financials[-1].free_cash_flow == p_pos.annual_financials[-1].free_cash_flow == 100.0


def test_edge_cases_missing_capex_nan_negative_earnings():
    cols = [pd.Timestamp("2024-12-31"), pd.Timestamp("2023-12-31")]
    inc = pd.DataFrame(
        {
            cols[0]: [100.0, float("nan"), -20.0, -25.0, -1.5],
            cols[1]: [0.0, 0.0, -10.0, -12.0, -0.8],
        },
        index=[
            "Total Revenue",
            "Gross Profit",
            "Operating Income",
            "Net Income",
            "Diluted EPS",
        ],
    )
    cf = pd.DataFrame(
        {
            cols[0]: [10.0],
            cols[1]: [float("nan")],
        },
        index=["Operating Cash Flow"],  # CapEx completely missing
    )
    info = {
        "longName": "LossCo Inc.",
        "currentPrice": 10.0,
        "trailingPE": -6.67,
        "forwardPE": float("nan"),
        "enterpriseToEbitda": math.inf,
    }

    payload = build_financial_payload("LOSS", info, inc, None, cf)

    assert payload.metrics.trailing_pe is None
    assert payload.metrics.forward_pe is None
    assert payload.metrics.ev_to_ebitda is None
    # Missing CapEx without direct FCF row -> None, no crash
    assert payload.annual_financials[-1].free_cash_flow is None
    assert payload.annual_financials[-1].fcf_margin_pct is None
    # NaN gross profit -> None
    assert payload.annual_financials[-1].gross_profit is None
    assert payload.annual_financials[-1].gross_margin_pct is None
    # Previous revenue 0 -> YoY growth None (no ZeroDivisionError)
    assert payload.annual_financials[-1].yoy_revenue_growth_pct is None
    # No targetMeanPrice, negative EPS, no FCF -> graceful None baseline
    assert payload.valuation.target_price is None
    assert payload.valuation.implied_upside_pct is None


def test_valuation_fallback_earnings_multiple():
    info, inc, bs, cf = _sample_fixtures()
    info_no_target = dict(info)
    info_no_target.pop("targetMeanPrice")
    info_no_target["trailingPE"] = 20.0
    info_no_target["forwardEps"] = 11.0

    payload = build_financial_payload("FBK", info_no_target, inc, bs, cf)
    assert payload.valuation.target_price == 220.0
    assert payload.valuation.implied_upside_pct == 10.0
    assert "Earnings Baseline" in payload.valuation.method


def test_normalize_ticker_validation():
    assert normalize_ticker("  msft ") == "MSFT"
    assert normalize_ticker("brk-b") == "BRK-B"
    with pytest.raises(InvalidTickerError):
        normalize_ticker("INVALID TICKER!")
    with pytest.raises(InvalidTickerError):
        normalize_ticker("")


def test_trim_summary_respects_word_cap():
    long_text = " ".join(["word"] * 250)
    trimmed = trim_summary(long_text, max_words=150)
    assert trimmed is not None
    assert len(trimmed.split()) <= 150
