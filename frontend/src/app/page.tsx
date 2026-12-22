"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { Filter, Search, BookOpen, AlertCircle } from "lucide-react";
import { listReports, type ReportSummary } from "@/lib/api";
import { TickerSearch } from "@/components/TickerSearch";
import { ReportCard } from "@/components/ReportCard";

const RATING_FILTERS = ["ALL", "BUY", "HOLD", "SELL"] as const;

export default function HomePage() {
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [selectedSector, setSelectedSector] = useState("All");
  const [selectedRating, setSelectedRating] = useState<(typeof RATING_FILTERS)[number]>("ALL");

  const fetchLibrary = useCallback(async () => {
    try {
      setError(null);
      const data = await listReports();
      setReports(data);
    } catch {
      setError(
        "Unable to load the research library. Ensure the backend API is running."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchLibrary();
  }, [fetchLibrary]);

  const sectors = useMemo(() => {
    const unique = new Set<string>();
    reports.forEach((r) => {
      if (r.sector) unique.add(r.sector);
    });
    return ["All", ...Array.from(unique).sort()];
  }, [reports]);

  const filteredReports = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return reports.filter((report) => {
      if (selectedSector !== "All" && report.sector !== selectedSector) {
        return false;
      }
      if (selectedRating !== "ALL" && report.rating !== selectedRating) {
        return false;
      }
      if (q) {
        const matchesTicker = report.ticker.toLowerCase().includes(q);
        const matchesName = report.company_name.toLowerCase().includes(q);
        if (!matchesTicker && !matchesName) return false;
      }
      return true;
    });
  }, [reports, searchQuery, selectedSector, selectedRating]);

  return (
    <main className="mx-auto min-h-screen max-w-6xl px-5 py-10 sm:px-8 sm:py-14">
      {/* Editorial Masthead / Hero */}
      <header className="border-b border-[#E2E8F0] pb-10">
        <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-[#64748B]">
          <span>Institutional Equity Research</span>
          <span className="text-[#CBD5E1]">•</span>
          <span>Tear Sheet Edition</span>
        </div>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-[#0F172A] sm:text-4xl">
          Equity Research Portal
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-relaxed text-[#475569] sm:text-base">
          Deterministic Python financial modeling paired with concise Gemini
          qualitative synthesis. Cached to a shared public research library for
          instant, reproducible tear sheets.
        </p>

        <div className="mt-7">
          <TickerSearch onReportGenerated={fetchLibrary} />
        </div>
      </header>

      {/* Library Filter Bar */}
      <section className="mt-8">
        <div className="flex flex-col gap-4 border-b border-[#E2E8F0] pb-4 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-[#0F172A]" strokeWidth={1.75} />
            <h2 className="text-sm font-semibold uppercase tracking-wider text-[#0F172A]">
              Published Research Library
            </h2>
            <span className="rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] px-1.5 py-0.5 font-mono text-[11px] tabular-nums text-[#64748B]">
              {filteredReports.length}
            </span>
          </div>

          <div className="flex flex-col gap-2.5 sm:flex-row sm:flex-wrap sm:items-center">
            {/* Search Library */}
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Filter library..."
                aria-label="Filter saved reports by ticker or company name"
                className="h-9 w-full rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] pl-8 pr-3 text-xs text-[#0F172A] placeholder:text-[#94A3B8] focus:border-[#0F172A] focus:outline-none sm:w-48"
              />
            </div>

            {/* Sector Select */}
            <div className="relative flex items-center">
              <Filter className="pointer-events-none absolute left-2.5 h-3.5 w-3.5 text-[#64748B]" />
              <select
                value={selectedSector}
                onChange={(e) => setSelectedSector(e.target.value)}
                aria-label="Filter by sector"
                className="h-9 w-full appearance-none rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] pl-8 pr-7 text-xs text-[#0F172A] focus:border-[#0F172A] focus:outline-none sm:w-auto"
              >
                {sectors.map((sector) => (
                  <option key={sector} value={sector}>
                    {sector === "All" ? "All Sectors" : sector}
                  </option>
                ))}
              </select>
            </div>

            {/* Rating Pills */}
            <div
              className="flex items-center rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] p-0.5"
              role="group"
              aria-label="Filter by rating"
            >
              {RATING_FILTERS.map((rating) => {
                const active = selectedRating === rating;
                return (
                  <button
                    key={rating}
                    type="button"
                    onClick={() => setSelectedRating(rating)}
                    className={`rounded-sm px-2.5 py-1 font-mono text-[11px] font-semibold tracking-wider transition-colors ${
                      active
                        ? "bg-[#0F172A] text-white"
                        : "text-[#64748B] hover:text-[#0F172A]"
                    }`}
                  >
                    {rating === "ALL" ? "All" : rating}
                  </button>
                );
              })}
            </div>
          </div>
        </div>

        {/* Report Grid */}
        <div className="mt-6">
          {error && (
            <div className="flex items-center gap-2 rounded-sm border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-sm text-[#991B1B]">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {loading ? (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {[0, 1, 2].map((i) => (
                <div
                  key={i}
                  className="h-48 animate-pulse rounded-sm border border-[#E2E8F0] bg-[#FFFFFF]"
                />
              ))}
            </div>
          ) : !error && filteredReports.length === 0 ? (
            <div className="rounded-sm border border-dashed border-[#CBD5E1] bg-[#FFFFFF] px-6 py-14 text-center">
              <p className="text-sm font-medium text-[#0F172A]">
                {reports.length === 0
                  ? "No research reports have been generated yet."
                  : "No reports match your current filters."}
              </p>
              <p className="mt-1 text-xs text-[#64748B]">
                {reports.length === 0
                  ? "Enter a ticker symbol above (such as AAPL, UNH, or MSFT) to generate your first institutional tear sheet."
                  : "Try clearing the search query or switching sector and rating filters."}
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {filteredReports.map((report) => (
                <ReportCard key={report.ticker} report={report} />
              ))}
            </div>
          )}
        </div>
      </section>

      <footer className="mt-16 border-t border-[#E2E8F0] pt-6 text-center text-[11px] text-[#64748B]">
        Automated equity research for informational purposes only. Market and
        financial statement data sourced via yfinance; commentary synthesized by
        Gemini. Not investment advice.
      </footer>
    </main>
  );
}
