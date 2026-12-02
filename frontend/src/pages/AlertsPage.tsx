import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, BellOff, Plus, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useToast } from "../components/ToastProvider";
import {
  ApiError,
  api,
  getActiveWorkspaceId,
  type AlertChannel,
  type AlertMetric,
  type AlertOperator,
  type AlertRule,
  type UserWorkspace,
} from "../lib/api";
import { enablePushNotifications, isPushSupported } from "../lib/pushSubscription";
import { SUPPORTED_CURRENCIES } from "../lib/valuationView";
import { useWorkspacePermissions } from "../lib/workspaceContext";

export const METRIC_LABELS: Record<AlertMetric, string> = {
  SPOT_XAU: "Gold spot (XAU)",
  SPOT_XAG: "Silver spot (XAG)",
  SPOT_XPT: "Platinum spot (XPT)",
  SPOT_XPD: "Palladium spot (XPD)",
  SPOT_XCU: "Copper spot (XCU)",
  GSR: "Gold/Silver Ratio",
  PORTFOLIO_VALUE: "Portfolio value",
};

export const OPERATOR_LABELS: Record<AlertOperator, string> = {
  GT: "is above",
  LT: "is below",
  CROSSES_ABOVE: "crosses above",
  CROSSES_BELOW: "crosses below",
};

const CHANNEL_LABELS: Record<AlertChannel, string> = {
  PUSH: "Web Push",
  EMAIL: "Email",
  WEBHOOK: "Webhook",
};

export function describeRule(rule: Pick<AlertRule, "metric" | "operator" | "threshold" | "currency">): string {
  const unit = rule.metric === "GSR" ? "" : ` ${rule.currency}`;
  return `${METRIC_LABELS[rule.metric]} ${OPERATOR_LABELS[rule.operator]} ${Number(rule.threshold)}${unit}`;
}

