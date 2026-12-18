import { buildSrcSet } from "../lib/responsiveImage";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowUpRight,
  Bell,
  Calculator,
  Camera,
  CheckCircle2,
  Circle,
  RefreshCw,
  Scale,
  Sparkles,
  Trash2,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { useToast } from "../components/ToastProvider";
import { AllocationPlannerDrawer } from "../components/valuation/AllocationPlannerDrawer";
import { JunkSilverCalculatorModal } from "../components/valuation/JunkSilverCalculatorModal";
import { PortfolioHistoryChart } from "../components/valuation/PortfolioHistoryChart";
import { WeightedAvgCostCard } from "../components/valuation/WeightedAvgCostCard";
import { api, getActiveWorkspaceId, type UserWorkspace } from "../lib/api";
import { CATEGORY_LABELS, METAL_LABELS, formatOz } from "../lib/format";
import {
  SUPPORTED_CURRENCIES,
  VALUATION_MODE_LABELS,
  formatMoney,
  isSupportedCurrency,
  loadValuationView,
  saveValuationView,
  type ValuationMode,
  type ValuationViewPrefs,
} from "../lib/valuationView";
import { usePrivacyBlur } from "../lib/privacyBlur";
import { useWorkspacePermissions } from "../lib/workspaceContext";

const SPOT_AUTO_REFRESH_MS = 5 * 60 * 1000;

