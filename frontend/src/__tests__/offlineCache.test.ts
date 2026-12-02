import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

/** Minimal controllable IndexedDB double so every offlineCache failure path is exercisable. */
interface Knobs {
  openThrows?: boolean;
  openError?: boolean;
  existingStores?: string[];
  requestError?: boolean;
  txError?: boolean;
  txThrows?: boolean;
  storeThrows?: Record<string, boolean>;
  countOverride?: number;
}

function makeIdb(knobs: Knobs = {}) {
  const stores = new Map<string, Map<string, unknown>>();
  const db: Record<string, unknown> = {
    objectStoreNames: { contains: (n: string) => knobs.existingStores?.includes(n) ?? false },
    createObjectStore: vi.fn((n: string) => {
      stores.set(n, new Map());
    }),
    close: vi.fn(),
    onversionchange: null,
    onclose: null,
  };
  const ensure = (n: string) => {
    if (!stores.has(n)) stores.set(n, new Map());
    return stores.get(n)!;
  };
  const request = (fn: () => unknown) => {
    const req: { result?: unknown; onsuccess?: () => void; onerror?: () => void } = {};
    setTimeout(() => {
      if (knobs.requestError) {
        req.onerror?.();
        return;
      }
      req.result = fn();
      req.onsuccess?.();
    }, 0);
    return req;
  };
  db.transaction = vi.fn((names: string | string[]) => {
    if (knobs.txThrows) throw new Error("tx boom");
    const tx: { oncomplete?: () => void; onerror?: () => void; objectStore: (n: string) => unknown } = {
      objectStore: (n: string) => {
        const map = ensure(n);
        return {
          put: (v: unknown, k: string) => {
            if (knobs.storeThrows?.put) throw new Error("put boom");
            map.set(k, v);
          },
          get: (k: string) => request(() => map.get(k)),
          delete: (k: string) => {
            if (knobs.storeThrows?.delete) throw new Error("delete boom");
            map.delete(k);
          },
          clear: () => map.clear(),
          count: () => request(() => knobs.countOverride ?? map.size),
          openCursor: () => {
            const keys = Array.from(map.keys());
            let i = 0;
            const req: { result?: unknown; onsuccess?: () => void } = {};
            const step = () =>
              setTimeout(() => {
                req.result =
                  i < keys.length
                    ? {
                        delete: () => map.delete(keys[i]),
                        continue: () => {
                          i += 1;
                          step();
                        },
                      }
                    : null;
                req.onsuccess?.();
              }, 0);
            step();
            return req;
          },
        };
      },
    };
    void names;
    setTimeout(() => {
      if (knobs.txError) tx.onerror?.();
      else tx.oncomplete?.();
    }, 15);
    return tx;
  });
  const open = vi.fn(() => {
    if (knobs.openThrows) throw new Error("open boom");
    const req: { result: unknown; onupgradeneeded?: () => void; onsuccess?: () => void; onerror?: () => void } = {
      result: db,
    };
    setTimeout(() => {
      if (knobs.openError) {
        req.onerror?.();
        return;
      }
      req.onupgradeneeded?.();
      req.onsuccess?.();
    }, 0);
    return req;
  });
  return { open, db, stores };
}

async function load(knobs?: Knobs | null) {
  vi.resetModules();
  const idb = knobs === null ? null : makeIdb(knobs);
  vi.stubGlobal("indexedDB", idb ? { open: idb.open } : undefined);
  const mod = await import("../lib/offlineCache");
  return { mod, idb };
}

const item = (id: string) => ({ id, title: `Item ${id}` }) as never;

