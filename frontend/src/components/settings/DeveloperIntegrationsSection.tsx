import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Link2, RefreshCw, Webhook } from "lucide-react";
import { useState } from "react";
import { ApiError } from "../../lib/api";
import {
  WEBHOOK_EVENT_OPTIONS,
  developerApi,
  type DevApiKey,
  type DevWebhook,
} from "../../lib/developerApi";
import { useToast } from "../ToastProvider";

interface Props {
  isOwner: boolean;
}

function errMsg(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Request failed.";
}

export function DeveloperIntegrationsSection({ isOwner }: Props) {
  const toast = useToast();
  const qc = useQueryClient();
  const [keyName, setKeyName] = useState("Automation");
  const [scopes, setScopes] = useState<string[]>(["items:read"]);
  const [createdSecret, setCreatedSecret] = useState<string | null>(null);
  const [hookUrl, setHookUrl] = useState("https://");
  const [hookEvents, setHookEvents] = useState<string[]>(["item.sold"]);
  const [hookSecret, setHookSecret] = useState<string | null>(null);
  const [inspectId, setInspectId] = useState<string | null>(null);
  const [qboToken, setQboToken] = useState("");
  const [cdnKey, setCdnKey] = useState("");

  const keysQuery = useQuery({ queryKey: ["dev-api-keys"], queryFn: developerApi.listKeys });
  const hooksQuery = useQuery({ queryKey: ["dev-webhooks"], queryFn: developerApi.listWebhooks });
  const acctQuery = useQuery({ queryKey: ["dev-accounting"], queryFn: developerApi.listAccounting });
  const cdnQuery = useQuery({ queryKey: ["dev-cdn"], queryFn: developerApi.getCdn });
  const deliveriesQuery = useQuery({
    queryKey: ["dev-deliveries", inspectId],
    queryFn: () => developerApi.listDeliveries(inspectId!),
    enabled: Boolean(inspectId),
  });

  const createKeyMut = useMutation({
    mutationFn: () => developerApi.createKey({ name: keyName, scopes }),
    onSuccess: (key: DevApiKey) => {
      setCreatedSecret(key.secret || null);
      void qc.invalidateQueries({ queryKey: ["dev-api-keys"] });
      toast.success("API key created — copy the secret now.");
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  const revokeMut = useMutation({
    mutationFn: (id: string) => developerApi.revokeKey(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["dev-api-keys"] });
      toast.success("API key revoked.");
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  const createHookMut = useMutation({
    mutationFn: () => developerApi.createWebhook({ url: hookUrl, events: hookEvents }),
    onSuccess: (hook: DevWebhook) => {
      setHookSecret(hook.secret || null);
      void qc.invalidateQueries({ queryKey: ["dev-webhooks"] });
      toast.success("Webhook endpoint registered.");
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  const deleteHookMut = useMutation({
    mutationFn: (id: string) => developerApi.deleteWebhook(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["dev-webhooks"] });
      setInspectId(null);
      toast.success("Webhook removed.");
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  const connectAcctMut = useMutation({
    mutationFn: () =>
      developerApi.connectAccounting({
        provider: "QBO",
        access_token: qboToken,
        account_mapping: {
          undeposited_funds: "UndepositedFunds",
          sales_revenue: "SalesRevenue",
          sales_tax_payable: "SalesTaxPayable",
          cogs: "COGS",
          inventory_asset: "InventoryAsset",
        },
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["dev-accounting"] });
      toast.success("QuickBooks connection saved.");
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  const upsertCdnMut = useMutation({
    mutationFn: () => developerApi.upsertCdn({ api_key: cdnKey }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["dev-cdn"] });
      toast.success("CDN / Greysheet credentials saved.");
    },
    onError: (e) => toast.error(errMsg(e)),
  });

  function toggleScope(scope: string) {
    setScopes((prev) => (prev.includes(scope) ? prev.filter((s) => s !== scope) : [...prev, scope]));
  }

  function toggleEvent(event: string) {
    setHookEvents((prev) =>
      prev.includes(event) ? prev.filter((e) => e !== event) : [...prev, event]
    );
  }

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-slate-100 flex items-center gap-2">
          <KeyRound className="h-5 w-5 text-amber-400" /> Developer & Integrations
        </h2>
        <p className="text-sm text-slate-400 mt-1">
          API keys (Unlimited+), signed webhooks, QuickBooks/Xero, and Greysheet/CDN (Dealer Pro+).
        </p>
      </div>

      <div className="space-y-3">
        <h3 className="text-sm font-medium text-slate-200">API keys</h3>
        {createdSecret && (
          <p className="text-xs font-mono break-all rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-100 p-3">
            {createdSecret}
          </p>
        )}
        {isOwner && (
          <div className="flex flex-wrap gap-2 items-end">
            <label className="text-sm">
              <span className="text-xs text-slate-400">Name</span>
              <input
                value={keyName}
                onChange={(e) => setKeyName(e.target.value)}
                className="mt-1 block px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
              />
            </label>
            <div className="flex flex-wrap gap-1.5">
              {["items:read", "items:write", "valuations:read", "pos:write"].map((s) => (
                <button
                  key={s}
                  type="button"
                  onClick={() => toggleScope(s)}
                  className={`px-2 py-1 rounded-lg text-xs border ${
                    scopes.includes(s)
                      ? "bg-amber-500/20 border-amber-500/40 text-amber-100"
                      : "border-slate-700 text-slate-400"
                  }`}
                >
                  {s}
                </button>
              ))}
            </div>
            <button
              type="button"
              disabled={!scopes.length || createKeyMut.isPending}
              onClick={() => createKeyMut.mutate()}
              className="px-3 py-2 rounded-xl bg-amber-500 text-slate-950 text-sm font-semibold disabled:opacity-40"
            >
              Create key
            </button>
          </div>
        )}
        <ul className="space-y-1.5 text-sm">
          {(keysQuery.data || []).map((k) => (
            <li
              key={k.id}
              className="flex items-center justify-between gap-2 rounded-xl border border-slate-800 px-3 py-2"
            >
              <span>
                <span className="text-slate-200">{k.name}</span>{" "}
                <span className="text-slate-500 font-mono text-xs">ss_live_{k.key_prefix}_…</span>
                <span className="block text-xs text-slate-500">{k.scopes.join(", ")}</span>
              </span>
              {isOwner && (
                <button
                  type="button"
                  onClick={() => revokeMut.mutate(k.id)}
                  className="text-xs text-rose-300 hover:text-rose-200"
                >
                  Revoke
                </button>
              )}
            </li>
          ))}
          {!keysQuery.data?.length && (
            <li className="text-xs text-slate-500">No active API keys.</li>
          )}
        </ul>
      </div>

      <div className="space-y-3 border-t border-slate-800 pt-4">
        <h3 className="text-sm font-medium text-slate-200 flex items-center gap-2">
          <Webhook className="h-4 w-4" /> Webhooks
        </h3>
        {hookSecret && (
          <p className="text-xs font-mono break-all rounded-xl bg-slate-950 border border-slate-800 p-3 text-slate-300">
            Signing secret: {hookSecret}
          </p>
        )}
        {isOwner && (
          <div className="space-y-2">
            <input
              value={hookUrl}
              onChange={(e) => setHookUrl(e.target.value)}
              placeholder="https://example.com/hooks/stackers"
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            />
            <div className="flex flex-wrap gap-1.5">
              {WEBHOOK_EVENT_OPTIONS.map((ev) => (
                <button
                  key={ev}
                  type="button"
                  onClick={() => toggleEvent(ev)}
                  className={`px-2 py-1 rounded-lg text-xs border ${
                    hookEvents.includes(ev)
                      ? "bg-amber-500/20 border-amber-500/40 text-amber-100"
                      : "border-slate-700 text-slate-400"
                  }`}
                >
                  {ev}
                </button>
              ))}
            </div>
            <button
              type="button"
              disabled={createHookMut.isPending || hookEvents.length === 0}
              onClick={() => createHookMut.mutate()}
              className="px-3 py-2 rounded-xl bg-slate-800 text-sm font-medium disabled:opacity-40"
            >
              Add endpoint
            </button>
          </div>
        )}
        <ul className="space-y-1.5 text-sm">
          {(hooksQuery.data || []).map((h) => (
            <li key={h.id} className="rounded-xl border border-slate-800 px-3 py-2 space-y-1">
              <div className="flex justify-between gap-2">
                <span className="truncate text-slate-200">{h.url}</span>
                <div className="flex gap-2 shrink-0">
                  <button
                    type="button"
                    className="text-xs text-amber-300"
                    onClick={() => setInspectId(h.id)}
                  >
                    Logs
                  </button>
                  {isOwner && (
                    <button
                      type="button"
                      className="text-xs text-rose-300"
                      onClick={() => deleteHookMut.mutate(h.id)}
                    >
                      Delete
                    </button>
                  )}
                </div>
              </div>
              <p className="text-xs text-slate-500">{h.events.join(", ")}</p>
            </li>
          ))}
        </ul>
        {inspectId && (
          <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-3 text-xs space-y-1 max-h-40 overflow-y-auto">
            <p className="text-slate-400 mb-1">Delivery log</p>
            {(deliveriesQuery.data || []).map((d) => (
              <div key={d.id} className="flex justify-between gap-2 text-slate-300">
                <span>
                  {d.event} · {d.status}
                  {d.status_code != null ? ` · HTTP ${d.status_code}` : ""}
                </span>
                <span className="text-slate-500">{d.attempt_count}×</span>
              </div>
            ))}
            {!deliveriesQuery.data?.length && <p className="text-slate-500">No deliveries yet.</p>}
          </div>
        )}
      </div>

      <div className="space-y-3 border-t border-slate-800 pt-4">
        <h3 className="text-sm font-medium text-slate-200 flex items-center gap-2">
          <Link2 className="h-4 w-4" /> QuickBooks / Xero
        </h3>
        <ul className="text-xs text-slate-400 space-y-1">
          {(acctQuery.data || []).map((c) => (
            <li key={c.id}>
              {c.provider} · {c.status}
              {c.last_synced_at ? ` · synced ${new Date(c.last_synced_at).toLocaleString()}` : ""}
            </li>
          ))}
          {!acctQuery.data?.length && <li>No accounting connections.</li>}
        </ul>
        {isOwner && (
          <div className="flex flex-wrap gap-2">
            <input
              value={qboToken}
              onChange={(e) => setQboToken(e.target.value)}
              placeholder="QBO access token"
              className="flex-1 min-w-[12rem] px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            />
            <button
              type="button"
              disabled={!qboToken.trim() || connectAcctMut.isPending}
              onClick={() => connectAcctMut.mutate()}
              className="px-3 py-2 rounded-xl bg-slate-800 text-sm disabled:opacity-40"
            >
              Connect QBO
            </button>
          </div>
        )}
      </div>

      <div className="space-y-3 border-t border-slate-800 pt-4">
        <h3 className="text-sm font-medium text-slate-200 flex items-center gap-2">
          <RefreshCw className="h-4 w-4" /> Greysheet / CDN Exchange
        </h3>
        <p className="text-xs text-slate-500">
          {cdnQuery.data?.has_credentials
            ? `Credentials on file${cdnQuery.data.last_sync_at ? ` · last sync ${new Date(cdnQuery.data.last_sync_at).toLocaleString()}` : ""}`
            : "No CDN credentials yet."}
        </p>
        {isOwner && (
          <div className="flex flex-wrap gap-2">
            <input
              value={cdnKey}
              onChange={(e) => setCdnKey(e.target.value)}
              placeholder="Greysheet / CDN API key"
              className="flex-1 min-w-[12rem] px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            />
            <button
              type="button"
              disabled={!cdnKey.trim() || upsertCdnMut.isPending}
              onClick={() => upsertCdnMut.mutate()}
              className="px-3 py-2 rounded-xl bg-slate-800 text-sm disabled:opacity-40"
            >
              Save credentials
            </button>
          </div>
        )}
      </div>
    </section>
  );
}
