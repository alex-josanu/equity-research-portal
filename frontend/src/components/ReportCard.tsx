import Link from "next/link";
import type { ReportSummary } from "@/lib/api";
import {
  formatPercent,
  formatPrice,
  formatShortDate,
  getRatingBadgeClasses,
} from "@/lib/formatters";

interface ReportCardProps {
  report: ReportSummary;
}

export function ReportCard({ report }: ReportCardProps) {
  const upside = report.implied_upside_pct;
  const upsideColor =
    upside === null || upside === undefined
      ? "text-[#64748B]"
      : upside > 0
        ? "text-[#065F46]"
        : upside < 0
          ? "text-[#991B1B]"
          : "text-[#64748B]";

  return (
    <Link
      href={`/report/${encodeURIComponent(report.ticker)}`}
      className="group flex flex-col justify-between rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] p-5 transition-colors hover:border-[#0F172A]"
    >
      <div>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="font-mono text-sm font-semibold tracking-wide text-[#0F172A]">
                {report.ticker}
              </span>
              {report.sector && (
                <span className="truncate rounded-sm border border-[#E2E8F0] bg-[#FAFAFA] px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wider text-[#64748B]">
                  {report.sector}
                </span>
              )}
            </div>
            <h3 className="mt-1.5 truncate text-base font-semibold text-[#0F172A] group-hover:underline">
              {report.company_name}
            </h3>
          </div>
          <span
            className={`shrink-0 rounded-sm border px-2 py-0.5 font-mono text-[11px] font-semibold tracking-wider ${getRatingBadgeClasses(
              report.rating
            )}`}
          >
            {report.rating}
          </span>
        </div>

        <div className="mt-5 grid grid-cols-3 gap-2 border-t border-[#E2E8F0] pt-4">
          <div>
            <p className="text-[10px] font-medium uppercase tracking-wider text-[#64748B]">
              Price
            </p>
            <p className="mt-0.5 font-mono text-sm font-medium tabular-nums text-[#0F172A]">
              {formatPrice(report.current_price, report.currency)}
            </p>
          </div>
          <div>
            <p className="text-[10px] font-medium uppercase tracking-wider text-[#64748B]">
              Target
            </p>
            <p className="mt-0.5 font-mono text-sm font-medium tabular-nums text-[#0F172A]">
              {formatPrice(report.target_price, report.currency)}
            </p>
          </div>
          <div className="text-right">
            <p className="text-[10px] font-medium uppercase tracking-wider text-[#64748B]">
              Implied
            </p>
            <p
              className={`mt-0.5 font-mono text-sm font-semibold tabular-nums ${upsideColor}`}
            >
              {formatPercent(upside, { signed: true, decimals: 1 })}
            </p>
          </div>
        </div>
      </div>

      <div className="mt-4 flex items-center justify-between border-t border-[#F1F5F9] pt-3 text-[11px] text-[#64748B]">
        <span>Conviction: {report.conviction}</span>
        <span className="font-mono tabular-nums">
          {formatShortDate(report.last_refreshed_at)}
        </span>
      </div>
    </Link>
  );
}
