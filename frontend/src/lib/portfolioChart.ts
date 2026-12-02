/**
 * Pure helpers for the Portfolio History chart, weighted average cost card, and rebalance planner.
 * Values arrive from the API as USD decimal strings; `fxRate` converts to the display currency.
 */

import type { AllocationBucket, HistoryRange, PortfolioHistoryPoint } from "./api";

export const HISTORY_RANGES: HistoryRange[] = ["1M", "3M", "1Y", "ALL"];
/** Ranges visible on the Free tier; the rest require Plus+ when billing tiers are enforced. */
export const FREE_HISTORY_RANGES: HistoryRange[] = ["1M", "3M"];

export type HistoryChartMode = "VALUE_VS_COST" | "MELT_VS_PREMIUM";

export const HISTORY_MODE_LABELS: Record<HistoryChartMode, string> = {
  VALUE_VS_COST: "Value vs. DCA Cost",
  MELT_VS_PREMIUM: "Melt vs. Premium",
};

export const ALLOCATION_BUCKETS: AllocationBucket[] = [
  "GOLD",
  "SILVER",
  "PLATINUM",
  "PALLADIUM",
  "COPPER",
  "NUMISMATIC",
];

export const ALLOCATION_LABELS: Record<AllocationBucket, string> = {
  GOLD: "Gold",
  SILVER: "Silver",
  PLATINUM: "Platinum",
  PALLADIUM: "Palladium",
  COPPER: "Copper",
  NUMISMATIC: "Numismatics",
};

export const SWAP_METALS = ["GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER"] as const;

export interface TierInfo {
  tier?: string;
  enforce_tiers?: boolean;
}

/** True when `range` is paywalled for the caller (unknown tier info => not locked; API still enforces). */
export function isHistoryRangeLocked(range: HistoryRange, billing: TierInfo | null | undefined): boolean {
  if (FREE_HISTORY_RANGES.includes(range)) return false;
  if (!billing) return false;
  return Boolean(billing.enforce_tiers) && billing.tier === "FREE";
}

export function isPlannerLocked(billing: TierInfo | null | undefined): boolean {
  if (!billing) return false;
  return Boolean(billing.enforce_tiers) && billing.tier === "FREE";
}

export function toNumber(value: string | number | null | undefined): number | null {
  if (value === null || value === undefined || value === "") return null;
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? n : null;
}

export interface ChartSeries {
  key: string;
  label: string;
  color: string;
  /** Draw as a filled stacked area (Melt vs. Premium) instead of a line. */
  area?: boolean;
  dashed?: boolean;
  /** `null` marks gaps (e.g. baseline points with no market value). */
  values: Array<number | null>;
}

export function buildSeries(
  points: PortfolioHistoryPoint[],
  mode: HistoryChartMode,
  fxRate = 1
): ChartSeries[] {
  const conv = (v: string | null): number | null => {
    const n = toNumber(v);
    return n === null ? null : n * fxRate;
  };
  if (mode === "MELT_VS_PREMIUM") {
    const melt = points.map((p) => conv(p.total_melt_value));
    const total = points.map((p, i) => {
      const premium = conv(p.numismatic_premium_value);
      return melt[i] === null || premium === null ? null : (melt[i] as number) + premium;
    });
    return [
      { key: "premium", label: "Collector Premium", color: "#a78bfa", area: true, values: total },
      { key: "melt", label: "Pure Melt", color: "#fbbf24", area: true, values: melt },
    ];
  }
  return [
    {
      key: "market",
      label: "Total Value",
      color: "#fbbf24",
      values: points.map((p) => conv(p.total_market_value)),
    },
    {
      key: "cost",
      label: "DCA Cost Basis",
      color: "#38bdf8",
      values: points.map((p) => conv(p.total_cost_basis)),
    },
    {
      key: "melt",
      label: "Melt Value",
      color: "#94a3b8",
      dashed: true,
      values: points.map((p) => conv(p.total_melt_value)),
    },
  ];
}

export interface ChartGeometry {
  xs: number[];
  yFor: (v: number) => number;
  min: number;
  max: number;
  yTicks: number[];
}

export interface ChartBox {
  width: number;
  height: number;
  padLeft: number;
  padRight: number;
  padTop: number;
  padBottom: number;
}

