import { vi } from "vitest";

/** Minimal IndexedDB stub for `containerTagOffline` (keyPath: id). */
export function stubContainerTagsIndexedDB() {
  const rows = new Map<string, unknown>();
  const storeNames = new Set<string>();
  const db = {
    objectStoreNames: { contains: (n: string) => storeNames.has(n) },
    createObjectStore: vi.fn((n: string) => {
      storeNames.add(n);
    }),
    close: vi.fn(),
    transaction: vi.fn((_names: string, _mode?: string) => {
      const tx: {
        objectStore: () => {
          put: (v: { id: string }) => void;
          get: (id: string) => { result: unknown; onsuccess: (() => void) | null; onerror: (() => void) | null };
        };
        oncomplete: (() => void) | null;
        onerror: (() => void) | null;
      } = {
        objectStore: () => ({
          put: (v: { id: string }) => {
            rows.set(v.id, v);
          },
          get: (id: string) => {
            const req = {
              result: rows.get(id),
              onsuccess: null as (() => void) | null,
              onerror: null as (() => void) | null,
            };
            queueMicrotask(() => req.onsuccess?.());
            return req;
          },
        }),
        oncomplete: null,
        onerror: null,
      };
      queueMicrotask(() => tx.oncomplete?.());
      return tx;
    }),
  };
  vi.stubGlobal("indexedDB", {
    open: () => {
      const req: {
        result: typeof db;
        onupgradeneeded: (() => void) | null;
        onsuccess: (() => void) | null;
        onerror: (() => void) | null;
      } = {
        result: db,
        onupgradeneeded: null,
        onsuccess: null,
        onerror: null,
      };
      queueMicrotask(() => {
        req.onupgradeneeded?.();
        req.onsuccess?.();
      });
      return req;
    },
  });
  return rows;
}

export function stubAnchorDownload() {
  const click = vi.fn();
  const native = Document.prototype.createElement;
  vi.spyOn(document, "createElement").mockImplementation(function create(tag: string) {
    const el = native.call(document, tag);
    if (tag === "a") el.click = click;
    return el;
  });
  vi.stubGlobal("URL", {
    createObjectURL: vi.fn(() => "blob:dl"),
    revokeObjectURL: vi.fn(),
  });
  return click;
}