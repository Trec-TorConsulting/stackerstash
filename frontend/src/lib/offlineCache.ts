import { getActiveWorkspaceId, type CollectionItem, type ValuationHistoryEntry } from "./api";

export interface CachedItemSnapshot {
  item: CollectionItem;
  valuations: ValuationHistoryEntry[];
  cachedAt: string;
}

const DB_NAME = "stackerstash-offline";
const DB_VERSION = 2;
const STORE_NAME = "item-snapshots";
const SCAN_DRAFTS_STORE = "scan-drafts";
const SCAN_OUTBOX_STORE = "scan-outbox";
const CACHE_TTL_MS = 7 * 24 * 60 * 60 * 1000;
const MAX_CACHE_ENTRIES = 500;
const memoryFallback = new Map<string, CachedItemSnapshot>();
const memoryDrafts = new Map<string, ScanDraftSnapshot>();
const memoryOutbox = new Map<string, ScanOutboxEntry>();
let activeOfflineUserId: string | null = null;
let dbPromise: Promise<IDBDatabase | null> | null = null;

export function setActiveOfflineUserId(userId: string | null): void {
  activeOfflineUserId = userId;
}

export interface ScanDraftSnapshot {
  workspaceId: string;
  updatedAt: string;
  form: Record<string, unknown>;
  barcodeHint?: string;
}

export interface ScanOutboxEntry {
  id: string;
  workspaceId: string;
  idempotencyKey: string;
  createdItemId?: string | null;
  payload: Record<string, unknown>;
  createdAt: string;
}

function buildCacheKey(itemId: string, workspaceId?: string | null, userId?: string | null): string {
  const effectiveUser = userId ?? activeOfflineUserId ?? "anon";
  return `${effectiveUser}:${workspaceId || getActiveWorkspaceId() || "default"}:${itemId}`;
}

function openDb(): Promise<IDBDatabase | null> {
  if (typeof indexedDB === "undefined") {
    return Promise.resolve(null);
  }
  if (dbPromise) return dbPromise;
  dbPromise = new Promise((resolve) => {
    try {
      const req = indexedDB.open(DB_NAME, DB_VERSION);
      req.onupgradeneeded = () => {
        const db = req.result;
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME);
        }
        if (!db.objectStoreNames.contains(SCAN_DRAFTS_STORE)) {
          db.createObjectStore(SCAN_DRAFTS_STORE);
        }
        if (!db.objectStoreNames.contains(SCAN_OUTBOX_STORE)) {
          db.createObjectStore(SCAN_OUTBOX_STORE);
        }
      };
      req.onsuccess = () => {
        const db = req.result;
        db.onversionchange = () => {
          db.close();
          dbPromise = null;
        };
        db.onclose = () => {
          dbPromise = null;
        };
        resolve(db);
      };
      req.onerror = () => {
        dbPromise = null;
        resolve(null);
      };
    } catch {
      dbPromise = null;
      resolve(null);
    }
  });
  return dbPromise;
}

function isSnapshotExpired(snapshot: CachedItemSnapshot | null | undefined): boolean {
  if (!snapshot?.cachedAt) return true;
  const cachedMs = Date.parse(snapshot.cachedAt);
  if (Number.isNaN(cachedMs)) return true;
  return Date.now() - cachedMs > CACHE_TTL_MS;
}

function enforceMemoryCacheLimit(): void {
  while (memoryFallback.size > MAX_CACHE_ENTRIES) {
    // size > MAX_CACHE_ENTRIES guarantees at least one key exists.
    memoryFallback.delete(memoryFallback.keys().next().value as string);
  }
}

export async function cacheItemSnapshot(
  item: CollectionItem,
  valuations: ValuationHistoryEntry[] = [],
  opts?: { workspaceId?: string | null; userId?: string | null }
): Promise<void> {
  const key = buildCacheKey(item.id, opts?.workspaceId, opts?.userId);
  const snapshot: CachedItemSnapshot = {
    item,
    valuations,
    cachedAt: new Date().toISOString(),
  };
  memoryFallback.delete(key);
  memoryFallback.set(key, snapshot);
  enforceMemoryCacheLimit();

  const db = await openDb();
  if (!db) return;
  await new Promise<void>((resolve) => {
    try {
      const tx = db.transaction(STORE_NAME, "readwrite");
      const store = tx.objectStore(STORE_NAME);
      store.put(snapshot, key);
      const countReq = store.count();
      countReq.onsuccess = () => {
        if (countReq.result > MAX_CACHE_ENTRIES) {
          let toDelete = countReq.result - MAX_CACHE_ENTRIES;
          const cursorReq = store.openCursor();
          cursorReq.onsuccess = () => {
            const cursor = cursorReq.result;
            if (cursor && toDelete > 0) {
              cursor.delete();
              toDelete -= 1;
              cursor.continue();
            }
          };
        }
      };
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    } catch {
      resolve();
    }
  });
}

