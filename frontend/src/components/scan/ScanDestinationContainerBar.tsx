import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FolderPlus, FolderTree, X } from "lucide-react";
import { useState } from "react";
import { api } from "../../lib/api";
import { useToast } from "../ToastProvider";

export interface ScanDestinationContainerBarProps {
  containerId: string;
  flatContainers: Array<{ id: string; label: string }>;
  onChange: (containerId: string) => void;
  activeWorkspaceId?: string;
}

function stripTreePrefix(label: string): string {
  return label.replace(/^(—\s*)+/, "");
}

export function ScanDestinationContainerBar({
  containerId,
  flatContainers,
  onChange,
  activeWorkspaceId: _activeWorkspaceId,
}: ScanDestinationContainerBarProps) {
  const qc = useQueryClient();
  const toast = useToast();
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [newType, setNewType] = useState("BOX");
  const [newParentId, setNewParentId] = useState("");

  const matched = containerId ? flatContainers.find((c) => c.id === containerId) : undefined;
  const selectedLabel = containerId
    ? matched
      ? stripTreePrefix(matched.label)
      : "Selected container"
    : "";

  const createMut = useMutation({
    mutationFn: () =>
      api.createContainer({
        name: newName.trim(),
        container_type: newType,
        parent_id: newParentId || null,
        location_notes: "",
      }),
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ["containers"] });
      onChange(created.id);
      setNewName("");
      setNewParentId("");
      setShowCreate(false);
      toast.success(`Created "${created.name}" and selected it as destination.`);
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to create container.");
    },
  });

  return (
    <div
      className={`p-3.5 rounded-2xl border transition space-y-2.5 ${
        containerId
          ? "bg-amber-500/5 border-amber-500/40"
          : "bg-slate-900 border-slate-800"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <FolderTree className={`h-4 w-4 shrink-0 ${containerId ? "text-amber-400" : "text-slate-400"}`} />
          <span className="text-sm font-semibold text-slate-100">Destination Container</span>
        </div>
        {containerId && (
          <div className="flex items-center gap-1.5">
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 border border-amber-500/40 px-2.5 py-0.5 text-xs font-medium text-amber-300">
              Scanning into: {selectedLabel}
            </span>
            <button
              type="button"
              onClick={() => onChange("")}
              aria-label="Clear destination container"
              className="inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-xs text-slate-400 hover:text-slate-100 hover:bg-slate-800 transition"
            >
              <X className="h-3 w-3" />
              Clear
            </button>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <select
          aria-label="Destination container"
          value={containerId}
          onChange={(e) => onChange(e.target.value)}
          className="flex-1 min-w-[200px] px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100 focus:outline-none focus:border-amber-500/50"
        >
          <option value="">No container (unassigned)</option>
          {flatContainers.map((c) => (
            <option key={c.id} value={c.id}>
              {c.label}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={() => setShowCreate((prev) => !prev)}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 text-xs font-medium text-slate-100 transition shrink-0"
        >
          <FolderPlus className="h-3.5 w-3.5 text-amber-400" />
          + New container
        </button>
      </div>

      <p className="text-xs text-slate-400">
        {containerId
          ? `Every item you save (including Save & Scan Next and Batch uploads) will be placed into "${selectedLabel}" automatically.`
          : "Optional — pick a box, tube, or safe before scanning so every item lands there automatically."}
      </p>

      {showCreate && (
        <div role="region" aria-label="Create destination container">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (newName.trim()) {
                createMut.mutate();
              }
            }}
            className="mt-1 pt-3 border-t border-slate-800 flex flex-wrap items-center gap-2"
          >
            <input
              type="text"
              aria-label="Quick container name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="e.g. Slab Box 01"
              className="flex-1 min-w-[160px] px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100 focus:outline-none focus:border-amber-500/50"
            />
            <select
              aria-label="Quick container type"
              value={newType}
              onChange={(e) => setNewType(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-100"
            >
              <option value="BOX">Box</option>
              <option value="SAFE">Safe / Vault</option>
              <option value="TUBE">Coin Tube</option>
              <option value="BINDER">Binder / Album</option>
              <option value="OTHER">Other</option>
            </select>
            <select
              aria-label="Quick container parent"
              value={newParentId}
              onChange={(e) => setNewParentId(e.target.value)}
              className="px-2.5 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-100"
            >
              <option value="">Top Level</option>
              {flatContainers.map((c) => (
                <option key={c.id} value={c.id}>
                  Inside: {c.label}
                </option>
              ))}
            </select>
            <div className="flex items-center gap-1.5 ml-auto">
              <button
                type="button"
                onClick={() => setShowCreate(false)}
                className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-slate-300 transition"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={!newName.trim() || createMut.isPending}
                className="px-3 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs disabled:opacity-50 transition"
              >
                {createMut.isPending ? "Creating..." : "Create & Select"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
