import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, FolderTree, Pencil, Plus, RefreshCw, Star, Trash2, Vault } from "lucide-react";
import { useState } from "react";
import { ConfirmDialog } from "../ConfirmDialog";
import { useToast } from "../ToastProvider";
import {
  api,
  getWorkspaceRole,
  type AuthUser,
  type UserWorkspace,
  type WorkspaceSettings,
} from "../../lib/api";
import { formatUsd } from "../../lib/format";

interface VaultsManagementSectionProps {
  vaults: UserWorkspace[];
  isLoading: boolean;
  isError: boolean;
  error?: Error | null;
  onRetry: () => void;
  resolvedUser?: AuthUser;
  workspaceSettings?: WorkspaceSettings;
  showOverviewHub: boolean;
  isOwner: boolean;
  isSharedActive: boolean;
  onNotice: (msg: string) => void;
  onSwitchWorkspace?: (workspaceId: string) => Promise<void> | void;
  onWorkspacesChanged?: () => Promise<void> | void;
}

export function VaultsManagementSection({
  vaults,
  isLoading,
  isError,
  error,
  onRetry,
  resolvedUser,
  workspaceSettings,
  showOverviewHub,
  isOwner,
  isSharedActive,
  onNotice,
  onSwitchWorkspace,
  onWorkspacesChanged,
}: VaultsManagementSectionProps) {
  const qc = useQueryClient();
  const toast = useToast();

  const [newVaultName, setNewVaultName] = useState("");
  const [newVaultDesc, setNewVaultDesc] = useState("");
  const [newVaultCurrency, setNewVaultCurrency] = useState("USD");
  const [editingVault, setEditingVault] = useState<UserWorkspace | null>(null);
  const [editVaultName, setEditVaultName] = useState("");
  const [editVaultDesc, setEditVaultDesc] = useState("");
  const [editVaultCurrency, setEditVaultCurrency] = useState("USD");
  const [editVaultAutoSort, setEditVaultAutoSort] = useState(true);
  const [pendingDeleteVault, setPendingDeleteVault] = useState<UserWorkspace | null>(null);

  const createVaultMut = useMutation({
    mutationFn: () =>
      api.createWorkspace({
        name: newVaultName.trim(),
        description: newVaultDesc.trim(),
        default_currency: newVaultCurrency.trim() || "USD",
      }),
    onSuccess: async (created) => {
      setNewVaultName("");
      setNewVaultDesc("");
      onNotice(`Created vault "${created.name}".`);
      toast.success(`Created vault "${created.name}".`);
      await qc.invalidateQueries({ queryKey: ["workspaces"] });
      await onWorkspacesChanged?.();
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to create vault.");
    },
  });

  const updateVaultMut = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: string;
      payload: {
        name?: string;
        description?: string;
        default_currency?: string;
        auto_sort_enabled?: boolean;
      };
    }) => api.updateWorkspace(id, payload),
    onSuccess: async (updated) => {
      setEditingVault(null);
      onNotice(`Updated vault "${updated.name}".`);
      toast.success(`Updated vault "${updated.name}".`);
      await qc.invalidateQueries({ queryKey: ["workspaces"] });
      await qc.invalidateQueries({ queryKey: ["workspace-settings"] });
      await onWorkspacesChanged?.();
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to update vault.");
    },
  });

  const setDefaultVaultMut = useMutation({
    mutationFn: (id: string) => api.setDefaultWorkspace(id),
    onSuccess: async (updated) => {
      onNotice(`"${updated.name}" is now your default vault.`);
      toast.success(`"${updated.name}" set as default.`);
      await qc.invalidateQueries({ queryKey: ["workspaces"] });
      await qc.invalidateQueries({ queryKey: ["workspace-settings"] });
      await qc.invalidateQueries({ queryKey: ["credentials"] });
      await onWorkspacesChanged?.();
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to set default vault.");
    },
  });

  const deleteVaultMut = useMutation({
    mutationFn: (id: string) => api.deleteWorkspace(id),
    onSuccess: async (_, deletedId) => {
      const remaining = vaults.filter((v) => v.id !== deletedId);
      const fallback = remaining.find((v) => v.is_default) || remaining[0];
      setPendingDeleteVault(null);
      toast.success("Vault deleted.");
      await qc.invalidateQueries({ queryKey: ["workspaces"] });
      if (resolvedUser?.workspace.id === deletedId && fallback && onSwitchWorkspace) {
        await onSwitchWorkspace(fallback.id);
      } else {
        await onWorkspacesChanged?.();
      }
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to delete vault.");
    },
  });

  const toggleAutoSortMut = useMutation({
    mutationFn: (enabled: boolean) => api.updateWorkspaceSettings({ auto_sort_enabled: enabled }),
    onSuccess: (ws) => {
      const msg = ws.auto_sort_enabled
        ? "Auto-Sort enabled for new items."
        : "Auto-Sort disabled. New items will not be sorted automatically.";
      onNotice(msg);
      toast.success(msg);
      qc.invalidateQueries({ queryKey: ["workspace-settings"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to update Auto-Sort setting.");
    },
  });

  const toggleCompletenessMut = useMutation({
    mutationFn: (enabled: boolean) =>
      api.updateWorkspaceSettings({ collection_completeness_report_enabled: enabled }),
    onSuccess: (ws) => {
      const msg = ws.collection_completeness_report_enabled
        ? "Collection completeness report enabled."
        : "Collection completeness report disabled.";
      onNotice(msg);
      toast.success(msg);
      qc.invalidateQueries({ queryKey: ["workspace-settings"] });
      qc.invalidateQueries({ queryKey: ["vault-reports"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to update completeness report setting.");
    },
  });

  const resortMut = useMutation({
    mutationFn: api.resortCollection,
    onSuccess: (res) => {
      const msg = `Queued background re-sort for ${res.queued_count} unpinned item(s).`;
      onNotice(msg);
      toast.success(msg);
      qc.invalidateQueries({ queryKey: ["items"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to trigger re-sort.");
    },
  });

  const ownedVaults = vaults.filter((v) => !v.is_shared);
  const sharedVaults = vaults.filter((v) => Boolean(v.is_shared));
  const ownedTotal = ownedVaults.reduce(
    (sum, v) => sum + (parseFloat(v.total_market_value || "0") || 0),
    0,
  );
  const sharedTotal = sharedVaults.reduce(
    (sum, v) => sum + (parseFloat(v.total_market_value || "0") || 0),
    0,
  );

  return (
    <>
      <section className="p-4 rounded-2xl bg-slate-900 border border-slate-800 space-y-4">
        <div className="flex items-start gap-3">
          <Vault className="h-5 w-5 text-amber-400 mt-0.5 shrink-0" />
          <div>
            <h2 className="text-sm font-semibold text-slate-100">My Vaults</h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Organize separate collections (Personal Stack, IRA Bullion, Trading Cards). Secondary
              vaults automatically inherit BYOK API keys from your default vault unless overridden.
            </p>
          </div>
        </div>

        {isLoading && (
          <div className="flex items-center gap-2 text-xs text-slate-400 py-2">
            <RefreshCw className="h-3.5 w-3.5 animate-spin text-amber-400" />
            <span>Loading vaults...</span>
          </div>
        )}

        {isError && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center justify-between gap-2">
            <span>{error?.message || "Failed to load vaults."}</span>
            <button
              type="button"
              onClick={onRetry}
              className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 font-semibold"
            >
              Retry
            </button>
          </div>
        )}

        {showOverviewHub && vaults.length > 0 && (
          <div className="p-3.5 rounded-xl bg-slate-950/80 border border-slate-800 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold text-slate-300 uppercase tracking-wider">
                All-Vaults Overview ({vaults.length})
              </h3>
              <div className="flex flex-wrap items-center gap-3 text-xs font-mono">
                <span className="text-amber-400">
                  Owned Total: {formatUsd(ownedTotal.toFixed(2))}
                </span>
                {sharedVaults.length > 0 && (
                  <span className="text-sky-300">
                    Shared Total: {formatUsd(sharedTotal.toFixed(2))}
                  </span>
                )}
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {vaults.map((v) => {
                const isActive =
                  v.id === resolvedUser?.workspace.id || v.id === workspaceSettings?.id;
                const isSharedVault = Boolean(v.is_shared);
                const vaultRole = getWorkspaceRole(v);
                return (
                  <div
                    key={`overview-${v.id}`}
                    className={`p-3 rounded-xl border flex flex-col justify-between gap-2.5 transition ${
                      isActive
                        ? "bg-amber-500/10 border-amber-500/40 shadow-sm"
                        : "bg-slate-900/60 border-slate-800 hover:border-slate-700"
                    }`}
                  >
                    <div>
                      <div className="flex items-center justify-between gap-1.5">
                        <span className="font-semibold text-sm text-slate-100 truncate">
                          {v.name}
                        </span>
                        {isActive ? (
                          <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 text-[10px] font-semibold shrink-0">
                            Active
                          </span>
                        ) : isSharedVault ? (
                          <span className="px-2 py-0.5 rounded-full bg-sky-500/15 text-sky-300 border border-sky-500/30 text-[10px] font-medium shrink-0">
                            {vaultRole === "EDITOR" ? "Editor" : "Viewer"}
                          </span>
                        ) : v.is_default ? (
                          <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30 text-[10px] font-medium shrink-0">
                            Default
                          </span>
                        ) : null}
                      </div>
                      <div className="text-xs text-slate-400 mt-1 flex items-center justify-between">
                        <span>{v.item_count ?? 0} items</span>
                        <span className="font-mono text-slate-200">
                          {formatUsd(v.total_market_value)}
                        </span>
                      </div>
                    </div>
                    {!isActive && onSwitchWorkspace && (
                      <button
                        type="button"
                        onClick={() => void onSwitchWorkspace(v.id)}
                        className="w-full py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 transition text-center"
                      >
                        Switch to this Vault
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (newVaultName.trim() && !createVaultMut.isPending) {
              createVaultMut.mutate();
            }
          }}
          className="grid grid-cols-1 sm:grid-cols-4 gap-2.5 items-end"
        >
          <div className="sm:col-span-2">
            <label htmlFor="new-vault-name" className="block text-xs text-slate-400 mb-1">
              New Vault Name
            </label>
            <input
              id="new-vault-name"
              required
              value={newVaultName}
              onChange={(e) => setNewVaultName(e.target.value)}
              placeholder="e.g. IRA Bullion"
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            />
          </div>
          <div>
            <label htmlFor="new-vault-desc" className="block text-xs text-slate-400 mb-1">
              Description
            </label>
            <input
              id="new-vault-desc"
              value={newVaultDesc}
              onChange={(e) => setNewVaultDesc(e.target.value)}
              placeholder="Optional description"
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            />
          </div>
          <div className="flex gap-2">
            <div className="w-20">
              <label htmlFor="new-vault-currency" className="block text-xs text-slate-400 mb-1">
                Curr
              </label>
              <input
                id="new-vault-currency"
                maxLength={3}
                value={newVaultCurrency}
                onChange={(e) => setNewVaultCurrency(e.target.value.toUpperCase())}
                className="w-full px-2.5 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm uppercase"
              />
            </div>
            <button
              type="submit"
              disabled={!newVaultName.trim() || createVaultMut.isPending}
              className="flex-1 inline-flex items-center justify-center gap-1 px-3 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs disabled:opacity-50"
            >
              <Plus className="h-3.5 w-3.5" />
              {createVaultMut.isPending ? "Creating..." : "Create Vault"}
            </button>
          </div>
        </form>

        {vaults.length > 0 && (
          <div className="space-y-2.5">
            {(() => {
              const ownedCount = ownedVaults.length;
              return vaults.map((v) => {
                const isActive =
                  v.id === resolvedUser?.workspace.id || v.id === workspaceSettings?.id;
                const isEditingThis = editingVault?.id === v.id;
                const isSharedVault = Boolean(v.is_shared);
                const vaultRole = getWorkspaceRole(v);
                return (
                  <div
                    key={v.id}
                    className={`p-3.5 rounded-xl border space-y-3 ${
                      isActive
                        ? "bg-amber-500/5 border-amber-500/40"
                        : "bg-slate-950/70 border-slate-800"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="font-semibold text-sm text-slate-100">{v.name}</span>
                          {isSharedVault ? (
                            <>
                              <span className="px-2 py-0.5 rounded-full bg-sky-500/15 text-sky-300 border border-sky-500/30 text-[10px] font-medium">
                                Shared
                              </span>
                              <span className="px-2 py-0.5 rounded-full bg-slate-800 text-amber-300 border border-slate-700 text-[10px] font-medium">
                                {vaultRole === "EDITOR" ? "Editor" : "Viewer"}
                              </span>
                            </>
                          ) : (
                            v.is_default && (
                              <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30 text-[10px] font-medium">
                                Default
                              </span>
                            )
                          )}
                          {isActive && (
                            <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 text-[10px] font-medium">
                              Active
                            </span>
                          )}
                        </div>
                        <div className="text-xs text-slate-400 mt-0.5">
                          {v.item_count ?? 0} entries • {formatUsd(v.total_market_value)} •{" "}
                          {v.default_currency}
                          {isSharedVault && v.owner_email ? ` • Owner: ${v.owner_email}` : ""}
                          {v.description ? ` • ${v.description}` : ""}
                        </div>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        {!isActive && onSwitchWorkspace && (
                          <button
                            type="button"
                            onClick={() => void onSwitchWorkspace(v.id)}
                            className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200"
                          >
                            Switch
                          </button>
                        )}
                        {!isSharedVault && !v.is_default && (
                          <button
                            type="button"
                            disabled={setDefaultVaultMut.isPending}
                            onClick={() => setDefaultVaultMut.mutate(v.id)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-amber-300 disabled:opacity-50"
                          >
                            <Star className="h-3 w-3" /> Set Default
                          </button>
                        )}
                        {!isSharedVault && (
                          <>
                            <button
                              type="button"
                              aria-label={`Edit vault ${v.name}`}
                              onClick={() => {
                                if (isEditingThis) {
                                  setEditingVault(null);
                                } else {
                                  setEditingVault(v);
                                  setEditVaultName(v.name);
                                  setEditVaultDesc(v.description || "");
                                  setEditVaultCurrency(v.default_currency || "USD");
                                  setEditVaultAutoSort(v.auto_sort_enabled ?? true);
                                }
                              }}
                              className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300"
                            >
                              <Pencil className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              disabled={ownedCount <= 1 || deleteVaultMut.isPending}
                              title={
                                ownedCount <= 1
                                  ? "You must keep at least one vault"
                                  : `Delete ${v.name}`
                              }
                              aria-label={`Delete vault ${v.name}`}
                              onClick={() => setPendingDeleteVault(v)}
                              className="p-1.5 rounded-lg bg-slate-800 hover:bg-rose-500/20 text-slate-400 hover:text-rose-300 disabled:opacity-30"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          </>
                        )}
                      </div>
                    </div>

                    {isEditingThis && !isSharedVault && (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          if (!editVaultName.trim()) return;
                          updateVaultMut.mutate({
                            id: v.id,
                            payload: {
                              name: editVaultName.trim(),
                              description: editVaultDesc.trim(),
                              default_currency: editVaultCurrency.trim() || "USD",
                              auto_sort_enabled: editVaultAutoSort,
                            },
                          });
                        }}
                        className="pt-2.5 border-t border-slate-800 grid grid-cols-1 sm:grid-cols-3 gap-2.5"
                      >
                        <input
                          aria-label="Edit vault name"
                          required
                          value={editVaultName}
                          onChange={(e) => setEditVaultName(e.target.value)}
                          className="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs"
                        />
                        <input
                          aria-label="Edit vault description"
                          value={editVaultDesc}
                          onChange={(e) => setEditVaultDesc(e.target.value)}
                          placeholder="Description"
                          className="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs"
                        />
                        <div className="flex items-center gap-2">
                          <input
                            aria-label="Edit vault currency"
                            maxLength={3}
                            value={editVaultCurrency}
                            onChange={(e) => setEditVaultCurrency(e.target.value.toUpperCase())}
                            className="w-16 px-2 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs uppercase"
                          />
                          <label className="inline-flex items-center gap-1.5 text-xs text-slate-300">
                            <input
                              type="checkbox"
                              checked={editVaultAutoSort}
                              onChange={(e) => setEditVaultAutoSort(e.target.checked)}
                              className="h-3.5 w-3.5 accent-amber-500"
                            />
                            Auto-Sort
                          </label>
                          <button
                            type="submit"
                            disabled={updateVaultMut.isPending}
                            className="ml-auto inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-amber-500 text-slate-950 font-semibold text-xs"
                          >
                            <Check className="h-3 w-3" /> Save
                          </button>
                        </div>
                      </form>
                    )}
                  </div>
                );
              });
            })()}
          </div>
        )}
      </section>

      {isOwner && !isSharedActive && (
        <section className="p-4 rounded-2xl bg-slate-900 border border-slate-800 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-start gap-3">
              <FolderTree className="h-5 w-5 text-amber-400 mt-0.5 shrink-0" />
              <div>
                <h2 className="text-sm font-semibold text-slate-100">Collection Auto-Sort</h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Automatically classify new items in the background into Coins, Paper Currency,
                  Bars, and Rounds with Country/Ancient or Mint/Pourer sub-categories using local
                  rules.
                </p>
              </div>
            </div>
            <label className="inline-flex items-center gap-2 cursor-pointer select-none">
              <input
                type="checkbox"
                aria-label="Auto-Sort Collection Items"
                checked={workspaceSettings?.auto_sort_enabled ?? true}
                disabled={toggleAutoSortMut.isPending}
                onChange={(e) => toggleAutoSortMut.mutate(e.target.checked)}
                className="h-4 w-4 rounded border-slate-700 bg-slate-950 text-amber-500 focus:ring-amber-500"
              />
              <span className="text-xs font-medium text-slate-200">
                {(workspaceSettings?.auto_sort_enabled ?? true) ? "Enabled" : "Disabled"}
              </span>
            </label>
          </div>
          <div className="pt-2 border-t border-slate-800/80 flex items-center justify-between gap-3">
            <span className="text-xs text-slate-500">
              Manually overridden items are always preserved during re-sort.
            </span>
            <button
              type="button"
              disabled={resortMut.isPending}
              onClick={() => resortMut.mutate()}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 disabled:opacity-50"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${resortMut.isPending ? "animate-spin" : ""}`}
              />
              {resortMut.isPending ? "Queuing..." : "Re-sort Unpinned Items"}
            </button>
          </div>
          <div className="pt-3 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-100">Collection Completeness Report</h3>
              <p className="text-xs text-slate-400 mt-0.5">
                Show started-set gaps on Reports using static packs and shared learnings (on by
                default).
              </p>
            </div>
            <label className="inline-flex items-center gap-2 cursor-pointer select-none">
              <input
                type="checkbox"
                aria-label="Collection Completeness Report"
                checked={workspaceSettings?.collection_completeness_report_enabled ?? true}
                disabled={toggleCompletenessMut.isPending}
                onChange={(e) => toggleCompletenessMut.mutate(e.target.checked)}
                className="h-4 w-4 rounded border-slate-700 bg-slate-950 text-amber-500 focus:ring-amber-500"
              />
              <span className="text-xs font-medium text-slate-200">
                {(workspaceSettings?.collection_completeness_report_enabled ?? true)
                  ? "Enabled"
                  : "Disabled"}
              </span>
            </label>
          </div>
        </section>
      )}

      <ConfirmDialog
        open={pendingDeleteVault !== null}
        title="Delete Vault?"
        description={
          pendingDeleteVault
            ? `Deleting "${pendingDeleteVault.name}" will permanently delete all catalog items, containers, photos, and overrides inside it.${
                pendingDeleteVault.is_default
                  ? " Your earliest remaining vault will become your default vault and inherit any non-overridden BYOK keys."
                  : ""
              }`
            : ""
        }
        confirmLabel="Delete Vault"
        isPending={deleteVaultMut.isPending}
        onCancel={() => setPendingDeleteVault(null)}
        onConfirm={() => {
          if (pendingDeleteVault) deleteVaultMut.mutate(pendingDeleteVault.id);
        }}
      />
    </>
  );
}
