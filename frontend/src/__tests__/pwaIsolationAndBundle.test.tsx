import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, renderHook, screen, waitFor } from "@testing-library/react";
import {
  cacheItemSnapshot,
  clearOfflineCache,
  getCachedItemSnapshot,
  setActiveOfflineUserId,
} from "../lib/offlineCache";
import { usePwaInstall } from "../hooks/usePwaInstall";
import { api, getActiveWorkspaceId, setActiveWorkspaceId, setAuthToken } from "../lib/api";
import App from "../App";

describe("Change 4: offlineCache user+workspace isolation & TTL eviction", () => {
  beforeEach(async () => {
    await clearOfflineCache();
  });

  it("isolates cached item snapshots by userId and workspaceId", async () => {
    const item = { id: "item-1", title: "Morgan Dollar" } as never;
    await cacheItemSnapshot(item, [], { userId: "user-a", workspaceId: "ws-1" });

    expect(
      await getCachedItemSnapshot("item-1", { userId: "user-a", workspaceId: "ws-1" })
    ).not.toBeNull();
    expect(
      await getCachedItemSnapshot("item-1", { userId: "user-b", workspaceId: "ws-1" })
    ).toBeNull();
    expect(
      await getCachedItemSnapshot("item-1", { userId: "user-a", workspaceId: "ws-2" })
    ).toBeNull();
  });

  it("evicts expired snapshots older than 7 days", async () => {
    vi.useFakeTimers();
    try {
      vi.setSystemTime(new Date("2026-01-01T00:00:00Z"));
      setActiveOfflineUserId("user-ttl");
      await cacheItemSnapshot({ id: "item-old", title: "Old" } as never, [], {
        workspaceId: "ws-1",
      });

      vi.setSystemTime(new Date("2026-01-09T00:00:01Z"));
      const expired = await getCachedItemSnapshot("item-old", { workspaceId: "ws-1" });
      expect(expired).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("Change 4: usePwaInstall standalone & prompt cleanup", () => {
  it("detects standalone display mode on initialization and clears deferredPrompt in finally", async () => {
    const origMatchMedia = window.matchMedia;
    window.matchMedia = vi.fn().mockReturnValue({ matches: true }) as never;
    const { result } = renderHook(() => usePwaInstall());
    expect(result.current.installed).toBe(true);
    expect(result.current.canInstall).toBe(false);
    window.matchMedia = origMatchMedia;

    const { result: promptHook } = renderHook(() => usePwaInstall());
    const promptFn = vi.fn().mockRejectedValue(new Error("User aborted"));
    const evt = new Event("beforeinstallprompt") as Event & {
      prompt: () => Promise<void>;
      userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
    };
    evt.prompt = promptFn;
    evt.userChoice = Promise.resolve({ outcome: "dismissed" });

    act(() => {
      window.dispatchEvent(evt);
    });
    expect(promptHook.current.canInstall).toBe(true);

    let caughtErr: unknown = null;
    await act(async () => {
      try {
        await promptHook.current.promptInstall();
      } catch (err) {
        caughtErr = err;
      }
    });
    expect((caughtErr as Error)?.message).toBe("User aborted");
    expect(promptHook.current.canInstall).toBe(false);
  });
});

describe("Change 4: App auth failure cache purge", () => {
  it("purges activeWorkspaceId and client caches when api.me() fails on startup", async () => {
    setAuthToken("expired-token");
    setActiveWorkspaceId("ws-stale");
    await cacheItemSnapshot({ id: "stale-item", title: "Secret" } as never, [], {
      userId: "user-stale",
      workspaceId: "ws-stale",
    });

    vi.spyOn(api, "me").mockRejectedValueOnce(new Error("401 Unauthorized"));
    const deleteCacheSpy = vi.fn().mockResolvedValue(true);
    Object.defineProperty(globalThis, "caches", {
      value: { delete: deleteCacheSpy },
      configurable: true,
    });

    render(<App />);

    await waitFor(() => {
      expect(getActiveWorkspaceId()).toBeNull();
    });
    expect(
      await getCachedItemSnapshot("stale-item", { userId: "user-stale", workspaceId: "ws-stale" })
    ).toBeNull();
    expect(deleteCacheSpy).toHaveBeenCalledWith("api-items-valuation-cache");
    expect(deleteCacheSpy).toHaveBeenCalledWith("item-media-cache");
    expect(screen.queryByText(/Unlocking vault/i)).toBeNull();
  });
});
