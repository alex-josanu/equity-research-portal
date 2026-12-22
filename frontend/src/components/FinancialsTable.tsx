import type { AnnualFinancialRow } from "@/lib/api";
import {
  formatCompactCurrency,
  formatPercent,
  formatPrice,
} from "@/lib/formatters";

interface FinancialsTableProps {
  rows: AnnualFinancialRow[];
  currency: string;
}

interface MetricDefinition {
  label: string;
  render: (row: AnnualFinancialRow, currency: string) => string;
  subtle?: boolean;
  dividerAbove?: boolean;
}

const METRICS: MetricDefinition[] = [
  {
    label: "Revenue",
    render: (r, c) => formatCompactCurrency(r.revenue, c),
  },
  {
    label: "YoY Revenue Growth",
    render: (r) => formatPercent(r.yoy_revenue_growth_pct, { signed: true }),
    subtle: true,
  },
  {
    label: "Gross Profit",
    render: (r, c) => formatCompactCurrency(r.gross_profit, c),
    dividerAbove: true,
  },
  {
    label: "Gross Margin",
    render: (r) => formatPercent(r.gross_margin_pct),
    subtle: true,
  },
  {
    label: "Operating Income",
    render: (r, c) => formatCompactCurrency(r.operating_income, c),
    dividerAbove: true,
  },
  {
    label: "Operating Margin",
    render: (r) => formatPercent(r.operating_margin_pct),
    subtle: true,
  },
  {
    label: "Net Income",
    render: (r, c) => formatCompactCurrency(r.net_income, c),
    dividerAbove: true,
  },
  {
    label: "Net Margin",
    render: (r) => formatPercent(r.net_margin_pct),
    subtle: true,
  },
  {
    label: "Diluted EPS",
    render: (r, c) => formatPrice(r.diluted_eps, c),
  },
  {
    label: "Free Cash Flow",
    render: (r, c) => formatCompactCurrency(r.free_cash_flow, c),
    dividerAbove: true,
  },
  {
    label: "FCF Margin",
    render: (r) => formatPercent(r.fcf_margin_pct),
    subtle: true,
  },
  {
    label: "Total Debt",
    render: (r, c) => formatCompactCurrency(r.total_debt, c),
    dividerAbove: true,
  },
  {
    label: "Cash & Equivalents",
    render: (r, c) => formatCompactCurrency(r.cash_and_equivalents, c),
  },
];

export function FinancialsTable({ rows, currency }: FinancialsTableProps) {
  return (
    <section className="tear-sheet-section rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] p-5">
      <div className="mb-3 flex items-baseline justify-between gap-2 border-b border-[#E2E8F0] pb-2.5">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-[#0F172A]">
          3-Year Historical Financial Summary
        </h2>
        <span className="text-[11px] text-[#64748B]">
          Annual ({currency}) • Deterministic calculations
        </span>
      </div>

      {rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-[#64748B]">
          Annual financial statements are unavailable for this ticker.
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-[#CBD5E1] text-[11px] font-semibold uppercase tracking-wider text-[#64748B]">
                <th className="py-2 pr-4">Line Item</th>
                {rows.map((row) => (
                  <th
                    key={row.year}
                    className="py-2 pl-4 text-right font-mono tabular-nums text-[#0F172A]"
                  >
                    FY{row.year}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {METRICS.map((metric) => (
                <tr
                  key={metric.label}
                  className={`${
                    metric.dividerAbove ? "border-t border-[#E2E8F0]" : "border-t border-[#F1F5F9]"
                  }`}
                >
                  <td
                    className={`py-2 pr-4 ${
                      metric.subtle
                        ? "pl-3 text-[#64748B] italic"
                        : "font-medium text-[#0F172A]"
                    }`}
                  >
                    {metric.label}
                  </td>
                  {rows.map((row) => (
                    <td
                      key={`${metric.label}-${row.year}`}
                      className={`py-2 pl-4 text-right font-mono tabular-nums ${
                        metric.subtle ? "text-[#64748B]" : "font-medium text-[#0F172A]"
                      }`}
                    >
                      {metric.render(row, currency)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
