import { apiFetch, encodePathSegment } from "./api";

export type SyndicationChannelCode =
  | "WHATNOT_CSV"
  | "EBAY_CSV"
  | "HIBID_ZIP"
  | "REDDIT_PMSFORSALE"
  | "EBAY_API"
  | "SHOPIFY";

export interface SyndicationChannel {
  code: SyndicationChannelCode | string;
  label: string;
  kind: "FILE" | "API" | string;
  min_tier: string;
  required_plan: string;
  accessible: boolean;
  fee_pct: string;
  fee_fixed: string;
  fee_note: string;
  connected: boolean | null;
  needs_reauth: boolean;
}

export interface ChannelsCatalog {
  channels: SyndicationChannel[];
  shipping_presets: Record<string, string>;
  payment_presets: Record<string, string>;
  default_shipping_preset: string;
  default_payment_presets: string[];
}

export interface PreviewLine {
  item_id: string;
  title: string;
  quantity: number;
  unit_price: string;
  gross: string;
  fee: string;
  net_proceeds: string;
  cost_basis: string | null;
  net_profit: string | null;
}

export interface PreviewTotals {
  gross: string;
  fee: string;
  net_proceeds: string;
  net_profit: string | null;
}

export interface PreviewResult {
  channel: string;
  fee_pct: string;
  fee_fixed: string;
  fee_note: string;
  items: PreviewLine[];
  totals: PreviewTotals;
}

export interface ExportJob {
  id: string;
  channel: string;
  status: string;
  row_count: number;
  artifact_url: string;
  proof_image_url: string;
  result: Record<string, unknown>;
  error: string;
  created_at: string;
}

export interface SyncResult {
  item_id: string;
  status: string;
  error: string;
  external_id: string;
  message: string;
  price: string | null;
}

export interface SyncJob {
  job_id: string;
  status: string;
  results: SyncResult[];
}

export interface ChannelConnection {
  id: string;
  channel: string;
  shop_domain: string;
  status: string;
  config: Record<string, string>;
  last_error: string;
  access_expires_at: string | null;
  created_at: string;
}

function downloadFromUrl(url: string, filename: string) {
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

export function saveTextFile(text: string, filename: string, mime = "text/plain;charset=utf-8") {
  const blob = new Blob([text], { type: mime });
  const url = URL.createObjectURL(blob);
  downloadFromUrl(url, filename);
  URL.revokeObjectURL(url);
}

export function triggerArtifactDownload(url: string, filename: string) {
  if (!url) return;
  downloadFromUrl(url, filename);
}

export const syndicationApi = {
  listChannels: () => apiFetch<ChannelsCatalog>("/syndication/channels"),

  preview: (body: {
    channel: string;
    item_ids: string[];
    price_overrides?: Record<string, string>;
    fee_pct_override?: string | null;
  }) =>
    apiFetch<PreviewResult>("/syndication/preview", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  export: (body: {
    channel: string;
    item_ids: string[];
    options?: Record<string, unknown>;
    price_overrides?: Record<string, string>;
    hold_override_reason?: string | null;
  }) =>
    apiFetch<ExportJob>("/syndication/export", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  pmsforsale: (body: {
    item_ids: string[];
    username: string;
    shipping_preset?: string;
    payment_presets?: string[];
    notes?: string;
    price_overrides?: Record<string, string>;
    proof_photo_id?: string | null;
    include_proof?: boolean;
    hold_override_reason?: string | null;
  }) =>
    apiFetch<ExportJob>("/syndication/pmsforsale", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  sync: (body: {
    channel: string;
    item_ids: string[];
    pricing_mode?: string;
    premium_amount?: string;
    min_price_delta_pct?: string;
    publish?: boolean;
    connection_id?: string | null;
    price_overrides?: Record<string, string>;
    hold_override_reason?: string | null;
  }) =>
    apiFetch<SyncJob>("/syndication/sync", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  listConnections: () => apiFetch<ChannelConnection[]>("/syndication/connections"),

  startOAuth: (channel: "EBAY" | "SHOPIFY", shop_domain = "") =>
    apiFetch<{ authorize_url: string | null; state: string | null; connection: ChannelConnection | null }>(
      `/syndication/connections/${encodePathSegment(channel)}/oauth`,
      { method: "POST", body: JSON.stringify({ shop_domain }) }
    ),
};
