import { useQuery } from "@tanstack/react-query";
import { BadgeCheck, ExternalLink, MapPin, TrendingDown } from "lucide-react";
import { useMemo, useState } from "react";
import { formatUsd } from "../lib/format";
import { liquidityApi, type DealOffer, type VerifiedDealer } from "../lib/liquidityApi";

function money(v: string | null | undefined): string {
  if (v == null || v === "") return "—";
  const n = Number(v);
  return Number.isFinite(n) ? formatUsd(n) : v;
}

export function DealFinderPage() {
  const [sku, setSku] = useState("ASE_1OZ");
  const [state, setState] = useState("");
  const [specialty, setSpecialty] = useState("Bullion");
  const [tab, setTab] = useState<"deals" | "dealers">("deals");

  const skusQuery = useQuery({ queryKey: ["liquidity-skus"], queryFn: liquidityApi.listSkus });
  const dealsQuery = useQuery({
    queryKey: ["liquidity-deals", sku],
    queryFn: () => liquidityApi.listDeals(sku),
    enabled: tab === "deals",
  });
  const dealersQuery = useQuery({
    queryKey: ["liquidity-dealers", state, specialty],
    queryFn: () => liquidityApi.listDealers({ state: state || undefined, specialty: specialty || undefined }),
    enabled: tab === "dealers",
  });

  const deals: DealOffer[] = dealsQuery.data ?? [];
  const dealers: VerifiedDealer[] = dealersQuery.data ?? [];
  const skuOptions = useMemo(() => skusQuery.data ?? [], [skusQuery.data]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100 flex items-center gap-2">
          <TrendingDown className="h-6 w-6 text-amber-400" /> Deal Finder
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          Live bullion premiums ranked lowest-first, plus verified LCS directory and liquidation quotes.
        </p>
      </div>

      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => setTab("deals")}
          className={`px-3 py-1.5 rounded-xl text-sm font-medium ${
            tab === "deals" ? "bg-amber-500 text-slate-950" : "bg-slate-800 text-slate-300"
          }`}
        >
          Best premiums
        </button>
        <button
          type="button"
          onClick={() => setTab("dealers")}
          className={`px-3 py-1.5 rounded-xl text-sm font-medium ${
            tab === "dealers" ? "bg-amber-500 text-slate-950" : "bg-slate-800 text-slate-300"
          }`}
        >
          Verified LCS
        </button>
      </div>

      {tab === "deals" && (
        <div className="space-y-4">
          <label className="block text-sm max-w-md">
            <span className="text-xs text-slate-400">Product</span>
            <select
              value={sku}
              onChange={(e) => setSku(e.target.value)}
              className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800"
            >
              {skuOptions.map((s) => (
                <option key={s.code} value={s.code}>
                  {s.label}
                </option>
              ))}
            </select>
          </label>
          <div className="space-y-2">
            {deals.map((d) => (
              <div
                key={d.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800 bg-slate-900/60 px-4 py-3"
              >
                <div>
                  <p className="text-slate-100 font-medium">{d.dealer_name}</p>
                  <p className="text-xs text-slate-400">
                    Cash {money(d.ask_price_cash)}
                    {d.ask_price_card ? ` · Card ${money(d.ask_price_card)}` : ""} · fetched{" "}
                    {new Date(d.fetched_at).toLocaleString()}
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-amber-300 font-semibold">
                    +{money(d.premium_per_ozt)}/ozt · {Number(d.premium_pct).toFixed(2)}%
                  </p>
                  {d.affiliate_url && (
                    <a
                      href={d.affiliate_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-xs text-slate-300 hover:text-amber-200"
                    >
                      Buy <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
              </div>
            ))}
            {!deals.length && !dealsQuery.isLoading && (
              <p className="text-sm text-slate-500">No fresh in-stock offers for this SKU (feeds older than 2h are hidden).</p>
            )}
          </div>
        </div>
      )}

      {tab === "dealers" && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-3">
            <input
              value={state}
              onChange={(e) => setState(e.target.value.toUpperCase())}
              placeholder="State (TX)"
              maxLength={2}
              className="w-24 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            />
            <input
              value={specialty}
              onChange={(e) => setSpecialty(e.target.value)}
              placeholder="Specialty"
              className="flex-1 min-w-[12rem] px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            />
          </div>
          <div className="space-y-2">
            {dealers.map((d) => (
              <div
                key={d.id}
                className="rounded-2xl border border-slate-800 bg-slate-900/60 px-4 py-3"
              >
                <div className="flex items-center gap-2">
                  <p className="text-slate-100 font-medium">{d.business_name}</p>
                  {d.is_verified && <BadgeCheck className="h-4 w-4 text-emerald-400" />}
                </div>
                <p className="text-xs text-slate-400 flex items-center gap-1 mt-1">
                  <MapPin className="h-3 w-3" />
                  {d.city}, {d.state} {d.postal_code}
                  {d.distance_miles != null ? ` · ${d.distance_miles} mi` : ""}
                </p>
                <p className="text-xs text-slate-500 mt-1">{(d.specialties || []).join(" · ")}</p>
                {d.buyback_spread_note && (
                  <p className="text-xs text-amber-200/80 mt-1">{d.buyback_spread_note}</p>
                )}
              </div>
            ))}
            {!dealers.length && !dealersQuery.isLoading && (
              <p className="text-sm text-slate-500">No verified dealers match these filters.</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
