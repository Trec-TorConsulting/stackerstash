import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { PosSyncTransaction } from "../lib/posApi";

interface Knobs {
  openThrows?: boolean;
  openError?: boolean;
  getAllError?: boolean;
  getAllThrows?: boolean;
  txThrows?: boolean;
  txError?: boolean;
  existingStore?: boolean;
  preload?: Array<{ key: string; value: unknown }>;
  nullResult?: boolean;
}

function makeIdb(knobs: Knobs = {}) {
  const rows = new Map<string, unknown>((knobs.preload ?? []).map((r) => [r.key, r.value]));
  const db = {
    objectStoreNames: { contains: () => Boolean(knobs.existingStore) },
    createObjectStore: vi.fn(),
    transaction: vi.fn((_name: string, mode: string) => {
      if (knobs.txThrows && mode === "readwrite") throw new Error("tx boom");
      if (knobs.getAllThrows && mode === "readonly") throw new Error("getAll boom");
      const tx: { oncomplete?: () => void; onerror?: () => void; objectStore: () => unknown } = {
        objectStore: () => ({
          put: (row: { key: string; value: unknown }) => rows.set(row.key, row.value),
          delete: (key: string) => rows.delete(key),
          getAll: () => {
            const req: { result?: unknown; onsuccess?: () => void; onerror?: () => void } = {};
            setTimeout(() => {
              if (knobs.getAllError) return req.onerror?.();
              req.result = knobs.nullResult ? undefined : Array.from(rows, ([key, value]) => ({ key, value }));
              req.onsuccess?.();
            }, 0);
            return req;
          },
        }),
      };
      if (mode === "readwrite") {
        setTimeout(() => (knobs.txError ? tx.onerror?.() : tx.oncomplete?.()), 0);
      }
      return tx;
    }),
  };
  const open = vi.fn(() => {
    if (knobs.openThrows) throw new Error("open boom");
    const req: { result: unknown; onupgradeneeded?: () => void; onsuccess?: () => void; onerror?: () => void } = {
      result: db,
    };
    setTimeout(() => {
      if (knobs.openError) return req.onerror?.();
      req.onupgradeneeded?.();
      req.onsuccess?.();
    }, 0);
    return req;
  });
  return { open, db, rows };
}

const sync = vi.fn();
vi.mock("../lib/posApi", async (orig) => {
  const mod = await orig<typeof import("../lib/posApi")>();
  return { ...mod, posApi: { ...mod.posApi, syncTransactions: (...a: unknown[]) => sync(...a) } };
});

async function load(knobs: Knobs | null = {}) {
  vi.resetModules();
  const idb = knobs === null ? null : makeIdb(knobs);
  vi.stubGlobal("indexedDB", idb ? { open: idb.open } : undefined);
  const mod = await import("../lib/posOffline");
  return { mod, idb };
}

const payload = (id: string): PosSyncTransaction => ({
  client_tx_id: id,
  state_code: "TX",
  lines: [],
  tenders: [],
  trade_in_credit: "0",
  tax_amount: "0",
  surcharge_amount: "0",
  total: "0",
  offline: true,
  occurred_at: "2026-12-03T10:00:00Z",
});

const sale = (id: string, createdAt = "2026-12-03T10:00:00Z", status: "PENDING" | "SYNCED" | "HELD" = "PENDING") => ({
  id,
  workspaceId: "ws",
  status,
  payload: payload(id),
  receipt: {} as never,
  createdAt,
});

beforeEach(() => sync.mockReset());
afterEach(() => vi.unstubAllGlobals());

describe("posOffline durable store", () => {
  it("persists writes through IndexedDB and hydrates a fresh session", async () => {
    const { mod, idb } = await load();
    await mod.enqueueSale(sale("a", "2026-12-03T10:00:02Z"));
    await mod.enqueueSale(sale("b", "2026-12-03T10:00:01Z"));
    expect(idb!.rows.size).toBe(2);
    expect((await mod.listQueuedSales("ws")).map((s) => s.id)).toEqual(["b", "a"]);
    expect(await mod.pendingSaleCount("ws")).toBe(2);
    expect(await mod.listQueuedSales("other")).toEqual([]);

    // Simulate an app restart: new module instance, same database contents.
    vi.resetModules();
    vi.stubGlobal("indexedDB", { open: makeIdb({ preload: Array.from(idb!.rows, ([key, value]) => ({ key, value })) }).open });
    const fresh = await import("../lib/posOffline");
    expect((await fresh.listQueuedSales("ws")).length).toBe(2);
    await fresh.removeQueuedSale("ws", "a");
    expect((await fresh.listQueuedSales("ws")).length).toBe(1);
  });

  it("updates, caches catalog/config and tracks the staff session", async () => {
    const { mod } = await load({ existingStore: true });
    await mod.enqueueSale(sale("a"));
    await mod.updateQueuedSale("ws", "a", { status: "HELD" });
    await mod.updateQueuedSale("ws", "missing", { status: "HELD" });
    expect((await mod.listQueuedSales("ws"))[0].status).toBe("HELD");
    expect(await mod.pendingSaleCount("ws")).toBe(1);

    expect(await mod.loadPosCatalog("ws")).toBeNull();
    await mod.markCachedItemsSold("ws", [{ item_id: "x", quantity: 1 }]);
    const items = [
      { id: "i1", quantity: 2, status: "IN_VAULT" },
      { id: "i2", quantity: 1, status: "IN_VAULT" },
      { id: "i3", quantity: 5, status: "IN_VAULT" },
    ] as never[];
    await mod.cachePosCatalog("ws", items);
    await mod.markCachedItemsSold("ws", [
      { item_id: "i1", quantity: 1 },
      { item_id: "i2", quantity: 1 },
    ]);
    const cached = await mod.loadPosCatalog("ws");
    expect(cached!.items.map((i) => [i.id, i.quantity])).toEqual([
      ["i1", 1],
      ["i3", 5],
    ]);

    expect(await mod.loadPosConfig("ws")).toBeNull();
    await mod.cachePosConfig("ws", { settings: {} as never, rules: [], staff: [] });
    expect((await mod.loadPosConfig("ws"))!.rules).toEqual([]);

    await mod.saveStaffSession("ws", { staffId: "s", displayName: "Sam", role: "STAFF", token: "tok" });
    expect((await mod.loadStaffSession("ws"))!.displayName).toBe("Sam");
    await mod.clearStaffSession("ws");
    expect(await mod.loadStaffSession("ws")).toBeNull();
  });

  it("degrades to memory when IndexedDB is missing or failing", async () => {
    for (const knobs of [
      null,
      { openThrows: true },
      { openError: true },
      { getAllError: true },
      { getAllThrows: true },
      { txThrows: true },
      { txError: true },
      { nullResult: true },
    ] as Array<Knobs | null>) {
      const { mod } = await load(knobs);
      await mod.enqueueSale(sale("a"));
      await mod.removeQueuedSale("ws", "zzz");
      expect((await mod.listQueuedSales("ws")).map((s) => s.id)).toEqual(["a"]);
      mod.resetPosOfflineForTests();
    }
  });

  it("does not overwrite memory with stale rows during hydrate", async () => {
    const { mod } = await load({ preload: [{ key: "queue:ws:a", value: sale("a") }] });
    expect((await mod.listQueuedSales("ws")).length).toBe(1);
  });
});

