import { apiFetch, apiFetchBlob, encodePathSegment, type CollectionItem, type WantListMatch } from "./api";

export type BuyLineKind =
  | "SCRAP_GOLD"
  | "STERLING"
  | "JUNK_SILVER"
  | "BULLION"
  | "SLAB";

export interface BuyLineInput {
  kind: BuyLineKind;
  title?: string;
  quantity?: number;
  payout_pct?: string;
  karat?: number;
  weight_g?: string;
  silver_type?: string;
  face_value?: string;
  x_face?: string;
  metal_type?: string;
  fine_troy_oz?: string;
  weight_value?: string;
  weight_unit?: string;
  purity?: string;
  bid_value?: string;
  series?: string;
  year?: string;
  grade?: string;
  grading_service?: string;
  cert_number?: string;
}

export interface PricedLine {
  kind: string;
  description: string;
  quantity: number;
  base_value: string;
  payout_pct: string | null;
  payout: string;
  detail: Record<string, unknown>;
}

export interface BuyDeskCalculation {
  lines: PricedLine[];
  subtotal: string;
  trade_in_offset: string;
  total_payout: string;
  spot_prices: Record<string, string>;
}

export interface BuyTicket {
  id: string;
  customer_id: string | null;
  customer_name: string;
  subtotal: string;
  trade_in_offset: string;
  total_payout: string;
  payment_method: string;
  hold_days: number;
  hold_until: string | null;
  has_id_photo: boolean;
  has_signature: boolean;
  compliance_complete: boolean;
  created_at: string;
  lines: Array<{ id: string; item_id: string | null; kind: string; description: string; payout: string }>;
  want_list_matches: WantListMatch[];
}

export interface BuyTicketInput {
  lines: BuyLineInput[];
  customer_id?: string | null;
  customer?: { name: string; phone?: string; email?: string; customer_type?: string };
  trade_in_offset?: string;
  payment_method?: string;
  hold_days?: number | null;
  id_photo_data_url?: string;
  signature_data_url?: string;
  id_barcode_raw?: string;
  dl_number_last4?: string;
  notes?: string;
}

export interface DealerCustomer {
  id: string;
  name: string;
  phone: string;
  email: string;
  customer_type: string;
  dl_number_last4: string;
  has_id_photo: boolean;
  notes: string;
  exempt_alert: string | null;
  can_apply_exemption: boolean;
  certificate_count: number;
  created_at: string;
}

export interface Consignment {
  id: string;
  customer_id: string;
  customer_name: string;
  item_id: string | null;
  item_title: string;
  commission_pct: string | null;
  flat_fee: string | null;
  reserve_price: string | null;
  status: "ACTIVE" | "PENDING_SETTLEMENT" | "SETTLED" | "RETURNED" | string;
  sale_price: string | null;
  dealer_commission: string | null;
  net_due_consignor: string | null;
  created_at: string;
}

export interface MemoRecord {
  id: string;
  customer_id: string;
  customer_name: string;
  item_id: string | null;
  item_title: string;
  memo_price: string | null;
  due_date: string;
  sight_seen: boolean;
  status: "OUT" | "RETURNED" | "INVOICED" | string;
  is_overdue: boolean;
  days_overdue: number;
}

export interface DealerWant {
  id: string;
  customer_id: string;
  customer_name: string;
  criteria: Record<string, unknown>;
  max_price: string | null;
  is_active: boolean;
  notes: string;
  reserved_item_id: string | null;
  last_matched_at: string | null;
}

export interface DealerAlert {
  code: string;
  severity: string;
  message: string;
  ref_id: string;
  days: number;
}

export interface ResaleCertificate {
  id: string;
  customer_id: string;
  state_code: string;
  cert_number: string;
  expires_at: string | null;
  has_document: boolean;
  alert: string | null;
  created_at: string;
}

export interface CustomerHistoryRow {
  kind: string;
  id: string;
  label: string;
  amount: string | null;
  status: string;
  at: string;
}

export interface DealerCustomerDetail extends DealerCustomer {
  certificates: ResaleCertificate[];
  history: CustomerHistoryRow[];
  want_list_count: number;
}

export interface DealerSettings {
  payout_pcts: Record<string, string>;
  default_payout_pcts: Record<string, string>;
  default_hold_days: number;
  id_retention_days: number;
  line_kinds: string[];
}

function qs(params: Record<string, string | undefined>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v) sp.set(k, v);
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

const post = <T>(path: string, body?: unknown) =>
  apiFetch<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

