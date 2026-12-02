import { useQuery } from "@tanstack/react-query";
import { Archive, Download, FileText, Lock } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { TAX_METHOD_LABELS } from "../components/tax/RecordSaleModal";
import { useToast } from "../components/ToastProvider";
import { ApiError, api, getActiveWorkspaceId, type TaxBucket, type UserWorkspace } from "../lib/api";
import { formatUsd } from "../lib/format";
import { usePrivacyBlur } from "../lib/privacyBlur";
import { useWorkspacePermissions } from "../lib/workspaceContext";

const DEFAULT_RATE_PERCENT = "24";

function BucketCard({
  title,
  subtitle,
  bucket,
  testId,
}: {
  title: string;
  subtitle: string;
  bucket: TaxBucket;
  testId: string;
}) {
  const { maskMoney } = usePrivacyBlur();
  return (
    <section
      data-testid={testId}
      className="p-4 rounded-2xl bg-slate-900 border border-slate-800 space-y-2"
      aria-label={title}
    >
      <div>
        <h2 className="text-sm font-semibold text-slate-100">{title}</h2>
        <p className="text-xs text-slate-500">{subtitle}</p>
      </div>
      <dl className="grid grid-cols-3 gap-2 text-xs">
        <div>
          <dt className="text-slate-500">Proceeds</dt>
          <dd className="font-mono text-slate-200">{maskMoney(formatUsd(bucket.proceeds))}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Basis</dt>
          <dd className="font-mono text-slate-200">{maskMoney(formatUsd(bucket.cost_basis))}</dd>
        </div>
        <div>
          <dt className="text-slate-500">Gain / (Loss)</dt>
          <dd
            className={`font-mono font-semibold ${
              Number(bucket.gain_loss) < 0 ? "text-rose-300" : "text-emerald-300"
            }`}
          >
            {maskMoney(formatUsd(bucket.gain_loss))}
          </dd>
        </div>
      </dl>
      <p className="text-[11px] text-slate-500">{bucket.count} lot disposition(s)</p>
    </section>
  );
}

