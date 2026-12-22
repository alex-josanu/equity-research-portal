export type Rating = "BUY" | "HOLD" | "SELL";
export type Conviction = "High" | "Medium" | "Low";

export interface RiskMitigant {
  risk: string;
  mitigant: string;
}

export interface AICommentary {
  rating: Rating;
  conviction: Conviction;
  executive_summary: string;
  investment_thesis: string[];
  economic_moat: string;
  key_catalysts: string[];
  risks_and_mitigants: RiskMitigant[];
}

export interface AnnualFinancialRow {
  year: string;
  revenue: number | null;
  yoy_revenue_growth_pct: number | null;
  gross_profit: number | null;
  gross_margin_pct: number | null;
  operating_income: number | null;
  operating_margin_pct: number | null;
  net_income: number | null;
  net_margin_pct: number | null;
  diluted_eps: number | null;
  free_cash_flow: number | null;
  fcf_margin_pct: number | null;
  total_debt: number | null;
  cash_and_equivalents: number | null;
}

export interface ChartDataPoint {
  year: string;
  revenue: number | null;
  fcf: number | null;
  operating_margin: number | null;
}

export interface ValuationBaseline {
  method: string;
  target_price: number | null;
  implied_upside_pct: number | null;
}

export interface MarketMetrics {
  market_cap: number | null;
  enterprise_value: number | null;
  current_price: number | null;
  fifty_two_week_high: number | null;
  fifty_two_week_low: number | null;
  trailing_pe: number | null;
  forward_pe: number | null;
  ev_to_ebitda: number | null;
  dividend_yield_pct: number | null;
  beta: number | null;
  currency: string;
}

export interface FinancialDataPayload {
  ticker: string;
  company_name: string;
  exchange: string | null;
  sector: string | null;
  industry: string | null;
  business_summary: string | null;
  metrics: MarketMetrics;
  valuation: ValuationBaseline;
  annual_financials: AnnualFinancialRow[];
  chart_data: ChartDataPoint[];
  data_source: string;
}

export interface ReportSummary {
  ticker: string;
  company_name: string;
  exchange: string | null;
  sector: string | null;
  industry: string | null;
  rating: Rating;
  conviction: Conviction;
  current_price: number | null;
  target_price: number | null;
  implied_upside_pct: number | null;
  currency: string;
  created_at: string;
  updated_at: string;
  last_refreshed_at: string;
}

export interface ReportDetail extends ReportSummary {
  financial_data: FinancialDataPayload;
  ai_commentary: AICommentary;
  cached: boolean;
  cooldown_remaining_seconds: number;
}

export class ApiError extends Error {
  status: number;
  cooldownRemainingSeconds?: number;

  constructor(message: string, status: number, cooldownRemainingSeconds?: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.cooldownRemainingSeconds = cooldownRemainingSeconds;
  }
}

function resolveApiBaseUrl(): string {
  const configured = (process.env.NEXT_PUBLIC_API_URL || "").trim();
  if (configured) {
    return configured.replace(/\/+$/, "");
  }
  // Use same-origin relative /api/* paths in production (Vercel Services).
  if (process.env.NODE_ENV === "production") {
    return "";
  }
  return "http://localhost:8000";
}

export const API_BASE_URL = resolveApiBaseUrl();

async function parseError(res: Response): Promise<ApiError> {
  let detail = `Request failed (${res.status})`;
  let cooldown: number | undefined;
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") {
      detail = data.detail;
    }
    if (typeof data?.cooldown_remaining_seconds === "number") {
      cooldown = data.cooldown_remaining_seconds;
    }
  } catch {
    // Fallback to default message
  }
  return new ApiError(detail, res.status, cooldown);
}

export async function listReports(filters?: {
  q?: string;
  sector?: string;
  rating?: string;
}): Promise<ReportSummary[]> {
  const params = new URLSearchParams();
  if (filters?.q?.trim()) params.set("q", filters.q.trim());
  if (filters?.sector && filters.sector !== "All") params.set("sector", filters.sector);
  if (filters?.rating && filters.rating !== "ALL") params.set("rating", filters.rating);

  const queryString = params.toString();
  const url = `${API_BASE_URL}/api/reports${queryString ? `?${queryString}` : ""}`;
  const res = await fetch(url, { cache: "no-store" });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function getReport(ticker: string): Promise<ReportDetail> {
  const encoded = encodeURIComponent(ticker.trim().toUpperCase());
  const res = await fetch(`${API_BASE_URL}/api/reports/${encoded}`, {
    cache: "no-store",
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function generateReport(
  ticker: string,
  refresh = false
): Promise<ReportDetail> {
  const res = await fetch(`${API_BASE_URL}/api/reports/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ticker: ticker.trim().toUpperCase(), refresh }),
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

export async function refreshReport(ticker: string): Promise<ReportDetail> {
  const encoded = encodeURIComponent(ticker.trim().toUpperCase());
  const res = await fetch(`${API_BASE_URL}/api/reports/${encoded}/refresh`, {
    method: "POST",
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}
