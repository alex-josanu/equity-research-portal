"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ChartDataPoint } from "@/lib/api";
import { determineScale, formatPercent } from "@/lib/formatters";

interface RevenueFCFChartProps {
  data: ChartDataPoint[];
  currency: string;
}

interface ScaledPoint {
  year: string;
  revenue: number | null;
  fcf: number | null;
  operating_margin: number | null;
}

export function RevenueFCFChart({ data, currency }: RevenueFCFChartProps) {
  const allValues = data.flatMap((d) => [d.revenue, d.fcf]);
  const { divisor, label: scaleLabel } = determineScale(allValues);

  const scaledData: ScaledPoint[] = data.map((d) => ({
    year: `FY${d.year}`,
    revenue: d.revenue !== null ? Number((d.revenue / divisor).toFixed(2)) : null,
    fcf: d.fcf !== null ? Number((d.fcf / divisor).toFixed(2)) : null,
    operating_margin: d.operating_margin,
  }));

  const unitSuffix =
    scaleLabel === "Billions" ? "B" : scaleLabel === "Millions" ? "M" : "";

  return (
    <section className="tear-sheet-section flex flex-col rounded-sm border border-[#E2E8F0] bg-[#FFFFFF] p-5">
      <div className="mb-3 flex items-baseline justify-between gap-2 border-b border-[#E2E8F0] pb-2.5">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-[#0F172A]">
          Revenue &amp; Free Cash Flow
        </h2>
        <span className="text-[11px] text-[#64748B]">
          {currency} {scaleLabel}
        </span>
      </div>

      {scaledData.length === 0 ? (
        <div className="flex flex-1 items-center justify-center py-12 text-sm text-[#64748B]">
          No historical chart data available.
        </div>
      ) : (
        <div className="h-[270px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={scaledData}
              margin={{ top: 10, right: 12, left: 0, bottom: 4 }}
              barGap={6}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                vertical={false}
                stroke="#E2E8F0"
              />
              <XAxis
                dataKey="year"
                tick={{ fill: "#64748B", fontSize: 11, fontFamily: "var(--font-jetbrains-mono)" }}
                axisLine={{ stroke: "#CBD5E1" }}
                tickLine={false}
              />
              <YAxis
                tickFormatter={(val: number) => `${val}${unitSuffix}`}
                tick={{ fill: "#64748B", fontSize: 11, fontFamily: "var(--font-jetbrains-mono)" }}
                axisLine={false}
                tickLine={false}
                width={58}
              />
              <Tooltip
                cursor={{ fill: "#F8FAFC" }}
                contentStyle={{
                  backgroundColor: "#FFFFFF",
                  border: "1px solid #E2E8F0",
                  borderRadius: "2px",
                  fontSize: "12px",
                  fontFamily: "var(--font-jetbrains-mono)",
                  boxShadow: "none",
                }}
                formatter={(value, name) => {
                  if (value === null || value === undefined) return ["N/A", name];
                  return [`${Number(value).toFixed(2)}${unitSuffix}`, name];
                }}
                labelFormatter={(label, payload) => {
                  const point = payload?.[0]?.payload as ScaledPoint | undefined;
                  const marginStr = point
                    ? formatPercent(point.operating_margin)
                    : "N/A";
                  return `${label}  •  Op. Margin: ${marginStr}`;
                }}
              />
              <Legend
                wrapperStyle={{
                  fontSize: "11px",
                  paddingTop: "8px",
                  color: "#475569",
                }}
                iconType="square"
                iconSize={9}
              />
              <Bar
                dataKey="revenue"
                name="Revenue"
                fill="#1E293B"
                radius={[2, 2, 0, 0]}
                maxBarSize={44}
                isAnimationActive={false}
              />
              <Bar
                dataKey="fcf"
                name="Free Cash Flow"
                fill="#0F766E"
                radius={[2, 2, 0, 0]}
                maxBarSize={44}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
