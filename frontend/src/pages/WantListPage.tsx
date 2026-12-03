import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, BellOff, CheckCircle2, Copy, Download, ExternalLink, Heart, Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useToast } from "../components/ToastProvider";
import { ApiError, api, getActiveWorkspaceId, type UserWorkspace, type WantListItem } from "../lib/api";
import { sanitizeExternalUrl } from "../lib/urlSafety";
import { GRADING_SERVICES, downloadTextFile } from "../lib/registryView";
import { useWorkspacePermissions } from "../lib/workspaceContext";

const FIELD =
  "w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100";

export function WantListPage({ activeWorkspace }: { activeWorkspace?: UserWorkspace } = {}) {
  const { workspace, canEdit } = useWorkspacePermissions(activeWorkspace);
  const wsId = workspace?.id ?? getActiveWorkspaceId() ?? "default";
  const [tab, setTab] = useState<"want" | "trade">("want");

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <Heart className="h-6 w-6 text-amber-400" /> Want-List &amp; Trade-List
        </h1>
        <p className="text-sm text-slate-400">
          Set target prices and minimum grades, get alerted when eBay listings hit your number, and share what you have
          for sale or trade.
        </p>
      </div>
      <div role="tablist" aria-label="Want-List views" className="flex gap-2">
        {(
          [
            ["want", "Want-List"],
            ["trade", "Trade-List"],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            role="tab"
            aria-selected={tab === key}
            onClick={() => setTab(key)}
            className={`px-3 py-2 rounded-xl text-sm border ${
              tab === key
                ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                : "bg-slate-900 border-slate-800 text-slate-300 hover:border-slate-600"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === "want" ? <WantTab wsId={wsId} canEdit={canEdit} /> : <TradeTab wsId={wsId} />}
    </div>
  );
}

function WantTab({ wsId, canEdit }: { wsId: string; canEdit: boolean }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [search, setSearch] = useState("");
  const [serviceFilter, setServiceFilter] = useState("");
  const [alertsOnly, setAlertsOnly] = useState(false);
  const [showFulfilled, setShowFulfilled] = useState(false);
  const [maxPriceFilter, setMaxPriceFilter] = useState("");
  const [minGradeFilter, setMinGradeFilter] = useState("");

  const [title, setTitle] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [minGrade, setMinGrade] = useState("");
  const [service, setService] = useState("");
  const [autoAlert, setAutoAlert] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [upgradeNeeded, setUpgradeNeeded] = useState(false);

  const params: Record<string, string> = {};
  if (search.trim()) params.q = search.trim();
  if (serviceFilter) params.grading_service = serviceFilter;
  if (alertsOnly) params.alerts_only = "true";
  if (showFulfilled) params.include_fulfilled = "true";
  const queryKey = ["want-items", wsId, params];
  const wantsQuery = useQuery({ queryKey, queryFn: () => api.listWantItems(params) });

  const refresh = () => qc.invalidateQueries({ queryKey: ["want-items"] });

  const createItem = useMutation({
    mutationFn: api.createWantItem,
    onSuccess: () => {
      setTitle("");
      setMaxPrice("");
      setMinGrade("");
      setAutoAlert(false);
      setFormError(null);
      setUpgradeNeeded(false);
      refresh();
      toast.success("Added to your Want-List.");
    },
    onError: (err: Error) => {
      setFormError(err.message || "Failed to add item.");
      setUpgradeNeeded(err instanceof ApiError && err.status === 402);
    },
  });

  const updateItem = useMutation({
    mutationFn: ({ id, ...payload }: { id: string } & Parameters<typeof api.updateWantItem>[1]) =>
      api.updateWantItem(id, payload),
    onSuccess: refresh,
    onError: (err: Error) => toast.error(err.message || "Failed to update item."),
  });

  const deleteItem = useMutation({
    mutationFn: api.deleteWantItem,
    onSuccess: () => {
      refresh();
      toast.info("Removed from Want-List.");
    },
    onError: (err: Error) => toast.error(err.message || "Failed to remove item."),
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    if (!title.trim()) {
      setFormError("Describe what you want (e.g. 1893-S Morgan Dollar).");
      return;
    }
    const price = maxPrice.trim() ? Number(maxPrice) : null;
    if (price !== null && (!Number.isFinite(price) || price < 0)) {
      setFormError("Enter a valid target price.");
      return;
    }
    if (autoAlert && price === null) {
      setFormError("Set a target price to enable alerts.");
      return;
    }
    createItem.mutate({
      title_query: title.trim(),
      max_price: price,
      min_grade: minGrade.trim(),
      grading_service: service,
      auto_alert: autoAlert,
    });
  }

  const items = (wantsQuery.data ?? []).filter((w) => {
    if (maxPriceFilter.trim() && !(w.max_price !== null && Number(w.max_price) <= Number(maxPriceFilter))) return false;
    if (minGradeFilter.trim() && !w.min_grade.toLowerCase().includes(minGradeFilter.trim().toLowerCase())) return false;
    return true;
  });

  return (
    <div className="space-y-5">
      {canEdit && (
        <form
          onSubmit={handleSubmit}
          noValidate
          aria-label="Add want-list item"
          className="p-5 rounded-2xl bg-slate-900 border border-slate-800 grid grid-cols-1 md:grid-cols-4 gap-3"
        >
          <label className="md:col-span-2 text-xs text-slate-400 space-y-1">
            <span>What do you want?</span>
            <input aria-label="Want title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="1893-S Morgan Dollar" className={FIELD} />
          </label>
          <label className="text-xs text-slate-400 space-y-1">
            <span>Max price ($)</span>
            <input aria-label="Max price" type="number" min="0" step="any" value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)} className={`${FIELD} font-mono`} />
          </label>
          <label className="text-xs text-slate-400 space-y-1">
            <span>Min grade</span>
            <input aria-label="Min grade" value={minGrade} onChange={(e) => setMinGrade(e.target.value)} placeholder="VF30" className={FIELD} />
          </label>
          <label className="text-xs text-slate-400 space-y-1">
            <span>Grader</span>
            <select aria-label="Grader" value={service} onChange={(e) => setService(e.target.value)} className={FIELD}>
              <option value="">Any</option>
              {GRADING_SERVICES.filter((g) => g !== "NONE").map((g) => (
                <option key={g} value={g}>
                  {g}
                </option>
              ))}
            </select>
          </label>
          <label className="md:col-span-2 flex items-center gap-2 text-sm text-slate-200 self-end pb-2">
            <input type="checkbox" checked={autoAlert} onChange={(e) => setAutoAlert(e.target.checked)} />
            Alert me when an eBay listing is at or below my max price
          </label>
          <div className="flex justify-end self-end">
            <button
              type="submit"
              disabled={createItem.isPending}
              className="flex items-center gap-2 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 text-sm font-semibold"
            >
              <Plus className="h-4 w-4" />
              {createItem.isPending ? "Adding…" : "Add to Want-List"}
            </button>
          </div>
          {formError && (
            <div
              role="alert"
              className="md:col-span-4 p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm flex flex-wrap items-center justify-between gap-2"
            >
              <span>{formError}</span>
              {upgradeNeeded && (
                <Link to="/settings#billing" className="px-3 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs">
                  Upgrade Plan
                </Link>
              )}
            </div>
          )}
        </form>
      )}

      <div className="flex flex-wrap items-end gap-3" role="search" aria-label="Filter want-list">
        <input aria-label="Search want-list" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search…" className={`${FIELD} max-w-[12rem]`} />
        <select aria-label="Filter by grader" value={serviceFilter} onChange={(e) => setServiceFilter(e.target.value)} className={`${FIELD} max-w-[9rem]`}>
          <option value="">All graders</option>
          {GRADING_SERVICES.filter((g) => g !== "NONE").map((g) => (
            <option key={g} value={g}>
              {g}
            </option>
          ))}
        </select>
        <input aria-label="Filter max price" type="number" min="0" value={maxPriceFilter} onChange={(e) => setMaxPriceFilter(e.target.value)} placeholder="Target ≤ $" className={`${FIELD} max-w-[9rem] font-mono`} />
        <input aria-label="Filter min grade" value={minGradeFilter} onChange={(e) => setMinGradeFilter(e.target.value)} placeholder="Min grade" className={`${FIELD} max-w-[8rem]`} />
        <label className="flex items-center gap-2 text-sm text-slate-300">
          <input type="checkbox" checked={alertsOnly} onChange={(e) => setAlertsOnly(e.target.checked)} /> Alerts on
        </label>
        <label className="flex items-center gap-2 text-sm text-slate-300">
          <input type="checkbox" checked={showFulfilled} onChange={(e) => setShowFulfilled(e.target.checked)} /> Show acquired
        </label>
      </div>

      <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800">
        {wantsQuery.isLoading ? (
          <p className="text-sm text-slate-500">Loading want-list…</p>
        ) : wantsQuery.isError ? (
          <p role="alert" className="text-sm text-rose-300">
            Unable to load want-list.
          </p>
        ) : items.length === 0 ? (
          <p className="text-sm text-slate-500">Nothing here yet. Add an item above or use “Add Missing Slots” from an album.</p>
        ) : (
          <ul className="space-y-2.5">
            {items.map((w) => (
              <WantRow
                key={w.id}
                item={w}
                canEdit={canEdit}
                onToggleAlert={() => updateItem.mutate({ id: w.id, auto_alert: !w.auto_alert })}
                onToggleFulfilled={() => updateItem.mutate({ id: w.id, is_fulfilled: !w.is_fulfilled })}
                onDelete={() => deleteItem.mutate(w.id)}
              />
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function WantRow({
  item,
  canEdit,
  onToggleAlert,
  onToggleFulfilled,
  onDelete,
}: {
  item: WantListItem;
  canEdit: boolean;
  onToggleAlert: () => void;
  onToggleFulfilled: () => void;
  onDelete: () => void;
}) {
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-xl bg-slate-950 border border-slate-800/80">
      <div className="min-w-0">
        <div className={`text-sm font-medium ${item.is_fulfilled ? "text-slate-500 line-through" : "text-slate-100"}`}>
          {item.title_query}
        </div>
        <div className="text-xs text-slate-400">
          {item.max_price !== null ? `Max $${Number(item.max_price).toFixed(2)}` : "No target price"}
          {item.min_grade ? ` • min ${item.min_grade}` : ""}
          {item.grading_service ? ` • ${item.grading_service}` : ""}
          {item.auto_alert ? " • alerts on" : ""}
        </div>
        {item.last_alert_at && item.last_match_price !== null && (
          <div className="text-xs text-emerald-300 mt-0.5" data-testid="want-hit">
            Hit: ${Number(item.last_match_price).toFixed(2)} — {item.last_match_title}{" "}
            {sanitizeExternalUrl(item.last_match_url) && (
              <a href={sanitizeExternalUrl(item.last_match_url) ?? undefined} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-0.5 underline">
                View <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>
        )}
      </div>
      {canEdit && (
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onToggleAlert}
            aria-pressed={item.auto_alert}
            aria-label={`${item.auto_alert ? "Turn off" : "Turn on"} alerts for ${item.title_query}`}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-100"
          >
            {item.auto_alert ? <BellOff className="h-3.5 w-3.5" /> : <Bell className="h-3.5 w-3.5" />}
            {item.auto_alert ? "Alerts on" : "Alerts off"}
          </button>
          <button
            type="button"
            onClick={onToggleFulfilled}
            aria-label={`${item.is_fulfilled ? "Reopen" : "Mark acquired"} ${item.title_query}`}
            className="p-2 rounded-lg text-emerald-400 hover:bg-emerald-500/10"
          >
            <CheckCircle2 className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={onDelete}
            aria-label={`Delete ${item.title_query}`}
            className="p-2 rounded-lg text-rose-400 hover:bg-rose-500/10"
          >
            <Trash2 className="h-4 w-4" />
          </button>
        </div>
      )}
    </li>
  );
}

function TradeTab({ wsId }: { wsId: string }) {
  const toast = useToast();
  const tradeQuery = useQuery({ queryKey: ["trade-list", wsId], queryFn: api.getTradeList });
  const items = tradeQuery.data ?? [];

  const exportList = useMutation({
    mutationFn: (format: "csv" | "text") => api.exportTradeList(format),
    onSuccess: (res) => downloadTextFile(res.filename, res.content, res.content_type),
    onError: (err: Error) => toast.error(err.message || "Export failed."),
  });

  const copyText = useMutation({
    mutationFn: async () => {
      const res = await api.exportTradeList("text");
      await navigator.clipboard.writeText(res.content);
    },
    onSuccess: () => toast.success("Trade-List copied to clipboard."),
    onError: (err: Error) => toast.error(err.message || "Copy failed."),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-slate-400">
          Items marked <strong className="text-slate-200">For Sale</strong> or{" "}
          <strong className="text-slate-200">For Trade</strong> in your vault appear here.
        </p>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => exportList.mutate("csv")}
            disabled={items.length === 0 || exportList.isPending}
            className="flex items-center gap-2 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-sm font-semibold disabled:opacity-50"
          >
            <Download className="h-4 w-4 text-amber-400" /> Export CSV
          </button>
          <button
            type="button"
            onClick={() => copyText.mutate()}
            disabled={items.length === 0 || copyText.isPending}
            className="flex items-center gap-2 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-sm font-semibold disabled:opacity-50"
          >
            <Copy className="h-4 w-4 text-amber-400" /> Copy text
          </button>
        </div>
      </div>
      <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800">
        {tradeQuery.isLoading ? (
          <p className="text-sm text-slate-500">Loading trade-list…</p>
        ) : tradeQuery.isError ? (
          <p role="alert" className="text-sm text-rose-300">
            Unable to load trade-list.
          </p>
        ) : items.length === 0 ? (
          <p className="text-sm text-slate-500">No items are marked For Sale or For Trade.</p>
        ) : (
          <ul className="divide-y divide-slate-800">
            {items.map((t) => (
              <li key={t.id} className="py-2.5 flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-sm text-slate-100 truncate">{t.title}</div>
                  <div className="text-xs text-slate-400">
                    {t.grading_service} {t.grade}
                    {t.quantity > 1 ? ` • x${t.quantity}` : ""}
                  </div>
                </div>
                <div className="flex items-center gap-3 text-xs">
                  <span
                    className={`px-2 py-0.5 rounded border ${
                      t.status === "FOR_TRADE"
                        ? "bg-violet-500/15 text-violet-300 border-violet-500/30"
                        : "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                    }`}
                  >
                    {t.status === "FOR_TRADE" ? "For Trade" : "For Sale"}
                  </span>
                  {t.estimated_value && <span className="font-mono text-slate-300">~${t.estimated_value}</span>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