export function AlertsPage({ activeWorkspace }: { activeWorkspace?: UserWorkspace } = {}) {
  const { workspace } = useWorkspacePermissions(activeWorkspace);
  const activeWorkspaceId = workspace?.id ?? getActiveWorkspaceId() ?? "default";
  const qc = useQueryClient();
  const toast = useToast();
  const queryKey = ["alert-rules", activeWorkspaceId];

  const rulesQuery = useQuery({ queryKey, queryFn: api.listAlertRules });

  const [metric, setMetric] = useState<AlertMetric>("SPOT_XAG");
  const [operator, setOperator] = useState<AlertOperator>("CROSSES_BELOW");
  const [threshold, setThreshold] = useState("");
  const [currency, setCurrency] = useState("USD");
  const [channels, setChannels] = useState<AlertChannel[]>(["PUSH", "EMAIL"]);
  const [webhookUrl, setWebhookUrl] = useState("");
  const [cooldown, setCooldown] = useState("360");
  const [formError, setFormError] = useState<string | null>(null);
  const [upgradeNeeded, setUpgradeNeeded] = useState(false);

  const createRule = useMutation({
    mutationFn: api.createAlertRule,
    onSuccess: () => {
      setThreshold("");
      setFormError(null);
      setUpgradeNeeded(false);
      qc.invalidateQueries({ queryKey });
      toast.success("Alert rule created.");
    },
    onError: (err: Error) => {
      setFormError(err.message || "Failed to create alert rule.");
      setUpgradeNeeded(err instanceof ApiError && err.status === 402);
    },
  });

  const toggleRule = useMutation({
    mutationFn: ({ id, is_active }: { id: string; is_active: boolean }) =>
      api.updateAlertRule(id, { is_active }),
    onSuccess: () => qc.invalidateQueries({ queryKey }),
    onError: (err: Error) => {
      setUpgradeNeeded(err instanceof ApiError && err.status === 402);
      toast.error(err.message || "Failed to update alert rule.");
    },
  });

  const deleteRule = useMutation({
    mutationFn: api.deleteAlertRule,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey });
      toast.info("Alert rule deleted.");
    },
    onError: (err: Error) => toast.error(err.message || "Failed to delete alert rule."),
  });

  function toggleChannel(channel: AlertChannel) {
    setChannels((prev) =>
      prev.includes(channel) ? prev.filter((c) => c !== channel) : [...prev, channel]
    );
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    const value = Number(threshold);
    if (!threshold.trim() || !Number.isFinite(value) || value < 0) {
      setFormError("Enter a valid threshold.");
      return;
    }
    if (channels.length === 0) {
      setFormError("Select at least one delivery channel.");
      return;
    }
    if (channels.includes("WEBHOOK") && !webhookUrl.trim()) {
      setFormError("Webhook URL is required when the Webhook channel is enabled.");
      return;
    }
    createRule.mutate({
      metric,
      operator,
      threshold: value,
      currency,
      channels,
      webhook_url: channels.includes("WEBHOOK") ? webhookUrl.trim() : "",
      cooldown_minutes: Math.max(0, Number(cooldown) || 0),
    });
  }

  async function handleEnablePush() {
    const result = await enablePushNotifications();
    if (result.ok) {
      toast.success("Push notifications enabled on this device.");
      return;
    }
    const messages: Record<string, string> = {
      unsupported: "This browser does not support push notifications.",
      denied: "Notification permission was denied.",
      "not-configured": "Push notifications are not configured on this server.",
      error: result.message || "Failed to enable push notifications.",
    };
    toast.error(messages[result.reason]);
  }

  const rules = rulesQuery.data ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Price Alerts</h1>
          <p className="text-sm text-slate-400">
            Get notified when spot prices, the Gold/Silver Ratio, or your portfolio value hit a threshold.
          </p>
        </div>
        <button
          type="button"
          onClick={handleEnablePush}
          disabled={!isPushSupported()}
          className="flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-sm font-semibold text-slate-100 disabled:opacity-50"
        >
          <Bell className="h-4 w-4 text-amber-400" />
          Enable push on this device
        </button>
      </div>

      <form
        onSubmit={handleSubmit}
        aria-label="Create alert rule"
        className="p-5 rounded-2xl bg-slate-900 border border-slate-800 grid grid-cols-1 md:grid-cols-4 gap-3"
      >
        <label className="text-xs text-slate-400 space-y-1">
          <span>Metric</span>
          <select
            value={metric}
            onChange={(e) => setMetric(e.target.value as AlertMetric)}
            className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100"
          >
            {(Object.keys(METRIC_LABELS) as AlertMetric[]).map((m) => (
              <option key={m} value={m}>
                {METRIC_LABELS[m]}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-slate-400 space-y-1">
          <span>Condition</span>
          <select
            value={operator}
            onChange={(e) => setOperator(e.target.value as AlertOperator)}
            className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100"
          >
            {(Object.keys(OPERATOR_LABELS) as AlertOperator[]).map((o) => (
              <option key={o} value={o}>
                {OPERATOR_LABELS[o]}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-slate-400 space-y-1">
          <span>Threshold</span>
          <input
            type="number"
            inputMode="decimal"
            step="any"
            min="0"
            value={threshold}
            onChange={(e) => setThreshold(e.target.value)}
            placeholder={metric === "GSR" ? "85" : "28.00"}
            className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm font-mono text-slate-100"
          />
        </label>
        <label className="text-xs text-slate-400 space-y-1">
          <span>Currency</span>
          <select
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
            disabled={metric === "GSR"}
            className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100 disabled:opacity-50"
          >
            {SUPPORTED_CURRENCIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>

        <fieldset className="md:col-span-3 flex flex-wrap items-center gap-4 text-sm text-slate-200">
          <legend className="text-xs text-slate-400 mb-1">Delivery channels</legend>
          {(Object.keys(CHANNEL_LABELS) as AlertChannel[]).map((c) => (
            <label key={c} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={channels.includes(c)}
                onChange={() => toggleChannel(c)}
              />
              {CHANNEL_LABELS[c]}
            </label>
          ))}
        </fieldset>
        <label className="text-xs text-slate-400 space-y-1">
          <span>Cooldown (minutes)</span>
          <input
            type="number"
            min="0"
            value={cooldown}
            onChange={(e) => setCooldown(e.target.value)}
            className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm font-mono text-slate-100"
          />
        </label>
        {channels.includes("WEBHOOK") && (
          <label className="md:col-span-4 text-xs text-slate-400 space-y-1">
            <span>Webhook URL (Discord, Telegram, or custom JSON — HTTPS only)</span>
            <input
              type="url"
              value={webhookUrl}
              onChange={(e) => setWebhookUrl(e.target.value)}
              placeholder="https://discord.com/api/webhooks/…"
              className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100"
            />
          </label>
        )}

        {formError && (
          <div
            role="alert"
            className="md:col-span-4 p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm flex flex-wrap items-center justify-between gap-2"
          >
            <span>{formError}</span>
            {upgradeNeeded && (
              <Link
                to="/settings#billing"
                className="px-3 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs"
              >
                Upgrade Plan
              </Link>
            )}
          </div>
        )}

        <div className="md:col-span-4 flex justify-end">
          <button
            type="submit"
            disabled={createRule.isPending}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 text-sm font-semibold"
          >
            <Plus className="h-4 w-4" />
            {createRule.isPending ? "Creating…" : "Create alert"}
          </button>
        </div>
      </form>

      <div className="p-5 rounded-2xl bg-slate-900 border border-slate-800">
        <h2 className="text-sm font-semibold text-slate-200 mb-4">Your alert rules</h2>
        {rulesQuery.isLoading ? (
          <p className="text-sm text-slate-500">Loading alerts…</p>
        ) : rulesQuery.isError ? (
          <p role="alert" className="text-sm text-rose-300">
            Unable to load alert rules.
          </p>
        ) : rules.length === 0 ? (
          <p className="text-sm text-slate-500">No alert rules yet. Create one above.</p>
        ) : (
          <ul className="space-y-2.5">
            {rules.map((rule) => (
              <li
                key={rule.id}
                className="flex flex-wrap items-center justify-between gap-3 p-3 rounded-xl bg-slate-950 border border-slate-800/80"
              >
                <div className="min-w-0">
                  <div className="text-sm font-medium text-slate-100">{describeRule(rule)}</div>
                  <div className="text-xs text-slate-400">
                    {rule.channels.map((c) => CHANNEL_LABELS[c]).join(", ")} • cooldown{" "}
                    {rule.cooldown_minutes}m
                    {rule.last_triggered_at
                      ? ` • last fired ${new Date(rule.last_triggered_at).toLocaleString()}`
                      : ""}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => toggleRule.mutate({ id: rule.id, is_active: !rule.is_active })}
                    aria-label={`${rule.is_active ? "Pause" : "Resume"} ${describeRule(rule)}`}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-100"
                  >
                    {rule.is_active ? (
                      <>
                        <BellOff className="h-3.5 w-3.5" /> Pause
                      </>
                    ) : (
                      <>
                        <Bell className="h-3.5 w-3.5" /> Resume
                      </>
                    )}
                  </button>
                  <button
                    type="button"
                    onClick={() => deleteRule.mutate(rule.id)}
                    aria-label={`Delete ${describeRule(rule)}`}
                    className="p-2 rounded-lg text-rose-400 hover:bg-rose-500/10"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
