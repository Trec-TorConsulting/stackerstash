import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  Bell,
  Briefcase,
  CheckCircle2,
  Copy,
  CreditCard,
  Lock,
  Mail,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
  ShieldCheck,
  Smartphone,
  SlidersHorizontal,
  Sparkles,
  Store,
} from "lucide-react";
import { useState } from "react";
import { useToast } from "../ToastProvider";
import {
  api,
  type AdminBillingSettingsResponse,
  type PlatformSettingItem,
} from "../../lib/api";

const BILLING_GROUP_META: {
  id: string;
  title: string;
  subtitle: string;
  icon: typeof CreditCard;
}[] = [
  {
    id: "general",
    title: "General & Enforcement",
    subtitle: "Platform-wide tier quotas and canonical HTTPS origin for billing redirects.",
    icon: SlidersHorizontal,
  },
  {
    id: "stripe",
    title: "Stripe Web Checkout & Portal",
    subtitle: "API keys, webhook signing secret, and recurring monthly/annual Price IDs.",
    icon: CreditCard,
  },
  {
    id: "apple_iap",
    title: "Apple App Store IAP",
    subtitle: "StoreKit receipt verification secret and expected iOS bundle identifier.",
    icon: Smartphone,
  },
  {
    id: "google_play",
    title: "Google Play IAP",
    subtitle: "Play Billing service account credentials and Android package name.",
    icon: ShieldCheck,
  },
];

const PLATFORM_GROUP_META: {
  id: string;
  pill: string;
  title: string;
  subtitle: string;
  icon: typeof CreditCard;
}[] = [
  {
    id: "email",
    pill: "Email",
    title: "Transactional Email (Resend)",
    subtitle: "Resend API key, verified sender address, and Reply-To address for all outbound emails.",
    icon: Mail,
  },
  {
    id: "ai_vision",
    pill: "AI & Pricing",
    title: "Platform AI Vision & Pricing Sync",
    subtitle: "Server-side Gemini/Ollama vision keys, confidence thresholds, and daily pricing sync budgets.",
    icon: Sparkles,
  },
  {
    id: "grading_certs",
    pill: "Grading APIs",
    title: "Grading & Cert Verification APIs",
    subtitle: "Platform-level PCGS, PSA, and NGC API tokens for cert checks and population lookups.",
    icon: ShieldCheck,
  },
  {
    id: "syndication",
    pill: "Syndication",
    title: "Marketplace Syndication (eBay & Shopify)",
    subtitle: "Platform OAuth credentials, environment selection, and API scopes.",
    icon: Store,
  },
  {
    id: "push_notifications",
    pill: "Web Push",
    title: "Web Push Alerts (VAPID)",
    subtitle: "VAPID public/private keys and claim email for browser spot/GSR alerts.",
    icon: Bell,
  },
  {
    id: "auth_security",
    pill: "Auth & Security",
    title: "Auth, OAuth, MFA & Passkeys",
    subtitle: "Platform MFA enforcement, Google/Apple OAuth client IDs, WebAuthn origins, and token TTLs.",
    icon: Lock,
  },
  {
    id: "dealer_compliance",
    pill: "Dealer Defaults",
    title: "Dealer Desk Global Defaults",
    subtitle: "Global seller ID retention, maximum police hold days, and resale certificate alert windows.",
    icon: Briefcase,
  },
  ...BILLING_GROUP_META.map((g) => ({
    ...g,
    pill: g.id === "general" ? "General" : g.id === "stripe" ? "Stripe" : g.id === "apple_iap" ? "Apple IAP" : "Google Play",
  })),
];

const SOURCE_BADGE_STYLES: Record<string, { label: string; className: string }> = {
  database: {
    label: "Database",
    className: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  },
  environment: {
    label: "Environment",
    className: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  },
  unset: {
    label: "Unset",
    className: "bg-slate-800 text-slate-400 border-slate-700",
  },
};

function statusPillClass(ready: boolean): string {
  return ready
    ? "bg-emerald-500/10 text-emerald-300 border-emerald-500/30"
    : "bg-rose-500/10 text-rose-300 border-rose-500/30";
}

