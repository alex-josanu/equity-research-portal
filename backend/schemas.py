from __future__ import annotations

from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class RiskMitigant(BaseModel):
    risk: str = Field(..., description="Concise investment risk")
    mitigant: str = Field(..., description="Concise mitigating factor")


class AICommentarySchema(BaseModel):
    """Strict structured output schema enforced on Gemini responses."""

    rating: Literal["BUY", "HOLD", "SELL"]
    conviction: Literal["High", "Medium", "Low"]
    executive_summary: str = Field(..., description="2 concise institutional sentences.")
    investment_thesis: List[str] = Field(
        ..., description="Exactly 3 concise bullets, each max 30 words."
    )
    economic_moat: str = Field(..., description="1 concise paragraph, max 70 words.")
    key_catalysts: List[str] = Field(..., description="3 concise key catalysts.")
    risks_and_mitigants: List[RiskMitigant] = Field(
        ..., description="2 to 4 concise risk and mitigant pairs."
    )


class AnnualFinancialRow(BaseModel):
    year: str
    revenue: Optional[float] = None
    yoy_revenue_growth_pct: Optional[float] = None
    gross_profit: Optional[float] = None
    gross_margin_pct: Optional[float] = None
    operating_income: Optional[float] = None
    operating_margin_pct: Optional[float] = None
    net_income: Optional[float] = None
    net_margin_pct: Optional[float] = None
    diluted_eps: Optional[float] = None
    free_cash_flow: Optional[float] = None
    fcf_margin_pct: Optional[float] = None
    total_debt: Optional[float] = None
    cash_and_equivalents: Optional[float] = None


class ChartDataPoint(BaseModel):
    year: str
    revenue: Optional[float] = None
    fcf: Optional[float] = None
    operating_margin: Optional[float] = None


class ValuationBaseline(BaseModel):
    method: str
    target_price: Optional[float] = None
    implied_upside_pct: Optional[float] = None


class MarketMetrics(BaseModel):
    market_cap: Optional[float] = None
    enterprise_value: Optional[float] = None
    current_price: Optional[float] = None
    fifty_two_week_high: Optional[float] = None
    fifty_two_week_low: Optional[float] = None
    trailing_pe: Optional[float] = None
    forward_pe: Optional[float] = None
    ev_to_ebitda: Optional[float] = None
    dividend_yield_pct: Optional[float] = None
    beta: Optional[float] = None
    currency: str = "USD"


class FinancialDataPayload(BaseModel):
    ticker: str
    company_name: str
    exchange: Optional[str] = None
    sector: Optional[str] = None
    industry: Optional[str] = None
    business_summary: Optional[str] = None
    metrics: MarketMetrics
    valuation: ValuationBaseline
    annual_financials: List[AnnualFinancialRow]
    chart_data: List[ChartDataPoint]
    data_source: str = "yfinance"


class GenerateReportRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=16)
    refresh: bool = False


class ReportSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ticker: str
    company_name: str
    exchange: Optional[str] = None
    sector: Optional[str] = None
    industry: Optional[str] = None
    rating: Literal["BUY", "HOLD", "SELL"]
    conviction: Literal["High", "Medium", "Low"]
    current_price: Optional[float] = None
    target_price: Optional[float] = None
    implied_upside_pct: Optional[float] = None
    currency: str = "USD"
    created_at: datetime
    updated_at: datetime
    last_refreshed_at: datetime


class ReportDetailResponse(ReportSummaryResponse):
    financial_data: FinancialDataPayload
    ai_commentary: AICommentarySchema
    cached: bool = False
    cooldown_remaining_seconds: int = 0
