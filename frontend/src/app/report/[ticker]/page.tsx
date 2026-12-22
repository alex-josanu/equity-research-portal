"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowLeft,
  RefreshCw,
  Printer,
  AlertCircle,
  Clock,
  CheckCircle2,
  Loader2,
} from "lucide-react";
import {
  ApiError,
  getReport,
  refreshReport,
  type ReportDetail,
} from "@/lib/api";
import { formatCooldown, formatTimestamp } from "@/lib/formatters";
import { TearSheetHeader } from "@/components/TearSheetHeader";
import { FinancialsTable } from "@/components/FinancialsTable";
import { RevenueFCFChart } from "@/components/RevenueFCFChart";
import { AICommentary } from "@/components/AICommentary";

export default function ReportPage() {
  const params = useParams<{ ticker: string }>();
  const rawTicker = Array.isArray(params?.ticker)
    ? params.ticker[0]
    : params?.ticker ?? "";
  const ticker = decodeURIComponent(rawTicker).toUpperCase();

  const [report, setReport] = useState<ReportDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [refreshing, setRefreshing] = useState(false);
  const [refreshNotice, setRefreshNotice] = useState<{
    type: "cooldown" | "success" | "error";
    message: string;
  } | null>(null);
  const [cooldownSeconds, setCooldownSeconds] = useState(0);

  const loadReport = useCallback(async () => {
    if (!ticker) return;
    setLoading(true);
    setError(null);
    try {
      const data = await getReport(ticker);
      setReport(data);
      setCooldownSeconds(data.cooldown_remaining_seconds || 0);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Unable to load report. Confirm the backend API is running.");
      }
    } finally {
      setLoading(false);
    }
  }, [ticker]);

  useEffect(() => {
    loadReport();
  }, [loadReport]);

  useEffect(() => {
    if (cooldownSeconds <= 0) return;
    const timer = setInterval(() => {
      setCooldownSeconds((prev) => (prev > 1 ? prev - 1 : 0));
    }, 1000);
    return () => clearInterval(timer);
  }, [cooldownSeconds]);

  async function handleRefresh() {
    if (!ticker || refreshing) return;
    setRefreshing(true);
    setRefreshNotice(null);

    try {
      const updated = await refreshReport(ticker);
      setReport(updated);
      setCooldownSeconds(updated.cooldown_remaining_seconds || 600);
      setRefreshNotice({
        type: "success",
        message: "Report refreshed with latest market data and commentary.",
      });
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) {
        const remaining = err.cooldownRemainingSeconds ?? cooldownSeconds;
        if (remaining > 0) setCooldownSeconds(remaining);
        setRefreshNotice({
          type: "cooldown",
          message: err.message,
        });
      } else if (err instanceof ApiError) {
        setRefreshNotice({
          type: "error",
          message: err.message,
        });
      } else {
        setRefreshNotice({
          type: "error",
          message: "Failed to refresh report. Please try again shortly.",
        });
      }
    } finally {
      setRefreshing(false);
    }
  }

  function handlePrint() {
    window.print();
  }

  if (loading) {
    return (
      <main className="mx-auto max-w-6xl px-5 py-12 sm:px-8">
        <div className="flex flex-col items-center justify-center rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] py-24 text-center">
          <Loader2 className="h-6 w-6 animate-spin text-[#0F172A]" />
          <p className="mt-3 text-sm font-medium text-[#0F172A]">
            Loading institutional tear sheet for{" "}
            <span className="font-mono font-semibold">{ticker}</span>
          </p>
          <p className="mt-1 text-xs text-[#64748B]">
            Checking database cache before fetching live financials.
          </p>
        </div>
      </main>
    );
  }

  if (error || !report) {
    return (
      <main className="mx-auto max-w-3xl px-5 py-16 sm:px-8">
        <div className="rounded-sm border border-[#FECACA] bg-[#FFFFFF] p-8 text-center">
          <AlertCircle className="mx-auto h-7 w-7 text-[#991B1B]" />
          <h1 className="mt-3 text-lg font-semibold text-[#0F172A]">
            Report Unavailable for{" "}
            <span className="font-mono">{ticker || "Unknown Ticker"}</span>
          </h1>
          <p className="mt-2 text-sm text-[#64748B]">
            {error || "The requested equity report could not be retrieved."}
          </p>
          <div className="mt-6 flex items-center justify-center gap-3">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] px-4 py-2 text-xs font-medium text-[#0F172A] hover:border-[#0F172A]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Library
            </Link>
            <button
              type="button"
              onClick={loadReport}
              className="inline-flex items-center gap-1.5 rounded-sm bg-[#0F172A] px-4 py-2 text-xs font-medium text-white hover:bg-[#1E293B]"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Retry
            </button>
          </div>
        </div>
      </main>
    );
  }

  const currency = report.financial_data.metrics.currency || report.currency || "USD";

  return (
    <main className="tear-sheet-page mx-auto max-w-6xl px-5 py-8 sm:px-8 sm:py-10">
      {/* Top Action Bar (hidden when printing) */}
      <nav className="print:hidden mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-[#E2E8F0] pb-4">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[#475569] transition-colors hover:text-[#0F172A]"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Library
        </Link>

        <div className="flex flex-wrap items-center gap-2">
          {report.cached && (
            <span className="rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] px-2 py-1 text-[11px] text-[#64748B]">
              Cached Report
            </span>
          )}
          <button
            type="button"
            onClick={handleRefresh}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] px-3 py-1.5 text-xs font-medium text-[#0F172A] transition-colors hover:border-[#0F172A] disabled:opacity-60"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`}
            />
            <span>
              {refreshing
                ? "Refreshing..."
                : cooldownSeconds > 0
                  ? `Refresh (${formatCooldown(cooldownSeconds)})`
                  : "Refresh Data"}
            </span>
          </button>
          <button
            type="button"
            onClick={handlePrint}
            className="inline-flex items-center gap-1.5 rounded-sm bg-[#0F172A] px-3.5 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[#1E293B]"
          >
            <Printer className="h-3.5 w-3.5" />
            Save as PDF
          </button>
        </div>
      </nav>

      {/* Refresh Status / Cooldown Feedback (hidden when printing) */}
      {refreshNotice && (
        <div
          role={refreshNotice.type === "error" ? "alert" : "status"}
          className={`print:hidden mb-4 flex items-start gap-2 rounded-sm border px-3.5 py-2.5 text-xs ${
            refreshNotice.type === "cooldown"
              ? "border-[#FDE68A] bg-[#FFFBEB] text-[#92400E]"
              : refreshNotice.type === "success"
                ? "border-[#A7F3D0] bg-[#ECFDF5] text-[#065F46]"
                : "border-[#FECACA] bg-[#FEF2F2] text-[#991B1B]"
          }`}
        >
          {refreshNotice.type === "cooldown" ? (
            <Clock className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          ) : refreshNotice.type === "success" ? (
            <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          ) : (
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          )}
          <span>{refreshNotice.message}</span>
        </div>
      )}

      {/* Tear Sheet Content */}
      <div className="space-y-4">
        <TearSheetHeader report={report} />

        {/* Executive Summary Callout */}
        <section className="tear-sheet-section rounded-sm border border-[#E2E8F0] border-l-2 border-l-[#0F172A] bg-[#FFFFFF] px-5 py-4">
          <p className="text-[10px] font-semibold uppercase tracking-widest text-[#64748B]">
            Executive Summary
          </p>
          <p className="mt-1.5 text-sm leading-relaxed text-[#0F172A]">
            {report.ai_commentary.executive_summary}
          </p>
        </section>

        {/* Financials Table + Chart */}
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
          <div className="xl:col-span-7">
            <FinancialsTable
              rows={report.financial_data.annual_financials}
              currency={currency}
            />
          </div>
          <div className="xl:col-span-5">
            <RevenueFCFChart
              data={report.financial_data.chart_data}
              currency={currency}
            />
          </div>
        </div>

        {/* Qualitative AI Commentary */}
        <AICommentary commentary={report.ai_commentary} />

        {/* Disclaimer Footer */}
        <footer className="tear-sheet-section rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] px-5 py-3.5 text-[10px] leading-relaxed text-[#64748B]">
          <strong className="uppercase tracking-wider text-[#0F172A]">
            Disclaimer:
          </strong>{" "}
          This automated institutional tear sheet is generated solely for
          informational and research purposes and does not constitute investment
          advice, an offer, or a solicitation to buy or sell any security. All
          numerical calculations, margins, multiples, and valuation baselines are
          computed deterministically in Python from market data sourced via{" "}
          <span className="font-mono text-[#0F172A]">
            {report.financial_data.data_source}
          </span>
          . Qualitative commentary is synthesized by Gemini using
          pre-calculated summary inputs. Generated{" "}
          <span className="font-mono tabular-nums text-[#0F172A]">
            {formatTimestamp(report.last_refreshed_at)}
          </span>
          .
        </footer>
      </div>
    </main>
  );
}
