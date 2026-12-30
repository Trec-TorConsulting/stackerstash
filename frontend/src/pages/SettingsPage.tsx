import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, CreditCard, Download, KeyRound, ShieldAlert, Smartphone, UserCheck, Vault } from "lucide-react";
import { useEffect, useState } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import { PwaInstallModal } from "../components/PwaInstallModal";
import { BillingPlansSection } from "../components/settings/BillingPlansSection";
import { ByokCredentialsSection } from "../components/settings/ByokCredentialsSection";
import { DeveloperIntegrationsSection } from "../components/settings/DeveloperIntegrationsSection";
import { ProfileSecuritySection } from "../components/settings/ProfileSecuritySection";
import { PublicShowcaseSection } from "../components/settings/PublicShowcaseSection";
import { VaultSharingSection } from "../components/settings/VaultSharingSection";
import { VaultsManagementSection } from "../components/settings/VaultsManagementSection";
import { EmergencyAccessPage } from "./EmergencyAccessPage";
import { useToast } from "../components/ToastProvider";
import { usePwaInstall } from "../hooks/usePwaInstall";
import { api, getWorkspaceRole, type AuthUser } from "../lib/api";

type SettingsTab = "profile" | "vaults" | "emergency" | "credentials" | "billing";
const VALID_TABS: readonly SettingsTab[] = [
  "profile",
  "vaults",
  "emergency",
  "credentials",
  "billing",
];

interface SettingsPageProps {
  currentUser?: AuthUser;
  onUserUpdated?: (user: AuthUser) => void;
  onAccountDeleted?: () => void;
  onSwitchWorkspace?: (workspaceId: string) => Promise<void> | void;
  onWorkspacesChanged?: () => Promise<void> | void;
}

