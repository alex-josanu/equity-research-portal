"use client";

import { useEffect, useState, FormEvent } from "react";
import { useRouter } from "next/navigation";
import { Search, Loader2, AlertCircle, ArrowRight } from "lucide-react";
import { ApiError, generateReport } from "@/lib/api";

const PIPELINE_STEPS = [
  "Checking cache",
  "Fetching financials",
  "Running valuation",
  "Synthesizing thesis",
];

interface TickerSearchProps {
  onReportGenerated?: () => void;
}

export function TickerSearch({ onReportGenerated }: TickerSearchProps) {
  const router = useRouter();
  const [ticker, setTicker] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [activeStepIndex, setActiveStepIndex] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isLoading) {
      setActiveStepIndex(0);
      return;
    }

    const timer = setInterval(() => {
      setActiveStepIndex((prev) =>
        prev < PIPELINE_STEPS.length - 1 ? prev + 1 : prev
      );
    }, 1100);

    return () => clearInterval(timer);
  }, [isLoading]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const clean = ticker.trim().toUpperCase();
    if (!clean) {
      setError("Enter a stock ticker symbol (e.g., AAPL, UNH, MSFT).");
      return;
    }

    setError(null);
    setIsLoading(true);
    setActiveStepIndex(0);

    try {
      const report = await generateReport(clean, false);
      onReportGenerated?.();
      router.push(`/report/${encodeURIComponent(report.ticker)}`);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError(
          "Unable to reach the research API. Confirm the backend server is running."
        );
      }
      setIsLoading(false);
    }
  }

  return (
    <div className="w-full max-w-2xl">
      <form
        onSubmit={handleSubmit}
        className="flex flex-col gap-2.5 sm:flex-row sm:items-stretch"
      >
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#64748B]"
            strokeWidth={1.75}
          />
          <input
            type="text"
            value={ticker}
            onChange={(e) => {
              setTicker(e.target.value.toUpperCase());
              if (error) setError(null);
            }}
            placeholder="Enter ticker (e.g., AAPL, UNH, MSFT)"
            disabled={isLoading}
            aria-label="Stock ticker symbol"
            maxLength={12}
            className="h-11 w-full rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] pl-10 pr-4 font-mono text-sm uppercase tracking-wide text-[#0F172A] placeholder:font-sans placeholder:normal-case placeholder:tracking-normal placeholder:text-[#94A3B8] focus:border-[#0F172A] focus:outline-none disabled:bg-slate-50"
          />
        </div>
        <button
          type="submit"
          disabled={isLoading}
          className="inline-flex h-11 shrink-0 items-center justify-center gap-2 rounded-sm bg-[#0F172A] px-5 text-sm font-medium text-white transition-colors hover:bg-[#1E293B] disabled:cursor-not-allowed disabled:opacity-70"
        >
          {isLoading ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Generating</span>
            </>
          ) : (
            <>
              <span>Generate Report</span>
              <ArrowRight className="h-3.5 w-3.5" />
            </>
          )}
        </button>
      </form>

      {isLoading && (
        <div
          className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] px-3.5 py-2 text-xs text-[#64748B]"
          role="status"
          aria-live="polite"
        >
          {PIPELINE_STEPS.map((step, idx) => {
            const isActive = idx === activeStepIndex;
            const isDone = idx < activeStepIndex;
            return (
              <span key={step} className="inline-flex items-center gap-2">
                <span
                  className={
                    isActive
                      ? "font-medium text-[#0F172A]"
                      : isDone
                        ? "text-[#065F46]"
                        : "text-[#94A3B8]"
                  }
                >
                  {isDone ? "✓ " : isActive ? "● " : ""}
                  {step}
                </span>
                {idx < PIPELINE_STEPS.length - 1 && (
                  <span className="text-[#CBD5E1]">→</span>
                )}
              </span>
            );
          })}
        </div>
      )}

      {error && (
        <div
          className="mt-3 flex items-start gap-2 rounded-sm border border-[#FECACA] bg-[#FEF2F2] px-3.5 py-2.5 text-xs text-[#991B1B]"
          role="alert"
        >
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}
    </div>
  );
}
