/**
 * Offline POS store (own IndexedDB database so vault-cache purges on workspace switch / logout can never
 * drop an unsynced sale) plus the idempotent queue sync. All reads are served from an in-memory mirror
 * that is hydrated once from IndexedDB; every write is write-through and best-effort durable.
 */
import { ApiError } from "./api";
import { posApi, type PosCatalogItem, type PosSettings, type PosStaff, type PosSyncTransaction, type SyncResult } from "./posApi";
import type { StateTaxRule } from "./posTax";

const DB_NAME = "stackerstash-pos";
const STORE = "kv";
const MAX_SYNCED_KEPT = 25;

export type QueuedStatus = "PENDING" | "SYNCED" | "CONFLICT" | "HELD" | "REJECTED";

export interface ReceiptSnapshot {
  shopName: string;
  footer: string;
  stateCode: string;
  staffName: string;
  lines: Array<{ description: string; quantity: number; lineTotal: string }>;
  subtotal: string;
  tradeIn: string;
  tax: string;
  surcharge: string;
  total: string;
  tenders: Array<{ method: string; amount: string }>;
  createdAt: string;
}

export interface QueuedSale {
  id: string; // == client_tx_id
  workspaceId: string;
  status: QueuedStatus;
  payload: PosSyncTransaction;
  receipt: ReceiptSnapshot;
  createdAt: string;
  serverTransactionId?: string | null;
  flags?: string[];
  detail?: string;
}

export interface PosConfigCache {
  settings: PosSettings;
  rules: StateTaxRule[];
  staff: PosStaff[];
  cachedAt: string;
}

export interface StaffSession {
  staffId: string;
  displayName: string;
  role: string;
  token: string;
  signedInAt: string;
}

interface Row {
  key: string;
  value: unknown;
}

const mem = new Map<string, unknown>();
let dbPromise: Promise<IDBDatabase | null> | null = null;
let hydrated: Promise<void> | null = null;

function openDb(): Promise<IDBDatabase | null> {
  if (typeof indexedDB === "undefined") return Promise.resolve(null);
  if (dbPromise) return dbPromise;
  dbPromise = new Promise((resolve) => {
    try {
      const req = indexedDB.open(DB_NAME, 1);
      req.onupgradeneeded = () => {
        if (!req.result.objectStoreNames.contains(STORE)) {
          req.result.createObjectStore(STORE, { keyPath: "key" });
        }
      };
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => resolve(null);
    } catch {
      resolve(null);
    }
  });
  return dbPromise;
}

function hydrate(): Promise<void> {
  if (hydrated) return hydrated;
  hydrated = openDb().then(
    (db) =>
      new Promise<void>((resolve) => {
        if (!db) return resolve();
        try {
          const req = db.transaction(STORE, "readonly").objectStore(STORE).getAll();
          req.onsuccess = () => {
            for (const row of (req.result ?? []) as Row[]) {
              if (!mem.has(row.key)) mem.set(row.key, row.value);
            }
            resolve();
          };
          req.onerror = () => resolve();
        } catch {
          resolve();
        }
      })
  );
  return hydrated;
}

async function put(key: string, value: unknown): Promise<void> {
  await hydrate();
  mem.set(key, value);
  const db = await openDb();
  if (!db) return;
  await new Promise<void>((resolve) => {
    try {
      const tx = db.transaction(STORE, "readwrite");
      tx.objectStore(STORE).put({ key, value } satisfies Row);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    } catch {
      resolve();
    }
  });
}

