import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Users } from "lucide-react";
import { useState } from "react";
import { ApiError, api } from "../lib/api";
import { groupGradingApi } from "../lib/groupGradingApi";
import { useToast } from "../components/ToastProvider";

export function GroupGradingPage() {
  const toast = useToast();
  const qc = useQueryClient();
  const [title, setTitle] = useState("Club submission");
  const [shipping, setShipping] = useState("25");
  const [joinToken, setJoinToken] = useState("");
  const [joinItemId, setJoinItemId] = useState("");
  const [selectedBatch, setSelectedBatch] = useState<string | null>(null);

  const batchesQuery = useQuery({ queryKey: ["group-batches"], queryFn: groupGradingApi.listBatches });
  const itemsQuery = useQuery({ queryKey: ["gg-items"], queryFn: () => api.getItems({ page_size: "50" }) });
  const entriesQuery = useQuery({
    queryKey: ["group-entries", selectedBatch],
    queryFn: () => groupGradingApi.listEntries(selectedBatch!),
    enabled: Boolean(selectedBatch),
  });

  const createMut = useMutation({
    mutationFn: () =>
      groupGradingApi.createBatch({
        title,
        shared_shipping_fee: shipping,
        shared_insurance_fee: "0",
        split_mode: "PROPORTIONAL_VALUE",
      }),
    onSuccess: (b) => {
      void qc.invalidateQueries({ queryKey: ["group-batches"] });
      toast.success(`Batch created. Invite token: ${b.invite_token}`);
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed"),
  });

  const joinMut = useMutation({
    mutationFn: () => groupGradingApi.join(joinToken.trim(), { item_id: joinItemId, grading_fee: "30" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["group-batches"] });
      toast.success("Joined group batch with your item snapshot.");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Join failed"),
  });

  const items = Array.isArray(itemsQuery.data) ? itemsQuery.data : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100 flex items-center gap-2">
          <Users className="h-6 w-6 text-amber-400" /> Group Grading Hub
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          Host club submissions with invite tokens. Participants add items without exposing private vaults.
        </p>
      </div>

      <div className="grid md:grid-cols-2 gap-4">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-2">
          <h2 className="text-sm font-medium text-slate-200">Host a batch</h2>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
          />
          <input
            value={shipping}
            onChange={(e) => setShipping(e.target.value)}
            placeholder="Shared shipping $"
            className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
          />
          <button
            type="button"
            onClick={() => createMut.mutate()}
            className="px-3 py-2 rounded-xl bg-amber-500 text-slate-950 text-sm font-semibold"
          >
            Create batch
          </button>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-2">
          <h2 className="text-sm font-medium text-slate-200">Join with invite</h2>
          <input
            value={joinToken}
            onChange={(e) => setJoinToken(e.target.value)}
            placeholder="Invite token"
            className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
          />
          <select
            value={joinItemId}
            onChange={(e) => setJoinItemId(e.target.value)}
            className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
          >
            <option value="">Your item…</option>
            {items.map((it) => (
              <option key={it.id} value={it.id}>
                {it.title}
              </option>
            ))}
          </select>
          <button
            type="button"
            disabled={!joinToken || !joinItemId}
            onClick={() => joinMut.mutate()}
            className="px-3 py-2 rounded-xl bg-slate-800 text-sm disabled:opacity-40"
          >
            Submit item
          </button>
        </div>
      </div>

      <div className="space-y-2">
        {(batchesQuery.data || []).map((b) => (
          <button
            key={b.id}
            type="button"
            onClick={() => setSelectedBatch(b.id)}
            className={`w-full text-left rounded-2xl border px-4 py-3 ${
              selectedBatch === b.id ? "border-amber-500/50 bg-amber-500/10" : "border-slate-800 bg-slate-900/60"
            }`}
          >
            <p className="text-slate-100 font-medium">{b.title}</p>
            <p className="text-xs text-slate-500">
              {b.status} · {b.entry_count} entries · shared ${b.shared_total}
              {b.invite_token ? ` · invite ${b.invite_token}` : ""}
            </p>
          </button>
        ))}
      </div>

      {selectedBatch && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-2">
          <h3 className="text-sm font-medium text-slate-200">Cost-split ledger</h3>
          {(entriesQuery.data || []).map((e) => (
            <div key={e.id} className="flex justify-between text-sm text-slate-300 border-t border-slate-800 pt-2">
              <span className="truncate">{e.title_snapshot}{e.is_mine ? " (you)" : ""}</span>
              <span className="text-xs text-slate-500">
                grade ${e.grading_fee} + shared ${e.allocated_shared_fee}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
