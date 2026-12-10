import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { api, ApiError, type AuthUser } from "../lib/api";

const PAID_TIERS: Record<string, "PLUS" | "UNLIMITED" | "DEALER_PRO" | "DEDICATED"> = {
  plus: "PLUS",
  unlimited: "UNLIMITED",
  dealer_pro: "DEALER_PRO",
  "dealer-pro": "DEALER_PRO",
  dedicated: "DEDICATED",
};

interface PendingCheckoutBannerProps {
  user: AuthUser;
  onRedirect?: (url: string) => void;
}

export function PendingCheckoutBanner({ user, onRedirect }: PendingCheckoutBannerProps) {
  const location = useLocation();
  const attemptedRef = useRef<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [isConflict, setIsConflict] = useState(false);

  const queryPlan = new URLSearchParams(location.search).get("plan") || "";
  const rawTier = (user.pending_checkout_tier || queryPlan || "").trim().toLowerCase();
  const resolvedTier = PAID_TIERS[rawTier] || null;

  useEffect(() => {
    if (!resolvedTier) return;
    if (user.email_verified === false) {
      setIsConflict(false);
      setNotice(
        `Verify your email address to continue into Stripe Checkout for the ${resolvedTier} plan.`
      );
      return;
    }
    if (attemptedRef.current === resolvedTier) return;
    attemptedRef.current = resolvedTier;
    let active = true;
    api
      .createCheckoutSession({ tier: resolvedTier, billing_interval: "monthly" })
      .then((res) => {
        if (!active || !res?.url) return;
        if (onRedirect) {
          onRedirect(res.url);
        } else {
          window.location.assign(res.url);
        }
      })
      .catch((err: unknown) => {
        if (!active) return;
        const status = err instanceof ApiError ? err.status : 0;
        const msg =
          err instanceof Error
            ? err.message
            : "Could not start Stripe Checkout for the selected plan.";
        setIsConflict(status === 409);
        setNotice(msg);
        if (status === 409) {
          void api.clearPendingCheckout().catch(() => {});
        }
      });
    return () => {
      active = false;
    };
  }, [resolvedTier, user.email_verified, onRedirect]);

  if (!notice) return null;

  return (
    <div
      role="alert"
      className={`px-4 py-2.5 text-xs border-b flex items-center justify-between gap-3 ${
        isConflict
          ? "bg-rose-500/10 border-rose-500/30 text-rose-200"
          : "bg-amber-500/10 border-amber-500/30 text-amber-200"
      }`}
    >
      <span>{notice}</span>
      <button
        type="button"
        onClick={() => {
          setNotice(null);
          void api.clearPendingCheckout().catch(() => {});
        }}
        className="px-2 py-0.5 rounded bg-slate-800 hover:bg-slate-700 text-slate-200 font-semibold shrink-0"
      >
        Dismiss
      </button>
    </div>
  );
}