function SettingRow({
  item,
  canEdit,
  isSaving,
  isResetting,
  onSave,
  onReset,
}: {
  item: PlatformSettingItem;
  canEdit: boolean;
  isSaving: boolean;
  isResetting: boolean;
  onSave: (key: string, value: string, onSuccessClear?: () => void) => void;
  onReset: (key: string) => void;
}) {
  const initialDraft = item.is_secret ? "" : item.value || "";
  const [draft, setDraft] = useState(initialDraft);
  const sourceMeta = SOURCE_BADGE_STYLES[item.source] ?? SOURCE_BADGE_STYLES.unset;
  const busy = isSaving || isResetting;

  const handleSave = () => {
    const trimmed = draft.trim();
    onSave(item.key, trimmed, () => {
      if (item.is_secret) setDraft("");
    });
  };

  return (
    <div className="p-4 rounded-xl bg-slate-950/70 border border-slate-800 space-y-2.5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor={`setting-${item.key}`} className="text-sm font-semibold text-slate-100">
              {item.label}
            </label>
            <code className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-900 border border-slate-800 text-slate-400">
              {item.key}
            </code>
            <span
              className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${sourceMeta.className}`}
            >
              {sourceMeta.label}
            </span>
            {item.is_secret && item.is_configured && item.masked_hint && (
              <span className="text-[11px] font-mono text-emerald-300 bg-emerald-500/10 border border-emerald-500/20 px-2 py-0.5 rounded">
                {item.masked_hint}
              </span>
            )}
          </div>
          <p className="text-xs text-slate-400">{item.description}</p>
        </div>

        {item.source === "database" && (item.updated_at || item.updated_by_email) && (
          <div className="text-[11px] text-slate-500 text-right shrink-0">
            {item.updated_by_email && <div>Updated by {item.updated_by_email}</div>}
            {item.updated_at && <div>{new Date(item.updated_at).toLocaleString()}</div>}
          </div>
        )}
      </div>

      <div className="flex flex-col sm:flex-row items-stretch sm:items-start gap-2">
        {item.input_type === "boolean" ? (
          <select
            id={`setting-${item.key}`}
            disabled={!canEdit || busy}
            value={draft || item.value || item.default_value || "true"}
            onChange={(e) => setDraft(e.target.value)}
            className="flex-1 px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-sm text-slate-100 disabled:opacity-50 focus:outline-none focus:border-amber-500/60"
          >
            <option value="true">Enabled (true)</option>
            <option value="false">Disabled (false)</option>
          </select>
        ) : item.input_type === "json_secret" ? (
          <textarea
            id={`setting-${item.key}`}
            rows={3}
            disabled={!canEdit || busy}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={
              item.is_configured && item.masked_hint
                ? `Configured (${item.masked_hint}) — paste new JSON to replace`
                : item.placeholder
            }
            className="flex-1 px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-xs font-mono text-slate-100 placeholder:text-slate-500 disabled:opacity-50 focus:outline-none focus:border-amber-500/60"
          />
        ) : (
          <input
            id={`setting-${item.key}`}
            type={item.input_type === "secret" ? "password" : "text"}
            autoComplete="off"
            disabled={!canEdit || busy}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={
              item.is_secret && item.is_configured && item.masked_hint
                ? `Configured (${item.masked_hint}) — enter new value to replace`
                : item.placeholder
            }
            className="flex-1 px-3 py-2 rounded-xl bg-slate-900 border border-slate-700 text-sm font-mono text-slate-100 placeholder:text-slate-500 disabled:opacity-50 focus:outline-none focus:border-amber-500/60"
          />
        )}

        {canEdit && (
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              disabled={busy || !draft.trim()}
              onClick={handleSave}
              aria-label={`Save ${item.label}`}
              className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs disabled:opacity-40 transition"
            >
              <Save className="h-3.5 w-3.5" />
              {isSaving ? "Saving..." : "Save"}
            </button>
            {item.source === "database" && (
              <button
                type="button"
                disabled={busy}
                onClick={() => onReset(item.key)}
                aria-label={`Reset ${item.label}`}
                title="Remove DB override and revert to environment default"
                className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium text-xs disabled:opacity-40 transition"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                {isResetting ? "Resetting..." : "Reset"}
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export function AdminBillingSettingsSection({
  mode = "billing",
}: {
  mode?: "billing" | "platform";
}) {
  const qc = useQueryClient();
  const toast = useToast();
  const [activeKey, setActiveKey] = useState<string | null>(null);
  const [activeAction, setActiveAction] = useState<"save" | "reset" | null>(null);
  const [groupFilter, setGroupFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState("");

  const settingsQuery = useQuery({
    queryKey: ["admin-billing-settings"],
    queryFn: api.adminBillingSettings,
  });

  const applyUpdatedPayload = (next: AdminBillingSettingsResponse) => {
    qc.setQueryData(["admin-billing-settings"], next);
    void qc.invalidateQueries({ queryKey: ["billing-plans"] });
    void qc.invalidateQueries({ queryKey: ["billing-status"] });
  };

  const upsertMutation = useMutation({
    mutationFn: ({ key, value }: { key: string; value: string }) =>
      api.adminUpsertBillingSetting(key, value),
    onSuccess: (next, vars) => {
      applyUpdatedPayload(next);
      toast.success(`Saved ${vars.key}.`);
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to save platform setting.");
    },
    onSettled: () => {
      setActiveKey(null);
      setActiveAction(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (key: string) => api.adminDeleteBillingSetting(key),
    onSuccess: (next, key) => {
      applyUpdatedPayload(next);
      toast.success(`Reset ${key} to environment default.`);
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to reset platform setting.");
    },
    onSettled: () => {
      setActiveKey(null);
      setActiveAction(null);
    },
  });

  const handleCopy = async (label: string, url: string) => {
    try {
      await navigator.clipboard.writeText(url);
      toast.success(`Copied ${label} URL.`);
    } catch {
      toast.error("Unable to copy URL to clipboard.");
    }
  };

  if (settingsQuery.isError) {
    return (
      <div className="rounded-2xl bg-rose-950/20 border border-rose-500/30 p-5 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 text-sm text-rose-200">
          <AlertCircle className="h-4 w-4 text-rose-400 shrink-0" />
          <span>
            {settingsQuery.error instanceof Error
              ? settingsQuery.error.message
              : "Failed to load platform billing settings."}
          </span>
        </div>
        <button
          type="button"
          onClick={() => settingsQuery.refetch()}
          className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200"
        >
          Retry
        </button>
      </div>
    );
  }

  if (settingsQuery.isLoading || !settingsQuery.data) {
    return (
      <div className="rounded-2xl bg-slate-900/70 border border-slate-800 p-6 flex items-center gap-2 text-sm text-slate-400">
        <RefreshCw className="h-4 w-4 animate-spin text-amber-400" />
        <span>Loading platform billing settings...</span>
      </div>
    );
  }

  const data = settingsQuery.data;
  const { readiness, can_edit: canEdit, settings } = data;
  const stripeModeLabel =
    readiness.stripe_live_mode === true
      ? "Ready (Live)"
      : readiness.stripe_live_mode === false
        ? "Ready (Test)"
        : readiness.stripe_checkout_ready
          ? "Ready"
          : "Not Configured";

  const webhookEntries: { key: string; label: string; url: string }[] = [
    { key: "stripe", label: "Stripe Webhook", url: readiness.webhook_urls.stripe },
    { key: "apple_asn", label: "Apple ASN v2", url: readiness.webhook_urls.apple_asn },
    { key: "google_rtdn", label: "Google RTDN Pub/Sub", url: readiness.webhook_urls.google_rtdn },
  ];

  const activeGroups = mode === "platform" ? PLATFORM_GROUP_META : BILLING_GROUP_META;
  const searchNeedle = searchQuery.trim().toLowerCase();
  const matchesSearch = (item: PlatformSettingItem) =>
    !searchNeedle ||
    `${item.key} ${item.label} ${item.description}`.toLowerCase().includes(searchNeedle);

  const gradingReady = readiness.grading_apis_ready ?? [];
  const syndicationReady = readiness.syndication_ready ?? [];

  return (
    <div className="space-y-5">
      {mode === "platform" && (
        <div className="rounded-2xl bg-slate-900/70 border border-slate-800 p-4 space-y-3">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Global PaaS Service Readiness
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium ${statusPillClass(Boolean(readiness.email_ready))}`}>
              Email (Resend): {readiness.email_ready ? "Ready" : "Not Configured"}
            </span>
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium ${statusPillClass(Boolean(readiness.platform_ai_ready))}`}>
              Platform AI Vision: {readiness.platform_ai_ready ? "Ready" : "Not Configured"}
            </span>
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium ${statusPillClass(gradingReady.length > 0)}`}>
              Grading APIs: {gradingReady.length > 0 ? gradingReady.join(", ") : "None"}
            </span>
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium ${statusPillClass(syndicationReady.length > 0)}`}>
              Syndication: {syndicationReady.length > 0 ? syndicationReady.join(", ") : "None"}
            </span>
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium ${statusPillClass(Boolean(readiness.push_ready))}`}>
              Web Push (VAPID): {readiness.push_ready ? "Ready" : "Not Configured"}
            </span>
            <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium ${statusPillClass(readiness.mfa_enabled ?? true)}`}>
              MFA Enforcement: {(readiness.mfa_enabled ?? true) ? "Enabled" : "Disabled"}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <div className="relative flex-1 min-w-[14rem]">
              <Search className="h-3.5 w-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="search"
                aria-label="Filter platform settings"
                placeholder="Search any global setting key or label…"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="w-full rounded-xl bg-slate-950 border border-slate-800 pl-8 pr-3 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-amber-500/50"
              />
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                onClick={() => setGroupFilter("ALL")}
                className={`px-2.5 py-1 rounded-full text-[11px] font-medium border ${
                  groupFilter === "ALL"
                    ? "bg-amber-500/20 text-amber-200 border-amber-500/40"
                    : "bg-slate-950 text-slate-400 border-slate-800 hover:text-slate-200"
                }`}
              >
                All
              </button>
              {PLATFORM_GROUP_META.map((g) => (
                <button
                  key={g.id}
                  type="button"
                  onClick={() => setGroupFilter(g.id)}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-medium border ${
                    groupFilter === g.id
                      ? "bg-amber-500/20 text-amber-200 border-amber-500/40"
                      : "bg-slate-950 text-slate-400 border-slate-800 hover:text-slate-200"
                  }`}
                >
                  {g.pill}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Live Readiness Strip */}
      <div className="rounded-2xl bg-slate-900/70 border border-slate-800 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Live Payment Readiness
          </div>
          <span
            className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full border ${
              readiness.enforce_tiers
                ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                : "bg-slate-800 text-slate-300 border-slate-700"
            }`}
          >
            Tier Enforcement: {readiness.enforce_tiers ? "Enforced" : "Unmetered"}
          </span>
        </div>

        <div className="flex flex-wrap gap-2 text-xs">
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium ${statusPillClass(
              readiness.stripe_checkout_ready
            )}`}
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            Stripe Checkout: {stripeModeLabel}
          </span>
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium ${statusPillClass(
              readiness.stripe_webhook_ready
            )}`}
          >
            Stripe Webhooks: {readiness.stripe_webhook_ready ? "Ready" : "Missing Secret"}
          </span>
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium ${statusPillClass(
              readiness.apple_iap_ready
            )}`}
          >
            Apple IAP: {readiness.apple_iap_ready ? "Ready" : "Not Configured"}
          </span>
          <span
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium ${statusPillClass(
              readiness.google_play_ready
            )}`}
          >
            Google Play IAP: {readiness.google_play_ready ? "Ready" : "Not Configured"}
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1 text-xs">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-slate-400 mr-1">Monthly tiers:</span>
            {["PLUS", "UNLIMITED", "DEALER_PRO"].map((tier) => {
              const ok = readiness.stripe_monthly_tiers_ready.includes(tier);
              return (
                <span
                  key={`mo-${tier}`}
                  className={`px-2 py-0.5 rounded border text-[11px] font-mono ${statusPillClass(ok)}`}
                >
                  {tier}
                </span>
              );
            })}
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-slate-400 mr-1">Annual tiers:</span>
            {["PLUS", "UNLIMITED", "DEALER_PRO"].map((tier) => {
              const ok = readiness.stripe_annual_tiers_ready.includes(tier);
              return (
                <span
                  key={`yr-${tier}`}
                  className={`px-2 py-0.5 rounded border text-[11px] font-mono ${statusPillClass(ok)}`}
                >
                  {tier}
                </span>
              );
            })}
          </div>
        </div>
      </div>

      {/* Webhook Endpoints */}
      <div className="rounded-2xl bg-slate-900/70 border border-slate-800 p-4 space-y-3">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">Webhook Endpoints</h3>
          <p className="text-xs text-slate-400">
            Register these endpoints in Stripe Dashboard, App Store Connect, and Google Play Console.
          </p>
        </div>
        <div className="space-y-2">
          {webhookEntries.map((entry) => (
            <div
              key={entry.key}
              className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-3 py-2 rounded-xl bg-slate-950/70 border border-slate-800 text-xs"
            >
              <div className="min-w-0">
                <span className="font-semibold text-slate-300 mr-2">{entry.label}</span>
                <code className="font-mono text-amber-300 break-all">POST {entry.url}</code>
              </div>
              <button
                type="button"
                onClick={() => void handleCopy(entry.label, entry.url)}
                aria-label={`Copy ${entry.label} URL`}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium shrink-0 self-start sm:self-auto transition"
              >
                <Copy className="h-3.5 w-3.5" /> Copy
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* Read-only notice for non-superuser staff */}
      {!canEdit && (
        <div
          role="status"
          className="rounded-xl bg-amber-500/10 border border-amber-500/30 px-4 py-3 text-xs text-amber-200 flex items-center gap-2"
        >
          <Lock className="h-4 w-4 text-amber-400 shrink-0" />
          <span>
            Read-only view. Only a <strong>superuser</strong> can modify or reset platform billing settings.
          </span>
        </div>
      )}

      {/* Grouped Setting Cards */}
      {activeGroups
        .filter((group) => mode !== "platform" || groupFilter === "ALL" || groupFilter === group.id)
        .map((group) => {
        const groupItems = settings.filter(
          (s) => s.group === group.id && (mode !== "platform" || matchesSearch(s))
        );
        if (groupItems.length === 0) return null;
        const Icon = group.icon;
        return (
          <div
            key={group.id}
            className="rounded-2xl bg-slate-900/70 border border-slate-800 p-5 space-y-4"
          >
            <div className="flex items-start gap-2.5">
              <Icon className="h-5 w-5 text-amber-400 shrink-0 mt-0.5" />
              <div>
                <h3 className="text-sm font-semibold text-slate-100">{group.title}</h3>
                <p className="text-xs text-slate-400">{group.subtitle}</p>
              </div>
            </div>
            <div className="space-y-3">
              {groupItems.map((item) => (
                <SettingRow
                  key={`${item.key}:${item.source}:${item.updated_at ?? ""}:${item.value}`}
                  item={item}
                  canEdit={canEdit}
                  isSaving={activeKey === item.key && activeAction === "save"}
                  isResetting={activeKey === item.key && activeAction === "reset"}
                  onSave={(key, value, onSuccessClear) => {
                    setActiveKey(key);
                    setActiveAction("save");
                    upsertMutation.mutate(
                      { key, value },
                      {
                        onSuccess: () => onSuccessClear?.(),
                      }
                    );
                  }}
                  onReset={(key) => {
                    setActiveKey(key);
                    setActiveAction("reset");
                    deleteMutation.mutate(key);
                  }}
                />
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
