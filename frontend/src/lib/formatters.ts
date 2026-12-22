import type { Rating } from "./api";

const CURRENCY_SYMBOLS: Record<string, string> = {
  USD: "$",
  EUR: "€",
  GBP: "£",
  JPY: "¥",
  CAD: "C$",
  AUD: "A$",
  CHF: "CHF ",
};

function currencyPrefix(currency?: string): string {
  const code = (currency || "USD").toUpperCase();
  return CURRENCY_SYMBOLS[code] ?? `${code} `;
}

export function formatPrice(
  value: number | null | undefined,
  currency = "USD"
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "N/A";
  const prefix = currencyPrefix(currency);
  const formatted = Math.abs(value).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return value < 0 ? `-${prefix}${formatted}` : `${prefix}${formatted}`;
}

export function formatCompactCurrency(
  value: number | null | undefined,
  currency = "USD"
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "N/A";
  const prefix = currencyPrefix(currency);
  const absVal = Math.abs(value);
  const sign = value < 0 ? "-" : "";

  if (absVal >= 1e12) {
    return `${sign}${prefix}${(absVal / 1e12).toFixed(2)}T`;
  }
  if (absVal >= 1e9) {
    return `${sign}${prefix}${(absVal / 1e9).toFixed(2)}B`;
  }
  if (absVal >= 1e6) {
    return `${sign}${prefix}${(absVal / 1e6).toFixed(1)}M`;
  }
  if (absVal >= 1e3) {
    return `${sign}${prefix}${(absVal / 1e3).toFixed(1)}K`;
  }
  return `${sign}${prefix}${absVal.toFixed(0)}`;
}

export function formatPercent(
  value: number | null | undefined,
  options?: { signed?: boolean; decimals?: number }
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "N/A";
  const decimals = options?.decimals ?? 2;
  const formatted = value.toFixed(decimals);
  if (options?.signed && value > 0) {
    return `+${formatted}%`;
  }
  return `${formatted}%`;
}

export function formatMultiple(
  value: number | null | undefined,
  decimals = 2
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "N/A";
  return `${value.toFixed(decimals)}x`;
}

export function formatNumber(
  value: number | null | undefined,
  decimals = 2
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "N/A";
  return value.toFixed(decimals);
}

export function formatShortDate(isoDate: string | null | undefined): string {
  if (!isoDate) return "N/A";
  const d = new Date(isoDate);
  if (Number.isNaN(d.getTime())) return "N/A";
  return d.toLocaleDateString("en-US", {
    month: "short",
    day: "2-digit",
    year: "numeric",
  });
}

export function formatTimestamp(isoDate: string | null | undefined): string {
  if (!isoDate) return "N/A";
  const d = new Date(isoDate);
  if (Number.isNaN(d.getTime())) return "N/A";
  return d.toLocaleString("en-US", {
    month: "short",
    day: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  });
}

export function formatCooldown(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  if (mins <= 0) return `${secs}s`;
  return `${mins}m ${secs.toString().padStart(2, "0")}s`;
}

export function getRatingBadgeClasses(rating: Rating): string {
  switch (rating) {
    case "BUY":
      return "bg-[#ECFDF5] text-[#065F46] border-[#A7F3D0]";
    case "HOLD":
      return "bg-[#FFFBEB] text-[#92400E] border-[#FDE68A]";
    case "SELL":
      return "bg-[#FEF2F2] text-[#991B1B] border-[#FECACA]";
    default:
      return "bg-slate-50 text-slate-700 border-slate-200";
  }
}

export function determineScale(values: Array<number | null | undefined>): {
  divisor: number;
  label: string;
} {
  const maxAbs = values.reduce<number>((acc, val) => {
    if (val === null || val === undefined || Number.isNaN(val)) return acc;
    return Math.max(acc, Math.abs(val));
  }, 0);
  if (maxAbs >= 1e9) return { divisor: 1e9, label: "Billions" };
  if (maxAbs >= 1e6) return { divisor: 1e6, label: "Millions" };
  return { divisor: 1, label: "USD" };
}
