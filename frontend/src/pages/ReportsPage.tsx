import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Info,
  Layers,
  Package,
  Printer,
  Scale,
  Search,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import {
  computeReportSummary,
  downloadReportsCsv,
  formatMetalLabel,
  formatOz,
  formatSignedUsd,
  formatUsd,
  metalColorClass,
  parseNum,
} from "../lib/reportsView";

type ReportTab = "ALL" | "METALS" | "MARKET" | "HEALTH" | "COLLECTIONS";
type PremiumFilter = "ALL" | "premium" | "under_melt";

const SELL_PREVIEW_LIMIT = 15;

function signedTone(value: string | number | null | undefined): string {
  const n = parseNum(value);
  if (n > 0) return "text-emerald-300";
  if (n < 0) return "text-rose-300";
  return "text-slate-300";
}

export function ReportsPage() {
  const [activeTab, setActiveTab] = useState<ReportTab>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [premiumFilter, setPremiumFilter] = useState<PremiumFilter>("ALL");
  const [showAllSell, setShowAllSell] = useState(false);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["vault-reports"],
    queryFn: () => api.getVaultReports(),
  });

  const summary = useMemo(() => (data ? computeReportSummary(data) : null), [data]);
  const needle = searchQuery.trim().toLowerCase();

  if (isLoading) return <p className="text-sm text-slate-400">Loading reports...</p>;
  if (isError || !data || !summary) {
    return <p className="text-sm text-rose-300">Reports could not be loaded.</p>;
  }

  const matchesText = (...parts: Array<string | null | undefined>) =>
    !needle || parts.some((p) => (p || "").toLowerCase().includes(needle));

  const filteredMetals = summary.metalShares.filter((row) =>
    matchesText(row.metal_type, formatMetalLabel(row.metal_type)),
  );
  const filteredContainers = summary.containerShares.filter((row) => matchesText(row.container));
  const filteredSell = data.sell_comparison.filter((row) =>
    matchesText(row.title, row.metal_type, formatMetalLabel(row.metal_type)),
  );
  const visibleSell = showAllSell ? filteredSell : filteredSell.slice(0, SELL_PREVIEW_LIMIT);
  const filteredPremium = data.premium_gaps.filter(
    (row) =>
      (premiumFilter === "ALL" || row.kind === premiumFilter) &&
      matchesText(row.title, row.kind),
  );
  const filteredMissingWeight = data.missing_weight.filter((row) =>
    matchesText(row.title, row.metal_type, formatMetalLabel(row.metal_type)),
  );
  const filteredCostGaps = data.cost_basis_gaps.filter((row) => matchesText(row.title));
  const filteredFlags = (data.vault_review?.actionable_flags ?? []).filter((f) =>
    matchesText(f.title, f.detail, f.flag_type),
  );
  const filteredCollections = (data.collection_completeness?.collections ?? []).filter((c) =>
    matchesText(c.name, c.set_key, c.status),
  );

  const showMetals = activeTab === "ALL" || activeTab === "METALS";
  const showMarket = activeTab === "ALL" || activeTab === "MARKET";
  const showHealth = activeTab === "ALL" || activeTab === "HEALTH";
  const showCollections =
    Boolean(data.collection_completeness) && (activeTab === "ALL" || activeTab === "COLLECTIONS");

  const tabs: Array<{ id: ReportTab; label: string }> = [
    { id: "ALL", label: "All Sections" },
    { id: "METALS", label: "Metals & Storage" },
    { id: "MARKET", label: "Market vs. Cost" },
    { id: "HEALTH", label: "Gaps & Health" },
  ];
  if (data.collection_completeness) {
    tabs.push({ id: "COLLECTIONS", label: "Collections" });
  }

  return (
    <div className="space-y-6 pb-8">
      {/* Executive Header */}
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold text-slate-100 flex items-center gap-2">
            <BarChart3 className="h-6 w-6 text-amber-400" />
            Vault Reports &amp; Analytics
          </h1>
          <p className="text-sm text-slate-400">
            Portfolio melt exposure, market vs. cost benchmarks, storage audits, and data hygiene.
          </p>
        </div>
        <div className="flex items-center gap-2 print:hidden">
          <button
            type="button"
            onClick={() => downloadReportsCsv(data)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5" /> Export CSV
          </button>
          <button
            type="button"
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            <Printer className="h-3.5 w-3.5" /> Print / PDF
          </button>
        </div>
      </header>

      {/* Disclaimer Banner */}
      <div
        className="flex items-start gap-2.5 rounded-xl border border-sky-500/30 bg-sky-500/10 px-4 py-3 text-sm text-sky-100"
        data-testid="comparison-label"
      >
        <Info className="h-4 w-4 shrink-0 text-sky-300 mt-0.5" />
        <p>{data.comparison_label}</p>
      </div>

      {/* KPI Summary Strip */}
      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3" aria-label="Vault report summary">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-1">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Vault Market Value</p>
          <p className="text-2xl font-semibold text-slate-100 tabular-nums">
            {formatUsd(summary.totalVaultValue)}
          </p>
          <p className="text-xs text-slate-500">
            {summary.totalItemCount} item{summary.totalItemCount === 1 ? "" : "s"} across {data.containers.length}{" "}
            location{data.containers.length === 1 ? "" : "s"}
          </p>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-1">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Bullion Melt Value</p>
          <p className="text-2xl font-semibold text-amber-300 tabular-nums">
            {formatUsd(summary.totalMeltValue)}
          </p>
          <p className="text-xs text-slate-500">
            {formatOz(summary.totalFineOz)} across {data.metal_allocation.length} metal
            {data.metal_allocation.length === 1 ? "" : "s"}
          </p>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-1">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Above Purchase Cost</p>
          <p className="text-2xl font-semibold text-emerald-300 tabular-nums">
            {summary.aboveCostRetailCount} / {data.sell_comparison.length}
          </p>
          <p className="text-xs text-slate-500">
            {summary.aboveCostBidCount} above dealer bid · {summary.premiumCount} over melt
          </p>
        </div>

        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-1">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Data Health &amp; Gaps</p>
          <p
            className={`text-2xl font-semibold tabular-nums ${
              summary.totalGapCount === 0 ? "text-emerald-300" : "text-amber-300"
            }`}
          >
            {summary.totalGapCount === 0 ? "All clear" : `${summary.totalGapCount} to review`}
          </p>
          <p className="text-xs text-slate-500">
            {data.missing_weight.length} weight · {data.cost_basis_gaps.length} cost · {summary.underMeltCount} under melt
          </p>
        </div>
      </section>

      {/* Section Filter Tabs & Search */}
      <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Report sections">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={activeTab === tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`px-3 py-1.5 rounded-full text-xs font-medium border transition-colors ${
                activeTab === tab.id
                  ? "bg-amber-500/20 text-amber-200 border-amber-500/40"
                  : "bg-slate-900/60 text-slate-400 border-slate-800 hover:text-slate-200"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
        <div className="relative w-full sm:w-64">
          <Search className="h-3.5 w-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            aria-label="Filter report items"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search items, metals, or containers…"
            className="w-full rounded-xl border border-slate-800 bg-slate-950 pl-8 pr-3 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-amber-500/50 focus:outline-none"
          />
        </div>
      </div>

      {/* Metals & Storage Grid */}
      {showMetals && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Metal Allocation */}
          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-4">
            <div className="space-y-0.5">
              <h2 className="text-base font-semibold text-slate-100 flex items-center gap-2">
                <Scale className="h-4 w-4 text-amber-400" /> Metal Allocation
              </h2>
              <p className="text-xs text-slate-400">
                Fine troy ounces, live melt value, and percentage share of total vault melt.
              </p>
            </div>

            {filteredMetals.length === 0 ? (
              <p className="text-sm text-slate-500 py-4 text-center rounded-xl border border-dashed border-slate-800">
                No weighted bullion items match this view.
              </p>
            ) : (
              <>
                <div className="space-y-2">
                  <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-800">
                    {filteredMetals.map((row) => (
                      <div
                        key={row.metal_type}
                        style={{ width: `${Math.max(row.sharePct, 0)}%` }}
                        className={metalColorClass(row.metal_type).bar}
                        title={`${formatMetalLabel(row.metal_type)}: ${row.sharePct.toFixed(1)}%`}
                      />
                    ))}
                  </div>
                  <div className="flex flex-wrap gap-3 text-xs text-slate-400">
                    {filteredMetals.map((row) => (
                      <span key={row.metal_type} className="inline-flex items-center gap-1.5">
                        <span className={`h-2 w-2 rounded-full ${metalColorClass(row.metal_type).bar}`} />
                        {formatMetalLabel(row.metal_type)} {row.sharePct.toFixed(1)}%
                      </span>
                    ))}
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
                        <th className="pb-2 font-medium">Metal</th>
                        <th className="pb-2 font-medium text-right">Fine Weight</th>
                        <th className="pb-2 font-medium text-right">Melt Value</th>
                        <th className="pb-2 font-medium text-right">Share</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {filteredMetals.map((row) => (
                        <tr key={row.metal_type}>
                          <td className="py-2.5">
                            <span
                              className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium border ${metalColorClass(row.metal_type).badge}`}
                            >
                              {formatMetalLabel(row.metal_type)}
                            </span>
                          </td>
                          <td className="py-2.5 text-right tabular-nums text-slate-200">
                            {formatOz(row.fine_troy_oz)}
                          </td>
                          <td className="py-2.5 text-right tabular-nums font-medium text-slate-100">
                            {formatUsd(row.melt_value)}
                          </td>
                          <td className="py-2.5 text-right tabular-nums text-slate-400">
                            {row.sharePct.toFixed(1)}%
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </section>

          {/* Storage & Containers */}
          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-4">
            <div className="space-y-0.5">
              <h2 className="text-base font-semibold text-slate-100 flex items-center gap-2">
                <Package className="h-4 w-4 text-sky-400" /> Storage &amp; Containers Audit
              </h2>
              <p className="text-xs text-slate-400">
                Physical reconciliation of item counts and market value by storage location.
              </p>
            </div>

            {filteredContainers.length === 0 ? (
              <p className="text-sm text-slate-500 py-4 text-center rounded-xl border border-dashed border-slate-800">
                No storage containers match this view.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
                      <th className="pb-2 font-medium">Container</th>
                      <th className="pb-2 font-medium text-right">Items</th>
                      <th className="pb-2 font-medium text-right">Market Value</th>
                      <th className="pb-2 font-medium text-right">% of Vault</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {filteredContainers.map((row) => (
                      <tr key={row.container}>
                        <td className="py-2.5 text-slate-100 font-medium">{row.container}</td>
                        <td className="py-2.5 text-right tabular-nums text-slate-300">{row.count}</td>
                        <td className="py-2.5 text-right tabular-nums font-medium text-slate-100">
                          {formatUsd(row.market_value)}
                        </td>
                        <td className="py-2.5 text-right">
                          <div className="flex items-center justify-end gap-2">
                            <div className="w-16 h-1.5 rounded-full bg-slate-800 overflow-hidden hidden sm:block">
                              <div
                                style={{ width: `${Math.min(row.sharePct, 100)}%` }}
                                className="h-full bg-sky-400"
                              />
                            </div>
                            <span className="tabular-nums text-xs text-slate-400 w-10 text-right">
                              {row.sharePct.toFixed(1)}%
                            </span>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}

      {/* Market vs. Cost & Premium/Under-Melt */}
      {showMarket && (
        <div className="space-y-4">
          {/* Sell Comparison Table */}
          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
            <div className="space-y-0.5">
              <h2 className="text-base font-semibold text-slate-100 flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-emerald-400" /> Market vs. Cost Comparison
              </h2>
              <p className="text-xs text-slate-400">
                Weighted items with a purchase price, ranked by retail and estimated dealer bid above your cost and
                average metal cost per ounce.
              </p>
            </div>

            {filteredSell.length === 0 ? (
              <p className="text-sm text-slate-500 py-4 text-center rounded-xl border border-dashed border-slate-800">
                No weighted items with a purchase price to compare.
              </p>
            ) : (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
                        <th className="pb-2 font-medium">Item</th>
                        <th className="pb-2 font-medium">Metal</th>
                        <th className="pb-2 font-medium text-right">Retail vs. Cost</th>
                        <th className="pb-2 font-medium text-right">Dealer Bid vs. Cost</th>
                        <th className="pb-2 font-medium text-right">vs. Avg Cost/oz</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {visibleSell.map((row) => (
                        <tr key={row.id} className="hover:bg-slate-800/30">
                          <td className="py-2.5 pr-3">
                            <Link to={`/items/${row.id}`} className="text-amber-200 hover:underline font-medium">
                              {row.title}
                            </Link>
                          </td>
                          <td className="py-2.5 pr-3">
                            <span
                              className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium border ${metalColorClass(row.metal_type).badge}`}
                            >
                              {formatMetalLabel(row.metal_type)}
                            </span>
                          </td>
                          <td className={`py-2.5 text-right tabular-nums font-medium ${signedTone(row.retail_vs_cost)}`}>
                            {formatSignedUsd(row.retail_vs_cost)}
                          </td>
                          <td className={`py-2.5 text-right tabular-nums font-medium ${signedTone(row.liquidation_vs_cost)}`}>
                            {formatSignedUsd(row.liquidation_vs_cost)}
                          </td>
                          <td className="py-2.5 text-right tabular-nums text-xs text-slate-400">
                            {row.retail_vs_avg_cost != null
                              ? `${formatSignedUsd(row.retail_vs_avg_cost)} / ${formatSignedUsd(row.liquidation_vs_avg_cost)}`
                              : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {filteredSell.length > SELL_PREVIEW_LIMIT && (
                  <button
                    type="button"
                    onClick={() => setShowAllSell((prev) => !prev)}
                    className="text-xs font-medium text-amber-300 hover:underline"
                  >
                    {showAllSell ? "Show fewer" : `Show all ${filteredSell.length} items`}
                  </button>
                )}
              </>
            )}
          </section>

          {/* Premium vs Under-Melt */}
          <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="space-y-0.5">
                <h2 className="text-base font-semibold text-slate-100">Premium vs. Under-Melt</h2>
                <p className="text-xs text-slate-400">
                  Difference between current retail market value and raw bullion melt value.
                </p>
              </div>
              <div className="flex gap-1.5 print:hidden">
                {(
                  [
                    ["ALL", `All (${data.premium_gaps.length})`],
                    ["premium", `Premium (${summary.premiumCount})`],
                    ["under_melt", `Under Melt (${summary.underMeltCount})`],
                  ] as Array<[PremiumFilter, string]>
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setPremiumFilter(key)}
                    className={`px-2.5 py-1 rounded-full text-xs font-medium border ${
                      premiumFilter === key
                        ? "bg-amber-500/20 text-amber-200 border-amber-500/40"
                        : "bg-slate-950 text-slate-400 border-slate-800 hover:text-slate-200"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            {filteredPremium.length === 0 ? (
              <p className="text-sm text-slate-500 py-4 text-center rounded-xl border border-dashed border-slate-800">
                No items match this melt-spread filter.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b border-slate-800 text-left text-xs uppercase tracking-wide text-slate-400">
                      <th className="pb-2 font-medium">Item</th>
                      <th className="pb-2 font-medium">Position</th>
                      <th className="pb-2 font-medium text-right">Dollar Gap</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {filteredPremium.map((row) => {
                      const isUnder = row.kind === "under_melt";
                      return (
                        <tr key={row.id} className="hover:bg-slate-800/30">
                          <td className="py-2.5 pr-3">
                            <Link to={`/items/${row.id}`} className="text-amber-200 hover:underline font-medium">
                              {row.title}
                            </Link>
                          </td>
                          <td className="py-2.5 pr-3">
                            <span
                              className={`inline-flex px-2 py-0.5 rounded-full text-xs font-medium border ${
                                isUnder
                                  ? "bg-rose-500/15 text-rose-300 border-rose-500/30"
                                  : "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                              }`}
                            >
                              {isUnder ? "Under Melt" : "Premium"}
                            </span>
                          </td>
                          <td className={`py-2.5 text-right tabular-nums font-medium ${isUnder ? "text-rose-300" : "text-emerald-300"}`}>
                            {formatSignedUsd(row.gap)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}

      {/* Data Hygiene & Vault Review */}
      {showHealth && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Missing Fine Weight */}
            <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="space-y-0.5">
                  <h2 className="text-base font-semibold text-slate-100 flex items-center gap-2">
                    <AlertTriangle className="h-4 w-4 text-amber-400" /> Missing Fine Weight
                  </h2>
                  <p className="text-xs text-slate-400">
                    Bullion, Goldback, and Silverback items excluded from melt totals until fine weight is set.
                  </p>
                </div>
                <span className="shrink-0 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-800 text-slate-200 border border-slate-700">
                  {filteredMissingWeight.length}
                </span>
              </div>
              {filteredMissingWeight.length === 0 ? (
                <p className="text-xs text-emerald-300 flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5" /> Every metal item has a recorded fine weight.
                </p>
              ) : (
                <ul className="divide-y divide-slate-800/70 text-sm">
                  {filteredMissingWeight.map((row) => (
                    <li key={row.id} className="py-2 flex items-center justify-between gap-2">
                      <Link to={`/items/${row.id}`} className="text-amber-200 hover:underline truncate">
                        {row.title}
                      </Link>
                      <span
                        className={`shrink-0 px-2 py-0.5 rounded-full text-xs border ${metalColorClass(row.metal_type).badge}`}
                      >
                        {formatMetalLabel(row.metal_type)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {/* Missing Cost Basis */}
            <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div className="space-y-0.5">
                  <h2 className="text-base font-semibold text-slate-100 flex items-center gap-2">
                    <AlertTriangle className="h-4 w-4 text-amber-400" /> Missing Cost Basis
                  </h2>
                  <p className="text-xs text-slate-400">
                    Owned items without a purchase price cannot be ranked in Market vs. Cost comparisons.
                  </p>
                </div>
                <span className="shrink-0 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-800 text-slate-200 border border-slate-700">
                  {filteredCostGaps.length}
                </span>
              </div>
              {filteredCostGaps.length === 0 ? (
                <p className="text-xs text-emerald-300 flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5" /> Every owned item has a recorded purchase price.
                </p>
              ) : (
                <ul className="divide-y divide-slate-800/70 text-sm">
                  {filteredCostGaps.map((row) => (
                    <li key={row.id} className="py-2">
                      <Link to={`/items/${row.id}`} className="text-amber-200 hover:underline">
                        {row.title}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          {data.vault_review && (
            <section
              className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-4"
              data-testid="vault-review-health"
            >
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="space-y-0.5">
                  <h2 className="text-base font-semibold text-slate-100 flex items-center gap-2">
                    <ShieldCheck className="h-4 w-4 text-emerald-400" /> Vault Review &amp; Health
                  </h2>
                  <p className="text-xs text-slate-400">
                    Automated photo quality, catalog sync, and missing-documentation audit summary.
                  </p>
                </div>
                <div className="flex flex-wrap gap-2 text-xs text-slate-300">
                  <span className="px-2.5 py-1 rounded-full bg-slate-950 border border-slate-800">
                    Last reviewed:{" "}
                    {data.vault_review.last_reviewed_at
                      ? new Date(data.vault_review.last_reviewed_at).toLocaleString()
                      : "Not yet run"}
                  </span>
                  <span className="px-2.5 py-1 rounded-full bg-slate-950 border border-slate-800">
                    Last KB sync:{" "}
                    {data.vault_review.last_kb_synced_at
                      ? new Date(data.vault_review.last_kb_synced_at).toLocaleString()
                      : "Not yet synced"}
                  </span>
                </div>
              </div>

              {data.vault_review.latest_run && (
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                    <p className="text-[11px] uppercase tracking-wide text-slate-500">Trigger</p>
                    <p className="text-xs font-medium text-slate-200 mt-0.5 truncate">
                      {data.vault_review.latest_run.trigger}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                    <p className="text-[11px] uppercase tracking-wide text-slate-500">Items Updated</p>
                    <p className="text-sm font-semibold text-slate-100 tabular-nums">
                      {data.vault_review.latest_run.items_updated}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                    <p className="text-[11px] uppercase tracking-wide text-slate-500">Photos Cleaned</p>
                    <p className="text-sm font-semibold text-emerald-300 tabular-nums">
                      {data.vault_review.latest_run.photos_cleaned}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                    <p className="text-[11px] uppercase tracking-wide text-slate-500">Locked Skipped</p>
                    <p className="text-sm font-semibold text-slate-200 tabular-nums">
                      {data.vault_review.latest_run.items_skipped_locked}
                    </p>
                  </div>
                  <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-2.5">
                    <p className="text-[11px] uppercase tracking-wide text-slate-500">Photos Flagged</p>
                    <p className="text-sm font-semibold text-amber-300 tabular-nums">
                      {data.vault_review.latest_run.photos_flagged}
                    </p>
                  </div>
                </div>
              )}

              {filteredFlags.length === 0 ? (
                <p className="text-xs text-emerald-300 flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5" /> No actionable item or photo gaps detected.
                </p>
              ) : (
                <ul className="divide-y divide-slate-800/70 text-sm">
                  {filteredFlags.map((flag, idx) => (
                    <li
                      key={`${flag.item_id}-${flag.flag_type}-${idx}`}
                      className="py-2 flex flex-wrap items-center justify-between gap-2"
                    >
                      <Link to={`/items/${flag.item_id}`} className="text-amber-300 hover:underline font-medium">
                        {flag.title || flag.item_id}
                      </Link>
                      <span className="text-xs text-slate-400">{flag.detail}</span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
        </div>
      )}

      {/* Collection Completeness */}
      {showCollections && data.collection_completeness && (
        <section
          className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-4"
          data-testid="collection-completeness"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="space-y-0.5">
              <h2 className="text-base font-semibold text-slate-100 flex items-center gap-2">
                <Layers className="h-4 w-4 text-amber-400" /> Collection Completeness
              </h2>
              <p className="text-xs text-slate-400">
                Progress across started coin, note, and card series with remaining missing slots.
              </p>
            </div>
            <Link to="/albums" className="text-xs font-medium text-amber-300 hover:underline print:hidden">
              Open Albums &amp; Registry →
            </Link>
          </div>

          {filteredCollections.length === 0 ? (
            <p className="text-sm text-slate-400">
              No started collections yet. Add items from a series to see gaps.
            </p>
          ) : (
            <ul className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
              {filteredCollections.map((row) => {
                const pct = Math.round((row.progress || 0) * 100);
                return (
                  <li key={row.set_key} className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 space-y-2">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <span className="font-medium text-slate-100">{row.name}</span>
                      <span className="text-xs text-slate-400 tabular-nums">
                        {row.owned}/{row.total || "?"} · {pct}% · {row.status}
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-slate-800 overflow-hidden">
                      <div
                        style={{ width: `${Math.min(Math.max(pct, 0), 100)}%` }}
                        className="h-full bg-amber-400"
                      />
                    </div>
                    {row.status === "unknown_gaps" && (
                      <p className="text-xs text-amber-300/90">
                        Checklist unknown — enable vision BYOK to learn gaps, or wait for catalog coverage.
                      </p>
                    )}
                    {row.status === "catalog_limited" && (
                      <p className="text-xs text-slate-500">Catalog coverage is limited for this set.</p>
                    )}
                    {row.missing.length > 0 && (
                      <p className="text-xs text-slate-400">
                        Missing: {row.missing.map((m) => m.label).slice(0, 8).join(", ")}
                        {row.missing.length > 8 ? "…" : ""}
                      </p>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      )}

      {/* Official Exports Footer */}
      <section className="space-y-3 print:hidden" aria-label="Official exports">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">Official Exports</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 flex items-start justify-between gap-4">
            <div className="space-y-1">
              <p className="text-sm font-semibold text-slate-100 flex items-center gap-2">
                <FileSpreadsheet className="h-4 w-4 text-emerald-400" /> Form 8949 &amp; Capital Gains
              </p>
              <p className="text-xs text-slate-400">
                Realized sales ledger and tax-ready CSV/PDF schedules for your CPA.
              </p>
            </div>
            <Link
              to={data.tax_export_path}
              className="shrink-0 rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-amber-200 hover:bg-slate-700"
            >
              Tax export
            </Link>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 flex items-start justify-between gap-4">
            <div className="space-y-1">
              <p className="text-sm font-semibold text-slate-100 flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-sky-400" /> Insurance &amp; Estate Documentation
              </p>
              <p className="text-xs text-slate-400">
                Scheduled inventory packets, valuation summaries, and executor liquidation guides.
              </p>
            </div>
            <Link
              to={data.insurance_packet_path}
              className="shrink-0 rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-xs font-medium text-amber-200 hover:bg-slate-700"
            >
              Insurance packet
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
