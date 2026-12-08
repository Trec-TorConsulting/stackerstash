import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import {
  disablePushNotifications,
  enablePushNotifications,
  isPushSupported,
  urlBase64ToUint8Array,
} from "../lib/pushSubscription";

function installPushEnv(opts: {
  permission?: NotificationPermission;
  existing?: boolean;
}) {
  const subscription = {
    endpoint: "https://push.example.com/abc",
    getKey: (name: string) => new Uint8Array(name === "p256dh" ? [251, 255, 1] : [2, 3]).buffer,
    unsubscribe: vi.fn().mockResolvedValue(true),
  };
  const pushManager = {
    getSubscription: vi.fn().mockResolvedValue(opts.existing ? subscription : null),
    subscribe: vi.fn().mockResolvedValue(subscription),
  };
  Object.defineProperty(navigator, "serviceWorker", {
    configurable: true,
    value: { ready: Promise.resolve({ pushManager }) },
  });
  vi.stubGlobal("PushManager", class {});
  vi.stubGlobal("Notification", { requestPermission: vi.fn().mockResolvedValue(opts.permission ?? "granted") });
  return { subscription, pushManager };
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "serviceWorker");
});

describe("push subscription helpers", () => {
  it("decodes URL-safe base64 VAPID keys", () => {
    expect(Array.from(urlBase64ToUint8Array("AQID"))).toEqual([1, 2, 3]);
    expect(Array.from(urlBase64ToUint8Array("-_8"))).toEqual([251, 255]);
  });

  it("reports unsupported browsers", async () => {
    expect(isPushSupported()).toBe(false);
    expect(await enablePushNotifications()).toEqual({ ok: false, reason: "unsupported" });
    await expect(disablePushNotifications()).resolves.toBeUndefined();
  });

  it("registers push keys even when getKey returns null buffers", async () => {
    const subscription = {
      endpoint: "https://push.example.com/null",
      getKey: () => null,
      unsubscribe: vi.fn().mockResolvedValue(true),
    };
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: {
        ready: Promise.resolve({
          pushManager: {
            getSubscription: vi.fn().mockResolvedValue(subscription),
            subscribe: vi.fn().mockResolvedValue(subscription),
          },
        }),
      },
    });
    vi.stubGlobal("PushManager", class {});
    vi.stubGlobal("Notification", { requestPermission: vi.fn().mockResolvedValue("granted") });
    vi.spyOn(api, "getPushPublicKey").mockResolvedValue({ public_key: "AQID", enabled: true });
    const sub = vi.spyOn(api, "pushSubscribe").mockResolvedValue({ id: "1", endpoint: "x" });
    expect((await enablePushNotifications()).ok).toBe(true);
    expect(sub).toHaveBeenCalledWith(expect.objectContaining({ p256dh: "", auth: "" }));
  });

  it("subscribes and registers the subscription with the API", async () => {
    const { pushManager } = installPushEnv({});
    vi.spyOn(api, "getPushPublicKey").mockResolvedValue({ public_key: "AQID", enabled: true });
    const sub = vi.spyOn(api, "pushSubscribe").mockResolvedValue({ id: "1", endpoint: "x" });
    expect(isPushSupported()).toBe(true);
    expect(await enablePushNotifications()).toEqual({ ok: true });
    expect(pushManager.subscribe).toHaveBeenCalled();
    expect(sub).toHaveBeenCalledWith(
      expect.objectContaining({ endpoint: "https://push.example.com/abc", p256dh: "-_8B", auth: "AgM" }),
    );
  });

  it("reuses an existing subscription", async () => {
    const { pushManager } = installPushEnv({ existing: true });
    vi.spyOn(api, "getPushPublicKey").mockResolvedValue({ public_key: "AQID", enabled: true });
    vi.spyOn(api, "pushSubscribe").mockResolvedValue({ id: "1", endpoint: "x" });
    expect((await enablePushNotifications()).ok).toBe(true);
    expect(pushManager.subscribe).not.toHaveBeenCalled();
  });

  it("handles unconfigured server, denied permission, and errors", async () => {
    installPushEnv({});
    const key = vi.spyOn(api, "getPushPublicKey");
    key.mockResolvedValueOnce({ public_key: "", enabled: false });
    expect(await enablePushNotifications()).toEqual({ ok: false, reason: "not-configured" });

    installPushEnv({ permission: "denied" });
    key.mockResolvedValueOnce({ public_key: "AQID", enabled: true });
    expect(await enablePushNotifications()).toEqual({ ok: false, reason: "denied" });

    key.mockRejectedValueOnce(new Error("network"));
    expect(await enablePushNotifications()).toEqual({ ok: false, reason: "error", message: "network" });
    key.mockRejectedValueOnce("weird");
    expect(await enablePushNotifications()).toEqual({ ok: false, reason: "error", message: undefined });
  });

  it("unsubscribes locally and server-side", async () => {
    const { subscription } = installPushEnv({ existing: true });
    const unsub = vi.spyOn(api, "pushUnsubscribe").mockResolvedValue(undefined);
    await disablePushNotifications();
    expect(unsub).toHaveBeenCalledWith("https://push.example.com/abc");
    expect(subscription.unsubscribe).toHaveBeenCalled();

    installPushEnv({ existing: false });
    unsub.mockClear();
    await disablePushNotifications();
    expect(unsub).not.toHaveBeenCalled();
  });
});

