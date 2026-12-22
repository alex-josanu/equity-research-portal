import type { ReportDetail } from "@/lib/api";
import {
  formatCompactCurrency,
  formatMultiple,
  formatNumber,
  formatPercent,
  formatPrice,
  formatTimestamp,
  getRatingBadgeClasses,
} from "@/lib/formatters";

interface TearSheetHeaderProps {
  report: ReportDetail;
}

export function TearSheetHeader({ report }: TearSheetHeaderProps) {
  const { financial_data: fin, ai_commentary: ai } = report;
  const { metrics, valuation } = fin;
  const currency = metrics.currency || report.currency || "USD";

  const upside = valuation.implied_upside_pct;
  const upsideColor =
    upside === null || upside === undefined
      ? "text-[#64748B]"
      : upside > 0
        ? "text-[#065F46]"
        : upside < 0
          ? "text-[#991B1B]"
          : "text-[#0F172A]";

  const rangeText =
    metrics.fifty_two_week_low !== null && metrics.fifty_two_week_high !== null
      ? `${formatPrice(metrics.fifty_two_week_low, currency)} – ${formatPrice(
          metrics.fifty_two_week_high,
          currency
        )}`
      : "N/A";

  const keyStats = [
    { label: "Market Cap", value: formatCompactCurrency(metrics.market_cap, currency) },
    { label: "Enterprise Value", value: formatCompactCurrency(metrics.enterprise_value, currency) },
    { label: "Trailing P/E", value: formatMultiple(metrics.trailing_pe) },
    { label: "Forward P/E", value: formatMultiple(metrics.forward_pe) },
    { label: "EV / EBITDA", value: formatMultiple(metrics.ev_to_ebitda) },
    { label: "Dividend Yield", value: formatPercent(metrics.dividend_yield_pct) },
    { label: "Beta", value: formatNumber(metrics.beta) },
    { label: "52W Range", value: rangeText },
  ];

  return (
    <header className="tear-sheet-section rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] p-6">
      <div className="flex flex-col justify-between gap-6 border-b border-[#E2E8F0] pb-5 lg:flex-row lg:items-start">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2 text-[11px] font-medium uppercase tracking-wider text-[#64748B]">
            <span className="font-mono font-semibold text-[#0F172A]">
              {fin.ticker}
            </span>
            {fin.exchange && (
              <>
                <span className="text-[#CBD5E1]">•</span>
                <span>{fin.exchange}</span>
              </>
            )}
            {fin.sector && (
              <>
                <span className="text-[#CBD5E1]">•</span>
                <span>{fin.sector}</span>
              </>
            )}
            {fin.industry && (
              <>
                <span className="text-[#CBD5E1]">•</span>
                <span>{fin.industry}</span>
              </>
            )}
          </div>
          <h1 className="mt-1.5 text-2xl font-bold tracking-tight text-[#0F172A] sm:text-3xl">
            {fin.company_name}
          </h1>
          <p className="mt-2 text-xs text-[#64748B]">
            Report updated{" "}
            <span className="font-mono tabular-nums text-[#0F172A]">
              {formatTimestamp(report.last_refreshed_at)}
            </span>
            <span className="mx-2 text-[#CBD5E1]">|</span>
            Target methodology: {valuation.method}
          </p>
        </div>

        <div className="flex flex-wrap items-stretch gap-4 sm:flex-nowrap">
          <div className="flex flex-col justify-center rounded-sm border border-[#E2E8F0] bg-[#FAFAFA] px-4 py-2.5">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
              Rating
            </span>
            <div className="mt-1 flex items-center gap-2">
              <span
                className={`rounded-sm border px-2.5 py-0.5 font-mono text-sm font-bold tracking-wider ${getRatingBadgeClasses(
                  ai.rating
                )}`}
              >
                {ai.rating}
              </span>
            </div>
            <span className="mt-1 text-[11px] text-[#64748B]">
              Conviction: <strong className="text-[#0F172A]">{ai.conviction}</strong>
            </span>
          </div>

          <div className="grid grid-cols-3 gap-4 rounded-sm border border-[#E2E8F0] bg-[#FAFAFA] px-4 py-2.5">
            <div>
              <span className="block text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                Current Price
              </span>
              <span className="mt-1 block font-mono text-lg font-semibold tabular-nums text-[#0F172A]">
                {formatPrice(metrics.current_price, currency)}
              </span>
            </div>
            <div>
              <span className="block text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                Target Price
              </span>
              <span className="mt-1 block font-mono text-lg font-semibold tabular-nums text-[#0F172A]">
                {formatPrice(valuation.target_price, currency)}
              </span>
            </div>
            <div className="text-right">
              <span className="block text-[10px] font-semibold uppercase tracking-wider text-[#64748B]">
                Implied Upside
              </span>
              <span
                className={`mt-1 block font-mono text-lg font-bold tabular-nums ${upsideColor}`}
              >
                {formatPercent(upside, { signed: true, decimals: 1 })}
              </span>
            </div>
          </div>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4 lg:grid-cols-8">
        {keyStats.map((stat) => (
          <div key={stat.label}>
            <p className="text-[10px] font-medium uppercase tracking-wider text-[#64748B]">
              {stat.label}
            </p>
            <p className="mt-0.5 font-mono text-xs font-semibold tabular-nums text-[#0F172A]">
              {stat.value}
            </p>
          </div>
        ))}
      </div>
    </header>
  );
}