beforeEach(() => {
  localStorage.clear();
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("offlineCache without IndexedDB (memory fallback)", () => {
  it("caches, reads, scopes by user/workspace, and expires snapshots", async () => {
    const { mod } = await load(null);
    mod.setActiveOfflineUserId("u1");
    await mod.cacheItemSnapshot(item("a"), [], { workspaceId: "w1" });
    expect((await mod.getCachedItemSnapshot("a", { workspaceId: "w1" }))?.item).toEqual(item("a"));
    expect(await mod.getCachedItemSnapshot("a", { workspaceId: "w2" })).toBeNull();
    expect(await mod.getCachedItemSnapshot("a", { workspaceId: "w1", userId: "other" })).toBeNull();

    vi.useFakeTimers();
    vi.setSystemTime(Date.now() + 8 * 24 * 60 * 60 * 1000);
    expect(await mod.getCachedItemSnapshot("a", { workspaceId: "w1" })).toBeNull();
    vi.useRealTimers();
    expect(await mod.getCachedItemSnapshot("a", { workspaceId: "w1" })).toBeNull(); // evicted

    mod.setActiveOfflineUserId(null);
    await mod.cacheItemSnapshot({ id: "c" } as never, [], { workspaceId: "w1", userId: "u1" });
    expect(await mod.getCachedItemSnapshot("c", { workspaceId: "w1", userId: "u1" })).not.toBeNull();
    await mod.cacheItemSnapshot(item("b")); // anon + default workspace
    expect(await mod.getCachedItemSnapshot("b")).not.toBeNull();
  });

  it("evicts the oldest entries beyond the memory cap", async () => {
    const { mod } = await load(null);
    for (let i = 0; i < 503; i += 1) await mod.cacheItemSnapshot(item(`i${i}`), [], { workspaceId: "w" });
    expect(await mod.getCachedItemSnapshot("i0", { workspaceId: "w" })).toBeNull();
    expect(await mod.getCachedItemSnapshot("i502", { workspaceId: "w" })).not.toBeNull();
  });

  it("stores drafts and outbox entries in memory and clears everything", async () => {
    const { mod } = await load(null);
    await mod.saveScanDraft("w1", { form: { title: "x" }, barcodeHint: "123" });
    expect((await mod.loadScanDraft("w1"))?.form).toEqual({ title: "x" });
    await mod.saveScanDraft("", { form: {} });
    expect((await mod.loadScanDraft(""))?.workspaceId).toBe("default");
    await mod.clearScanDraft("w1");
    expect(await mod.loadScanDraft("w1")).toBeNull();
    await mod.clearScanDraft("");
    await mod.enqueueScanOutbox({ id: "o1", workspaceId: "w1", idempotencyKey: "k", payload: {}, createdAt: "now" });
    await mod.removeScanOutbox("o1");
    await mod.cacheItemSnapshot(item("z"), [], { workspaceId: "w" });
    await mod.clearOfflineCache();
    expect(await mod.getCachedItemSnapshot("z", { workspaceId: "w" })).toBeNull();
  });
});

describe("offlineCache with IndexedDB", () => {
  it("creates stores on upgrade and skips existing ones", async () => {
    const fresh = await load({});
    await fresh.mod.saveScanDraft("w", { form: {} });
    expect(fresh.idb!.db.createObjectStore).toHaveBeenCalledTimes(3);
    const existing = await load({ existingStores: ["item-snapshots", "scan-drafts", "scan-outbox"] });
    await existing.mod.saveScanDraft("w", { form: {} });
    expect(existing.idb!.db.createObjectStore).not.toHaveBeenCalled();
  });

  it("falls back to memory when open throws or errors", async () => {
    for (const knobs of [{ openThrows: true }, { openError: true }]) {
      const { mod } = await load(knobs);
      await mod.cacheItemSnapshot(item("a"), [], { workspaceId: "w" });
      expect(await mod.getCachedItemSnapshot("a", { workspaceId: "w" })).not.toBeNull();
    }
  });

  it("resets the cached connection on versionchange / close", async () => {
    const { mod, idb } = await load({});
    await mod.saveScanDraft("w", { form: {} });
    (idb!.db.onversionchange as () => void)();
    expect(idb!.db.close).toHaveBeenCalled();
    await mod.saveScanDraft("w", { form: {} });
    expect(idb!.open).toHaveBeenCalledTimes(2);
    (idb!.db.onclose as () => void)();
    await mod.saveScanDraft("w", { form: {} });
    expect(idb!.open).toHaveBeenCalledTimes(3);
  });

  it("persists snapshots, reads them back, and expires stale rows", async () => {
    const { mod, idb } = await load({});
    await mod.cacheItemSnapshot(item("a"), [], { workspaceId: "w", userId: "u" });
    expect((await mod.getCachedItemSnapshot("a", { workspaceId: "w", userId: "u" }))?.item).toEqual(item("a"));
    const key = Array.from(idb!.stores.get("item-snapshots")!.keys())[0];
    idb!.stores.get("item-snapshots")!.set(key, { item: item("a"), valuations: [], cachedAt: "2000-01-01T00:00:00Z" });
    expect(await mod.getCachedItemSnapshot("a", { workspaceId: "w", userId: "u" })).toBeNull();
    expect(idb!.stores.get("item-snapshots")!.has(key)).toBe(false);
    expect(await mod.getCachedItemSnapshot("missing", { workspaceId: "w", userId: "u" })).toBeNull();
  });

  it("treats rows without a timestamp as expired", async () => {
    const { mod, idb } = await load({});
    await mod.cacheItemSnapshot(item("a"), [], { workspaceId: "w", userId: "u" });
    const key = Array.from(idb!.stores.get("item-snapshots")!.keys())[0];
    idb!.stores.get("item-snapshots")!.set(key, { item: item("a"), valuations: [] });
    expect(await mod.getCachedItemSnapshot("a", { workspaceId: "w", userId: "u" })).toBeNull();
  });

  it("tolerates a failing delete while expiring", async () => {
    const knobs: Knobs = {};
    const { mod, idb } = await load(knobs);
    await mod.cacheItemSnapshot(item("a"), [], { workspaceId: "w", userId: "u" });
    const key = Array.from(idb!.stores.get("item-snapshots")!.keys())[0];
    idb!.stores.get("item-snapshots")!.set(key, { item: item("a"), valuations: [], cachedAt: "bad-date" });
    knobs.storeThrows = { delete: true };
    expect(await mod.getCachedItemSnapshot("a", { workspaceId: "w", userId: "u" })).toBeNull();
  });

  it("trims persisted snapshots over the cap", async () => {
    const { mod, idb } = await load({ countOverride: 502 });
    for (const id of ["a", "b", "c"]) await mod.cacheItemSnapshot(item(id), [], { workspaceId: "w", userId: "u" });
    await new Promise((r) => setTimeout(r, 30));
    expect(idb!.stores.get("item-snapshots")!.size).toBeLessThan(3);
  });

  it("does not trim below the cap", async () => {
    const { mod, idb } = await load({ countOverride: 1 });
    await mod.cacheItemSnapshot(item("a"), [], { workspaceId: "w", userId: "u" });
    await new Promise((r) => setTimeout(r, 30));
    expect(idb!.stores.get("item-snapshots")!.size).toBe(1);
  });

  it("falls back to memory data on request errors and transaction throws", async () => {
    const errored = await load({ requestError: true });
    await errored.mod.cacheItemSnapshot(item("a"), [], { workspaceId: "w", userId: "u" });
    expect(await errored.mod.getCachedItemSnapshot("a", { workspaceId: "w", userId: "u" })).not.toBeNull();
    expect(await errored.mod.getCachedItemSnapshot("none", { workspaceId: "w", userId: "u" })).toBeNull();
    await errored.mod.saveScanDraft("w", { form: { a: 1 } });
    expect((await errored.mod.loadScanDraft("w"))?.form).toEqual({ a: 1 });

    const thrown = await load({});
    await thrown.mod.cacheItemSnapshot(item("a"), [], { workspaceId: "w", userId: "u" });
    await thrown.mod.saveScanDraft("w", { form: { a: 1 } });
    const knobsHolder = thrown.idb!.db.transaction as ReturnType<typeof vi.fn>;
    knobsHolder.mockImplementation(() => {
      throw new Error("tx boom");
    });
    expect(await thrown.mod.getCachedItemSnapshot("a", { workspaceId: "w", userId: "u" })).not.toBeNull();
    expect(await thrown.mod.getCachedItemSnapshot("zz", { workspaceId: "w", userId: "u" })).toBeNull();
    expect((await thrown.mod.loadScanDraft("w"))?.form).toEqual({ a: 1 });
    await thrown.mod.cacheItemSnapshot(item("b"), [], { workspaceId: "w", userId: "u" });
    await thrown.mod.saveScanDraft("w", { form: {} });
    await thrown.mod.clearScanDraft("w");
    await thrown.mod.enqueueScanOutbox({ id: "o", workspaceId: "w", idempotencyKey: "k", payload: {}, createdAt: "n" });
    await thrown.mod.removeScanOutbox("o");
    await thrown.mod.clearOfflineCache();
  });

  it("round-trips drafts and outbox entries and handles transaction errors", async () => {
    const { mod, idb } = await load({});
    await mod.saveScanDraft("w", { form: { t: 1 } });
    expect((await mod.loadScanDraft("w"))?.form).toEqual({ t: 1 });
    await mod.clearScanDraft("w");
    expect(await mod.loadScanDraft("w")).toBeNull();
    await mod.enqueueScanOutbox({ id: "o", workspaceId: "w", idempotencyKey: "k", payload: {}, createdAt: "n" });
    expect(idb!.stores.get("scan-outbox")!.has("o")).toBe(true);
    await mod.removeScanOutbox("o");
    expect(idb!.stores.get("scan-outbox")!.has("o")).toBe(false);
    await mod.cacheItemSnapshot(item("a"), [], { workspaceId: "w", userId: "u" });
    await mod.clearOfflineCache();
    expect(idb!.stores.get("item-snapshots")!.size).toBe(0);

    const bad = await load({ txError: true });
    await bad.mod.cacheItemSnapshot(item("a"));
    await bad.mod.saveScanDraft("w", { form: {} });
    await bad.mod.clearScanDraft("w");
    await bad.mod.enqueueScanOutbox({ id: "o", workspaceId: "w", idempotencyKey: "k", payload: {}, createdAt: "n" });
    await bad.mod.removeScanOutbox("o");
    await bad.mod.clearOfflineCache();
  });

  it("swallows put errors thrown inside a transaction", async () => {
    const { mod } = await load({ storeThrows: { put: true } });
    await mod.cacheItemSnapshot(item("a"));
    await mod.saveScanDraft("w", { form: {} });
    await mod.enqueueScanOutbox({ id: "o", workspaceId: "w", idempotencyKey: "k", payload: {}, createdAt: "n" });
  });
});
