import { CloudOff, Lock, LogOut, ShoppingCart } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { LabelStudio } from "../components/pos/LabelStudio";
import { PosRegister } from "../components/pos/PosRegister";
import { PosSalesShift } from "../components/pos/PosSalesShift";
import {
  AuditLogPanel,
  PosSettingsForm,
  ReviewQueue,
  StaffManager,
  TvBoardManager,
} from "../components/pos/PosSetup";
import { StaffGate } from "../components/pos/StaffGate";
import { BTN, BTN_SECONDARY, useOnline } from "../components/pos/posUi";
import { useToast } from "../components/ToastProvider";
import { ApiError, getActiveWorkspaceId, type PlanSummary } from "../lib/api";
import { dealerApi, type DealerCustomer } from "../lib/dealerApi";
import { posApi, type PosCatalogItem, type PosSettings, type PosStaff } from "../lib/posApi";
import {
  cachePosCatalog,
  cachePosConfig,
  clearStaffSession,
  loadPosCatalog,
  loadPosConfig,
  loadStaffSession,
  pendingSaleCount,
  saveStaffSession,
  syncQueuedSales,
  type StaffSession,
} from "../lib/posOffline";
import type { StateTaxRule } from "../lib/posTax";

type TabKey = "register" | "sales" | "labels" | "setup";
const TABS: Array<[TabKey, string]> = [
  ["register", "Register"],
  ["sales", "Sales & Shift"],
  ["labels", "Label Studio"],
  ["setup", "Setup"],
];

function UpgradeNotice() {
  return (
    <div
      role="status"
      className="p-6 rounded-2xl bg-slate-900 border border-violet-500/30 text-sm text-slate-300 space-y-3"
    >
      <div className="flex items-center gap-2 font-semibold text-violet-300">
        <Lock className="h-4 w-4" /> Dealer Pro required
      </div>
      <p>The offline POS, Thermal Label Studio and TV spot board are part of the Dealer Pro plan.</p>
      <Link to="/settings#billing" className={`${BTN} inline-block`}>
        View plans
      </Link>
    </div>
  );
}

const DEFAULT_SETTINGS: PosSettings = {
  cost_cipher: "BLACKHORSE",
  default_state_code: "",
  local_tax_rate: "0",
  card_surcharge_pct: "0",
  receipt_footer: "",
  shop_name: "",
  tax_rule_overrides: {},
};

