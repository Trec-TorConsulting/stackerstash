import { useMutation } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useId, useState } from "react";
import { ApiError } from "../../lib/api";
import { formatUsd } from "../../lib/format";
import { liquidityApi, type QuoteRequest } from "../../lib/liquidityApi";
import { Modal } from "../Modal";
import { useToast } from "../ToastProvider";

interface Props {
  open: boolean;
  onClose: () => void;
  item: { id: string; title: string };
}

export function GetQuotesModal({ open, onClose, item }: Props) {
  const titleId = useId();
  const toast = useToast();
  const [quoteType, setQuoteType] = useState<"BUYBACK" | "CONSIGNMENT">("BUYBACK");
  const [result, setResult] = useState<QuoteRequest | null>(null);

  const createMut = useMutation({
    mutationFn: () => liquidityApi.createQuote(item.id, quoteType),
    onSuccess: (data) => {
      setResult(data);
      toast.success("Quote request sent — partners will respond with offers.");
    },
    onError: (err) =>
      toast.error(err instanceof ApiError ? err.message : "Could not create quote request."),
  });

  return (
    <Modal
      open={open}
      onClose={onClose}
      ariaLabelledBy={titleId}
      panelClassName="w-full max-w-lg rounded-2xl bg-slate-900 border border-slate-800 p-5 shadow-2xl"
      portal
    >
      <div className="flex items-start justify-between gap-3 mb-3">
        <div>
          <h2 id={titleId} className="text-lg font-semibold text-slate-100">
            Get 3 Liquidation Quotes
          </h2>
          <p className="text-sm text-slate-400 mt-1">{item.title}</p>
        </div>
        <button type="button" onClick={onClose} className="p-1.5 text-slate-400" aria-label="Close">
          <X className="h-5 w-5" />
        </button>
      </div>
      <p className="text-xs text-slate-500 mb-4">
        Partners receive item specs, cert #, and photos only — no home address, container, or purchase
        history.
      </p>
      {!result ? (
        <div className="space-y-3">
          <label className="block text-sm">
            <span className="text-xs text-slate-400">Quote type</span>
            <select
              value={quoteType}
              onChange={(e) => setQuoteType(e.target.value as "BUYBACK" | "CONSIGNMENT")}
              className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800"
            >
              <option value="BUYBACK">Cash buyback</option>
              <option value="CONSIGNMENT">Auction consignment</option>
            </select>
          </label>
          <button
            type="button"
            disabled={createMut.isPending}
            onClick={() => createMut.mutate()}
            className="w-full px-4 py-2 rounded-xl bg-amber-500 text-slate-950 font-semibold disabled:opacity-40"
          >
            {createMut.isPending ? "Submitting…" : "Request quotes"}
          </button>
        </div>
      ) : (
        <div className="space-y-2 text-sm">
          <p className="text-emerald-300">Request {result.status}</p>
          {(result.responses || []).map((r) => (
            <div key={r.id} className="rounded-xl border border-slate-800 px-3 py-2 flex justify-between">
              <span>{r.partner_name}</span>
              <span className="text-amber-200">{formatUsd(Number(r.offered_amount))}</span>
            </div>
          ))}
          {!result.responses?.length && (
            <p className="text-slate-500 text-xs">Waiting for partner responses (up to 3).</p>
          )}
        </div>
      )}
    </Modal>
  );
}
