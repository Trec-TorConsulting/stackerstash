import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../lib/api";

export function ReportsPage() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["vault-reports"],
    queryFn: () => api.getVaultReports(),
  });

  if (isLoading) return <p className="text-sm text-slate-400">Loading reports...</p>;
  if (isError || !data) return <p className="text-sm text-rose-300">Reports could not be loaded.</p>;

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold text-slate-100">Reports</h1>
        <p className="text-sm text-slate-300" data-testid="comparison-label">
          {data.comparison_label}
        </p>
      </header>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">Sell comparison</h2>
        {data.sell_comparison.length === 0 ? (
          <p className="text-sm text-slate-400">No weighted items with a purchase price to compare.</p>
        ) : (
          <ul className="space-y-1 text-sm">
            {data.sell_comparison.map((row) => (
              <li key={row.id}>
                {row.title}: retail {row.retail_vs_cost} vs cost, bid {row.liquidation_vs_cost} vs cost
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">Metal allocation</h2>
        <ul className="text-sm">
          {data.metal_allocation.map((row) => (
            <li key={row.metal_type}>
              {row.metal_type}: {row.fine_troy_oz} ozt, melt {row.melt_value}
            </li>
          ))}
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">Missing weight</h2>
        <ul className="text-sm">
          {data.missing_weight.map((row) => (
            <li key={row.id}>{row.title}</li>
          ))}
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">Premium and under melt</h2>
        <ul className="text-sm">
          {data.premium_gaps.map((row) => (
            <li key={row.id}>
              {row.title}: {row.kind} {row.gap}
            </li>
          ))}
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">Cost basis gaps</h2>
        <ul className="text-sm">
          {data.cost_basis_gaps.map((row) => (
            <li key={row.id}>{row.title}</li>
          ))}
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">Containers</h2>
        <ul className="text-sm">
          {data.containers.map((row) => (
            <li key={row.container}>
              {row.container}: {row.count}
            </li>
          ))}
        </ul>
      </section>

      {data.collection_completeness && (
        <section className="space-y-2" data-testid="collection-completeness">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
            Collection completeness
          </h2>
          {data.collection_completeness.collections.length === 0 ? (
            <p className="text-sm text-slate-400">
              No started collections yet. Add items from a series to see gaps.
            </p>
          ) : (
            <ul className="space-y-3 text-sm">
              {data.collection_completeness.collections.map((row) => (
                <li key={row.set_key} className="rounded-xl border border-slate-800 bg-slate-900/60 p-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-medium text-slate-100">{row.name}</span>
                    <span className="text-xs text-slate-400">
                      {row.owned}/{row.total || "?"} · {Math.round((row.progress || 0) * 100)}% ·{" "}
                      {row.status}
                    </span>
                  </div>
                  {row.status === "unknown_gaps" && (
                    <p className="mt-1 text-xs text-amber-300/90">
                      Checklist unknown — enable vision BYOK to learn gaps, or wait for catalog coverage.
                    </p>
                  )}
                  {row.status === "catalog_limited" && (
                    <p className="mt-1 text-xs text-slate-500">Catalog coverage is limited for this set.</p>
                  )}
                  {row.missing.length > 0 && (
                    <p className="mt-1 text-xs text-slate-400">
                      Missing: {row.missing.map((m) => m.label).slice(0, 8).join(", ")}
                      {row.missing.length > 8 ? "…" : ""}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      <nav className="flex gap-4 text-sm">
        <Link to={data.tax_export_path}>Tax export</Link>
        <Link to={data.insurance_packet_path}>Insurance packet</Link>
      </nav>
    </div>
  );
}
