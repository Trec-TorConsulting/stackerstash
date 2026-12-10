import { ArrowRight, Calculator, Coins, Scale, CheckCircle2, AlertTriangle } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { BrandLogo } from "../components/BrandLogo";
import { SiteFooter } from "../components/SiteFooter";
import { MeltCalculatorCard } from "../components/specifications/MeltCalculatorCard";

export interface PublicSpotsPayload {
  spots: Record<string, string>;
  updated_at: string | null;
}

export interface PublicJunkSilverPayload {
  preset: string;
  label: string;
  face_value: string;
  fine_oz: string;
  silver_spot_usd: string | null;
  melt_value_usd: string | null;
  is_estimate: boolean;
}

const JUNK_PRESETS = [
  { id: "US_90_CIRC", label: "US 90% Silver (Circulated — 0.715 ozt / $1)" },
  { id: "US_90_UNC", label: "US 90% Silver (BU / Uncirculated — 0.7234 ozt / $1)" },
  { id: "US_40_KENNEDY", label: "US 40% Kennedy Halves (0.295 ozt / $1)" },
  { id: "US_35_WAR_NICKEL", label: "US 35% Silver War Nickels (1.1252 ozt / $1)" },
  { id: "CA_80_SILVER", label: "Canadian 80% Silver (0.60 ozt / $1)" },
];

