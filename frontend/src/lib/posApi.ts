import { apiFetch, apiFetchBlob, encodePathSegment } from "./api";
import type { LabelSize } from "./posLabels";
import type { StateTaxRule, TaxClass } from "./posTax";

export interface PosSettings {
  cost_cipher: string;
  default_state_code: string;
  local_tax_rate: string;
  card_surcharge_pct: string;
  receipt_footer: string;
  shop_name: string;
  tax_rule_overrides: Record<string, Record<string, unknown>>;
}

export interface PosCatalogItem {
  id: string;
  sku: string;
  title: string;
  category: string;
  metal_type: string;
  tax_class: TaxClass;
  grading_service: string;
  grade: string;
  cert_number: string;
  serial_number: string;
  quantity: number;
  status: string;
  ownership_type: string;
  price: string;
  hold_until: string | null;
  /** Cost encoded with the vault's cipher (never plaintext). */
  cost_code?: string;
}

export interface PosStaff {
  id: string;
  display_name: string;
  role: "STAFF" | "MANAGER" | string;
  is_active: boolean;
}

export interface VerifyPinResult {
  staff_id: string;
  display_name: string;
  role: string;
  staff_token: string;
}

export type TenderMethod = "CASH" | "CARD" | "CHECK" | "ZELLE" | "WIRE";
export const TENDER_METHODS: TenderMethod[] = ["CASH", "CARD", "CHECK", "ZELLE", "WIRE"];

export interface PosTender {
  method: TenderMethod;
  amount: string;
  reference?: string;
}

export interface PosSyncLine {
  item_id?: string | null;
  sku?: string;
  description: string;
  quantity: number;
  unit_price: string;
  list_price: string;
  tax_class: TaxClass;
}

export interface PosSyncTransaction {
  client_tx_id: string;
  staff_token?: string;
  customer_id?: string | null;
  state_code: string;
  lines: PosSyncLine[];
  tenders: PosTender[];
  trade_in_credit: string;
  tax_amount: string;
  surcharge_amount: string;
  total: string;
  resale_exempt?: boolean;
  offline: boolean;
  occurred_at: string;
}

export type SyncStatus = "CREATED" | "DUPLICATE" | "CONFLICT" | "HELD" | "REJECTED";

export interface SyncResult {
  client_tx_id: string;
  status: SyncStatus;
  transaction_id: string | null;
  transaction_status: string;
  flags: string[];
  conflicts: Array<{ item_id: string | null; code: string }>;
  detail: string;
  hold_until?: string;
}

export interface PosTransactionRow {
  id: string;
  client_tx_id: string;
  status: string;
  staff_name: string;
  state_code: string;
  subtotal: string;
  tax_amount: string;
  surcharge_amount: string;
  trade_in_credit: string;
  total: string;
  flags: string[];
  offline: boolean;
  synced_at: string;
  lines: Array<{ description: string; quantity: number; line_total: string; conflict: string }>;
}

export interface SpreadRule {
  label: string;
  metal: string;
  display: "USD" | "X_FACE";
  ozt_per_unit: string;
  buy_pct: string;
  sell_pct: string;
  buy_premium: string;
  sell_premium: string;
}

export interface TvBoard {
  id: string;
  public_token: string;
  title: string;
  theme: "dark" | "light";
  spread_rules: SpreadRule[];
  public_path: string;
}

export interface TvBoardFeed {
  title: string;
  theme: "dark" | "light";
  spot: Record<string, string>;
  gsr: string | null;
  tiles: Array<{ label: string; metal: string; display: "USD" | "X_FACE"; buy: string; sell: string }>;
  updated_at: string | null;
}

export interface AuditRow {
  id: string;
  staff_id: string | null;
  staff_name: string;
  action: string;
  target_id: string;
  diff_json: Record<string, unknown>;
  created_at: string;
}

const body = (value: unknown) => JSON.stringify(value);
const staffHeader = (token?: string | null): HeadersInit | undefined =>
  token ? { "X-Staff-Token": token } : undefined;