describe("service worker push + notificationclick listeners (public/sw-push.js)", () => {
  function loadSw() {
    const src = fs.readFileSync(path.resolve(__dirname, "../../public/sw-push.js"), "utf8");
    const handlers: Record<string, (e: unknown) => void> = {};
    const showNotification = vi.fn().mockResolvedValue(undefined);
    const openWindow = vi.fn().mockResolvedValue(undefined);
    const matchAll = vi.fn().mockResolvedValue([]);
    const self = {
      addEventListener: (type: string, fn: (e: unknown) => void) => {
        handlers[type] = fn;
      },
      registration: { showNotification },
      location: { origin: "https://app.example.com" },
      clients: { matchAll, openWindow },
    };
    vm.runInNewContext(src, { self, URL });
    return { handlers, showNotification, openWindow, matchAll };
  }

  it("shows a notification from the push payload", () => {
    const { handlers, showNotification } = loadSw();
    const waitUntil = vi.fn();
    handlers.push({
      data: { json: () => ({ title: "Silver", body: "Below $28", rule_id: "r1", url: "/alerts" }) },
      waitUntil,
    });
    expect(showNotification).toHaveBeenCalledWith(
      "Silver",
      expect.objectContaining({ body: "Below $28", tag: "r1", data: { url: "/alerts" } }),
    );
    expect(waitUntil).toHaveBeenCalled();
  });

  it("falls back to text payloads and defaults", () => {
    const { handlers, showNotification } = loadSw();
    handlers.push({
      data: {
        json: () => {
          throw new Error("not json");
        },
        text: () => "plain body",
      },
      waitUntil: vi.fn(),
    });
    expect(showNotification).toHaveBeenLastCalledWith(
      "Stacker Stash alert",
      expect.objectContaining({ body: "plain body" }),
    );
    handlers.push({ data: null, waitUntil: vi.fn() });
    expect(showNotification).toHaveBeenLastCalledWith(
      "Stacker Stash alert",
      expect.objectContaining({ body: "" }),
    );
  });

  it("opens or focuses same-origin targets on notificationclick", async () => {
    const { handlers, openWindow, matchAll } = loadSw();
    const close = vi.fn();
    let pending: Promise<unknown> = Promise.resolve();
    const waitUntil = (p: Promise<unknown>) => {
      pending = p;
    };

    handlers.notificationclick({ notification: { close, data: { url: "/alerts" } }, waitUntil });
    await pending;
    expect(close).toHaveBeenCalled();
    expect(openWindow).toHaveBeenLastCalledWith("https://app.example.com/alerts");

    // cross-origin targets are coerced back to /alerts
    handlers.notificationclick({
      notification: { close, data: { url: "https://evil.example.net/x" } },
      waitUntil,
    });
    await pending;
    expect(openWindow).toHaveBeenLastCalledWith("https://app.example.com/alerts");

    // focuses an already-open matching window
    const focus = vi.fn().mockResolvedValue(undefined);
    matchAll.mockResolvedValueOnce([{ url: "https://app.example.com/alerts", focus }]);
    handlers.notificationclick({ notification: { close, data: null }, waitUntil });
    await pending;
    expect(focus).toHaveBeenCalled();

    // navigates an open window elsewhere
    const navFocus = vi.fn();
    const navigate = vi.fn().mockResolvedValue({ focus: navFocus });
    matchAll.mockResolvedValueOnce([{ url: "https://app.example.com/", focus: vi.fn(), navigate }]);
    handlers.notificationclick({ notification: { close, data: { url: "/alerts" } }, waitUntil });
    await pending;
    expect(navigate).toHaveBeenCalledWith("https://app.example.com/alerts");
    expect(navFocus).toHaveBeenCalled();
  });

  it("is wired into the Workbox service worker via importScripts", () => {
    const cfg = fs.readFileSync(path.resolve(__dirname, "../../vite.config.ts"), "utf8");
    expect(cfg).toContain('importScripts: ["/sw-push.js"]');
  });
});