export async function getCachedItemSnapshot(
  itemId: string,
  opts?: { workspaceId?: string | null; userId?: string | null }
): Promise<CachedItemSnapshot | null> {
  const key = buildCacheKey(itemId, opts?.workspaceId, opts?.userId);
  const db = await openDb();
  if (!db) {
    const mem = memoryFallback.get(key) || null;
    if (mem && isSnapshotExpired(mem)) {
      memoryFallback.delete(key);
      return null;
    }
    return mem;
  }
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(STORE_NAME, "readwrite");
      const store = tx.objectStore(STORE_NAME);
      const req = store.get(key);
      req.onsuccess = () => {
        const result = (req.result as CachedItemSnapshot) || memoryFallback.get(key) || null;
        if (result && isSnapshotExpired(result)) {
          memoryFallback.delete(key);
          try {
            store.delete(key);
          } catch {
            // ignore
          }
          resolve(null);
          return;
        }
        resolve(result);
      };
      req.onerror = () => {
        const mem = memoryFallback.get(key) || null;
        resolve(mem && !isSnapshotExpired(mem) ? mem : null);
      };
    } catch {
      const mem = memoryFallback.get(key) || null;
      resolve(mem && !isSnapshotExpired(mem) ? mem : null);
    }
  });
}

export async function saveScanDraft(
  workspaceId: string,
  draft: Omit<ScanDraftSnapshot, "workspaceId" | "updatedAt">
): Promise<void> {
  const key = workspaceId || getActiveWorkspaceId() || "default";
  const record: ScanDraftSnapshot = {
    ...draft,
    workspaceId: key,
    updatedAt: new Date().toISOString(),
  };
  memoryDrafts.set(key, record);
  const db = await openDb();
  if (!db) return;
  await new Promise<void>((resolve) => {
    try {
      const tx = db.transaction(SCAN_DRAFTS_STORE, "readwrite");
      tx.objectStore(SCAN_DRAFTS_STORE).put(record, key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    } catch {
      resolve();
    }
  });
}

export async function loadScanDraft(workspaceId: string): Promise<ScanDraftSnapshot | null> {
  const key = workspaceId || getActiveWorkspaceId() || "default";
  const db = await openDb();
  if (!db) return memoryDrafts.get(key) || null;
  return new Promise((resolve) => {
    try {
      const tx = db.transaction(SCAN_DRAFTS_STORE, "readonly");
      const req = tx.objectStore(SCAN_DRAFTS_STORE).get(key);
      req.onsuccess = () => resolve((req.result as ScanDraftSnapshot) || memoryDrafts.get(key) || null);
      req.onerror = () => resolve(memoryDrafts.get(key) || null);
    } catch {
      resolve(memoryDrafts.get(key) || null);
    }
  });
}

export async function clearScanDraft(workspaceId: string): Promise<void> {
  const key = workspaceId || getActiveWorkspaceId() || "default";
  memoryDrafts.delete(key);
  const db = await openDb();
  if (!db) return;
  await new Promise<void>((resolve) => {
    try {
      const tx = db.transaction(SCAN_DRAFTS_STORE, "readwrite");
      tx.objectStore(SCAN_DRAFTS_STORE).delete(key);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    } catch {
      resolve();
    }
  });
}

export async function enqueueScanOutbox(entry: ScanOutboxEntry): Promise<void> {
  memoryOutbox.set(entry.id, entry);
  const db = await openDb();
  if (!db) return;
  await new Promise<void>((resolve) => {
    try {
      const tx = db.transaction(SCAN_OUTBOX_STORE, "readwrite");
      tx.objectStore(SCAN_OUTBOX_STORE).put(entry, entry.id);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    } catch {
      resolve();
    }
  });
}

export async function listScanOutbox(workspaceId?: string): Promise<ScanOutboxEntry[]> {
  const db = await openDb();
  let entries: ScanOutboxEntry[];
  if (!db) {
    entries = Array.from(memoryOutbox.values());
  } else {
    entries = await new Promise<ScanOutboxEntry[]>((resolve) => {
      try {
        const tx = db.transaction(SCAN_OUTBOX_STORE, "readonly");
        const req = tx.objectStore(SCAN_OUTBOX_STORE).getAll();
        req.onsuccess = () => resolve((req.result as ScanOutboxEntry[]) || Array.from(memoryOutbox.values()));
        req.onerror = () => resolve(Array.from(memoryOutbox.values()));
      } catch {
        resolve(Array.from(memoryOutbox.values()));
      }
    });
  }
  return workspaceId ? entries.filter((e) => e.workspaceId === workspaceId) : entries;
}

export async function removeScanOutbox(entryId: string): Promise<void> {
  memoryOutbox.delete(entryId);
  const db = await openDb();
  if (!db) return;
  await new Promise<void>((resolve) => {
    try {
      const tx = db.transaction(SCAN_OUTBOX_STORE, "readwrite");
      tx.objectStore(SCAN_OUTBOX_STORE).delete(entryId);
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    } catch {
      resolve();
    }
  });
}

export async function clearOfflineCache(): Promise<void> {
  activeOfflineUserId = null;
  memoryFallback.clear();
  memoryDrafts.clear();
  memoryOutbox.clear();
  const db = await openDb();
  if (!db) return;
  await new Promise<void>((resolve) => {
    try {
      const tx = db.transaction([STORE_NAME, SCAN_DRAFTS_STORE, SCAN_OUTBOX_STORE], "readwrite");
      tx.objectStore(STORE_NAME).clear();
      tx.objectStore(SCAN_DRAFTS_STORE).clear();
      tx.objectStore(SCAN_OUTBOX_STORE).clear();
      tx.oncomplete = () => resolve();
      tx.onerror = () => resolve();
    } catch {
      resolve();
    }
  });
}