export function DashboardPage({
  activeWorkspace,
  currentUser,
  onUserUpdated,
}: {
  activeWorkspace?: UserWorkspace;
  currentUser?: import("../lib/api").AuthUser;
  onUserUpdated?: (user: import("../lib/api").AuthUser) => void;
} = {}) {
  const { workspace, canEdit } = useWorkspacePermissions(activeWorkspace);
  const activeWorkspaceId = workspace?.id ?? getActiveWorkspaceId() ?? "default";
  const qc = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const [junkOpen, setJunkOpen] = useState(false);
  const [plannerOpen, setPlannerOpen] = useState(false);
  const [confirmSampleInsertOpen, setConfirmSampleInsertOpen] = useState(false);
  const [confirmSampleDeleteOpen, setConfirmSampleDeleteOpen] = useState(false);
  const [checklistDismissedLocal, setChecklistDismissedLocal] = useState(false);

  const dismissOnboardingMut = useMutation({
    mutationFn: () => api.dismissOnboarding(),
    onSuccess: (updated) => {
      setChecklistDismissedLocal(true);
      onUserUpdated?.(updated);
      qc.invalidateQueries({ queryKey: ["auth-me"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Could not dismiss checklist.");
    },
  });

  const insertSamplesMut = useMutation({
    mutationFn: () => api.insertSampleItems(),
    onSuccess: (res) => {
      setConfirmSampleInsertOpen(false);
      toast.success(`Added ${res.created_count} sample items to your vault.`);
      qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["auth-me"] });
    },
    onError: (err: Error) => {
      setConfirmSampleInsertOpen(false);
      toast.error(err.message || "Could not add sample items.");
    },
  });

  const deleteSamplesMut = useMutation({
    mutationFn: () => api.deleteSampleItems(),
    onSuccess: (res) => {
      setConfirmSampleDeleteOpen(false);
      toast.success(`Removed ${res.deleted_count} sample items.`);
      qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["auth-me"] });
    },
    onError: (err: Error) => {
      setConfirmSampleDeleteOpen(false);
      toast.error(err.message || "Could not remove sample items.");
    },
  });
  // Currency + Retail/Liquidation preference is persisted per vault (workspace).
  const [storedView, setStoredView] = useState<{ workspaceId: string; prefs: ValuationViewPrefs } | null>(
    null
  );
  const view: ValuationViewPrefs =
    storedView && storedView.workspaceId === activeWorkspaceId
      ? storedView.prefs
      : loadValuationView(activeWorkspaceId);
  const updateView = (patch: Partial<ValuationViewPrefs>) => {
    const next = { ...view, ...patch };
    saveValuationView(activeWorkspaceId, next);
    setStoredView({ workspaceId: activeWorkspaceId, prefs: next });
  };
  const { enabled: blurOn, maskMoney } = usePrivacyBlur();
  // `money` is for public data (live spot); `pmoney` masks portfolio-private dollar figures.
  const money = (value: string | number | null | undefined) => formatMoney(value, view.currency);
  const pmoney = (value: string | number | null | undefined) => maskMoney(money(value));
  const liquidation = view.mode === "LIQUIDATION";

  const {
    data: summary,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["portfolio-summary", activeWorkspaceId, view.currency, view.mode],
    queryFn: () => api.getSummary({ currency: view.currency, valuation_mode: view.mode }),
    placeholderData: keepPreviousData,
    refetchInterval: SPOT_AUTO_REFRESH_MS,
    refetchIntervalInBackground: false,
  });

  // Tier info only drives UX hints (lock icons); the API remains the enforcement point.
  const { data: billing } = useQuery({
    queryKey: ["billing-status"],
    queryFn: () => (typeof api.getBillingStatus === "function" ? api.getBillingStatus() : null),
    retry: false,
    staleTime: 60_000,
  });

  const refreshSpots = useMutation({
    mutationFn: api.refreshSpots,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["portfolio-summary", activeWorkspaceId] });
      qc.invalidateQueries({ queryKey: ["items"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to refresh live spot prices.");
    },
  });

  if (isError && !summary) {
    return (
      <div className="p-6 rounded-2xl bg-rose-950/20 border border-rose-500/30 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3 text-sm text-rose-200">
          <AlertCircle className="h-5 w-5 text-rose-400 shrink-0" />
          <div>
            <div className="font-semibold">Unable to load portfolio overview</div>
            <div className="text-xs text-rose-300/80 mt-0.5">
              {error instanceof Error ? error.message : "Network or server error."}
            </div>
          </div>
        </div>
        <button
          type="button"
          onClick={() => refetch()}
          className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-100 shrink-0"
        >
          Retry
        </button>
      </div>
    );
  }

  if (isLoading || !summary) {
    return (
      <div
        className="space-y-6 animate-pulse"
        aria-busy="true"
        aria-label="Loading portfolio overview"
      >
        <div className="flex items-center justify-between gap-4">
          <div className="space-y-2">
            <div className="h-7 w-48 bg-slate-800 rounded-lg" />
            <div className="h-4 w-64 bg-slate-900 rounded-lg" />
          </div>
          <div className="h-9 w-32 bg-slate-900 rounded-xl border border-slate-800" />
        </div>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-28 bg-slate-900 rounded-2xl border border-slate-800 p-4 space-y-3">
              <div className="h-3 w-20 bg-slate-800 rounded" />
              <div className="h-6 w-28 bg-slate-800 rounded" />
              <div className="h-3 w-16 bg-slate-800/70 rounded" />
            </div>
          ))}
        </div>
        <div className="h-64 bg-slate-900 rounded-2xl border border-slate-800" />
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="h-56 bg-slate-900 rounded-2xl border border-slate-800" />
          <div className="h-56 bg-slate-900 rounded-2xl border border-slate-800" />
        </div>
      </div>
    );
  }

  const displayRate = Number(summary.fx_rate || 1) || 1;
  const rawSilver = Number(summary.spot_prices.SILVER);
  const silverSpotUsd = rawSilver > 0 ? rawSilver / displayRate : null;

  const hasUnrealizedPnl =
    summary.unrealized_pnl !== "" &&
    summary.unrealized_pnl !== null &&
    summary.unrealized_pnl !== undefined &&
    Number(summary.total_cost_basis || 0) > 0;
  const pnlNum = hasUnrealizedPnl ? Number(summary.unrealized_pnl) : 0;
  const hasRealizedPnl =
    summary.realized_pnl !== "" &&
    summary.realized_pnl !== null &&
    summary.realized_pnl !== undefined &&
    Number(summary.realized_pnl) !== 0;
  const realizedPnlNum = hasRealizedPnl ? Number(summary.realized_pnl) : 0;

  const showChecklist =
    summary.total_items === 0 &&
    !checklistDismissedLocal &&
    !currentUser?.onboarding_dismissed_at;
  const hasSampleItems = Boolean(currentUser?.onboarding_steps?.has_sample_items);

  return (
    <div className="space-y-6">
      {showChecklist && (
        <section
          aria-label="Getting started checklist"
          className="p-5 rounded-2xl bg-slate-900 border border-amber-500/30 space-y-4"
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <Sparkles className="h-5 w-5 text-amber-400 shrink-0" />
              <div>
                <h2 className="text-sm font-bold text-slate-100">Welcome to your vault</h2>
                <p className="text-xs text-slate-400">
                  Complete these steps to set up your collection, or explore with sample items.
                </p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              {canEdit && (
                <button
                  type="button"
                  onClick={() => setConfirmSampleInsertOpen(true)}
                  className="px-3 py-1.5 rounded-xl bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/30 text-amber-300 text-xs font-semibold"
                >
                  Add sample items
                </button>
              )}
              <button
                type="button"
                disabled={dismissOnboardingMut.isPending}
                onClick={() => dismissOnboardingMut.mutate()}
                className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold"
              >
                Dismiss
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <Link
              to="/scan"
              className="p-3 rounded-xl bg-slate-950 border border-slate-800 hover:border-amber-500/40 flex items-start gap-2.5 transition"
            >
              {currentUser?.onboarding_steps?.has_items ? (
                <CheckCircle2 className="h-4 w-4 text-emerald-400 mt-0.5 shrink-0" />
              ) : (
                <Circle className="h-4 w-4 text-slate-500 mt-0.5 shrink-0" />
              )}
              <div>
                <p className="text-xs font-semibold text-slate-100">1. Add an item</p>
                <p className="text-[11px] text-slate-400">Scan a photo or pick a one-tap preset.</p>
              </div>
            </Link>
            <Link
              to="/collection"
              className="p-3 rounded-xl bg-slate-950 border border-slate-800 hover:border-amber-500/40 flex items-start gap-2.5 transition"
            >
              {currentUser?.onboarding_steps?.has_import ? (
                <CheckCircle2 className="h-4 w-4 text-emerald-400 mt-0.5 shrink-0" />
              ) : (
                <Circle className="h-4 w-4 text-slate-500 mt-0.5 shrink-0" />
              )}
              <div>
                <p className="text-xs font-semibold text-slate-100">2. Import a CSV</p>
                <p className="text-[11px] text-slate-400">Bring an existing spreadsheet into your vault.</p>
              </div>
            </Link>
            <Link
              to="/settings"
              className="p-3 rounded-xl bg-slate-950 border border-slate-800 hover:border-amber-500/40 flex items-start gap-2.5 transition"
            >
              {currentUser?.onboarding_steps?.has_vision_key ? (
                <CheckCircle2 className="h-4 w-4 text-emerald-400 mt-0.5 shrink-0" />
              ) : (
                <Circle className="h-4 w-4 text-slate-500 mt-0.5 shrink-0" />
              )}
              <div>
                <p className="text-xs font-semibold text-slate-100">3. Add a vision key (Optional)</p>
                <p className="text-[11px] text-slate-400">Connect Gemini, OpenAI, or Claude BYOK.</p>
              </div>
            </Link>
          </div>
        </section>
      )}

      {hasSampleItems && canEdit && (
        <div className="p-3.5 rounded-2xl bg-amber-500/10 border border-amber-500/30 flex flex-wrap items-center justify-between gap-3 text-xs">
          <span className="text-amber-200">
            This vault includes sample items (labeled <strong>Sample —</strong>). Remove them anytime without affecting real items.
          </span>
          <button
            type="button"
            onClick={() => setConfirmSampleDeleteOpen(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 border border-rose-500/40 text-rose-200 font-semibold"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Delete sample items
          </button>
        </div>
      )}

      <ConfirmDialog
        open={confirmSampleInsertOpen}
        title="Add Sample Collection?"
        description="This inserts 5 synthetic sample items (titles begin with 'Sample —') into your empty vault so you can explore valuation, melt math, and charts. Sample items count toward your item quota and can be deleted in one click."
        confirmLabel="Add sample items"
        isPending={insertSamplesMut.isPending}
        onCancel={() => setConfirmSampleInsertOpen(false)}
        onConfirm={() => insertSamplesMut.mutate()}
      />

      <ConfirmDialog
        open={confirmSampleDeleteOpen}
        title="Delete Sample Items?"
        description="This removes every sample item in the active vault and leaves all real items untouched."
        confirmLabel="Delete sample items"
        isPending={deleteSamplesMut.isPending}
        onCancel={() => setConfirmSampleDeleteOpen(false)}
        onConfirm={() => deleteSamplesMut.mutate()}
      />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Portfolio Overview</h1>
          <p className="text-sm text-slate-400">
            {summary.total_items} items across {summary.unique_entries} catalog entries
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="dashboard-currency">
            Display currency
          </label>
          <select
            id="dashboard-currency"
            value={view.currency}
            onChange={(e) => {
              if (isSupportedCurrency(e.target.value)) updateView({ currency: e.target.value });
            }}
            className="rounded-xl bg-slate-900 border border-slate-800 px-3 py-2 text-xs font-semibold text-slate-100"
          >
            {SUPPORTED_CURRENCIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <div
            role="group"
            aria-label="Valuation mode"
            className="flex rounded-xl bg-slate-900 border border-slate-800 p-0.5 text-xs font-semibold"
          >
            {(["RETAIL", "LIQUIDATION"] as ValuationMode[]).map((mode) => (
              <button
                key={mode}
                type="button"
                aria-pressed={view.mode === mode}
                onClick={() => updateView({ mode })}
                className={`px-3 py-1.5 rounded-[10px] transition cursor-pointer ${
                  view.mode === mode
                    ? "bg-amber-500 text-slate-950"
                    : "text-slate-400 hover:text-slate-100"
                }`}
              >
                {VALUATION_MODE_LABELS[mode]}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => setJunkOpen(true)}
            className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-xs font-semibold text-slate-100"
          >
            <Calculator className="h-3.5 w-3.5 text-amber-400" />
            Junk Silver
          </button>
          <button
            type="button"
            onClick={() => setPlannerOpen(true)}
            className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-xs font-semibold text-slate-100"
          >
            <Scale className="h-3.5 w-3.5 text-amber-400" />
            Rebalance
          </button>
          <Link
            to="/alerts"
            className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-xs font-semibold text-slate-100"
          >
            <Bell className="h-3.5 w-3.5 text-amber-400" />
            Alerts
          </Link>
        {canEdit && (
            <Link
              to="/scan"
              className="flex items-center gap-2 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold transition"
            >
              <Camera className="h-4 w-4" />
              Scan / Add
            </Link>
        )}
        </div>
      </div>

      {summary.fx_stale && view.currency !== "USD" && (
        <div role="status" className="text-xs text-amber-300/90">
          Using last-known {view.currency} exchange rate (live FX feed unavailable).
        </div>
      )}

      {/* Live Spot Ticker */}
      <div className="flex flex-wrap items-center gap-3 p-3 rounded-2xl bg-slate-900/80 border border-slate-800 text-xs">
        <div className="flex items-center gap-1.5 px-2">
          <span className="font-semibold text-amber-400 uppercase tracking-wider">
            Live Spot
          </span>
          <button
            type="button"
            onClick={() => refreshSpots.mutate()}
            disabled={refreshSpots.isPending}
            aria-label="Refresh live spot prices"
            title="Refresh live spot prices"
            className="p-1 rounded-md text-slate-400 hover:text-amber-300 hover:bg-slate-800 transition disabled:opacity-50 cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshSpots.isPending ? "animate-spin" : ""}`} />
          </button>
        </div>
        {["GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER"].map((metal) => (
          <div
            key={metal}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-800"
          >
            <span className="text-slate-400">{metal}:</span>
            <span className="font-mono font-semibold text-slate-100">
              {summary.spot_prices[metal] ? money(summary.spot_prices[metal]) : "—"}
            </span>
          </div>
        ))}
        {summary.gold_silver_ratio && (
          <div className="ml-auto flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-300">
            <span>GSR:</span>
            <span className="font-mono font-semibold">{summary.gold_silver_ratio}:1</span>
          </div>
        )}
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800">
          <div className="text-xs text-slate-400 mb-1">
            {liquidation ? "Total Liquidation Bid" : "Total Market Value"}
          </div>
          <div className="text-2xl font-bold text-amber-300 font-mono">
            {pmoney(summary.total_market_value)}
          </div>
        </div>
        <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800">
          <div className="text-xs text-slate-400 mb-1">Total Melt Value</div>
          <div className="text-2xl font-bold text-slate-100 font-mono">
            {pmoney(summary.total_melt_value)}
          </div>
        </div>
        <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800">
          <div className="text-xs text-slate-400 mb-1">Total Cost Basis</div>
          <div className="text-2xl font-bold text-slate-200 font-mono">
            {pmoney(summary.total_cost_basis)}
          </div>
        </div>
        <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800">
          <div className="text-xs text-slate-400 mb-1">Unrealized P&amp;L</div>
          {!hasUnrealizedPnl ? (
            <div className="text-2xl font-bold font-mono text-slate-400">—</div>
          ) : (
            <div
              className={`text-2xl font-bold font-mono flex items-center gap-1 ${
                pnlNum >= 0 ? "text-emerald-400" : "text-rose-400"
              }`}
            >
              {pnlNum >= 0 ? (
                <TrendingUp className="h-5 w-5" />
              ) : (
                <TrendingDown className="h-5 w-5" />
              )}
              {pnlNum >= 0 && !blurOn ? "+" : ""}
              {pmoney(summary.unrealized_pnl)}
            </div>
          )}
          {hasRealizedPnl && (
            <div
              className={`text-xs font-mono mt-1 ${
                realizedPnlNum >= 0 ? "text-emerald-400/90" : "text-rose-400/90"
              }`}
            >
              Realized: {realizedPnlNum >= 0 && !blurOn ? "+" : ""}
              {pmoney(summary.realized_pnl)}
            </div>
          )}
        </div>
      </div>

      <PortfolioHistoryChart
        workspaceId={activeWorkspaceId}
        currency={view.currency}
        fxRate={displayRate}
        billing={billing}
      />

      {/* Metal Weight & DCA Cost/oz + Category Breakdown */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800">
          <h2 className="text-sm font-semibold text-slate-200 mb-4">
            Metal Weight &amp; Average Cost (DCA)
          </h2>
          {summary.metal_breakdown.length === 0 ? (
            <p className="text-sm text-slate-500">No bullion items cataloged yet.</p>
          ) : (
            <div className="space-y-3">
              {summary.metal_breakdown.map((m) => (
                <div
                  key={m.metal_type}
                  className="flex items-center justify-between p-3 rounded-xl bg-slate-950 border border-slate-800/80"
                >
                  <div>
                    <div className="font-medium text-sm text-slate-100">
                      {METAL_LABELS[m.metal_type] || m.metal_type}
                    </div>
                    <div className="text-xs text-slate-400">
                      {formatOz(m.fine_troy_oz)} • Avg Cost:{" "}
                      {m.avg_cost_per_troy_oz ? `${pmoney(m.avg_cost_per_troy_oz)}/ozt` : "—"}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-sm font-mono font-semibold text-slate-100">
                      {pmoney(m.market_value)}
                    </div>
                    <div className="text-xs font-mono text-slate-400">
                      Melt {pmoney(m.melt_value)}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800">
          <h2 className="text-sm font-semibold text-slate-200 mb-4">Holdings by Category</h2>
          {summary.category_breakdown.length === 0 ? (
            <p className="text-sm text-slate-500">No items cataloged yet.</p>
          ) : (
            <div className="space-y-2.5">
              {summary.category_breakdown.map((c) => (
                <div
                  key={c.category}
                  className="flex items-center justify-between p-3 rounded-xl bg-slate-950 border border-slate-800/80"
                >
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-slate-200">
                      {CATEGORY_LABELS[c.category] || c.category}
                    </span>
                    <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-400">
                      {c.count}
                    </span>
                  </div>
                  <span className="text-sm font-mono font-semibold text-amber-300">
                    {pmoney(c.market_value)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <WeightedAvgCostCard
        workspaceId={activeWorkspaceId}
        currency={view.currency}
        fxRate={displayRate}
        spotPrices={summary.spot_prices}
      />

      {/* Most Valuable Items */}
      <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-sm font-semibold text-slate-200">Most Valuable Items</h2>
          <Link
            to="/collection?sort=-market_value_total"
            className="text-xs text-amber-400 hover:text-amber-300 flex items-center gap-1"
          >
            View all sorted <ArrowUpRight className="h-3.5 w-3.5" />
          </Link>
        </div>
        {summary.top_valuable_items.length === 0 ? (
          <div className="text-center py-8 text-slate-500 text-sm">
            {canEdit ? (
              <>
                Your vault is empty. Tap <strong className="text-amber-400">Scan / Add</strong> to
                catalog your first coin, banknote, bar, or slab.
              </>
            ) : (
              "This shared vault is currently empty (read-only access)."
            )}
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {summary.top_valuable_items.map((item) => (
              <Link
                key={item.id}
                to={`/items/${item.id}`}
                className="flex items-center gap-3 p-3 rounded-xl bg-slate-950 border border-slate-800 hover:border-amber-500/40 transition"
              >
                <div className="h-14 w-14 rounded-lg bg-slate-900 border border-slate-800 overflow-hidden shrink-0 flex items-center justify-center text-xs text-slate-600">
                  {item.primary_thumbnail_url || item.primary_photo_url ? (
                    <img
                      src={(item.primary_thumbnail_url || item.primary_photo_url)!}
                      srcSet={buildSrcSet(item.primary_variants)}
                      sizes="56px"
                      width={56}
                      height={56}
                      alt={item.title}
                      loading="lazy"
                      decoding="async"
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    CATEGORY_LABELS[item.category]?.slice(0, 4) || "ITEM"
                  )}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-slate-100 truncate">{item.title}</div>
                  <div className="text-xs text-slate-400">
                    x{item.quantity} • {item.grading_service !== "NONE" ? item.grading_service : CATEGORY_LABELS[item.category]}
                  </div>
                </div>
                <div className="text-right shrink-0">
                  <div className="text-sm font-mono font-bold text-amber-300">
                    {pmoney(item.total_market_value)}
                  </div>
                  {item.is_estimate && (
                    <span className="text-[10px] text-slate-500 uppercase">Est.</span>
                  )}
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
      <AllocationPlannerDrawer
        open={plannerOpen}
        onClose={() => setPlannerOpen(false)}
        workspaceId={activeWorkspaceId}
        currency={view.currency}
        fxRate={displayRate}
        canEdit={canEdit}
        billing={billing}
      />
      <JunkSilverCalculatorModal
        open={junkOpen}
        onClose={() => setJunkOpen(false)}
        silverSpotUsd={silverSpotUsd}
        onPrefillIntake={
          canEdit
            ? (preset) => {
                setJunkOpen(false);
                navigate("/scan", { state: { junkSilverPreset: preset } });
              }
            : undefined
        }
      />
    </div>
  );
}

