import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Info, X } from "lucide-react";
import { useId, useMemo, useState, type FormEvent } from "react";
import {
  api,
  type TaxDisposeInput,
  type TaxDisposeResult,
  type TaxLot,
  type TaxMethod,
  type TaxTerm,
} from "../../lib/api";
import { formatUsd } from "../../lib/format";
import { Modal } from "../Modal";
import { useToast } from "../ToastProvider";

export const TAX_METHOD_LABELS: Record<TaxMethod, string> = {
  FIFO: "FIFO (oldest lots first)",
  LIFO: "LIFO (newest lots first)",
  SPECIFIC_ID: "Specific ID (choose lots)",
};

export const TAX_TERM_LABELS: Record<TaxTerm, string> = {
  SHORT: "Short-term",
  LONG: "Long-term (28% collectibles)",
  UNKNOWN_TERM: "UNKNOWN_TERM (verify date)",
};

export const FORM_1099B_GENERAL_NOTICE =
  "Form 1099-B awareness: dealers may report certain bulk bullion sales (such as 1 kg / 100 oz gold bars, 1,000 oz silver bars, or 25+ one-ounce Krugerrands or Gold Maples) to the IRS. Every taxable sale is reportable by you whether or not a 1099-B is issued. This is informational, not tax advice.";

interface RecordSaleModalProps {
  open: boolean;
  onClose: () => void;
  item: { id: string; title: string; quantity: number };
}

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

