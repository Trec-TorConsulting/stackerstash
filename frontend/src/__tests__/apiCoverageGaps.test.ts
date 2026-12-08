import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  api,
  ApiError,
  apiFetch,
  apiFetchBlob,
  authEvents,
  encodePathSegment,
  isPlanLimitError,
  setActiveWorkspaceId,
  setAuthToken,
} from "../lib/api";

describe("api client coverage gaps", () => {
  beforeEach(() => {
    localStorage.clear();
    setAuthToken("tok-gap");
    setActiveWorkspaceId("ws-gap");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("calls auth, analytics, alerts, tax, registry, wantlist, reference, and showcase helpers", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ ok: true }), { status: 200 })));
    const file = new File([new Uint8Array([1])], "x.csv", { type: "text/csv" });
    const ac = new AbortController();

    await api.forgotPassword({ email: "a@b.com" });
    await api.resetPassword({ token: "t", new_password: "Password123!" });
    await api.verifyEmail("verify-tok");

    await api.getSummary({ currency: "EUR", valuation_mode: "LIQUIDATION" });
    await api.getValuationHistory("1Y");
    await api.getAllocationPlan();
    await api.saveAllocationTargets({ COIN: "60" });
    await api.simulateGsrSwap({
      from_metal: "AU",
      to_metal: "AG",
      oz_to_swap: "1",
      dealer_buy_spread_pct: "2",
      dealer_sell_spread_pct: "3",
    });
    await api.getFxRates();
    await api.getConstitutionalSilver();

    await api.listAlertRules();
    await api.createAlertRule({
      metric: "PORTFOLIO_VALUE",
      operator: "GT",
      threshold: 1000,
      currency: "USD",
      channels: ["EMAIL"],
      webhook_url: "",
      cooldown_minutes: 0,
    });
    await api.updateAlertRule("r1", { threshold: 2000 });
    await api.deleteAlertRule("r1");
    await api.listAlertDeliveries("r1");
    await api.getPushPublicKey();
    await api.pushSubscribe({ endpoint: "https://push/x", p256dh: "p", auth: "a" });
    await api.pushUnsubscribe("https://push/x");

    await api.listTaxLots({ itemId: "i1", includeEmpty: true });
    await api.disposeTaxItem({
      item_id: "i1",
      quantity: 1,
      unit_price: 100,
      method: "FIFO",
      disposed_date: "2026-01-01",
    });
    await api.getTaxSummary({ year: 2025, marginalRate: 0.24, niit: true });
    await api.exportForm8949({ year: 2025, format: "pdf", marginalRate: 0.24, niit: true });

    await api.listRegistryTemplates();
    await api.listAlbums();
    await api.getAlbum("alb1");
    await api.createAlbum({ name: "Lincolns", template_id: "ln-cent" });
    await api.deleteAlbum("alb1");
    await api.autoMatchAlbum("alb1");
    await api.assignAlbumSlot("alb1", 1, "i1");
    await api.assignAlbumSlot("alb1", 2, null);
    await api.listSlotCandidates("alb1", 1);
    await api.whatIfAlbum("alb1", { slot_position: 1, title: "1921 Morgan" });

    await api.listWantItems({ q: "morgan" });
    await api.createWantItem({ title_query: "Morgan", max_price: "500" });
    await api.updateWantItem("w1", { is_fulfilled: true });
    await api.deleteWantItem("w1");
    await api.addMissingSlotsToWantList("alb1");
    await api.getTradeList();
    await api.exportTradeList("csv");

    await api.getItemsPage({ category: "COIN" }, ac.signal);
    await api.bulkUpdateItems({
      item_ids: ["i1"],
      category: "COIN",
      status: "IN_COLLECTION",
      container_id: "c1",
      clear_container: true,
      metal_type: "AU",
      grading_service: "PCGS",
      clear_slab: true,
      add_tags: ["key"],
      remove_tags: ["junk"],
    });

    await api.lookupReference("morgan", { category: "COIN", year: "1921" });
    await api.analyzeSerial("44556677");
    await api.getReferenceStorageFit({
      item_type: "coin",
      diameter_mm: 40,
      thickness_mm: 2.5,
      point_thickness: 0.1,
    });
    await api.getGradingRoi({ raw_value: 100, graded_value: 500, service: "PCGS", tier: "REG" });
    await api.getGlossaryTerm("melt");
    await api.getMarketBaselines({ kind: "coin", symbol: "AU" });
    await api.getReferenceSyncStatus();

    await api.listShowcases();
    await api.createShowcase({ title: "Vault", scope_type: "VAULT" });
    await api.updateShowcase("s1", { title: "Renamed" });
    await api.deleteShowcase("s1");
    await api.getPublicShowcase("slug1");
    await api.inquirePublicShowcase("slug1", { email: "b@example.com", message: "Buy?" });

    await api.createCheckoutSession({
      tier: "DEDICATED",
      billing_interval: "annual",
      requested_subdomain: "myvault",
    });
    await api.adminUpdateUserSubscription("u1", { tier: "PLUS", clear_override: true, admin_notes: "ok" });

    await api.uploadPhoto("i1", file);
    await api.importCsv(file);
  });

  it("covers encodePathSegment, authEvents, plan-limit shape, and fetch edge branches", async () => {
    expect(() => encodePathSegment("")).toThrow(/Invalid path segment/);

    const badListener = vi.fn(() => {
      throw new Error("listener boom");
    });
    const goodListener = vi.fn();
    const unsub = authEvents.subscribe(badListener);
    authEvents.subscribe(goodListener);
    authEvents.emit("unauthorized");
    expect(goodListener).toHaveBeenCalledWith("unauthorized");
    unsub();

    const codeOnly = new ApiError("limit", { status: 200, code: "PLAN_LIMIT_REACHED" });
    expect(isPlanLimitError(codeOnly)).toBe(true);

    setAuthToken("tok-retry");
    setActiveWorkspaceId("ws-stale");

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ code: "WORKSPACE_NOT_FOUND" }), { status: 403 }),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify({ id: "u1" }), { status: 200 }))
      .mockResolvedValueOnce(new Response("", { status: 200 }))
      .mockResolvedValueOnce(new Response("not-json", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(api.me()).resolves.toEqual({ id: "u1" });
    expect(await apiFetch<void>("/empty")).toBeUndefined();
    await expect(apiFetch("/bad-json")).rejects.toMatchObject({
      message: "Invalid JSON response from server",
    });
  });

  it("composes abort signals when AbortSignal.timeout and AbortSignal.any exist", async () => {
    const caller = new AbortController().signal;
    const timeoutSpy = vi.fn(() => new AbortController().signal);
    const anySpy = vi.fn((signals: AbortSignal[]) => signals[0]);
    vi.stubGlobal("AbortSignal", {
      timeout: timeoutSpy,
      any: anySpy,
    });

    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);

    await api.getItems({}, caller);
    expect(timeoutSpy).toHaveBeenCalled();
    expect(anySpy).toHaveBeenCalled();
  });

  it("uses extended timeout for FormData bodies via blob export", async () => {
    const timeoutSpy = vi.fn(() => new AbortController().signal);
    vi.stubGlobal("AbortSignal", { timeout: timeoutSpy });

    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(new Blob(["pdf"]), { status: 200 })),
    );

    const form = new FormData();
    form.append("file", new File([new Uint8Array([1])], "x.jpg", { type: "image/jpeg" }));
    await apiFetchBlob("/upload-test", { method: "POST", body: form });
    expect(timeoutSpy).toHaveBeenCalledWith(120_000);
  });
});