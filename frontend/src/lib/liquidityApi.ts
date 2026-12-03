import { apiFetch, encodePathSegment } from "./api";

export interface DealOffer {
  id: string;
  dealer_name: string;
  canonical_sku: string;
  metal_type: string;
  fine_ozt: string;
  ask_price_cash: string;
  ask_price_card: string | null;
  spot_price: string;
  premium_per_ozt: string;
  premium_pct: string;
  in_stock: boolean;
  affiliate_url: string;
  fetched_at: string;
}

export interface VerifiedDealer {
  id: string;
  business_name: string;
  city: string;
  state: string;
  postal_code: string;
  specialties: string[];
  hours: string;
  buyback_spread_note: string;
  is_verified: boolean;
  accepts_quotes: boolean;
  distance_miles: number | null;
}

export interface QuoteRequest {
  id: string;
  quote_type: string;
  status: string;
  item_snapshot: Record<string, unknown>;
  created_at: string;
  expires_at: string | null;
  responses: Array<{
    id: string;
    partner_name: string;
    offered_amount: string;
    fee_terms: string;
    is_accepted: boolean;
  }>;
}

export const liquidityApi = {
  listSkus: () => apiFetch<Array<{ code: string; label: string }>>("/liquidity/skus"),
  listDeals: (sku?: string) => {
    const qs = sku ? `?sku=${encodeURIComponent(sku)}` : "";
    return apiFetch<DealOffer[]>(`/liquidity/deals${qs}`);
  },
  listDealers: (params: { state?: string; postal_code?: string; specialty?: string } = {}) => {
    const q = new URLSearchParams();
    if (params.state) q.set("state", params.state);
    if (params.postal_code) q.set("postal_code", params.postal_code);
    if (params.specialty) q.set("specialty", params.specialty);
    const qs = q.toString();
    return apiFetch<VerifiedDealer[]>(`/liquidity/dealers${qs ? `?${qs}` : ""}`);
  },
  createQuote: (item_id: string, quote_type = "BUYBACK") =>
    apiFetch<QuoteRequest>("/liquidity/quotes", {
      method: "POST",
      body: JSON.stringify({ item_id, quote_type }),
    }),
  listQuotes: () => apiFetch<QuoteRequest[]>("/liquidity/quotes"),
  acceptQuote: (requestId: string, responseId: string) =>
    apiFetch<QuoteRequest>(
      `/liquidity/quotes/${encodePathSegment(requestId)}/accept/${encodePathSegment(responseId)}`,
      { method: "POST" }
    ),
};
