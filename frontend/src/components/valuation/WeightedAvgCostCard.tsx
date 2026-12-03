import { useQuery } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import { api } from "../../lib/api";
import { METAL_LABELS, formatOz } from "../../lib/format";
import { pctDiff, toNumber } from "../../lib/portfolioChart";
import { formatMoney } from "../../lib/valuationView";

interface WeightedAvgCostCardProps {
  workspaceId: string;
  currency: string;
  /** USD -> display currency multiplier. */
  fxRate: number;
  /** Live spot prices already in display currency (from the portfolio summary). */
  spotPrices: Record<string, string>;
}

/** Weighted average cost per troy ounce by metal, compared with live spot. */
export function WeightedAvgCostCard({ workspaceId, currency, fxRate, spotPrices }: WeightedAvgCostCardProps) {
  // Same key as the chart's default range so React Query serves both from one request.
  const { data, isLoading, isError } = useQuery({
    queryKey: ["portfolio-history", workspaceId, "1M"],
    queryFn: () => api.getValuationHistory("1M"),
    retry: false,
  });
  const rows = data?.weighted_avg_cost ?? [];

  return (
    <section
      aria-label="Weighted average cost per troy ounce"
      className="p-5 rounded-2xl bg-slate-900 border border-slate-800"
      data-testid="weighted-avg-cost"
    >
      <h2 className="text-sm font-semibold text-slate-200 mb-1">Weighted Avg Cost / ozt</h2>
      <p className="text-xs text-slate-500 mb-4">Total paid ÷ fine ounces, excluding items with no recorded cost.</p>
      {isLoading ? (
        <div className="h-20 rounded-xl bg-slate-950 animate-pulse" />
      ) : isError ? (
        <p className="text-sm text-slate-500">Average cost is unavailable right now.</p>
      ) : rows.length === 0 ? (
        <p className="text-sm text-slate-500">No bullion items cataloged yet.</p>
      ) : (
        <div className="space-y-3">
          {rows.map((r) => {
            const avg = toNumber(r.avg_cost_per_troy_oz);
            const avgDisplay = avg === null ? null : avg * fxRate;
            const spot = toNumber(spotPrices[r.metal_type]);
            const premium = pctDiff(avgDisplay, spot);
            return (
              <div
                key={r.metal_type}
                data-testid={`avg-cost-${r.metal_type}`}
                className="p-3 rounded-xl bg-slate-950 border border-slate-800/80"
              >
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <div className="font-medium text-sm text-slate-100">
                      {METAL_LABELS[r.metal_type] || r.metal_type}
                    </div>
                    <div className="text-xs text-slate-400">{formatOz(r.fine_troy_oz)} held</div>
                  </div>
                  <div className="text-right">
                    <div className="text-sm font-mono font-semibold text-amber-300">
                      {avgDisplay === null ? "—" : `${formatMoney(avgDisplay, currency)}/ozt`}
                    </div>
                    <div className="text-xs font-mono text-slate-400">
                      {spot === null ? "Spot —" : `Spot ${formatMoney(spot, currency)}`}
                      {premium !== null && (
                        <span className={premium >= 0 ? " text-rose-300" : " text-emerald-300"}>
                          {" "}
                          ({premium >= 0 ? "+" : ""}
                          {premium.toFixed(1)}% vs spot)
                        </span>
                      )}
                    </div>
                  </div>
                </div>
                {r.partial_coverage && (
                  <div className="mt-2 flex items-center gap-1.5 text-[11px] text-amber-300/90">
                    <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />
                    Based on {Number(r.coverage_pct).toFixed(0)}% of ounces ({r.uncosted_items} item
                    {r.uncosted_items === 1 ? "" : "s"} without cost)
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
