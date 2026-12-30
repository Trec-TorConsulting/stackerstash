import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Search, X } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, type ContainerNode } from "../../lib/api";
import { Modal } from "../Modal";
import { useToast } from "../ToastProvider";

export interface ContainerAssignItemsModalProps {
  container: ContainerNode | null;
  onClose: () => void;
}

export function ContainerAssignItemsModal({
  container,
  onClose,
}: ContainerAssignItemsModalProps) {
  const qc = useQueryClient();
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [unassignedOnly, setUnassignedOnly] = useState(false);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());

  useEffect(() => {
    setSearch("");
    setUnassignedOnly(false);
    setSelectedIds(new Set());
  }, [container?.id]);

  const {
    data: items = [],
    isLoading,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["container-assign-items", container?.id, search],
    queryFn: () =>
      api.getItems({
        ...(search.trim() ? { q: search.trim() } : {}),
        limit: "100",
      }),
    enabled: Boolean(container),
  });

  const assignMut = useMutation({
    mutationFn: () =>
      api.bulkUpdateItems({
        item_ids: Array.from(selectedIds),
        container_id: container!.id,
      }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["containers"] });
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
      qc.invalidateQueries({ queryKey: ["container-assign-items"] });
      toast.success(
        `Moved ${res.updated_count} item${res.updated_count === 1 ? "" : "s"} into "${container!.name}".`
      );
      onClose();
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to move items into container.");
    },
  });

  if (!container) return null;

  const candidates = items.filter(
    (item) => item.container_id !== container.id && (!unassignedOnly || !item.container_id)
  );

  function toggleItem(id: string) {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }

  return (
    <Modal
      open={true}
      onClose={onClose}
      ariaLabel={`Add items to ${container.name}`}
      panelClassName="w-full max-w-xl max-h-[85dvh] overflow-y-auto rounded-2xl bg-slate-900 border border-slate-800 p-5 shadow-2xl space-y-4"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-bold text-slate-100">Add items to {container.name}</h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Select existing vault items to move into this container.
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close add items modal"
          className="text-slate-400 hover:text-slate-100 p-1 rounded-lg hover:bg-slate-800 transition"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="h-4 w-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="text"
            aria-label="Search vault items to add"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by title, year, cert, or serial..."
            className="w-full pl-9 pr-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100 focus:outline-none focus:border-amber-500/50"
          />
        </div>
        <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={unassignedOnly}
            onChange={(e) => setUnassignedOnly(e.target.checked)}
            className="rounded border-slate-700 bg-slate-950 text-amber-500 focus:ring-amber-500"
          />
          Unassigned only
        </label>
        {candidates.length > 0 && (
          <div className="flex items-center gap-2 text-xs ml-auto">
            <button
              type="button"
              onClick={() => setSelectedIds(new Set(candidates.map((c) => c.id)))}
              className="text-amber-300 hover:text-amber-200 font-medium"
            >
              Select all ({candidates.length})
            </button>
            {selectedIds.size > 0 && (
              <button
                type="button"
                onClick={() => setSelectedIds(new Set())}
                className="text-slate-400 hover:text-slate-200"
              >
                Clear ({selectedIds.size})
              </button>
            )}
          </div>
        )}
      </div>

      <div className="max-h-72 overflow-y-auto divide-y divide-slate-800 rounded-xl border border-slate-800 bg-slate-950">
        {isLoading ? (
          <div className="p-6 text-center text-sm text-slate-400">Loading vault items...</div>
        ) : isError ? (
          <div className="p-6 text-center space-y-2">
            <div className="inline-flex items-center gap-2 text-sm text-rose-300">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>Could not load vault items.</span>
            </div>
            <div>
              <button
                type="button"
                onClick={() => void refetch()}
                className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200"
              >
                Retry
              </button>
            </div>
          </div>
        ) : candidates.length === 0 ? (
          <div className="p-6 text-center text-sm text-slate-500">
            No matching items available to add.
          </div>
        ) : (
          candidates.map((item) => {
            const subLine = [
              item.year,
              item.grading_service && item.grading_service !== "NONE"
                ? [item.grading_service, item.grade].filter(Boolean).join(" ")
                : null,
              item.cert_number ? `#${item.cert_number}` : null,
            ]
              .filter(Boolean)
              .join(" • ");
            const checked = selectedIds.has(item.id);
            return (
              <label
                key={item.id}
                className={`flex items-center justify-between gap-3 px-3.5 py-2.5 cursor-pointer transition ${
                  checked ? "bg-amber-500/10" : "hover:bg-slate-900/70"
                }`}
              >
                <div className="flex items-start gap-3 min-w-0">
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggleItem(item.id)}
                    className="mt-0.5 rounded border-slate-700 bg-slate-900 text-amber-500 focus:ring-amber-500"
                  />
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-slate-100 truncate">{item.title}</div>
                    {subLine && (
                      <div className="text-xs text-slate-400 truncate">{subLine}</div>
                    )}
                  </div>
                </div>
                <span
                  className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium border ${
                    item.container_name
                      ? "bg-slate-900 border-slate-700 text-slate-300"
                      : "bg-slate-900/60 border-slate-800 text-slate-500"
                  }`}
                >
                  {item.container_name ? `In: ${item.container_name}` : "Unassigned"}
                </span>
              </label>
            );
          })
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        <Link
          to={`/scan?container_id=${container.id}`}
          onClick={onClose}
          className="text-xs font-medium text-amber-300 hover:text-amber-200 transition"
        >
          Scan new items into {container.name} →
        </Link>
        <div className="flex items-center gap-2 ml-auto">
          <button
            type="button"
            onClick={onClose}
            className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 transition"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={selectedIds.size === 0 || assignMut.isPending}
            onClick={() => assignMut.mutate()}
            className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs disabled:opacity-50 transition"
          >
            {assignMut.isPending
              ? "Moving..."
              : `Move ${selectedIds.size} item${selectedIds.size === 1 ? "" : "s"}`}
          </button>
        </div>
      </div>
    </Modal>
  );
}