export function PosPage({ plan }: { plan?: PlanSummary | null }) {
  const toast = useToast();
  const online = useOnline();
  const workspaceId = getActiveWorkspaceId() ?? "default";
  const [tab, setTab] = useState<TabKey>("register");
  const [gated, setGated] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [settings, setSettings] = useState<PosSettings>(DEFAULT_SETTINGS);
  const [rules, setRules] = useState<StateTaxRule[]>([]);
  const [staff, setStaff] = useState<PosStaff[]>([]);
  const [catalog, setCatalog] = useState<PosCatalogItem[]>([]);
  const [customers, setCustomers] = useState<DealerCustomer[]>([]);
  const [session, setSession] = useState<StaffSession | null>(null);
  const [cachedSession, setCachedSession] = useState<StaffSession | null>(null);
  const [ownerBypass, setOwnerBypass] = useState(false);
  const [pending, setPending] = useState(0);
  const [usingCache, setUsingCache] = useState(false);

  const refreshPending = useCallback(async () => setPending(await pendingSaleCount(workspaceId)), [workspaceId]);

  const reloadCatalog = useCallback(async () => {
    const cached = await loadPosCatalog(workspaceId);
    if (cached) setCatalog(cached.items);
  }, [workspaceId]);

  const load = useCallback(async () => {
    try {
      const [s, r, st, c, cust] = await Promise.all([
        posApi.getSettings(),
        posApi.listTaxRules(),
        posApi.listStaff(),
        posApi.catalog(),
        dealerApi.listCustomers().catch(() => [] as DealerCustomer[]),
      ]);
      setSettings(s);
      setRules(r);
      setStaff(st);
      setCatalog(c);
      setCustomers(cust);
      setUsingCache(false);
      await cachePosConfig(workspaceId, { settings: s, rules: r, staff: st });
      await cachePosCatalog(workspaceId, c);
    } catch (err) {
      if (err instanceof ApiError && err.status === 402) {
        setGated(true);
        return;
      }
      const cfg = await loadPosConfig(workspaceId);
      const cat = await loadPosCatalog(workspaceId);
      if (cfg) {
        setSettings(cfg.settings);
        setRules(cfg.rules);
        setStaff(cfg.staff);
      }
      if (cat) setCatalog(cat.items);
      setUsingCache(Boolean(cfg));
      if (!cfg) toast.error("Offline and nothing cached yet: open the POS once while connected.");
    } finally {
      setLoaded(true);
    }
  }, [workspaceId, toast]);

  useEffect(() => {
    void (async () => {
      const saved = await loadStaffSession(workspaceId);
      setCachedSession(saved);
      await refreshPending();
      // Online: fetch + cache. Offline (or failing network): `load` falls back to the offline cache.
      await load();
    })();
    // Reload when connectivity returns.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [online, workspaceId]);

  useEffect(() => {
    if (!online) return;
    void (async () => {
      const summary = await syncQueuedSales(workspaceId);
      if (summary.attempted > 0 && !summary.offline && !summary.error) {
        toast.success(`Reconnected: ${summary.synced} queued sale(s) synced.`);
        if (summary.conflicts || summary.held || summary.rejected) {
          toast.error("Some queued sales need review in Setup.");
        }
      }
      await refreshPending();
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [online, workspaceId]);

  async function signedIn(next: Omit<StaffSession, "signedInAt">) {
    await saveStaffSession(workspaceId, next);
    const saved = await loadStaffSession(workspaceId);
    setSession(saved);
    setCachedSession(saved);
  }

  async function signOut() {
    await clearStaffSession(workspaceId);
    setSession(null);
    setOwnerBypass(false);
  }

  if (plan && plan.dealer_suite === false) return <UpgradeNotice />;
  if (gated) return <UpgradeNotice />;
  if (!loaded) return <p className="text-sm text-slate-400">Loading POS...</p>;

  const needsPin = staff.length > 0 && !session && !ownerBypass;

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="text-lg font-semibold text-slate-100 flex items-center gap-2">
          <ShoppingCart className="h-5 w-5 text-amber-400" /> Point of Sale
        </h1>
        {settings.shop_name && (
          <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
            {settings.shop_name}
          </span>
        )}
        <span className="text-xs text-slate-500">{catalog.length} items</span>
        {(!online || usingCache) && (
          <span className="inline-flex items-center gap-1 text-xs text-amber-300">
            <CloudOff className="h-3.5 w-3.5" /> {online ? "Using cached data" : "Offline"}
          </span>
        )}
        {pending > 0 && <span className="text-xs text-amber-300">{pending} sale(s) waiting to sync</span>}
        <div className="ml-auto flex items-center gap-2 text-xs text-slate-400">
          {session && (
            <>
              <span>
                Signed in: <b className="text-slate-100">{session.displayName}</b>
              </span>
              <button type="button" className={BTN_SECONDARY} onClick={() => void signOut()}>
                <LogOut className="inline h-3.5 w-3.5 mr-1" />
                Switch staff
              </button>
            </>
          )}
        </div>
      </header>

      {needsPin ? (
        <div className="space-y-3">
          <StaffGate staff={staff} online={online} cachedSession={cachedSession} onSignedIn={(s) => void signedIn(s)} />
          <div className="text-center">
            <button type="button" className={BTN_SECONDARY} onClick={() => setOwnerBypass(true)}>
              Continue as owner without PIN
            </button>
            <p className="text-[11px] text-slate-500 mt-1">Sales without a PIN are flagged for manager review.</p>
          </div>
        </div>
      ) : (
        <>
          <div role="tablist" className="flex gap-1 border-b border-slate-800">
            {TABS.map(([key, label]) => (
              <button
                key={key}
                role="tab"
                aria-selected={tab === key}
                className={`px-3 py-2 text-sm -mb-px border-b-2 ${
                  tab === key ? "border-amber-400 text-amber-300" : "border-transparent text-slate-400 hover:text-slate-200"
                }`}
                onClick={() => setTab(key)}
              >
                {label}
              </button>
            ))}
          </div>
          {tab === "register" && (
            <PosRegister
              workspaceId={workspaceId}
              online={online}
              settings={settings}
              rules={rules}
              catalog={catalog}
              customers={customers}
              session={session}
              onQueueChanged={() => void refreshPending()}
              onCatalogChanged={() => void reloadCatalog()}
            />
          )}
          {tab === "sales" && <PosSalesShift online={online} />}
          {tab === "labels" && <LabelStudio online={online} settings={settings} catalog={catalog} />}
          {tab === "setup" && (
            <div className="space-y-4">
              <PosSettingsForm settings={settings} rules={rules} onSaved={(s) => { setSettings(s); void load(); }} />
              <StaffManager />
              <ReviewQueue staffToken={session?.token} />
              <TvBoardManager />
              <AuditLogPanel />
            </div>
          )}
        </>
      )}
    </div>
  );
}
