import { Maximize2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { posApi, type TvBoardFeed } from "../lib/posApi";

const REFRESH_MS = 30_000;
const CACHE_PREFIX = "stackerstash-tv-board:";
const METAL_NAMES: Record<string, string> = {
  GOLD: "Gold",
  SILVER: "Silver",
  PLATINUM: "Platinum",
  PALLADIUM: "Palladium",
  COPPER: "Copper",
};

function usd(value: string): string {
  const n = Number(value);
  return Number.isFinite(n)
    ? n.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 2 })
    : "—";
}

function tilePrice(value: string, display: "USD" | "X_FACE"): string {
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  return display === "X_FACE" ? `${n.toFixed(2)}x` : usd(value);
}

function readCache(token: string): TvBoardFeed | null {
  try {
    const raw = localStorage.getItem(CACHE_PREFIX + token);
    return raw ? (JSON.parse(raw) as TvBoardFeed) : null;
  } catch {
    return null;
  }
}

/** Public, fullscreen customer-facing spot board. Needs only the unguessable board token (no login). */
export function TvBoardPage() {
  const { token: pathToken } = useParams();
  const [params] = useSearchParams();
  const token = pathToken || params.get("board_id") || "";
  const [feed, setFeed] = useState<TvBoardFeed | null>(() => (token ? readCache(token) : null));
  const [error, setError] = useState("");
  const [stale, setStale] = useState(false);

  const refresh = useCallback(async () => {
    if (!token) return;
    try {
      const next = await posApi.publicBoard(token);
      setFeed(next);
      setError("");
      setStale(false);
      try {
        localStorage.setItem(CACHE_PREFIX + token, JSON.stringify(next));
      } catch {
        // storage full or blocked: the live feed still works
      }
    } catch (err) {
      setStale(true);
      setError(err instanceof Error ? err.message : "Board unavailable.");
    }
  }, [token]);

  useEffect(() => {
    void refresh();
    const id = setInterval(() => void refresh(), REFRESH_MS);
    return () => clearInterval(id);
  }, [refresh]);

  if (!token) {
    return (
      <main className="min-h-dvh bg-black text-slate-200 flex items-center justify-center p-8 text-center">
        <p>Missing board link. Open the TV board URL from Point of Sale → Setup.</p>
      </main>
    );
  }
  if (!feed) {
    return (
      <main className="min-h-dvh bg-black text-slate-300 flex items-center justify-center p-8 text-center">
        <p role={error ? "alert" : "status"}>{error || "Loading spot prices..."}</p>
      </main>
    );
  }

  const light = feed.theme === "light";
  const shell = light ? "bg-white text-slate-900" : "bg-black text-white";
  const card = light ? "bg-slate-100 border-slate-300" : "bg-slate-900 border-slate-700";
  const muted = light ? "text-slate-600" : "text-slate-400";

  return (
    <main className={`min-h-dvh ${shell} p-6 sm:p-10 flex flex-col gap-8`} data-theme={feed.theme}>
      <header className="flex items-end justify-between gap-4">
        <h1 className="text-4xl sm:text-6xl font-black tracking-tight">{feed.title}</h1>
        <div className="flex items-center gap-4">
          {feed.gsr && (
            <div className="text-right">
              <div className={`text-sm uppercase tracking-widest ${muted}`}>Gold / Silver ratio</div>
              <div className="text-3xl sm:text-5xl font-bold text-amber-400">{feed.gsr}</div>
            </div>
          )}
          <button
            type="button"
            aria-label="Enter fullscreen"
            className={`p-2 rounded-lg opacity-40 hover:opacity-100 ${muted}`}
            onClick={() => void document.documentElement.requestFullscreen?.()}
          >
            <Maximize2 className="h-5 w-5" />
          </button>
        </div>
      </header>

      <section aria-label="Spot prices" className="grid gap-4 grid-cols-2 lg:grid-cols-5">
        {Object.entries(feed.spot).map(([metal, price]) => (
          <div key={metal} className={`rounded-2xl border p-5 ${card}`}>
            <div className={`text-sm uppercase tracking-widest ${muted}`}>{METAL_NAMES[metal] ?? metal}</div>
            <div className="text-3xl sm:text-5xl font-extrabold mt-2">{usd(price)}</div>
            <div className={`text-xs mt-1 ${muted}`}>per troy oz</div>
          </div>
        ))}
      </section>

      {feed.tiles.length > 0 && (
        <section aria-label="Buy and sell prices" className="grid gap-4 grid-cols-1 sm:grid-cols-2 lg:grid-cols-3">
          {feed.tiles.map((t) => (
            <div key={t.label} className={`rounded-2xl border p-5 ${card}`}>
              <div className="text-xl sm:text-2xl font-bold mb-3">{t.label}</div>
              <div className="flex justify-between gap-4">
                <div>
                  <div className={`text-xs uppercase tracking-widest ${muted}`}>We buy</div>
                  <div className="text-3xl sm:text-4xl font-extrabold text-emerald-400">{tilePrice(t.buy, t.display)}</div>
                </div>
                <div className="text-right">
                  <div className={`text-xs uppercase tracking-widest ${muted}`}>We sell</div>
                  <div className="text-3xl sm:text-4xl font-extrabold text-amber-400">{tilePrice(t.sell, t.display)}</div>
                </div>
              </div>
            </div>
          ))}
        </section>
      )}

      <footer className={`mt-auto text-xs ${muted}`}>
        {feed.updated_at ? `Spot updated ${new Date(feed.updated_at).toLocaleTimeString()}` : "Awaiting spot feed"}
        {stale && <span className="text-amber-400"> · connection lost, showing last known prices</span>}
        {" · Prices subject to change; for display only."}
      </footer>
    </main>
  );
}
