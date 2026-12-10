import { Activity, CheckCircle2, AlertTriangle, XCircle, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BrandLogo } from "../components/BrandLogo";
import { SiteFooter } from "../components/SiteFooter";

export type ComponentState = "operational" | "degraded" | "outage";

export interface PublicStatusComponent {
  id: string;
  name: string;
  status: ComponentState;
  message: string;
}

export interface PublicStatusPayload {
  status: ComponentState;
  checked_at: string;
  components: PublicStatusComponent[];
}

const DEFAULT_COMPONENTS: PublicStatusComponent[] = [
  { id: "api", name: "API", status: "operational", message: "Checking API reachability..." },
  {
    id: "spot_prices",
    name: "Spot Prices",
    status: "operational",
    message: "Checking spot price freshness...",
  },
  {
    id: "background_jobs",
    name: "Background Jobs",
    status: "operational",
    message: "Checking background job health...",
  },
];

function stateBadge(status: ComponentState) {
  if (status === "operational") {
    return {
      label: "Operational",
      cls: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
      Icon: CheckCircle2,
    };
  }
  if (status === "degraded") {
    return {
      label: "Degraded",
      cls: "bg-amber-500/15 text-amber-300 border-amber-500/30",
      Icon: AlertTriangle,
    };
  }
  return {
    label: "Outage",
    cls: "bg-rose-500/15 text-rose-300 border-rose-500/30",
    Icon: XCircle,
  };
}

export function StatusPage() {
  const [payload, setPayload] = useState<PublicStatusPayload | null>(null);
  const [loading, setLoading] = useState(false);

  async function loadStatus() {
    setLoading(true);
    try {
      const resp = await fetch("/api/v1/public/status", {
        headers: { Accept: "application/json" },
      });
      if (!resp.ok) {
        setPayload({
          status: "outage",
          checked_at: new Date().toISOString(),
          components: DEFAULT_COMPONENTS.map((c) => ({
            ...c,
            status: "outage",
            message: "Unable to reach status endpoint.",
          })),
        });
        return;
      }
      const data = (await resp.json()) as PublicStatusPayload;
      setPayload(data);
    } catch {
      setPayload({
        status: "outage",
        checked_at: new Date().toISOString(),
        components: DEFAULT_COMPONENTS.map((c) => ({
          ...c,
          status: "outage",
          message: "Unable to reach status endpoint.",
        })),
      });
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadStatus();
  }, []);

  const overall = payload?.status ?? "operational";
  const overallBadge = stateBadge(overall);
  const OverallIcon = overallBadge.Icon;
  const components = payload?.components ?? DEFAULT_COMPONENTS;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <header className="border-b border-slate-800/80 bg-slate-950/90 px-4 md:px-8 h-16 flex items-center justify-between">
        <Link to="/">
          <BrandLogo size="sm" />
        </Link>
        <div className="flex items-center gap-4 text-xs">
          <Link to="/docs" className="text-slate-400 hover:text-amber-400 transition">
            Help Center
          </Link>
          <Link to="/login" className="text-slate-300 hover:text-amber-400 font-medium transition">
            Sign In
          </Link>
        </div>
      </header>

      <main className="flex-1 max-w-3xl w-full mx-auto px-4 py-10 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-400 mb-1">
              <Activity className="h-3.5 w-3.5" />
              Service Health
            </div>
            <h1 className="text-2xl md:text-3xl font-bold text-slate-100">System Status</h1>
            <p className="text-sm text-slate-400 mt-1">
              Live availability for the Stacker Stash API, precious-metal spot feeds, and background jobs.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadStatus()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-xs font-semibold text-slate-200 disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>

        <div className={`p-4 rounded-2xl border flex items-center justify-between gap-3 ${overallBadge.cls}`}>
          <div className="flex items-center gap-2.5">
            <OverallIcon className="h-5 w-5 shrink-0" />
            <span className="font-semibold text-sm">
              {overall === "operational"
                ? "All systems operational"
                : overall === "degraded"
                  ? "Partial service degradation"
                  : "Service disruption detected"}
            </span>
          </div>
          {payload?.checked_at && (
            <span className="text-xs opacity-80">
              Checked {new Date(payload.checked_at).toLocaleTimeString()}
            </span>
          )}
        </div>

        <section aria-label="Service components" className="space-y-3">
          {components.map((comp) => {
            const badge = stateBadge(comp.status);
            const Icon = badge.Icon;
            return (
              <div
                key={comp.id}
                className="p-4 rounded-2xl bg-slate-900 border border-slate-800 flex flex-wrap items-center justify-between gap-3"
              >
                <div>
                  <h2 className="text-sm font-semibold text-slate-100">{comp.name}</h2>
                  <p className="text-xs text-slate-400 mt-0.5">{comp.message}</p>
                </div>
                <span
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-xs font-semibold ${badge.cls}`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {badge.label}
                </span>
              </div>
            );
          })}
        </section>
      </main>

      <SiteFooter compact />
    </div>
  );
}