/** Time-proportional x positions and a padded y-scale across all non-null series values. */
export function computeGeometry(
  points: PortfolioHistoryPoint[],
  series: ChartSeries[],
  box: ChartBox
): ChartGeometry {
  const times = points.map((p) => Date.parse(`${p.date}T00:00:00Z`));
  const t0 = times[0] ?? 0;
  const span = (times[times.length - 1] ?? 0) - t0;
  const innerW = box.width - box.padLeft - box.padRight;
  const xs = times.map((t, i) => {
    if (times.length === 1) return box.padLeft + innerW / 2;
    // Fall back to index spacing when all timestamps are identical/invalid.
    const frac = span > 0 ? (t - t0) / span : i / (times.length - 1);
    return box.padLeft + frac * innerW;
  });

  const all = series.flatMap((s) => s.values).filter((v): v is number => v !== null);
  let min = all.length ? Math.min(...all) : 0;
  let max = all.length ? Math.max(...all) : 1;
  if (series.some((s) => s.area)) min = Math.min(0, min);
  if (max === min) {
    max = min + 1;
  }
  const pad = (max - min) * 0.08;
  const lo = series.some((s) => s.area) ? min : Math.max(0, min - pad);
  const hi = max + pad;
  const innerH = box.height - box.padTop - box.padBottom;
  const yFor = (v: number) => box.padTop + (1 - (v - lo) / (hi - lo)) * innerH;
  const yTicks = [0, 1, 2, 3].map((i) => lo + ((hi - lo) * i) / 3);
  return { xs, yFor, min: lo, max: hi, yTicks };
}

/** SVG path for a line, splitting into segments across null gaps. */
export function linePath(xs: number[], values: Array<number | null>, yFor: (v: number) => number): string {
  let d = "";
  let drawing = false;
  values.forEach((v, i) => {
    if (v === null) {
      drawing = false;
      return;
    }
    d += `${drawing ? "L" : "M"}${xs[i].toFixed(1)} ${yFor(v).toFixed(1)} `;
    drawing = true;
  });
  return d.trim();
}

/** Closed SVG path filling from `values` down to `lowerValues` (or the baseline when omitted). */
export function areaPath(
  xs: number[],
  values: Array<number | null>,
  lowerValues: Array<number | null> | null,
  yFor: (v: number) => number,
  baselineY: number
): string {
  const idx = values.map((v, i) => (v === null ? -1 : i)).filter((i) => i >= 0);
  if (idx.length === 0) return "";
  const top = idx.map((i, n) => `${n === 0 ? "M" : "L"}${xs[i].toFixed(1)} ${yFor(values[i] as number).toFixed(1)}`);
  const bottom = [...idx].reverse().map((i) => {
    const lower = lowerValues ? lowerValues[i] : null;
    const y = lower === null || lower === undefined ? baselineY : yFor(lower);
    return `L${xs[i].toFixed(1)} ${y.toFixed(1)}`;
  });
  return `${top.join(" ")} ${bottom.join(" ")} Z`;
}

export function nearestIndex(xs: number[], x: number): number {
  if (xs.length === 0) return -1;
  let best = 0;
  let bestDist = Math.abs(xs[0] - x);
  for (let i = 1; i < xs.length; i++) {
    const dist = Math.abs(xs[i] - x);
    if (dist < bestDist) {
      best = i;
      bestDist = dist;
    }
  }
  return best;
}

export function formatChartDate(iso: string): string {
  const d = new Date(`${iso}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
}

export function formatCompactMoney(value: number, currency = "USD"): string {
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      notation: "compact",
      maximumFractionDigits: 1,
    }).format(value);
  } catch {
    return value.toFixed(0);
  }
}

/** Sum of target percentages (for live "must equal 100" validation in the planner form). */
export function sumTargets(inputs: Record<string, string>): number {
  return Object.values(inputs).reduce((acc, v) => acc + (toNumber(v) ?? 0), 0);
}

export function targetsAreValid(inputs: Record<string, string>): boolean {
  const values = Object.values(inputs).map((v) => toNumber(v));
  if (values.some((v) => v !== null && (v < 0 || v > 100))) return false;
  return Math.abs(sumTargets(inputs) - 100) < 0.005;
}

/** Percent change of `value` relative to `reference`; null when not computable. */
export function pctDiff(value: number | null, reference: number | null): number | null {
  if (value === null || reference === null || reference === 0) return null;
  return ((value - reference) / reference) * 100;
}