export function TaxCenterPage({ activeWorkspace }: { activeWorkspace?: UserWorkspace }) {
  const { workspace } = useWorkspacePermissions(activeWorkspace);
  const activeWorkspaceId = workspace?.id ?? getActiveWorkspaceId() ?? "default";
  const { maskMoney } = usePrivacyBlur();
  const toast = useToast();
  const currentYear = new Date().getFullYear();
  const [year, setYear] = useState(currentYear);
  const [ratePercent, setRatePercent] = useState(DEFAULT_RATE_PERCENT);
  const [niit, setNiit] = useState(false);
  const [exporting, setExporting] = useState<"csv" | "pdf" | null>(null);
  const [upgradeNeeded, setUpgradeNeeded] = useState(false);

  const parsedRate = Number(ratePercent);
  const rateValid = ratePercent.trim() !== "" && Number.isFinite(parsedRate) && parsedRate >= 0 && parsedRate <= 100;
  const marginalRate = rateValid ? parsedRate / 100 : undefined;

  const summaryQuery = useQuery({
    queryKey: ["tax-summary", activeWorkspaceId, year, marginalRate, niit],
    queryFn: () => api.getTaxSummary({ year, marginalRate, niit }),
    enabled: rateValid,
  });
  const summary = summaryQuery.data;
  const years = Array.from(new Set([currentYear, year, ...(summary?.available_years ?? [])])).sort((a, b) => b - a);

  async function handleExport(format: "csv" | "pdf") {
    setExporting(format);
    setUpgradeNeeded(false);
    try {
      const blob = await api.exportForm8949({ year, format, marginalRate, niit });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download =
        format === "csv" ? `stackerstash-form-8949-${year}.csv` : `stackerstash-schedule-d-${year}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
      toast.success(`Form 8949 ${format.toUpperCase()} downloaded.`);
    } catch (err) {
      if (err instanceof ApiError && err.status === 402) {
        setUpgradeNeeded(true);
      }
      toast.error(err instanceof Error ? err.message : "Export failed.");
    } finally {
      setExporting(null);
    }
  }

  const exportAllowed = summary?.export_allowed ?? false;
  const est = summary?.estimated_tax;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Tax Center</h1>
          <p className="text-sm text-slate-400">
            Collectibles gains by tax year (IRC §408(m)), Form 8949 / Schedule D exports, and Jan 1 portfolio snapshots.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-xs text-slate-400 space-y-1">
            <span>Tax year</span>
            <select
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
              className="block rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100"
            >
              {years.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs text-slate-400 space-y-1">
            <span>Marginal rate (%)</span>
            <input
              type="number"
              min="0"
              max="100"
              step="any"
              value={ratePercent}
              onChange={(e) => setRatePercent(e.target.value)}
              className="block w-24 rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm font-mono text-slate-100"
            />
          </label>
          <label className="flex items-center gap-2 pb-2 text-xs text-slate-300">
            <input type="checkbox" checked={niit} onChange={(e) => setNiit(e.target.checked)} />
            Include 3.8% NIIT
          </label>
        </div>
      </div>

      {!rateValid && (
        <div role="alert" className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm">
          Enter a marginal rate between 0 and 100.
        </div>
      )}
      {summaryQuery.isError && (
        <div role="alert" className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm">
          {summaryQuery.error?.message || "Failed to load tax summary."}
        </div>
      )}
      {summaryQuery.isLoading && <p className="text-sm text-slate-400">Loading tax summary…</p>}

      {summary && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <BucketCard
              testId="short-term-summary"
              title="Short-Term Collectibles"
              subtitle="Held 365 days or less — taxed as ordinary income"
              bucket={summary.short_term}
            />
            <BucketCard
              testId="long-term-summary"
              title="Long-Term Collectibles (28% cap)"
              subtitle="Held more than 365 days — IRC §408(m) 28% maximum rate"
              bucket={summary.long_term}
            />
          </div>
          {summary.unknown_term.count > 0 && (
            <BucketCard
              testId="unknown-term-summary"
              title="UNKNOWN_TERM (Verify Date)"
              subtitle="Lots missing an acquisition date — estimated as short-term until verified"
              bucket={summary.unknown_term}
            />
          )}
          {summary.basis_unknown_rows > 0 && (
            <div role="status" className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-sm">
              {summary.basis_unknown_rows} disposition(s) have an unknown cost basis (treated as $0). Add purchase
              prices to the item lots before filing.
            </div>
          )}

          <section aria-label="Estimated tax" className="p-4 rounded-2xl bg-slate-900 border border-slate-800 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-slate-100">Estimated tax for {summary.year}</h2>
              <span className="text-xs text-slate-500">
                Net gain / (loss):{" "}
                <span data-testid="total-gain" className="font-mono text-slate-200">
                  {maskMoney(formatUsd(summary.total_gain_loss))}
                </span>
              </span>
            </div>
            <dl className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
              <div>
                <dt className="text-slate-500">Short-term tax</dt>
                <dd data-testid="est-short" className="font-mono text-slate-200">{maskMoney(formatUsd(est!.short_term_tax))}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Long-term collectibles tax</dt>
                <dd data-testid="est-long" className="font-mono text-slate-200">{maskMoney(formatUsd(est!.long_term_tax))}</dd>
              </div>
              <div>
                <dt className="text-slate-500">NIIT (3.8%)</dt>
                <dd data-testid="est-niit" className="font-mono text-slate-200">{maskMoney(formatUsd(est!.niit))}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Estimated total</dt>
                <dd data-testid="est-total" className="font-mono font-semibold text-amber-300">{maskMoney(formatUsd(est!.total))}</dd>
              </div>
            </dl>
            <p className="text-[11px] text-slate-500">{summary.disclaimer}</p>
          </section>

          <section aria-label="Form 8949 export" className="p-4 rounded-2xl bg-slate-900 border border-slate-800 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-100">Form 8949 / Schedule D packet</h2>
                <p className="text-xs text-slate-500">CPA / TurboTax-ready CSV and a PDF summary for {summary.year}.</p>
              </div>
              <div className="flex gap-2">
                {(["csv", "pdf"] as const).map((format) => (
                  <button
                    key={format}
                    type="button"
                    onClick={() => handleExport(format)}
                    disabled={!exportAllowed || exporting !== null}
                    className="flex items-center gap-2 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 text-sm font-semibold"
                  >
                    {format === "csv" ? <Download className="h-4 w-4" /> : <FileText className="h-4 w-4" />}
                    {exporting === format ? "Preparing…" : `Download ${format.toUpperCase()}`}
                  </button>
                ))}
              </div>
            </div>
            {(!exportAllowed || upgradeNeeded) && (
              <div
                role="status"
                className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-xl bg-slate-950/60 border border-slate-800 text-sm text-slate-300"
              >
                <span className="flex items-center gap-2">
                  <Lock className="h-4 w-4 text-amber-400" />
                  Form 8949 exports require an Unlimited or Dedicated plan.
                </span>
                <Link
                  to="/settings#billing"
                  className="px-3 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs"
                >
                  Upgrade Plan
                </Link>
              </div>
            )}
          </section>

          <section aria-label="Dispositions" className="p-4 rounded-2xl bg-slate-900 border border-slate-800">
            <h2 className="text-sm font-semibold text-slate-100 mb-3">Dispositions in {summary.year}</h2>
            {summary.dispositions.length === 0 ? (
              <p className="text-sm text-slate-500">No sales recorded for this tax year.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-slate-500">
                    <tr>
                      <th className="py-1 pr-3">Date sold</th>
                      <th className="py-1 pr-3">Property</th>
                      <th className="py-1 pr-3">Qty</th>
                      <th className="py-1 pr-3">Method</th>
                      <th className="py-1 pr-3 text-right">Proceeds</th>
                      <th className="py-1 text-right">Gain / (Loss)</th>
                    </tr>
                  </thead>
                  <tbody className="text-slate-300">
                    {summary.dispositions.map((d) => (
                      <tr key={d.id} className="border-t border-slate-800">
                        <td className="py-1.5 pr-3 font-mono">{d.disposed_date}</td>
                        <td className="py-1.5 pr-3">{d.description}</td>
                        <td className="py-1.5 pr-3 font-mono">{d.quantity}</td>
                        <td className="py-1.5 pr-3">{TAX_METHOD_LABELS[d.method]}</td>
                        <td className="py-1.5 pr-3 text-right font-mono">{maskMoney(formatUsd(d.gross_proceeds))}</td>
                        <td
                          className={`py-1.5 text-right font-mono ${
                            Number(d.realized_gain) < 0 ? "text-rose-300" : "text-emerald-300"
                          }`}
                        >
                          {maskMoney(formatUsd(d.realized_gain))}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section aria-label="January 1 snapshots" className="p-4 rounded-2xl bg-slate-900 border border-slate-800">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-100 mb-3">
              <Archive className="h-4 w-4 text-amber-400" />
              January 1 snapshot archive
            </h2>
            {summary.snapshots.length === 0 ? (
              <p className="text-sm text-slate-500">
                No snapshots yet. A portfolio snapshot is archived automatically every January 1 (00:00 UTC).
              </p>
            ) : (
              <ul className="divide-y divide-slate-800 text-sm">
                {summary.snapshots.map((snap) => (
                  <li key={snap.id} data-testid={`snapshot-${snap.year}`} className="flex flex-wrap justify-between gap-2 py-2">
                    <span className="font-semibold text-slate-200">{snap.year}</span>
                    <span className="text-xs text-slate-400">
                      {snap.item_count} items · {snap.total_quantity} units · basis{" "}
                      {maskMoney(formatUsd(snap.total_cost_basis))} · market {maskMoney(formatUsd(snap.total_market_value))}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}