/** Dealer Pro POS endpoints (`/api/v1/pos/*`). */
export const posApi = {
  getSettings: () => apiFetch<PosSettings>("/pos/settings/"),
  updateSettings: (payload: Partial<PosSettings>) =>
    apiFetch<PosSettings>("/pos/settings/", { method: "PUT", body: body(payload) }),
  listTaxRules: () => apiFetch<StateTaxRule[]>("/pos/tax-rules/"),
  catalog: () => apiFetch<PosCatalogItem[]>("/pos/catalog/"),
  lookup: (code: string) =>
    apiFetch<PosCatalogItem[]>(`/pos/items/lookup/?code=${encodeURIComponent(code)}`),

  renderLabels: (payload: {
    items: Array<{ item_id: string; asking_price?: string; copies?: number }>;
    size: LabelSize;
    format: "ZPL" | "PDF";
    include_cost?: boolean;
  }) => apiFetchBlob("/pos/labels/render/", { method: "POST", body: body(payload) }),

  listStaff: () => apiFetch<PosStaff[]>("/pos/staff/"),
  createStaff: (payload: { display_name: string; pin: string; role: string }) =>
    apiFetch<PosStaff>("/pos/staff/", { method: "POST", body: body(payload) }),
  updateStaff: (
    id: string,
    payload: { display_name?: string; pin?: string; role?: string; is_active?: boolean }
  ) => apiFetch<PosStaff>(`/pos/staff/${encodePathSegment(id)}/`, { method: "PATCH", body: body(payload) }),
  verifyPin: (payload: { pin: string; staff_id?: string }) =>
    apiFetch<VerifyPinResult>("/pos/staff/verify-pin/", { method: "POST", body: body(payload) }),
  appendAudit: (
    payload: { action: string; target_id?: string; before?: unknown; after?: unknown },
    staffToken: string
  ) =>
    apiFetch<AuditRow>("/pos/audit/", {
      method: "POST",
      body: body(payload),
      headers: staffHeader(staffToken),
    }),
  listAudit: () => apiFetch<AuditRow[]>("/pos/audit/"),

  syncTransactions: (transactions: PosSyncTransaction[], overrideReason?: string) =>
    apiFetch<{ results: SyncResult[] }>("/pos/transactions/sync/", {
      method: "POST",
      body: body({ transactions, override_reason: overrideReason }),
    }),
  listTransactions: (status?: string) =>
    apiFetch<PosTransactionRow[]>(`/pos/transactions/${status ? `?status=${encodeURIComponent(status)}` : ""}`),
  resolveTransaction: (id: string, note: string, staffToken?: string | null) =>
    apiFetch<PosTransactionRow>(`/pos/transactions/${encodePathSegment(id)}/resolve/`, {
      method: "POST",
      body: body({ note }),
      headers: staffHeader(staffToken),
    }),
  receiptPdf: (id: string) => apiFetchBlob(`/pos/transactions/${encodePathSegment(id)}/receipt/`),

  listBoards: () => apiFetch<TvBoard[]>("/pos/tv-boards/"),
  createBoard: (payload: { title?: string; theme?: string; spread_rules?: SpreadRule[] }) =>
    apiFetch<TvBoard>("/pos/tv-boards/", { method: "POST", body: body(payload) }),
  updateBoard: (id: string, payload: { title?: string; theme?: string; spread_rules?: SpreadRule[] }) =>
    apiFetch<TvBoard>(`/pos/tv-boards/${encodePathSegment(id)}/`, { method: "PATCH", body: body(payload) }),
  rotateBoardToken: (id: string) =>
    apiFetch<TvBoard>(`/pos/tv-boards/${encodePathSegment(id)}/rotate-token/`, { method: "POST" }),
  deleteBoard: (id: string) =>
    apiFetch<void>(`/pos/tv-boards/${encodePathSegment(id)}/`, { method: "DELETE" }),
  /** Public, unauthenticated feed used by `/tv-board`. */
  publicBoard: (token: string) =>
    apiFetch<TvBoardFeed>(`/pos/tv-board/${encodePathSegment(token)}/`, { auth: false, workspace: false }),
};