function PublicToolsShell({
  active,
  title,
  subtitle,
  children,
}: {
  active: "melt" | "junk-silver" | "gsr" | "newsletter";
  title: string;
  subtitle: string;
  children: React.ReactNode;
}) {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur">
        <div className="max-w-5xl mx-auto px-4 md:px-8 h-16 flex items-center justify-between gap-4">
          <Link to="/" className="flex items-center gap-2.5 text-slate-100 hover:text-amber-300">
            <BrandLogo size="sm" />
            <span className="font-bold tracking-tight">Stacker Stash</span>
          </Link>
          <div className="flex items-center gap-3 text-xs">
            <Link to="/docs" className="text-slate-300 hover:text-amber-300 hidden sm:inline">
              Docs
            </Link>
            <Link to="/status" className="text-slate-300 hover:text-amber-300 hidden sm:inline">
              Status
            </Link>
            <Link
              to="/register"
              className="px-3.5 py-1.5 rounded-lg bg-amber-500 text-slate-950 font-semibold hover:bg-amber-400"
            >
              Create Free Vault
            </Link>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-5xl w-full mx-auto px-4 md:px-8 py-10 space-y-6">
        <div className="space-y-3">
          {active !== "newsletter" && (
            <nav aria-label="Collector tools" className="flex flex-wrap gap-2">
              <Link
                to="/tools/melt"
                className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
                  active === "melt"
                    ? "bg-amber-500/15 border-amber-500/40 text-amber-300"
                    : "bg-slate-900 border-slate-800 text-slate-300 hover:text-white"
                }`}
              >
                Melt Calculator
              </Link>
              <Link
                to="/tools/junk-silver"
                className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
                  active === "junk-silver"
                    ? "bg-amber-500/15 border-amber-500/40 text-amber-300"
                    : "bg-slate-900 border-slate-800 text-slate-300 hover:text-white"
                }`}
              >
                Junk Silver Calculator
              </Link>
              <Link
                to="/tools/gsr"
                className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
                  active === "gsr"
                    ? "bg-amber-500/15 border-amber-500/40 text-amber-300"
                    : "bg-slate-900 border-slate-800 text-slate-300 hover:text-white"
                }`}
              >
                Gold / Silver Ratio
              </Link>
            </nav>
          )}
          <h1 className="text-3xl font-bold tracking-tight text-slate-50">{title}</h1>
          <p className="text-sm text-slate-400 max-w-2xl">{subtitle}</p>
        </div>

        {children}

        {active !== "newsletter" && (
          <div className="rounded-2xl bg-slate-900/60 border border-slate-800 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="text-sm font-semibold text-slate-100">
                Estimates only — save items permanently in your private vault
              </div>
              <p className="text-xs text-slate-400">
                Public calculator outputs are informational estimates and do not write into a vault.
              </p>
            </div>
            <Link
              to="/register"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-500 text-slate-950 text-xs font-semibold hover:bg-amber-400 shrink-0"
            >
              Track your stack free <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        )}
      </main>

      <SiteFooter />
    </div>
  );
}

function usePublicSpots() {
  const [data, setData] = useState<PublicSpotsPayload | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    fetch("/api/v1/public/spots", { headers: { Accept: "application/json" } })
      .then((res) => (res.ok ? res.json() : null))
      .then((json: PublicSpotsPayload | null) => {
        if (active) setData(json);
      })
      .catch(() => {
        if (active) setData(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  return { data, loading };
}

export function MeltToolPage() {
  const { data } = usePublicSpots();
  return (
    <PublicToolsShell
      active="melt"
      title="Precious Metal Melt Value Calculator"
      subtitle="Estimate gold, silver, platinum, palladium, and copper melt value from weight, fineness, and live spot quotes. Free to use without an account."
    >
      <div className="rounded-2xl bg-slate-900/70 border border-slate-800 p-4 sm:p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
          <span className="inline-flex items-center gap-1.5 font-medium text-amber-300">
            <Calculator className="h-4 w-4" /> Estimate based on latest spot quotes
          </span>
          {data?.updated_at && <span>Spot updated {new Date(data.updated_at).toLocaleString()}</span>}
        </div>
        <MeltCalculatorCard initialMetal="SILVER" spotPrices={data?.spots} />
      </div>
    </PublicToolsShell>
  );
}

export function JunkSilverToolPage() {
  const [preset, setPreset] = useState("US_90_CIRC");
  const [face, setFace] = useState("10");
  const [result, setResult] = useState<PublicJunkSilverPayload | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function calculate(selectedPreset: string, faceVal: string) {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ preset: selectedPreset, face: faceVal });
      const resp = await fetch(`/api/v1/public/junk-silver?${params.toString()}`, {
        headers: { Accept: "application/json" },
      });
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}));
        setError(body.detail || "Enter a valid positive face value.");
        setResult(null);
        return;
      }
      const json = (await resp.json()) as PublicJunkSilverPayload;
      setResult(json);
    } catch {
      setError("Unable to fetch junk silver calculation right now.");
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void calculate(preset, face);
  }, [preset, face]);

  return (
    <PublicToolsShell
      active="junk-silver"
      title="Constitutional & Junk Silver Calculator"
      subtitle="Calculate fine silver troy ounces and estimated melt value for US 90%, 40% Kennedy halves, 35% war nickels, and Canadian 80% silver coins."
    >
      <div className="rounded-2xl bg-slate-900/70 border border-slate-800 p-6 space-y-5">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <label className="block space-y-1.5 text-xs">
            <span className="text-slate-300 font-medium">Coinage preset</span>
            <select
              aria-label="Coinage preset"
              value={preset}
              onChange={(e) => setPreset(e.target.value)}
              className="w-full rounded-xl bg-slate-950 border border-slate-700 px-3 py-2.5 text-sm text-slate-100"
            >
              {JUNK_PRESETS.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>
          <label className="block space-y-1.5 text-xs">
            <span className="text-slate-300 font-medium">Face value ($ USD / CAD)</span>
            <input
              aria-label="Face value"
              type="number"
              min="0.05"
              step="0.25"
              value={face}
              onChange={(e) => setFace(e.target.value)}
              className="w-full rounded-xl bg-slate-950 border border-slate-700 px-3 py-2.5 text-sm text-slate-100"
            />
          </label>
        </div>

        {error && (
          <div className="rounded-xl bg-rose-500/10 border border-rose-500/30 px-4 py-3 text-xs text-rose-300">
            {error}
          </div>
        )}

        {result && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2">
            <div className="rounded-xl bg-slate-950 border border-slate-800 p-4">
              <div className="text-xs text-slate-400 flex items-center gap-1.5">
                <Coins className="h-3.5 w-3.5 text-amber-400" /> Fine Silver Content
              </div>
              <div className="text-2xl font-bold text-slate-50 mt-1" data-testid="junk-fine-oz">
                {result.fine_oz} ozt
              </div>
            </div>
            <div className="rounded-xl bg-slate-950 border border-slate-800 p-4">
              <div className="text-xs text-slate-400">Silver Spot Quote</div>
              <div className="text-2xl font-bold text-slate-50 mt-1">
                {result.silver_spot_usd ? `$${Number(result.silver_spot_usd).toFixed(2)}/oz` : "Unavailable"}
              </div>
            </div>
            <div className="rounded-xl bg-slate-950 border border-amber-500/30 p-4">
              <div className="text-xs text-amber-300">Estimated Melt Value</div>
              <div className="text-2xl font-bold text-amber-300 mt-1" data-testid="junk-melt-value">
                {result.melt_value_usd ? `$${result.melt_value_usd}` : "Quote unavailable"}
              </div>
            </div>
          </div>
        )}
        {loading && <p className="text-xs text-slate-400">Calculating…</p>}
      </div>
    </PublicToolsShell>
  );
}

export function GsrToolPage() {
  const { data, loading } = usePublicSpots();
  const gold = data?.spots?.GOLD ? Number(data.spots.GOLD) : NaN;
  const silver = data?.spots?.SILVER ? Number(data.spots.SILVER) : NaN;
  const hasRatio = Number.isFinite(gold) && Number.isFinite(silver) && gold > 0 && silver > 0;
  const ratio = hasRatio ? gold / silver : null;

  return (
    <PublicToolsShell
      active="gsr"
      title="Gold to Silver Ratio (GSR) Tracker"
      subtitle="Compare live gold and silver spot prices to see how many troy ounces of silver equal one troy ounce of gold. Estimate only."
    >
      <div className="rounded-2xl bg-slate-900/70 border border-slate-800 p-6 space-y-4">
        <div className="flex items-center gap-2 text-xs text-amber-300 font-medium">
          <Scale className="h-4 w-4" /> Live Spot Ratio Estimate
        </div>
        {loading ? (
          <p className="text-sm text-slate-400">Loading spot quotes…</p>
        ) : ratio !== null ? (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="rounded-xl bg-slate-950 border border-amber-500/30 p-5">
              <div className="text-xs text-amber-300">Gold / Silver Ratio</div>
              <div className="text-3xl font-bold text-amber-300 mt-1" data-testid="gsr-value">
                {ratio.toFixed(2)} : 1
              </div>
            </div>
            <div className="rounded-xl bg-slate-950 border border-slate-800 p-5">
              <div className="text-xs text-slate-400">Gold Spot (Au)</div>
              <div className="text-2xl font-bold text-slate-50 mt-1">${gold.toFixed(2)}</div>
            </div>
            <div className="rounded-xl bg-slate-950 border border-slate-800 p-5">
              <div className="text-xs text-slate-400">Silver Spot (Ag)</div>
              <div className="text-2xl font-bold text-slate-50 mt-1">${silver.toFixed(2)}</div>
            </div>
          </div>
        ) : (
          <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-5 text-sm text-amber-200">
            Quote unavailable — both live Gold and Silver spot quotes are required to compute the
            Gold / Silver ratio.
          </div>
        )}
      </div>
    </PublicToolsShell>
  );
}

export function NewsletterActionPage({ mode }: { mode: "confirm" | "unsubscribe" }) {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [status, setStatus] = useState<"loading" | "ok" | "error">("loading");
  const [message, setMessage] = useState("Processing your request…");

  useEffect(() => {
    if (!token) {
      setStatus("error");
      setMessage("Missing confirmation token.");
      return;
    }
    const endpoint =
      mode === "confirm"
        ? `/api/v1/public/newsletter/confirm?token=${encodeURIComponent(token)}`
        : `/api/v1/public/newsletter/unsubscribe?token=${encodeURIComponent(token)}`;
    fetch(endpoint, { headers: { Accept: "application/json" } })
      .then(async (res) => {
        const body = await res.json().catch(() => ({}));
        if (!res.ok) {
          setStatus("error");
          setMessage(body.detail || "This link is invalid or has expired.");
          return;
        }
        setStatus("ok");
        setMessage(
          body.detail ||
            (mode === "confirm"
              ? "Your newsletter subscription is confirmed."
              : "You have been unsubscribed."),
        );
      })
      .catch(() => {
        setStatus("error");
        setMessage("Unable to complete request right now.");
      });
  }, [mode, token]);

  return (
    <PublicToolsShell
      active="newsletter"
      title={mode === "confirm" ? "Newsletter Confirmation" : "Unsubscribe from Updates"}
      subtitle="Manage your Stacker Stash product update subscription."
    >
      <div className="rounded-2xl bg-slate-900/70 border border-slate-800 p-6 flex items-start gap-3">
        {status === "ok" ? (
          <CheckCircle2 className="h-5 w-5 text-emerald-400 shrink-0 mt-0.5" />
        ) : (
          <AlertTriangle className="h-5 w-5 text-amber-400 shrink-0 mt-0.5" />
        )}
        <div className="space-y-2">
          <p className="text-sm text-slate-100">{message}</p>
          <Link to="/" className="inline-block text-xs font-semibold text-amber-400 hover:text-amber-300">
            Return to Stacker Stash →
          </Link>
        </div>
      </div>
    </PublicToolsShell>
  );
}
