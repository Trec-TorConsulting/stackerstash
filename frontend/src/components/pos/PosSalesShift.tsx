import { useCallback, useEffect, useMemo, useState } from "react";
import { CloudOff, Download, RefreshCw, Search } from "lucide-react";
import { useToast } from "../ToastProvider";
import { saveBlob } from "../../lib/dealerApi";
import { posApi, type PosTransactionRow } from "../../lib/posApi";
import { formatUsd, parseCents, centsToString } from "../../lib/posMoney";
import { BTN_SECONDARY, FIELD, Section, errorMessage } from "./posUi";

interface Props {
  online: boolean;
}

type StatusFilter = "ALL" | "COMPLETED" | "NEEDS_REVIEW" | "HELD";

function safeCents(value: string): number {
  try {
    return parseCents(value || "0");
  } catch {
    return 0;
  }
}

function csvCell(value: string | number): string {
  const s = String(value);
  return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function buildShiftCsv(rows: PosTransactionRow[]): string {
  const header = ["Timestamp", "Staff", "Items", "State", "Subtotal", "Tax", "Surcharge", "Trade-In", "Total", "Status", "Flags", "Offline"];
  const body = rows.map((tx) => [
    tx.synced_at,
    tx.staff_name,
    tx.lines.map((l) => `${l.description} x${l.quantity}`).join("; "),
    tx.state_code,
    tx.subtotal,
    tx.tax_amount,
    tx.surcharge_amount,
    tx.trade_in_credit,
    tx.total,
    tx.status,
    tx.flags.join("; "),
    tx.offline ? "YES" : "NO",
  ]);
  return [header, ...body].map((r) => r.map(csvCell).join(",")).join("\n");
}

const BADGE: Record<string, string> = {
  COMPLETED: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  NEEDS_REVIEW: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  HELD: "bg-rose-500/15 text-rose-300 border-rose-500/30",
};

export function PosSalesShift({ online }: Props) {
  const toast = useToast();
  const [rows, setRows] = useState<PosTransactionRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("ALL");
  const [query, setQuery] = useState("");

  const load = useCallback(async () => {
    if (!online) {
      setErr("Shift ledger requires a connection to load synced server transactions.");
      return;
    }
    setLoading(true);
    setErr(null);
    try {
      setRows(await posApi.listTransactions());
    } catch (e) {
      setErr(errorMessage(e, "Could not load shift transactions."));
    } finally {
      setLoading(false);
    }
  }, [online]);

  useEffect(() => {
    void load();
  }, [load]);

  const stats = useMemo(() => {
    let gross = 0;
    let tax = 0;
    let surcharge = 0;
    let tradeIn = 0;
    let flagged = 0;
    for (const tx of rows) {
      gross += safeCents(tx.total);
      tax += safeCents(tx.tax_amount);
      surcharge += safeCents(tx.surcharge_amount);
      tradeIn += safeCents(tx.trade_in_credit);
      if (tx.status !== "COMPLETED" || tx.flags.length > 0) flagged += 1;
    }
    return { gross, tax, surcharge, tradeIn, flagged };
  }, [rows]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return rows.filter((tx) => {
      if (statusFilter !== "ALL" && tx.status !== statusFilter) return false;
      if (!q) return true;
      const itemsText = tx.lines.map((l) => l.description).join(" ");
      return `${tx.staff_name} ${tx.state_code} ${tx.client_tx_id} ${itemsText}`.toLowerCase().includes(q);
    });
  }, [rows, statusFilter, query]);

  async function downloadPdf(tx: PosTransactionRow) {
    try {
      saveBlob(`receipt-${tx.client_tx_id.slice(0, 8)}.pdf`, await posApi.receiptPdf(tx.id));
    } catch (e) {
      toast.error(errorMessage(e, "Could not download receipt PDF."));
    }
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3" aria-label="Shift summary">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3.5">
          <p className="text-[11px] uppercase tracking-wide text-slate-400">Gross Sales</p>
          <p className="text-xl font-semibold text-slate-100 tabular-nums">{formatUsd(centsToString(stats.gross))}</p>
          <p className="text-xs text-slate-500">{rows.length} tx</p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3.5">
          <p className="text-[11px] uppercase tracking-wide text-slate-400">Sales Tax Collected</p>
          <p className="text-xl font-semibold text-sky-300 tabular-nums">{formatUsd(centsToString(stats.tax))}</p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3.5">
          <p className="text-[11px] uppercase tracking-wide text-slate-400">Card Surcharges</p>
          <p className="text-xl font-semibold text-slate-100 tabular-nums">{formatUsd(centsToString(stats.surcharge))}</p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3.5">
          <p className="text-[11px] uppercase tracking-wide text-slate-400">Trade-In Credits</p>
          <p className="text-xl font-semibold text-amber-300 tabular-nums">{formatUsd(centsToString(stats.tradeIn))}</p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3.5">
          <p className="text-[11px] uppercase tracking-wide text-slate-400">Flagged / Review</p>
          <p className={`text-xl font-semibold tabular-nums ${stats.flagged > 0 ? "text-rose-300" : "text-emerald-300"}`}>
            {stats.flagged}
          </p>
        </div>
      </div>

      <Section
        title="Synced Sales Ledger"
        aside={
          <div className="flex items-center gap-2">
            <button
              type="button"
              className={BTN_SECONDARY}
              disabled={rows.length === 0}
              onClick={() =>
                saveBlob("pos-shift-report.csv", new Blob([buildShiftCsv(visible)], { type: "text/csv;charset=utf-8;" }))
              }
            >
              <Download className="inline h-3.5 w-3.5 mr-1" /> Export Shift CSV
            </button>
            <button type="button" className={BTN_SECONDARY} disabled={!online || loading} onClick={() => void load()}>
              <RefreshCw className="inline h-3.5 w-3.5 mr-1" /> Refresh
            </button>
          </div>
        }
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            {(["ALL", "COMPLETED", "NEEDS_REVIEW", "HELD"] as StatusFilter[]).map((key) => {
              const count = key === "ALL" ? rows.length : rows.filter((r) => r.status === key).length;
              return (
                <button
                  key={key}
                  type="button"
                  onClick={() => setStatusFilter(key)}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-medium border ${
                    statusFilter === key
                      ? "bg-amber-500/20 text-amber-200 border-amber-500/40"
                      : "bg-slate-950 text-slate-400 border-slate-800 hover:text-slate-200"
                  }`}
                >
                  {key.replace("_", " ")} ({count})
                </button>
              );
            })}
          </div>
          <div className="relative w-full sm:w-64">
            <Search className="h-3.5 w-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              aria-label="Search POS transactions"
              className={`${FIELD} pl-8 !py-1.5 !text-xs`}
              placeholder="Search staff, items, state…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
        </div>

        {!online ? (
          <p className="text-xs text-amber-300 flex items-center gap-1.5">
            <CloudOff className="h-3.5 w-3.5" /> {err}
          </p>
        ) : err ? (
          <p className="text-xs text-rose-300">{err}</p>
        ) : loading ? (
          <p className="text-xs text-slate-400">Loading transactions…</p>
        ) : visible.length === 0 ? (
          <p className="text-xs text-slate-500">No synced POS transactions match this view.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-left uppercase tracking-wide text-slate-400">
                  <th className="pb-2 font-medium">Time</th>
                  <th className="pb-2 font-medium">Staff</th>
                  <th className="pb-2 font-medium">Items</th>
                  <th className="pb-2 font-medium">State</th>
                  <th className="pb-2 font-medium text-right">Tax</th>
                  <th className="pb-2 font-medium text-right">Total</th>
                  <th className="pb-2 font-medium">Status</th>
                  <th className="pb-2 font-medium text-right">Receipt</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {visible.map((tx) => (
                  <tr key={tx.id}>
                    <td className="py-2 pr-2 text-slate-400 whitespace-nowrap">
                      {new Date(tx.synced_at).toLocaleString()}
                    </td>
                    <td className="py-2 pr-2 text-slate-200">{tx.staff_name || "Owner"}</td>
                    <td className="py-2 pr-2 text-slate-300">
                      {tx.lines.map((l) => `${l.description} ×${l.quantity}`).join(", ")}
                    </td>
                    <td className="py-2 pr-2 text-slate-400">{tx.state_code || "—"}</td>
                    <td className="py-2 pr-2 text-right tabular-nums text-slate-300">
                      {formatUsd(centsToString(safeCents(tx.tax_amount)))}
                    </td>
                    <td className="py-2 pr-2 text-right tabular-nums font-medium text-slate-100">
                      {formatUsd(centsToString(safeCents(tx.total)))}
                    </td>
                    <td className="py-2 pr-2">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded-full text-[10px] font-medium border ${
                          BADGE[tx.status] ?? "bg-slate-800 text-slate-300 border-slate-700"
                        }`}
                      >
                        {tx.status}
                      </span>
                      {tx.offline && <span className="ml-1 text-[10px] text-amber-300">Offline</span>}
                      {tx.flags.length > 0 && (
                        <span className="ml-1 text-[10px] text-amber-300">{tx.flags.join(", ")}</span>
                      )}
                    </td>
                    <td className="py-2 text-right">
                      <button type="button" className={BTN_SECONDARY} onClick={() => void downloadPdf(tx)}>
                        PDF
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>
    </div>
  );
}
