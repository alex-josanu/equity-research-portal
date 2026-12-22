from __future__ import annotations

import math
import os
import queue
import re
import threading
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd
import yfinance as yf

from schemas import (
    AnnualFinancialRow,
    ChartDataPoint,
    FinancialDataPayload,
    MarketMetrics,
    ValuationBaseline,
)

TICKER_PATTERN = re.compile(r"^[A-Z0-9.\-\^]{1,12}$")
YFINANCE_TIMEOUT_SECONDS = 12.0


class TickerNotFoundError(ValueError):
    """Raised when a ticker symbol is invalid or has no market data available."""


class InvalidTickerError(ValueError):
    """Raised when a ticker symbol fails basic format validation."""


class DataSourceTimeoutError(TimeoutError):
    """Raised when fetching market data from yfinance exceeds the timeout."""


def normalize_ticker(raw_ticker: str) -> str:
    clean = (raw_ticker or "").strip().upper()
    if not clean or not TICKER_PATTERN.match(clean):
        raise InvalidTickerError(
            f"Invalid ticker symbol '{raw_ticker}'. Use 1-12 alphanumeric characters."
        )
    return clean


def safe_float(value: Any) -> Optional[float]:
    """Convert a scalar value to finite Python float, returning None for NaN/Inf/missing."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(num) or math.isinf(num):
        return None
    return num


def safe_round(value: Optional[float], digits: int = 2) -> Optional[float]:
    if value is None:
        return None
    return round(value, digits)


def safe_div(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    if numerator is None or denominator is None:
        return None
    if abs(denominator) < 1e-12:
        return None
    result = numerator / denominator
    if math.isnan(result) or math.isinf(result):
        return None
    return result


def safe_pct(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    ratio = safe_div(numerator, denominator)
    if ratio is None:
        return None
    return round(ratio * 100.0, 2)


def trim_summary(text: Optional[str], max_words: int = 150) -> Optional[str]:
    """Trim business description to roughly max_words, preserving sentence endings when possible."""
    if not text:
        return None
    cleaned = " ".join(str(text).split())
    words = cleaned.split(" ")
    if len(words) <= max_words:
        return cleaned
    truncated = " ".join(words[:max_words])
    last_period = truncated.rfind(".")
    if last_period > len(truncated) // 2:
        return truncated[: last_period + 1]
    return truncated.rstrip(",;:") + "..."


def _sort_columns_chronologically(df: Optional[pd.DataFrame]) -> List[Tuple[str, Any]]:
    """Return (year_label, column_key) sorted ascending by date/year."""
    if df is None or df.empty:
        return []

    parsed: List[Tuple[str, str, Any]] = []
    for col in df.columns:
        if hasattr(col, "year"):
            sort_key = f"{col.year:04d}-{getattr(col, 'month', 1):02d}-{getattr(col, 'day', 1):02d}"
            label = str(col.year)
        else:
            col_str = str(col).strip()
            match = re.search(r"(19|20)\d{2}", col_str)
            if match:
                sort_key = col_str
                label = match.group(0)
            else:
                sort_key = col_str
                label = col_str
        parsed.append((sort_key, label, col))

    parsed.sort(key=lambda item: item[0])
    return [(label, col) for _, label, col in parsed]


def _get_row_value(
    df: Optional[pd.DataFrame],
    column_key: Any,
    candidates: Sequence[str],
) -> Optional[float]:
    if df is None or df.empty or column_key not in df.columns:
        return None

    # Exact match first, then case-insensitive fallback
    lower_map = {str(idx).strip().lower(): idx for idx in df.index}
    for name in candidates:
        if name in df.index:
            val = safe_float(df.at[name, column_key])
            if val is not None:
                return val
        mapped = lower_map.get(name.strip().lower())
        if mapped is not None:
            val = safe_float(df.at[mapped, column_key])
            if val is not None:
                return val
    return None


def _compute_dividend_yield_pct(info: Dict[str, Any], current_price: Optional[float]) -> Optional[float]:
    dividend_rate = safe_float(info.get("dividendRate"))
    if dividend_rate is not None and dividend_rate >= 0 and current_price and current_price > 0:
        return safe_round((dividend_rate / current_price) * 100.0, 2)

    raw_yield = safe_float(info.get("dividendYield"))
    if raw_yield is None or raw_yield < 0:
        return None
    # Older yfinance returns decimal (0.0052 for 0.52%), newer yfinance returns percent (0.52).
    if raw_yield <= 0.15:
        return safe_round(raw_yield * 100.0, 2)
    return safe_round(raw_yield, 2)


def _compute_valuation_baseline(
    info: Dict[str, Any],
    current_price: Optional[float],
    trailing_pe: Optional[float],
    annual_rows: List[AnnualFinancialRow],
) -> ValuationBaseline:
    target_mean = safe_float(info.get("targetMeanPrice"))
    if target_mean is not None and target_mean > 0:
        upside = None
        if current_price and current_price > 0:
            upside = safe_round(((target_mean - current_price) / current_price) * 100.0, 2)
        return ValuationBaseline(
            method="Analyst Consensus Target Mean (yfinance)",
            target_price=safe_round(target_mean, 2),
            implied_upside_pct=upside,
        )

    # Fallback 1: Earnings multiple baseline
    forward_eps = safe_float(info.get("forwardEps"))
    latest_eps = annual_rows[-1].diluted_eps if annual_rows else None
    eps_base = forward_eps if (forward_eps is not None and forward_eps > 0) else latest_eps
    if eps_base is not None and eps_base > 0:
        anchor_multiple = trailing_pe if (trailing_pe is not None and trailing_pe > 0) else 15.0
        bounded_multiple = min(max(anchor_multiple, 10.0), 25.0)
        target = eps_base * bounded_multiple
        upside = None
        if current_price and current_price > 0:
            upside = safe_round(((target - current_price) / current_price) * 100.0, 2)
        return ValuationBaseline(
            method=f"Deterministic Earnings Baseline ({bounded_multiple:.1f}x EPS)",
            target_price=safe_round(target, 2),
            implied_upside_pct=upside,
        )

    # Fallback 2: FCF per share baseline (15x)
    shares = safe_float(info.get("sharesOutstanding"))
    latest_fcf = annual_rows[-1].free_cash_flow if annual_rows else None
    if latest_fcf is not None and latest_fcf > 0 and shares and shares > 0:
        fcf_per_share = latest_fcf / shares
        target = fcf_per_share * 15.0
        upside = None
        if current_price and current_price > 0:
            upside = safe_round(((target - current_price) / current_price) * 100.0, 2)
        return ValuationBaseline(
            method="Deterministic FCF Baseline (15.0x FCF/sh)",
            target_price=safe_round(target, 2),
            implied_upside_pct=upside,
        )

    return ValuationBaseline(
        method="Insufficient Fundamentals for Target Baseline",
        target_price=None,
        implied_upside_pct=None,
    )


def _match_column_for_year(
    df: Optional[pd.DataFrame],
    year_label: str,
) -> Any:
    for label, col_key in _sort_columns_chronologically(df):
        if label == year_label:
            return col_key
    return None


def build_financial_payload(
    ticker: str,
    info: Dict[str, Any],
    income_stmt: Optional[pd.DataFrame],
    balance_sheet: Optional[pd.DataFrame],
    cash_flow: Optional[pd.DataFrame],
) -> FinancialDataPayload:
    """
    Pure deterministic calculator transforming yfinance structures into a typed FinancialDataPayload.
    Safe to call directly in unit tests with fixture DataFrames.
    """
    clean_ticker = normalize_ticker(ticker)
    info = info or {}

    sorted_income_cols = _sort_columns_chronologically(income_stmt)
    if not sorted_income_cols:
        sorted_income_cols = _sort_columns_chronologically(cash_flow)

    # Build up to 4 most recent years so oldest displayed year can compute YoY revenue growth
    recent_cols = sorted_income_cols[-4:]
    revenues_by_year: Dict[str, Optional[float]] = {}
    all_rows: List[AnnualFinancialRow] = []

    for year_label, _ in recent_cols:
        inc_col = _match_column_for_year(income_stmt, year_label)
        bs_col = _match_column_for_year(balance_sheet, year_label)
        cf_col = _match_column_for_year(cash_flow, year_label)

        revenue = _get_row_value(
            income_stmt, inc_col, ("Total Revenue", "Operating Revenue", "Revenue")
        )
        gross_profit = _get_row_value(income_stmt, inc_col, ("Gross Profit",))
        operating_income = _get_row_value(
            income_stmt,
            inc_col,
            ("Operating Income", "EBIT", "Operating Income Loss"),
        )
        net_income = _get_row_value(
            income_stmt,
            inc_col,
            (
                "Net Income",
                "Net Income Common Stockholders",
                "Net Income From Continuing Operation Net Minority Interest",
            ),
        )
        diluted_eps = _get_row_value(
            income_stmt, inc_col, ("Diluted EPS", "Basic EPS")
        )

        operating_cf = _get_row_value(
            cash_flow,
            cf_col,
            (
                "Operating Cash Flow",
                "Cash Flow From Continuing Operating Activities",
                "Total Cash From Operating Activities",
            ),
        )
        capex = _get_row_value(
            cash_flow,
            cf_col,
            ("Capital Expenditure", "Capital Expenditures"),
        )
        if operating_cf is not None and capex is not None:
            free_cash_flow = operating_cf - abs(capex)
        else:
            free_cash_flow = _get_row_value(cash_flow, cf_col, ("Free Cash Flow",))

        total_debt = _get_row_value(balance_sheet, bs_col, ("Total Debt",))
        cash_eq = _get_row_value(
            balance_sheet,
            bs_col,
            (
                "Cash And Cash Equivalents",
                "Cash Cash Equivalents And Short Term Investments",
                "Cash Financial",
            ),
        )

        prev_rev = all_rows[-1].revenue if all_rows else None
        yoy_growth = None
        if revenue is not None and prev_rev is not None and prev_rev > 0:
            yoy_growth = safe_round(((revenue - prev_rev) / prev_rev) * 100.0, 2)

        revenues_by_year[year_label] = revenue
        all_rows.append(
            AnnualFinancialRow(
                year=year_label,
                revenue=safe_round(revenue, 2),
                yoy_revenue_growth_pct=yoy_growth,
                gross_profit=safe_round(gross_profit, 2),
                gross_margin_pct=safe_pct(gross_profit, revenue),
                operating_income=safe_round(operating_income, 2),
                operating_margin_pct=safe_pct(operating_income, revenue),
                net_income=safe_round(net_income, 2),
                net_margin_pct=safe_pct(net_income, revenue),
                diluted_eps=safe_round(diluted_eps, 2),
                free_cash_flow=safe_round(free_cash_flow, 2),
                fcf_margin_pct=safe_pct(free_cash_flow, revenue),
                total_debt=safe_round(total_debt, 2),
                cash_and_equivalents=safe_round(cash_eq, 2),
            )
        )

    # Display strictly the most recent 3 fiscal years
    annual_rows = all_rows[-3:]

    current_price = safe_float(info.get("currentPrice"))
    if current_price is None:
        current_price = safe_float(info.get("regularMarketPrice"))
    if current_price is None:
        current_price = safe_float(info.get("previousClose"))

    trailing_pe = safe_float(info.get("trailingPE"))
    if trailing_pe is not None and trailing_pe <= 0:
        trailing_pe = None
    if trailing_pe is None and current_price and current_price > 0 and annual_rows:
        latest_eps = annual_rows[-1].diluted_eps
        if latest_eps is not None and latest_eps > 0:
            trailing_pe = safe_div(current_price, latest_eps)

    forward_pe = safe_float(info.get("forwardPE"))
    if forward_pe is not None and forward_pe <= 0:
        forward_pe = None

    ev_to_ebitda = safe_float(info.get("enterpriseToEbitda"))
    if ev_to_ebitda is not None and ev_to_ebitda <= 0:
        ev_to_ebitda = None

    metrics = MarketMetrics(
        market_cap=safe_round(safe_float(info.get("marketCap")), 2),
        enterprise_value=safe_round(safe_float(info.get("enterpriseValue")), 2),
        current_price=safe_round(current_price, 2),
        fifty_two_week_high=safe_round(safe_float(info.get("fiftyTwoWeekHigh")), 2),
        fifty_two_week_low=safe_round(safe_float(info.get("fiftyTwoWeekLow")), 2),
        trailing_pe=safe_round(trailing_pe, 2),
        forward_pe=safe_round(forward_pe, 2),
        ev_to_ebitda=safe_round(ev_to_ebitda, 2),
        dividend_yield_pct=_compute_dividend_yield_pct(info, current_price),
        beta=safe_round(safe_float(info.get("beta")), 2),
        currency=str(info.get("currency") or "USD").upper(),
    )

    valuation = _compute_valuation_baseline(
        info=info,
        current_price=current_price,
        trailing_pe=trailing_pe,
        annual_rows=annual_rows,
    )

    chart_data = [
        ChartDataPoint(
            year=row.year,
            revenue=row.revenue,
            fcf=row.free_cash_flow,
            operating_margin=row.operating_margin_pct,
        )
        for row in annual_rows
    ]

    company_name = (
        info.get("longName") or info.get("shortName") or clean_ticker
    )

    return FinancialDataPayload(
        ticker=clean_ticker,
        company_name=str(company_name).strip(),
        exchange=info.get("exchange") or info.get("fullExchangeName"),
        sector=info.get("sector"),
        industry=info.get("industry"),
        business_summary=trim_summary(info.get("longBusinessSummary"), max_words=150),
        metrics=metrics,
        valuation=valuation,
        annual_financials=annual_rows,
        chart_data=chart_data,
        data_source="yfinance",
    )


def _fetch_yfinance_raw(clean_ticker: str) -> Tuple[dict, Optional[pd.DataFrame], Optional[pd.DataFrame], Optional[pd.DataFrame]]:
    yf_ticker = yf.Ticker(clean_ticker)

    try:
        info = yf_ticker.info or {}
    except Exception as exc:
        raise TickerNotFoundError(
            f"Unable to retrieve market data for '{clean_ticker}'."
        ) from exc

    has_price = any(
        safe_float(info.get(k)) is not None
        for k in ("currentPrice", "regularMarketPrice", "previousClose")
    )
    has_identity = bool(info.get("longName") or info.get("shortName"))

    if not info or (not has_price and not has_identity):
        raise TickerNotFoundError(
            f"Ticker '{clean_ticker}' was not found or has no active market data."
        )

    def _safe_df(getter) -> Optional[pd.DataFrame]:
        try:
            df = getter()
            return df if isinstance(df, pd.DataFrame) else None
        except Exception:
            return None

    income_stmt = _safe_df(lambda: yf_ticker.income_stmt)
    balance_sheet = _safe_df(lambda: yf_ticker.balance_sheet)
    cash_flow = _safe_df(lambda: yf_ticker.cashflow)
    return info, income_stmt, balance_sheet, cash_flow


def fetch_and_calculate_financials(ticker: str) -> FinancialDataPayload:
    """Fetch live financial statements via yfinance with a hard timeout and compute tear sheet data."""
    if os.getenv("VERCEL") or os.getenv("VERCEL_ENV"):
        try:
            yf.set_tz_cache_location("/tmp/py-yfinance")
        except Exception:
            pass

    clean_ticker = normalize_ticker(ticker)
    result_queue: queue.Queue[Tuple[bool, Any]] = queue.Queue(maxsize=1)

    def _worker() -> None:
        try:
            result_queue.put((True, _fetch_yfinance_raw(clean_ticker)))
        except BaseException as exc:  # noqa: BLE001
            result_queue.put((False, exc))

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    try:
        ok, payload = result_queue.get(timeout=YFINANCE_TIMEOUT_SECONDS)
    except queue.Empty as exc:
        raise DataSourceTimeoutError(
            f"yfinance request for '{clean_ticker}' timed out after {YFINANCE_TIMEOUT_SECONDS:.0f}s."
        ) from exc

    if not ok:
        raise payload

    info, income_stmt, balance_sheet, cash_flow = payload
    return build_financial_payload(
        ticker=clean_ticker,
        info=info,
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cash_flow=cash_flow,
    )
