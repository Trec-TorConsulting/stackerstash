import type { VaultReports } from "./api";

export function parseNum(value: string | number | null | undefined): number {
  if (value === null || value === undefined || value === "") return 0;
  const n = typeof value === "number" ? value : Number(value);
  return Number.isFinite(n) ? n : 0;
}

const USD_FMT = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function formatUsd(value: string | number | null | undefined): string {
  const n = parseNum(value);
  return USD_FMT.format(Object.is(n, -0) ? 0 : n);
}

export function formatSignedUsd(value: string | number | null | undefined): string {
  const n = parseNum(value);
  if (n > 0) return `+${USD_FMT.format(n)}`;
  if (n < 0) return USD_FMT.format(n);
  return USD_FMT.format(0);
}

export function formatOz(value: string | number | null | undefined): string {
  const n = parseNum(value);
  const fixed = n.toFixed(4);
  const trimmed = fixed.replace(/(\.\d{2,}?)0+$/, "$1");
  return `${trimmed} ozt`;
}

const METAL_LABELS: Record<string, string> = {
  GOLD: "Gold",
  SILVER: "Silver",
  PLATINUM: "Platinum",
  PALLADIUM: "Palladium",
  COPPER: "Copper",
};

export function formatMetalLabel(code: string): string {
  const key = (code || "").toUpperCase();
  if (METAL_LABELS[key]) return METAL_LABELS[key];
  if (!key) return "Other";
  return key.charAt(0) + key.slice(1).toLowerCase();
}

const METAL_COLORS: Record<string, { bar: string; badge: string }> = {
  GOLD: {
    bar: "bg-amber-400",
    badge: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  },
  SILVER: {
    bar: "bg-slate-300",
    badge: "bg-slate-500/20 text-slate-200 border-slate-500/40",
  },
  PLATINUM: {
    bar: "bg-sky-400",
    badge: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  },
  PALLADIUM: {
    bar: "bg-violet-400",
    badge: "bg-violet-500/15 text-violet-300 border-violet-500/30",
  },
  COPPER: {
    bar: "bg-orange-400",
    badge: "bg-orange-500/15 text-orange-300 border-orange-500/30",
  },
};

export function metalColorClass(code: string): { bar: string; badge: string } {
  return (
    METAL_COLORS[(code || "").toUpperCase()] ?? {
      bar: "bg-emerald-400",
      badge: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
    }
  );
}

export interface MetalShareRow {
  metal_type: string;
  fine_troy_oz: string;
  melt_value: string;
  sharePct: number;
}

export interface ContainerShareRow {
  container: string;
  count: number;
  market_value: string;
  sharePct: number;
}

export interface ReportSummary {
  totalVaultValue: number;
  totalItemCount: number;
  totalMeltValue: number;
  totalFineOz: number;
  metalShares: MetalShareRow[];
  containerShares: ContainerShareRow[];
  aboveCostRetailCount: number;
  aboveCostBidCount: number;
  premiumCount: number;
  underMeltCount: number;
  totalGapCount: number;
}

export function computeReportSummary(data: VaultReports): ReportSummary {
  const totalVaultValue = data.containers.reduce((acc, row) => acc + parseNum(row.market_value), 0);
  const totalItemCount = data.containers.reduce((acc, row) => acc + (row.count || 0), 0);
  const totalMeltValue = data.metal_allocation.reduce((acc, row) => acc + parseNum(row.melt_value), 0);
  const totalFineOz = data.metal_allocation.reduce((acc, row) => acc + parseNum(row.fine_troy_oz), 0);

  const metalShares: MetalShareRow[] = [...data.metal_allocation]
    .sort((a, b) => parseNum(b.melt_value) - parseNum(a.melt_value))
    .map((row) => ({
      ...row,
      sharePct: totalMeltValue > 0 ? (parseNum(row.melt_value) / totalMeltValue) * 100 : 0,
    }));

  const containerShares: ContainerShareRow[] = [...data.containers]
    .sort((a, b) => parseNum(b.market_value) - parseNum(a.market_value))
    .map((row) => ({
      ...row,
      sharePct: totalVaultValue > 0 ? (parseNum(row.market_value) / totalVaultValue) * 100 : 0,
    }));

  const aboveCostRetailCount = data.sell_comparison.filter((r) => parseNum(r.retail_vs_cost) > 0).length;
  const aboveCostBidCount = data.sell_comparison.filter((r) => parseNum(r.liquidation_vs_cost) > 0).length;
  const premiumCount = data.premium_gaps.filter((r) => r.kind === "premium").length;
  const underMeltCount = data.premium_gaps.filter((r) => r.kind === "under_melt").length;
  const reviewFlagCount = data.vault_review?.actionable_flags.length ?? 0;

  return {
    totalVaultValue,
    totalItemCount,
    totalMeltValue,
    totalFineOz,
    metalShares,
    containerShares,
    aboveCostRetailCount,
    aboveCostBidCount,
    premiumCount,
    underMeltCount,
    totalGapCount: data.missing_weight.length + data.cost_basis_gaps.length + underMeltCount + reviewFlagCount,
  };
}

function csvCell(value: string | number | null | undefined): string {
  const s = value === null || value === undefined ? "" : String(value);
  if (/[",\n\r]/.test(s)) return `"${s.replace(/"/g, '""')}"`;
  return s;
}

export function buildReportsCsv(data: VaultReports): string {
  const lines: string[] = [];
  const pushRow = (cols: Array<string | number | null | undefined>) => {
    lines.push(cols.map(csvCell).join(","));
  };

  pushRow(["Section", "Name", "Metal / Category", "Metric 1", "Metric 2", "Metric 3", "Notes"]);
  const summary = computeReportSummary(data);

  for (const row of summary.metalShares) {
    pushRow([
      "Metal Allocation",
      formatMetalLabel(row.metal_type),
      row.metal_type,
      `${parseNum(row.fine_troy_oz).toFixed(4)} ozt`,
      parseNum(row.melt_value).toFixed(2),
      `${row.sharePct.toFixed(1)}%`,
      "",
    ]);
  }
  for (const row of data.sell_comparison) {
    pushRow([
      "Market vs Cost",
      row.title,
      row.metal_type,
      row.retail_vs_cost,
      row.liquidation_vs_cost,
      row.retail_vs_avg_cost ?? "",
      row.liquidation_vs_avg_cost ?? "",
    ]);
  }
  for (const row of data.premium_gaps) {
    pushRow(["Premium / Under-Melt", row.title, row.kind, row.gap, "", "", ""]);
  }
  for (const row of summary.containerShares) {
    pushRow([
      "Storage Containers",
      row.container,
      "",
      row.count,
      parseNum(row.market_value).toFixed(2),
      `${row.sharePct.toFixed(1)}%`,
      "",
    ]);
  }
  for (const row of data.missing_weight) {
    pushRow(["Missing Weight", row.title, row.metal_type, "", "", "", "Fine weight missing or zero"]);
  }
  for (const row of data.cost_basis_gaps) {
    pushRow(["Missing Cost Basis", row.title, "", "", "", "", "Purchase price missing"]);
  }
  return lines.join("\n");
}

export function downloadReportsCsv(data: VaultReports): void {
  const blob = new Blob([buildReportsCsv(data)], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "stackerstash-vault-report.csv";
  a.click();
  URL.revokeObjectURL(url);
}