/** Dealer Pro endpoints (`/api/v1/dealer/*`). Seller ID photos are never exposed via this client. */
export const dealerApi = {
  getSettings: () => apiFetch<DealerSettings>("/dealer/settings"),
  updateSettings: (payload: {
    payout_pcts?: Record<string, string>;
    default_hold_days?: number;
    id_retention_days?: number;
  }) => apiFetch<DealerSettings>("/dealer/settings", { method: "PUT", body: JSON.stringify(payload) }),
  calculate: (payload: { lines: BuyLineInput[]; trade_in_offset?: string }) =>
    post<BuyDeskCalculation>("/dealer/buy-desk/calculate", payload),
  listBuyTickets: () => apiFetch<BuyTicket[]>("/dealer/buy-tickets"),
  createBuyTicket: (payload: BuyTicketInput) => post<BuyTicket>("/dealer/buy-tickets", payload),
  parseBarcode: (barcode_raw: string) =>
    post<Record<string, string>>("/dealer/buy-tickets/parse-barcode", { barcode_raw }),
  releaseHold: (itemId: string, reason: string) =>
    post<{ item_id: string; hold_until: null }>(
      `/dealer/items/${encodePathSegment(itemId)}/release-hold`,
      { reason },
    ),

  listConsignments: (status?: string) =>
    apiFetch<Consignment[]>(`/dealer/consignments${qs({ status })}`),
  createConsignment: (payload: {
    customer_id: string;
    item_id: string;
    commission_pct?: string;
    flat_fee?: string;
    reserve_price?: string;
    notes?: string;
  }) => post<Consignment>("/dealer/consignments", payload),
  sellConsignment: (id: string, payload: { sale_price: string; hold_override_reason?: string }) =>
    post<Consignment>(`/dealer/consignments/${encodePathSegment(id)}/sell`, payload),
  returnConsignment: (id: string) =>
    post<Consignment>(`/dealer/consignments/${encodePathSegment(id)}/return`),
  settleConsignments: (payload: { consignment_ids: string[]; payment_method?: string; reference?: string }) =>
    post<Consignment[]>("/dealer/consignments/settle", payload),
  consignorStatement: (params: { customer_id: string; format: "csv" | "pdf"; include_settled?: string }) =>
    apiFetchBlob(`/dealer/consignments/statement${qs(params)}`),

  listMemos: (overdue?: boolean) =>
    apiFetch<MemoRecord[]>(`/dealer/memos${qs({ overdue: overdue ? "true" : undefined })}`),
  createMemo: (payload: { customer_id: string; item_id: string; due_date: string; memo_price?: string }) =>
    post<MemoRecord>("/dealer/memos", payload),
  markMemoSightSeen: (id: string) => post<MemoRecord>(`/dealer/memos/${encodePathSegment(id)}/sight-seen`),
  returnMemo: (id: string) => post<MemoRecord>(`/dealer/memos/${encodePathSegment(id)}/return`),
  invoiceMemo: (id: string, payload: { sold_price: string; hold_override_reason?: string }) =>
    post<MemoRecord>(`/dealer/memos/${encodePathSegment(id)}/invoice`, payload),

  listCustomers: (q?: string) => apiFetch<DealerCustomer[]>(`/dealer/customers${qs({ q })}`),
  getCustomer: (id: string) =>
    apiFetch<DealerCustomerDetail>(`/dealer/customers/${encodePathSegment(id)}`),
  createCustomer: (payload: {
    name: string;
    phone?: string;
    email?: string;
    customer_type?: string;
    notes?: string;
  }) => post<DealerCustomer>("/dealer/customers", payload),
  updateCustomer: (
    id: string,
    payload: { name?: string; phone?: string; email?: string; customer_type?: string; notes?: string },
  ) =>
    apiFetch<DealerCustomer>(`/dealer/customers/${encodePathSegment(id)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteCustomer: (id: string) =>
    apiFetch<void>(`/dealer/customers/${encodePathSegment(id)}`, { method: "DELETE" }),
  createCertificate: (
    customerId: string,
    payload: { state_code: string; cert_number: string; expires_at?: string | null },
  ) =>
    post<ResaleCertificate>(
      `/dealer/customers/${encodePathSegment(customerId)}/certificates`,
      payload,
    ),
  deleteCertificate: (certId: string) =>
    apiFetch<void>(`/dealer/certificates/${encodePathSegment(certId)}`, { method: "DELETE" }),

  listWantLists: () => apiFetch<DealerWant[]>("/dealer/want-lists"),
  createWantList: (payload: {
    customer_id: string;
    criteria: Record<string, unknown>;
    max_price?: string;
    notes?: string;
  }) => post<DealerWant>("/dealer/want-lists", payload),
  updateWantList: (
    id: string,
    payload: { is_active?: boolean; max_price?: string | null; notes?: string },
  ) =>
    apiFetch<DealerWant>(`/dealer/want-lists/${encodePathSegment(id)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteWantList: (id: string) =>
    apiFetch<void>(`/dealer/want-lists/${encodePathSegment(id)}`, { method: "DELETE" }),
  reserveWantList: (wantId: string, itemId: string) =>
    post<DealerWant>(`/dealer/want-lists/${encodePathSegment(wantId)}/reserve`, { item_id: itemId }),
  scanWantListMatches: () => apiFetch<WantListMatch[]>("/dealer/want-lists/matches"),

  listAlerts: () => apiFetch<DealerAlert[]>("/dealer/alerts"),
};

interface ToastLike {
  info: (message: string) => void;
}

/** One toast per want-list hit, e.g. when a scanned/bought item matches a customer's want list. */
export function notifyWantListMatches(toast: ToastLike, matches: WantListMatch[] | undefined | null): number {
  const rows = matches ?? [];
  for (const m of rows) {
    const budget = m.max_price ? (m.within_budget ? ` (within their $${m.max_price} budget)` : ` (over their $${m.max_price} budget)`) : "";
    toast.info(`Want-list match: "${m.item_title}" fits ${m.customer_name}${budget}.`);
  }
  return rows.length;
}

export function isOwnedInventory(item: CollectionItem): boolean {
  return (item.ownership_type ?? "OWNED") === "OWNED" && item.status !== "SOLD";
}

export function formatMoney(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  return n.toLocaleString(undefined, { style: "currency", currency: "USD" });
}

export function saveBlob(filename: string, blob: Blob): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