export function SettingsPage({
  currentUser,
  onUserUpdated,
  onAccountDeleted,
  onSwitchWorkspace,
  onWorkspacesChanged,
}: SettingsPageProps = {}) {
  const qc = useQueryClient();
  const toast = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const location = useLocation();
  const [notice, setNotice] = useState<string | null>(null);
  const [reconcilingCheckout, setReconcilingCheckout] = useState(false);
  const [installModalOpen, setInstallModalOpen] = useState(false);
  const { canInstall, installed, platform, promptInstall } = usePwaInstall();

  const meQuery = useQuery({
    queryKey: ["auth-me"],
    queryFn: api.me,
    enabled: !currentUser,
  });
  const resolvedUser = currentUser || meQuery.data;

  const vaultsQuery = useQuery({
    queryKey: ["workspaces"],
    queryFn: api.getWorkspaces,
  });

  const workspaceSettingsQuery = useQuery({
    queryKey: ["workspace-settings"],
    queryFn: api.getWorkspaceSettings,
  });

  const billingStatusQuery = useQuery({
    queryKey: ["billing-status"],
    queryFn: () =>
      typeof api.getBillingStatus === "function"
        ? api.getBillingStatus()
        : Promise.resolve(null),
  });

  const plansQuery = useQuery({
    queryKey: ["billing-plans"],
    queryFn: () =>
      typeof api.getPlans === "function" ? api.getPlans() : Promise.resolve([]),
  });

  const activeWorkspaceObj = workspaceSettingsQuery.data ?? resolvedUser?.workspace;
  const activeRole = getWorkspaceRole(activeWorkspaceObj);
  const isOwner = activeRole === "OWNER";
  const isSharedActive = Boolean(activeWorkspaceObj?.is_shared);
  const activeWorkspaceId = activeWorkspaceObj?.id;

  const rawTab = searchParams.get("tab");
  const requestedTab: SettingsTab =
    rawTab && (VALID_TABS as readonly string[]).includes(rawTab)
      ? (rawTab as SettingsTab)
      : location.hash === "#billing"
        ? "billing"
        : "profile";
  const currentTab: SettingsTab =
    requestedTab === "credentials" && (!isOwner || isSharedActive) ? "profile" : requestedTab;

  const handleSelectTab = (tab: SettingsTab) => {
    const next = new URLSearchParams(searchParams);
    if (tab === "profile") {
      next.delete("tab");
    } else {
      next.set("tab", tab);
    }
    setSearchParams(next);
  };

  const checkoutState = searchParams.get("checkout");
  useEffect(() => {
    if (checkoutState !== "success" && checkoutState !== "canceled") {
      return;
    }

    const clearCheckoutParam = () => {
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          next.delete("checkout");
          return next;
        },
        { replace: true },
      );
    };

    if (checkoutState === "canceled") {
      toast.info("Checkout was canceled. No charges were made.");
      clearCheckoutParam();
      return;
    }

    let cancelled = false;
    setReconcilingCheckout(true);

    async function reconcile() {
      const delays = [0, 500, 1000, 2000];
      for (let i = 0; i < delays.length; i += 1) {
        if (cancelled) return;
        if (delays[i] > 0) {
          await new Promise((r) => setTimeout(r, delays[i]));
        }
        if (cancelled) return;
        try {
          const [status, me] = await Promise.all([
            typeof api.getBillingStatus === "function"
              ? api.getBillingStatus()
              : Promise.resolve(null),
            typeof api.me === "function" ? api.me() : Promise.resolve(null),
          ]);
          if (me) {
            onUserUpdated?.(me);
          }
          await qc.invalidateQueries({ queryKey: ["billing-status"] });
          await qc.invalidateQueries({ queryKey: ["auth-me"] });
          if (status && status.tier !== "FREE" && status.status.toUpperCase() === "ACTIVE") {
            break;
          }
        } catch {
          // continue bounded polling
        }
      }
      if (!cancelled) {
        setReconcilingCheckout(false);
        toast.success("Subscription status updated.");
        clearCheckoutParam();
      }
    }

    void reconcile();
    return () => {
      cancelled = true;
    };
  }, [checkoutState, onUserUpdated, qc, setSearchParams, toast]);

  const showBillingTab =
    Boolean(billingStatusQuery.data) ||
    billingStatusQuery.isLoading ||
    billingStatusQuery.isError;
  const showOllama = billingStatusQuery.data?.enforce_tiers === false;

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Settings &amp; BYOK Vault</h1>
        <p className="text-sm text-slate-400">
          API keys are encrypted at rest per workspace and never returned in plaintext.
        </p>
      </div>

      {notice && (
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-sm">
          {notice}
        </div>
      )}

      {/* Settings Navigation Tabs */}
      <div
        role="tablist"
        aria-label="Settings sections"
        onKeyDown={(e) => {
          if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
          const tabs = Array.from(
            e.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]')
          );
          const idx = tabs.indexOf(document.activeElement as HTMLButtonElement);
          if (idx === -1) return;
          e.preventDefault();
          const next =
            e.key === "ArrowRight"
              ? tabs[(idx + 1) % tabs.length]
              : tabs[(idx - 1 + tabs.length) % tabs.length];
          next?.focus();
          next?.click();
        }}
        className="flex items-center gap-1.5 p-1 rounded-xl bg-slate-900 border border-slate-800 overflow-x-auto text-xs"
      >
        <button
          id="settings-tab-profile"
          type="button"
          role="tab"
          aria-selected={currentTab === "profile"}
          aria-controls="settings-panel"
          onClick={() => handleSelectTab("profile")}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-lg font-semibold transition shrink-0 ${
            currentTab === "profile"
              ? "bg-amber-500 text-slate-950 shadow"
              : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
          }`}
        >
          <UserCheck className="h-4 w-4" />
          <span>Profile &amp; Account</span>
        </button>
        <button
          id="settings-tab-vaults"
          type="button"
          role="tab"
          aria-selected={currentTab === "vaults"}
          aria-controls="settings-panel"
          onClick={() => handleSelectTab("vaults")}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-lg font-semibold transition shrink-0 ${
            currentTab === "vaults"
              ? "bg-amber-500 text-slate-950 shadow"
              : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
          }`}
        >
          <Vault className="h-4 w-4" />
          <span>Vaults &amp; Sharing</span>
        </button>
        <button
          id="settings-tab-emergency"
          type="button"
          role="tab"
          aria-selected={currentTab === "emergency"}
          aria-controls="settings-panel"
          onClick={() => handleSelectTab("emergency")}
          className={`flex items-center gap-2 px-3.5 py-2 rounded-lg font-semibold transition shrink-0 ${
            currentTab === "emergency"
              ? "bg-amber-500 text-slate-950 shadow"
              : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
          }`}
        >
          <ShieldAlert className="h-4 w-4" />
          <span>Emergency &amp; Security</span>
        </button>
        {isOwner && !isSharedActive && (
          <button
            id="settings-tab-credentials"
            type="button"
            role="tab"
            aria-selected={currentTab === "credentials"}
            aria-controls="settings-panel"
            onClick={() => handleSelectTab("credentials")}
            className={`flex items-center gap-2 px-3.5 py-2 rounded-lg font-semibold transition shrink-0 ${
              currentTab === "credentials"
                ? "bg-amber-500 text-slate-950 shadow"
                : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
            }`}
          >
            <KeyRound className="h-4 w-4" />
            <span>API Keys (BYOK)</span>
          </button>
        )}
        {showBillingTab && (
          <button
            id="settings-tab-billing"
            type="button"
            role="tab"
            aria-selected={currentTab === "billing"}
            aria-controls="settings-panel"
            onClick={() => handleSelectTab("billing")}
            className={`flex items-center gap-2 px-3.5 py-2 rounded-lg font-semibold transition shrink-0 ${
              currentTab === "billing"
                ? "bg-amber-500 text-slate-950 shadow"
                : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60"
            }`}
          >
            <CreditCard className="h-4 w-4" />
            <span>Billing &amp; Plans</span>
          </button>
        )}
      </div>

      <div
        id="settings-panel"
        role="tabpanel"
        aria-labelledby={`settings-tab-${currentTab}`}
        className="space-y-6"
      >

      {currentTab === "billing" && (
        <BillingPlansSection
          billingStatus={billingStatusQuery.data}
          isLoading={billingStatusQuery.isLoading}
          isError={billingStatusQuery.isError}
          error={billingStatusQuery.error as Error | null}
          onRetry={() => void billingStatusQuery.refetch()}
          plans={plansQuery.data ?? []}
          reconcilingCheckout={reconcilingCheckout}
        />
      )}

      {currentTab === "vaults" && (
        <>
          <VaultsManagementSection
            vaults={vaultsQuery.data ?? []}
            isLoading={vaultsQuery.isLoading}
            isError={vaultsQuery.isError}
            error={vaultsQuery.error as Error | null}
            onRetry={() => void vaultsQuery.refetch()}
            resolvedUser={resolvedUser}
            workspaceSettings={workspaceSettingsQuery.data}
            showOverviewHub={currentTab === "vaults"}
            isOwner={isOwner}
            isSharedActive={isSharedActive}
            onNotice={setNotice}
            onSwitchWorkspace={onSwitchWorkspace}
            onWorkspacesChanged={onWorkspacesChanged}
          />
          <VaultSharingSection
            activeWorkspaceId={activeWorkspaceId}
            activeWorkspaceObj={activeWorkspaceObj}
            activeRole={activeRole}
            isOwner={isOwner}
            isSharedActive={isSharedActive}
            onWorkspacesChanged={onWorkspacesChanged}
          />
          <PublicShowcaseSection canEdit={activeRole !== "VIEWER"} />
        </>
      )}

      {currentTab === "emergency" && <EmergencyAccessPage embedded />}

      {currentTab === "profile" && (
        <>
          <section className="rounded-2xl border border-slate-800 bg-slate-900 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-300">
                <Smartphone className="h-5 w-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-sm font-semibold text-slate-100">Install Stacker Stash App (PWA)</h2>
                  {installed && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-500/15 border border-emerald-500/30 text-[11px] font-medium text-emerald-300">
                      <CheckCircle2 className="h-3 w-3" /> Installed
                    </span>
                  )}
                </div>
                <p className="text-xs text-slate-400 mt-0.5">
                  {installed
                    ? "Running in standalone app mode with offline vault caching."
                    : "Install on iOS, Android, or desktop for instant launch and offline vault access."}
                </p>
              </div>
            </div>
            {!installed && (
              <button
                type="button"
                onClick={() => {
                  if (canInstall) {
                    void promptInstall();
                  } else {
                    setInstallModalOpen(true);
                  }
                }}
                className="shrink-0 inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold transition"
              >
                <Download className="h-4 w-4" />
                Install App
              </button>
            )}
          </section>
          <PwaInstallModal
            open={installModalOpen}
            onClose={() => setInstallModalOpen(false)}
            platform={platform}
            canInstall={canInstall}
            installed={installed}
            onPromptInstall={promptInstall}
          />
          <ProfileSecuritySection
            resolvedUser={resolvedUser}
            isLoading={!currentUser && meQuery.isLoading}
            isError={!currentUser && meQuery.isError}
            error={meQuery.error as Error | null}
            onRetry={() => void meQuery.refetch()}
            onNotice={setNotice}
            onUserUpdated={onUserUpdated}
            onAccountDeleted={onAccountDeleted}
          />
        </>
      )}

      {currentTab === "credentials" && (
        <>
          <ByokCredentialsSection
            activeWorkspaceId={activeWorkspaceId}
            workspaceSettings={workspaceSettingsQuery.data}
            isOwner={isOwner}
            isSharedActive={isSharedActive}
            showOllama={showOllama}
            onNotice={setNotice}
          />
          <DeveloperIntegrationsSection isOwner={isOwner} />
        </>
      )}
      </div>
    </div>
  );
}
