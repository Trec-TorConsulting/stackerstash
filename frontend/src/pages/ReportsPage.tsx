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

      <nav className="flex gap-4 text-sm">
        <Link to={data.tax_export_path}>Tax export</Link>
        <Link to={data.insurance_packet_path}>Insurance packet</Link>
      </nav>
    </div>
  );
}
