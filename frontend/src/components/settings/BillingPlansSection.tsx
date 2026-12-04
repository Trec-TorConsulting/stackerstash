import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CreditCard, ExternalLink, Info, RefreshCw, Server } from "lucide-react";
import { useState } from "react";
import { useToast } from "../ToastProvider";
import { api, type BillingIntervalCode, type BillingStatus, type PlanInfo } from "../../lib/api";
import { sanitizeExternalUrl } from "../../lib/urlSafety";

interface BillingPlansSectionProps {
  billingStatus?: BillingStatus | null;
  isLoading: boolean;
  isError: boolean;
  error?: Error | null;
  onRetry: () => void;
  plans: PlanInfo[];
  reconcilingCheckout?: boolean;
}

function formatPeriodDate(iso?: string | null): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export function BillingPlansSection({
  billingStatus,
  isLoading,
  isError,
  error,
  onRetry,
  plans,
  reconcilingCheckout = false,
}: BillingPlansSectionProps) {
  const toast = useToast();
  const qc = useQueryClient();
  const [requestedSubdomain, setRequestedSubdomain] = useState("");
  const [billingInterval, setBillingInterval] = useState<BillingIntervalCode>("monthly");

  const checkoutMut = useMutation({
    mutationFn: (payload: {
      tier: "PLUS" | "UNLIMITED" | "DEALER_PRO" | "DEDICATED";
      billing_interval?: BillingIntervalCode;
      requested_subdomain?: string;
    }) => api.createCheckoutSession(payload),
    onSuccess: (session) => {
      const safeUrl = sanitizeExternalUrl(session?.url, [
        "checkout.stripe.com",
        "billing.stripe.com",
      ]);
      if (safeUrl) {
        window.location.assign(safeUrl);
      } else if (session?.url) {
        toast.error("Blocked unexpected checkout redirect URL.");
      }
    },
    onError: (err: Error) => {
      toast.error(err.message || "Unable to start Stripe Checkout.");
    },
  });

  const portalMut = useMutation({
    mutationFn: () => api.createPortalSession(),
    onSuccess: (session) => {
      const safeUrl = sanitizeExternalUrl(session?.url, [
        "checkout.stripe.com",
        "billing.stripe.com",
      ]);
      if (safeUrl) {
        window.location.assign(safeUrl);
      } else if (session?.url) {
        toast.error("Blocked unexpected checkout redirect URL.");
      }
    },
    onError: (err: Error) => {
      toast.error(err.message || "Unable to open Billing Portal.");
    },
  });

  if (isLoading) {
    return (
      <section
        id="billing"
        className="p-4 rounded-2xl bg-slate-900 border border-slate-800 text-xs text-slate-400 flex items-center gap-2"
      >
        <RefreshCw className="h-4 w-4 animate-spin text-amber-400" />
        <span>Loading billing &amp; plan status...</span>
      </section>
    );
  }

  if (isError) {
    return (
      <section
        id="billing"
        className="p-4 rounded-2xl bg-slate-900 border border-rose-500/30 text-xs text-rose-300 flex items-center justify-between gap-3"
      >
        <span>{error?.message || "Failed to load billing status."}</span>
        <button
          type="button"
          onClick={() => {
            onRetry();
            void qc.invalidateQueries({ queryKey: ["billing-plans"] });
          }}
          className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 font-semibold shrink-0"
        >
          Retry
        </button>
      </section>
    );
  }

  if (!billingStatus) {
    return null;
  }

  const normalizedStatus = (billingStatus.status || "").toLowerCase();
  const periodEndLabel = formatPeriodDate(billingStatus.current_period_end);
  const purchaseRail = (billingStatus.purchase_rail || billingStatus.source || "DEFAULT").toUpperCase();
  const iapLocked = purchaseRail === "APPLE_IAP" || purchaseRail === "GOOGLE_PLAY";
  const canStartStripeCheckout =
    typeof billingStatus.can_start_stripe_checkout === "boolean"
      ? billingStatus.can_start_stripe_checkout
      : purchaseRail === "DEFAULT" || purchaseRail === "STRIPE" || purchaseRail === "NONE" || purchaseRail === "";
  const manageHint =
    billingStatus.manage_hint ||
    (iapLocked
      ? "This account is billed through the App Store or Google Play. Manage or cancel that subscription on the device store — Stripe Checkout is disabled for this account."
      : purchaseRail === "ADMIN_OVERRIDE"
        ? "A Global Admin override is active. Consumer checkout is disabled."
        : "");

  return (
    <section
      id="billing"
      className="p-4 rounded-2xl bg-slate-900 border border-slate-800 space-y-4"
    >
      {reconcilingCheckout && (
        <div
          role="status"
          className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs flex items-center gap-2"
        >
          <RefreshCw className="h-4 w-4 animate-spin shrink-0" />
          <span>Confirming your Stripe subscription status...</span>
        </div>
      )}

      {(normalizedStatus === "past_due" || normalizedStatus === "unpaid") && (
        <div
          role="alert"
          className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-200 text-xs flex items-start gap-2"
        >
          <AlertTriangle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold">
              {normalizedStatus === "unpaid" ? "Subscription unpaid." : "Payment past due."}
            </span>{" "}
            Please update your payment method in the Billing Portal to avoid service interruption
            {periodEndLabel ? ` (current period ends ${periodEndLabel})` : ""}.
          </div>
        </div>
      )}

      {normalizedStatus === "trialing" && (
        <div
          role="status"
          className="p-3 rounded-xl bg-sky-500/10 border border-sky-500/30 text-sky-200 text-xs flex items-start gap-2"
        >
          <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold">Trial active.</span>
            {periodEndLabel ? ` Your trial period ends on ${periodEndLabel}.` : ""}
          </div>
        </div>
      )}

      {billingStatus.cancel_at_period_end && (
        <div
          role="status"
          className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs flex items-start gap-2"
        >
          <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold">Subscription scheduled to cancel.</span>{" "}
            Your plan will remain active until{" "}
            {periodEndLabel ? periodEndLabel : "the end of the current billing period"}.
          </div>
        </div>
      )}

      {!canStartStripeCheckout && manageHint && (
        <div
          role="status"
          data-testid="billing-rail-lock"
          className="p-3 rounded-xl bg-sky-500/10 border border-sky-500/30 text-sky-100 text-xs flex items-start gap-2"
        >
          <Info className="h-4 w-4 text-sky-400 shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold">Billing locked to {purchaseRail.replace(/_/g, " ")}.</span>{" "}
            {manageHint}
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <CreditCard className="h-5 w-5 text-amber-400 mt-0.5 shrink-0" />
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-sm font-semibold text-slate-100">Plan &amp; Billing</h2>
              <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30 text-[11px] font-semibold">
                {billingStatus.plan_name} ({billingStatus.price_display})
                {billingStatus.tier !== "FREE" && billingStatus.billing_interval === "annual"
                  ? " · Annual"
                  : ""}
              </span>
              {!billingStatus.enforce_tiers && (
                <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 text-[11px] font-semibold">
                  Self-Hosted Mode (Unmetered)
                </span>
              )}
              {billingStatus.source === "ADMIN_OVERRIDE" && (
                <span className="px-2 py-0.5 rounded-full bg-sky-500/15 text-sky-300 border border-sky-500/30 text-[11px] font-medium">
                  Admin Override
                </span>
              )}
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              Account tier limits apply to vaults you own and active non-sold items inside them.
            </p>
          </div>
        </div>
        {billingStatus.has_stripe_customer && (
          <button
            type="button"
            disabled={portalMut.isPending}
            onClick={() => portalMut.mutate()}
            className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200 disabled:opacity-50"
          >
            {portalMut.isPending ? "Opening..." : "Manage Subscription"}
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
        <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 space-y-1.5">
          <div className="flex items-center justify-between text-slate-300">
            <span>Owned Vaults</span>
            <span className="font-mono font-semibold text-slate-100">
              {billingStatus.owned_vault_count} / {billingStatus.max_vaults ?? "Unlimited"}
            </span>
          </div>
          <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
            <div
              className="h-full bg-amber-400 rounded-full"
              style={{
                width: billingStatus.max_vaults
                  ? `${Math.min(100, (billingStatus.owned_vault_count / billingStatus.max_vaults) * 100)}%`
                  : "15%",
              }}
            />
          </div>
        </div>
        <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 space-y-1.5">
          <div className="flex items-center justify-between text-slate-300">
            <span>Active Catalog Items</span>
            <span className="font-mono font-semibold text-slate-100">
              {billingStatus.active_item_count} / {billingStatus.max_items ?? "Unlimited"}
            </span>
          </div>
          <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
            <div
              className="h-full bg-emerald-400 rounded-full"
              style={{
                width: billingStatus.max_items
                  ? `${Math.min(100, (billingStatus.active_item_count / billingStatus.max_items) * 100)}%`
                  : "15%",
              }}
            />
          </div>
        </div>
      </div>

      {billingStatus.dedicated_instance && (
        <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 space-y-2 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold text-emerald-300">
              <Server className="h-4 w-4" />
              Dedicated Server Provisioning:{" "}
              <span>{billingStatus.dedicated_instance.status}</span>
            </div>
            {billingStatus.dedicated_instance.status === "ACTIVE" &&
              (() => {
                const safeDedicatedUrl = sanitizeExternalUrl(
                  billingStatus.dedicated_instance.dedicated_url,
                );
                return safeDedicatedUrl ? (
                  <a
                    href={safeDedicatedUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 px-3 py-1 rounded-lg bg-emerald-500 text-slate-950 font-semibold hover:bg-emerald-400"
                  >
                    Open Dedicated Server
                    <ExternalLink className="h-3 w-3" />
                  </a>
                ) : null;
              })()}
          </div>
          {billingStatus.dedicated_instance.requested_subdomain && (
            <div className="text-slate-300">
              Requested Subdomain:{" "}
              <span className="font-mono text-slate-100">
                {billingStatus.dedicated_instance.requested_subdomain}
              </span>
            </div>
          )}
          {billingStatus.dedicated_instance.admin_notes && (
            <div className="text-slate-400">{billingStatus.dedicated_instance.admin_notes}</div>
          )}
        </div>
      )}

      {plans.some((p) => p.tier !== "FREE" && p.tier !== billingStatus.tier) && (
        <div className="space-y-2.5 pt-2 border-t border-slate-800/80">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium text-slate-300">Available Plan Upgrades</span>
            <div
              role="group"
              aria-label="Billing interval"
              className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-950 p-0.5 text-[11px] font-semibold"
            >
              {(
                [
                  ["monthly", "Monthly"],
                  ["annual", "Annual"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={billingInterval === key}
                  onClick={() => setBillingInterval(key)}
                  className={`px-3 py-1 rounded-full ${
                    billingInterval === key
                      ? "bg-amber-500 text-slate-950"
                      : "text-slate-300 hover:text-slate-100"
                  }`}
                >
                  {label}
                  {key === "annual" && <span className="ml-1 text-[10px]">Save 2 months</span>}
                </button>
              ))}
            </div>
            <input
              type="text"
              aria-label="Dedicated server subdomain preference"
              value={requestedSubdomain}
              onChange={(e) => setRequestedSubdomain(e.target.value)}
              placeholder="Optional subdomain for Dedicated ($99.99)"
              className="px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-800 text-xs text-slate-200 w-64"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
            {plans
              .filter((p) => p.tier !== "FREE")
              .map((p) => {
                const isCurrent = p.tier === billingStatus.tier;
                const paidTier = p.tier as "PLUS" | "UNLIMITED" | "DEALER_PRO" | "DEDICATED";
                const annual = billingInterval === "annual" && Boolean(p.annual_price_display);
                const checkoutEnabled = annual
                  ? Boolean(p.annual_checkout_enabled)
                  : p.checkout_enabled;
                return (
                  <div
                    key={p.tier}
                    className={`p-3 rounded-xl border text-xs flex flex-col justify-between gap-2 ${
                      isCurrent
                        ? "bg-amber-500/10 border-amber-500/40"
                        : "bg-slate-950/70 border-slate-800"
                    }`}
                  >
                    <div>
                      <div className="font-semibold text-slate-100 flex items-center justify-between">
                        <span>{p.name}</span>
                        <span className="text-amber-300">
                          {annual ? p.annual_price_display : p.price_display}
                        </span>
                      </div>
                      <div className="text-[11px] text-slate-400 mt-1">{p.summary}</div>
                    </div>
                    {isCurrent ? (
                      <span className="text-center py-1 rounded-lg bg-amber-500/20 text-amber-300 font-semibold">
                        Current Plan
                      </span>
                    ) : (
                      <button
                        type="button"
                        disabled={
                          checkoutMut.isPending ||
                          !canStartStripeCheckout ||
                          (!billingStatus.checkout_configured && !checkoutEnabled)
                        }
                        title={
                          !canStartStripeCheckout
                            ? manageHint || "Stripe Checkout unavailable for this billing rail"
                            : undefined
                        }
                        onClick={() =>
                          checkoutMut.mutate({
                            tier: paidTier,
                            billing_interval: annual ? "annual" : "monthly",
                            requested_subdomain:
                              paidTier === "DEDICATED" ? requestedSubdomain : "",
                          })
                        }
                        className="py-1.5 px-2.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold disabled:opacity-40"
                      >
                        Upgrade to {p.name}
                      </button>
                    )}
                  </div>
                );
              })}
          </div>
        </div>
      )}
    </section>
  );
}