export function RecordSaleModal({ open, onClose, item }: RecordSaleModalProps) {
  const titleId = useId();
  const toast = useToast();
  const qc = useQueryClient();
  const [quantity, setQuantity] = useState("1");
  const [unitPrice, setUnitPrice] = useState("");
  const [fees, setFees] = useState("0");
  const [disposedDate, setDisposedDate] = useState(todayIso());
  const [method, setMethod] = useState<TaxMethod>("FIFO");
  const [specific, setSpecific] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<TaxDisposeResult | null>(null);

  const lotsQuery = useQuery({
    queryKey: ["tax-lots", item.id],
    queryFn: () => api.listTaxLots({ itemId: item.id }),
    enabled: open,
  });
  const lots: TaxLot[] = useMemo(() => lotsQuery.data ?? [], [lotsQuery.data]);
  const remaining = lots.reduce((sum, lot) => sum + lot.quantity_remaining, 0);

  function buildPayload(simulate: boolean): TaxDisposeInput | null {
    const qty = Number(quantity);
    const price = Number(unitPrice);
    if (!Number.isInteger(qty) || qty <= 0) {
      setError("Enter a whole quantity greater than zero.");
      return null;
    }
    if (remaining > 0 && qty > remaining) {
      setError(`Only ${remaining} unit(s) remain in open lots.`);
      return null;
    }
    if (unitPrice.trim() === "" || !Number.isFinite(price) || price < 0) {
      setError("Enter a valid sale price per unit.");
      return null;
    }
    const feeValue = Number(fees || "0");
    if (!Number.isFinite(feeValue) || feeValue < 0) {
      setError("Fees must be zero or greater.");
      return null;
    }
    const payload: TaxDisposeInput = {
      item_id: item.id,
      quantity: qty,
      unit_price: price,
      fees: feeValue,
      method,
      disposed_date: disposedDate || undefined,
      simulate,
    };
    if (method === "SPECIFIC_ID") {
      const allocations = Object.entries(specific)
        .map(([lot_id, q]) => ({ lot_id, quantity: Number(q) }))
        .filter((a) => Number.isInteger(a.quantity) && a.quantity > 0);
      const total = allocations.reduce((sum, a) => sum + a.quantity, 0);
      if (total !== qty) {
        setError(`Specific-ID allocations (${total}) must add up to the quantity sold (${qty}).`);
        return null;
      }
      payload.allocations = allocations;
    }
    setError(null);
    return payload;
  }

  const previewMut = useMutation({
    mutationFn: (payload: TaxDisposeInput) => api.disposeTaxItem(payload),
    onSuccess: (result) => setPreview(result),
    onError: (err: Error) => {
      setPreview(null);
      setError(err.message || "Could not preview this sale.");
    },
  });

  const recordMut = useMutation({
    mutationFn: (payload: TaxDisposeInput) => api.disposeTaxItem(payload),
    onSuccess: (result) => {
      toast.success(
        result.item_status === "SOLD"
          ? "Sale recorded. Item moved to Sold."
          : `Sale recorded. ${result.remaining_quantity} unit(s) remain.`,
      );
      qc.invalidateQueries({ queryKey: ["item"] });
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
      qc.invalidateQueries({ queryKey: ["tax-lots"] });
      qc.invalidateQueries({ queryKey: ["tax-summary"] });
      onClose();
    },
    onError: (err: Error) => setError(err.message || "Failed to record sale."),
  });

  function handlePreview() {
    const payload = buildPayload(true);
    if (payload) previewMut.mutate(payload);
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const payload = buildPayload(false);
    if (payload) recordMut.mutate(payload);
  }

  const busy = previewMut.isPending || recordMut.isPending;
  const inputClass =
    "w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100";

  return (
    <Modal
      open={open}
      onClose={onClose}
      ariaLabelledBy={titleId}
      panelClassName="w-full max-w-xl max-h-[90vh] overflow-y-auto rounded-2xl bg-slate-900 border border-slate-800 p-5 shadow-2xl"
    >
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id={titleId} className="text-lg font-bold text-slate-100">
              Record Sale / Partial Disposition
            </h2>
            <p className="text-xs text-slate-400">
              {item.title} — {remaining || item.quantity} unit(s) available
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <label className="text-xs text-slate-400 space-y-1">
            <span>Quantity sold</span>
            <input
              type="number"
              min="1"
              step="1"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              className={`${inputClass} font-mono`}
            />
          </label>
          <label className="text-xs text-slate-400 space-y-1">
            <span>Sale price per unit ($)</span>
            <input
              type="number"
              min="0"
              step="any"
              inputMode="decimal"
              value={unitPrice}
              onChange={(e) => setUnitPrice(e.target.value)}
              className={`${inputClass} font-mono`}
            />
          </label>
          <label className="text-xs text-slate-400 space-y-1">
            <span>Selling fees ($)</span>
            <input
              type="number"
              min="0"
              step="any"
              inputMode="decimal"
              value={fees}
              onChange={(e) => setFees(e.target.value)}
              className={`${inputClass} font-mono`}
            />
          </label>
          <label className="text-xs text-slate-400 space-y-1">
            <span>Date sold</span>
            <input
              type="date"
              value={disposedDate}
              onChange={(e) => setDisposedDate(e.target.value)}
              className={inputClass}
            />
          </label>
          <label className="col-span-2 text-xs text-slate-400 space-y-1">
            <span>Lot selection method</span>
            <select
              value={method}
              onChange={(e) => {
                setMethod(e.target.value as TaxMethod);
                setPreview(null);
              }}
              className={inputClass}
            >
              {(Object.keys(TAX_METHOD_LABELS) as TaxMethod[]).map((m) => (
                <option key={m} value={m}>
                  {TAX_METHOD_LABELS[m]}
                </option>
              ))}
            </select>
          </label>
        </div>

        {method === "SPECIFIC_ID" && (
          <fieldset className="space-y-2 rounded-xl border border-slate-800 p-3">
            <legend className="px-1 text-xs text-slate-400">Allocate units from specific lots</legend>
            {lotsQuery.isLoading && <p className="text-xs text-slate-500">Loading lots…</p>}
            {lots.map((lot) => (
              <label key={lot.id} className="flex items-center justify-between gap-3 text-xs text-slate-300">
                <span>
                  {lot.acquired_date ?? "Undated"} · {lot.quantity_remaining} left @ {formatUsd(lot.unit_cost)}
                  {lot.basis_unknown ? " · basis unknown" : ""}
                </span>
                <input
                  type="number"
                  min="0"
                  max={lot.quantity_remaining}
                  step="1"
                  aria-label={`Quantity from lot ${lot.acquired_date ?? "undated"} ${lot.id}`}
                  value={specific[lot.id] ?? ""}
                  onChange={(e) => {
                    setSpecific({ ...specific, [lot.id]: e.target.value });
                    setPreview(null);
                  }}
                  className="w-20 rounded-lg bg-slate-950 border border-slate-800 px-2 py-1 text-right font-mono text-slate-100"
                />
              </label>
            ))}
            {!lotsQuery.isLoading && lots.length === 0 && (
              <p className="text-xs text-slate-500">No open lots found for this item.</p>
            )}
          </fieldset>
        )}

        <div
          role="note"
          data-testid="form-1099b-notice"
          className={`flex gap-2 rounded-xl border p-3 text-xs ${
            preview?.form_1099b_notice
              ? "border-amber-500/50 bg-amber-500/10 text-amber-200"
              : "border-slate-800 bg-slate-950/60 text-slate-400"
          }`}
        >
          <Info className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{preview?.form_1099b_notice ?? FORM_1099B_GENERAL_NOTICE}</span>
        </div>

        {preview && (
          <div data-testid="sale-preview" className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/60 p-3 text-xs">
            <div className="flex justify-between text-sm font-semibold text-slate-100">
              <span>Estimated realized gain / (loss)</span>
              <span data-testid="preview-gain">{formatUsd(preview.realized_gain)}</span>
            </div>
            <ul className="space-y-1 text-slate-400">
              {preview.allocations.map((a, idx) => (
                <li key={`${a.lot_id ?? "lot"}-${idx}`} className="flex justify-between gap-2">
                  <span>
                    {a.quantity} × {a.acquired_date ?? "undated"} — {TAX_TERM_LABELS[a.term]}
                  </span>
                  <span className="font-mono">{formatUsd(a.gain_loss)}</span>
                </li>
              ))}
            </ul>
            <p className="text-slate-500">
              {preview.remaining_quantity} unit(s) would remain
              {preview.item_status === "SOLD" ? " — item will move to Sold." : "."}
            </p>
          </div>
        )}

        {error && (
          <div role="alert" className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-sm text-rose-300">
            {error}
          </div>
        )}

        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={handlePreview}
            disabled={busy}
            className="px-4 py-2 rounded-xl bg-slate-900 border border-slate-700 hover:border-amber-500/40 text-sm font-semibold text-slate-200 disabled:opacity-50"
          >
            {previewMut.isPending ? "Calculating…" : "Preview gain"}
          </button>
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-sm font-semibold disabled:opacity-50"
          >
            {recordMut.isPending ? "Recording…" : "Record sale"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
