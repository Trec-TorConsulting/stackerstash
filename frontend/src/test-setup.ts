import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

/**
 * Map-backed Storage implementation. Using a Map (instead of a plain object)
 * avoids Object.prototype lookup leaks (e.g. `getItem("toString")`) and
 * implements the full Web Storage surface (`length`, `key(index)`).
 */
export class MemoryStorage implements Storage {
  private readonly store = new Map<string, string>();

  get length(): number {
    return this.store.size;
  }

  clear(): void {
    this.store.clear();
  }

  getItem(key: string): string | null {
    const k = String(key);
    return this.store.has(k) ? (this.store.get(k) as string) : null;
  }

  key(index: number): string | null {
    if (!Number.isInteger(index) || index < 0 || index >= this.store.size) return null;
    return Array.from(this.store.keys())[index] ?? null;
  }

  removeItem(key: string): void {
    this.store.delete(String(key));
  }

  setItem(key: string, value: string): void {
    this.store.set(String(key), String(value));
  }

  [name: string]: unknown;
}

const localStorageMock = new MemoryStorage();
const sessionStorageMock = new MemoryStorage();

for (const [name, value] of [
  ["localStorage", localStorageMock],
  ["sessionStorage", sessionStorageMock],
] as const) {
  Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
  if (typeof window !== "undefined") {
    Object.defineProperty(window, name, { value, configurable: true, writable: true });
  }
}

afterEach(() => {
  cleanup();
  localStorageMock.clear();
  sessionStorageMock.clear();
});

// jsdom does not implement media playback; GuidedCameraModal calls play() on mount.
Object.defineProperty(HTMLMediaElement.prototype, "play", {
  configurable: true,
  writable: true,
  value: () => Promise.resolve(),
});
Object.defineProperty(HTMLMediaElement.prototype, "pause", {
  configurable: true,
  writable: true,
  value: () => undefined,
});