describe("posOffline sync", () => {
  const result = (id: string, status: string, extra = {}) => ({
    client_tx_id: id,
    status,
    transaction_id: `srv-${id}`,
    transaction_status: "COMPLETED",
    flags: [],
    conflicts: [],
    detail: "",
    ...extra,
  });

  it("is a no-op with an empty queue", async () => {
    const { mod } = await load();
    expect(await mod.syncQueuedSales("ws")).toMatchObject({ attempted: 0, offline: false });
    expect(sync).not.toHaveBeenCalled();
  });

  it("applies per-sale outcomes and ignores unknown ids", async () => {
    const { mod } = await load();
    for (const id of ["a", "b", "c", "d", "e"]) await mod.enqueueSale(sale(id, `2026-12-03T10:00:0${id.charCodeAt(0) - 96}Z`));
    sync.mockResolvedValueOnce({
      results: [
        result("a", "CREATED"),
        result("b", "DUPLICATE"),
        result("c", "CONFLICT", { flags: ["DOUBLE_SELL"] }),
        result("d", "HELD", { detail: "police hold" }),
        result("e", "WEIRD"),
        result("ghost", "CREATED"),
      ],
    });
    const summary = await mod.syncQueuedSales("ws");
    expect(summary).toMatchObject({ attempted: 5, synced: 2, conflicts: 1, held: 1, rejected: 1, offline: false });
    const byId = Object.fromEntries((await mod.listQueuedSales("ws")).map((s) => [s.id, s]));
    expect(byId.c.flags).toEqual(["DOUBLE_SELL"]);
    expect(byId.d.status).toBe("HELD");
    expect(byId.a.serverTransactionId).toBe("srv-a");
  });

  it("is idempotent: a retried queue never re-sends synced sales and offline keeps them pending", async () => {
    const { mod } = await load();
    await mod.enqueueSale(sale("a"));
    sync.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    expect(await mod.syncQueuedSales("ws")).toMatchObject({ offline: true, synced: 0 });
    expect(await mod.pendingSaleCount("ws")).toBe(1);

    sync.mockResolvedValueOnce({ results: [result("a", "DUPLICATE")] });
    expect((await mod.syncQueuedSales("ws")).synced).toBe(1);
    expect(await mod.syncQueuedSales("ws")).toMatchObject({ attempted: 0 });
    expect(sync).toHaveBeenCalledTimes(2);
  });

  it("surfaces server errors and supports owner override of held sales", async () => {
    const { mod } = await load();
    await mod.enqueueSale(sale("h", "2026-12-03T10:00:00Z", "HELD"));
    expect((await mod.syncQueuedSales("ws")).attempted).toBe(0);
    const { ApiError } = await import("../lib/api"); // same module instance as the freshly loaded store
    sync.mockRejectedValueOnce(new ApiError("Forbidden", { status: 403 }));
    expect(await mod.syncQueuedSales("ws", { overrideReason: "approved" })).toMatchObject({
      attempted: 1,
      error: "Forbidden",
      offline: false,
    });
    expect(sync).toHaveBeenCalledWith([expect.objectContaining({ client_tx_id: "h" })], "approved");
  });

  it("prunes old synced sales beyond the retention window", async () => {
    const { mod } = await load();
    const ids = Array.from({ length: 30 }, (_, i) => `s${String(i).padStart(2, "0")}`);
    for (const [i, id] of ids.entries()) await mod.enqueueSale(sale(id, `2026-12-03T10:00:${String(i).padStart(2, "0")}Z`));
    sync.mockResolvedValueOnce({ results: ids.map((id) => result(id, "CREATED")) });
    await mod.syncQueuedSales("ws");
    const left = await mod.listQueuedSales("ws");
    expect(left).toHaveLength(25);
    expect(left[0].id).toBe("s05");
  });
});