async function del(key: string): Promise<void> {
  await hydrate();
  mem.delete(key);
  const db = await openDb();
  if (!db) return;
  await new Promise<void>((resolve) => {
    try {
      const tx = db.transaction(STORE, "readwrite");
      tx.objectStore(STORE).delete(key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    } catch {
      resolve();
    }
  });
}

async function get<T>(key: string): Promise<T | null> {
  await hydrate();
  return (mem.get(key) as T | undefined) ?? null;
}

const queueKey = (ws: string, id: string) => `queue:${ws}:${id}`;
const queuePrefix = (ws: string) => `queue:${ws}:`;

export async function enqueueSale(sale: QueuedSale): Promise<void> {
  await put(queueKey(sale.workspaceId, sale.id), sale);
}

export async function listQueuedSales(workspaceId: string): Promise<QueuedSale[]> {
  await hydrate();
  const prefix = queuePrefix(workspaceId);
  return Array.from(mem.entries())
    .filter(([k]) => k.startsWith(prefix))
    .map(([, v]) => v as QueuedSale)
    .sort((a, b) => a.createdAt.localeCompare(b.createdAt));
}

export async function updateQueuedSale(
  workspaceId: string,
  id: string,
  patch: Partial<Omit<QueuedSale, "id" | "workspaceId">>
): Promise<void> {
  const current = await get<QueuedSale>(queueKey(workspaceId, id));
  if (current) await put(queueKey(workspaceId, id), { ...current, ...patch });
}

export async function removeQueuedSale(workspaceId: string, id: string): Promise<void> {
  await del(queueKey(workspaceId, id));
}

export async function pendingSaleCount(workspaceId: string): Promise<number> {
  return (await listQueuedSales(workspaceId)).filter((s) => s.status === "PENDING" || s.status === "HELD").length;
}

// ---- Cached catalog / config / staff session -------------------------------------------------

export interface CatalogCache {
  items: PosCatalogItem[];
  cachedAt: string;
}

export async function cachePosCatalog(workspaceId: string, items: PosCatalogItem[]): Promise<void> {
  await put(`catalog:${workspaceId}`, { items, cachedAt: new Date().toISOString() } satisfies CatalogCache);
}

export async function loadPosCatalog(workspaceId: string): Promise<CatalogCache | null> {
  return get<CatalogCache>(`catalog:${workspaceId}`);
}

/** Locally mark sold lines (qty decrement / `SOLD`) so an offline device cannot sell the same slab twice. */
export async function markCachedItemsSold(
  workspaceId: string,
  sold: Array<{ item_id: string; quantity: number }>
): Promise<void> {
  const cache = await loadPosCatalog(workspaceId);
  if (!cache) return;
  const qty = new Map(sold.map((s) => [s.item_id, s.quantity]));
  const items = cache.items
    .map((it) => {
      const q = qty.get(it.id);
      if (!q) return it;
      const left = Math.max(0, it.quantity - q);
      return { ...it, quantity: left, status: left === 0 ? "SOLD" : it.status };
    })
    .filter((it) => it.status !== "SOLD");
  await put(`catalog:${workspaceId}`, { ...cache, items });
}

export async function cachePosConfig(workspaceId: string, cfg: Omit<PosConfigCache, "cachedAt">): Promise<void> {
  await put(`config:${workspaceId}`, { ...cfg, cachedAt: new Date().toISOString() } satisfies PosConfigCache);
}

export async function loadPosConfig(workspaceId: string): Promise<PosConfigCache | null> {
  return get<PosConfigCache>(`config:${workspaceId}`);
}

export async function saveStaffSession(workspaceId: string, session: Omit<StaffSession, "signedInAt">): Promise<void> {
  await put(`staff:${workspaceId}`, { ...session, signedInAt: new Date().toISOString() } satisfies StaffSession);
}

export async function loadStaffSession(workspaceId: string): Promise<StaffSession | null> {
  return get<StaffSession>(`staff:${workspaceId}`);
}

export async function clearStaffSession(workspaceId: string): Promise<void> {
  await del(`staff:${workspaceId}`);
}

/** Test hook: forget the in-memory mirror and the database handle. */
export function resetPosOfflineForTests(): void {
  mem.clear();
  dbPromise = null;
  hydrated = null;
}

// ---- Idempotent queue sync ---------------------------------------------------------------------

export interface SyncSummary {
  attempted: number;
  synced: number;
  conflicts: number;
  held: number;
  rejected: number;
  /** True when the network was unreachable; queued sales are untouched. */
  offline: boolean;
  error?: string;
}

const STATUS_FOR: Record<string, QueuedStatus> = {
  CREATED: "SYNCED",
  DUPLICATE: "SYNCED",
  CONFLICT: "CONFLICT",
  HELD: "HELD",
  REJECTED: "REJECTED",
};

/**
 * Push every PENDING (and HELD, when an Owner override reason is given) sale. Safe to retry: the server
 * deduplicates on `client_tx_id`, so a lost response never double-sells.
 */
export async function syncQueuedSales(workspaceId: string, opts: { overrideReason?: string } = {}): Promise<SyncSummary> {
  const queued = (await listQueuedSales(workspaceId)).filter(
    (s) => s.status === "PENDING" || (s.status === "HELD" && Boolean(opts.overrideReason))
  );
  const summary: SyncSummary = { attempted: queued.length, synced: 0, conflicts: 0, held: 0, rejected: 0, offline: false };
  if (queued.length === 0) return summary;
  let results: SyncResult[];
  try {
    results = (await posApi.syncTransactions(queued.map((q) => q.payload), opts.overrideReason)).results;
  } catch (err) {
    if (err instanceof ApiError && err.status) {
      summary.error = err.message;
    } else {
      summary.offline = true;
    }
    return summary;
  }
  for (const res of results) {
    const entry = queued.find((q) => q.id === res.client_tx_id);
    if (!entry) continue;
    const status = STATUS_FOR[res.status] ?? "REJECTED";
    await updateQueuedSale(workspaceId, entry.id, {
      status,
      serverTransactionId: res.transaction_id,
      flags: res.flags,
      detail: res.detail,
    });
    if (status === "SYNCED") summary.synced += 1;
    else if (status === "CONFLICT") summary.conflicts += 1;
    else if (status === "HELD") summary.held += 1;
    else summary.rejected += 1;
  }
  await pruneSynced(workspaceId);
  return summary;
}

async function pruneSynced(workspaceId: string): Promise<void> {
  const synced = (await listQueuedSales(workspaceId)).filter((s) => s.status === "SYNCED");
  for (const old of synced.slice(0, Math.max(0, synced.length - MAX_SYNCED_KEPT))) {
    await removeQueuedSale(workspaceId, old.id);
  }
}
