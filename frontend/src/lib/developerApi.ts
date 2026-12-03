import { apiFetch, encodePathSegment } from "./api";

export interface DevApiKey {
  id: string;
  name: string;
  key_prefix: string;
  scopes: string[];
  rate_limit_rpm: number;
  last_used_at: string | null;
  revoked_at: string | null;
  created_at: string;
  secret?: string;
}

export interface DevWebhook {
  id: string;
  url: string;
  events: string[];
  is_active: boolean;
  created_at: string;
  secret?: string;
}

export interface DevDelivery {
  id: string;
  endpoint_id: string;
  event: string;
  delivery_id: string;
  status: string;
  status_code: number | null;
  attempt_count: number;
  next_retry_at: string | null;
  last_error: string;
  created_at: string;
}

export interface AccountingConn {
  id: string;
  provider: string;
  status: string;
  realm_id: string;
  account_mapping: Record<string, string>;
  last_synced_at: string | null;
  last_error: string;
}

export interface CdnCred {
  id: string;
  has_credentials: boolean;
  last_sync_at: string | null;
  last_error: string;
}

export const WEBHOOK_EVENT_OPTIONS = [
  "item.created",
  "item.updated",
  "item.sold",
  "appraisal.completed",
  "spot.alert",
] as const;

export const developerApi = {
  listKeys: () => apiFetch<DevApiKey[]>("/developer/api-keys"),
  createKey: (body: { name: string; scopes: string[]; rate_limit_rpm?: number }) =>
    apiFetch<DevApiKey>("/developer/api-keys", { method: "POST", body: JSON.stringify(body) }),
  revokeKey: (id: string) =>
    apiFetch<void>(`/developer/api-keys/${encodePathSegment(id)}`, { method: "DELETE" }),

  listWebhooks: () => apiFetch<DevWebhook[]>("/developer/webhooks"),
  createWebhook: (body: { url: string; events: string[]; is_active?: boolean }) =>
    apiFetch<DevWebhook>("/developer/webhooks", { method: "POST", body: JSON.stringify(body) }),
  deleteWebhook: (id: string) =>
    apiFetch<void>(`/developer/webhooks/${encodePathSegment(id)}`, { method: "DELETE" }),
  listDeliveries: (id: string) =>
    apiFetch<DevDelivery[]>(`/developer/webhooks/${encodePathSegment(id)}/deliveries`),

  listAccounting: () => apiFetch<AccountingConn[]>("/integrations/accounting"),
  connectAccounting: (body: {
    provider: string;
    access_token: string;
    refresh_token?: string;
    realm_id?: string;
    account_mapping?: Record<string, string>;
  }) =>
    apiFetch<AccountingConn>("/integrations/accounting/connect", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  syncAccounting: (id: string, sales: Array<Record<string, string>>) =>
    apiFetch<{ id: string; status: string; entries_synced: number }>(
      `/integrations/accounting/${encodePathSegment(id)}/sync`,
      { method: "POST", body: JSON.stringify({ sales }) }
    ),

  getCdn: () => apiFetch<CdnCred | null>("/integrations/cdn-exchange"),
  upsertCdn: (body: { api_key?: string; username?: string; password?: string }) =>
    apiFetch<CdnCred>("/integrations/cdn-exchange", { method: "POST", body: JSON.stringify(body) }),
  syncCdn: (quotes?: Array<Record<string, string>>) =>
    apiFetch<Record<string, unknown>>("/integrations/cdn-exchange/sync", {
      method: "POST",
      body: JSON.stringify({ quotes: quotes ?? null }),
    }),
};
