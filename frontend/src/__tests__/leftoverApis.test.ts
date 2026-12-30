import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const apiFetch = vi.fn();
const apiFetchBlob = vi.fn();
vi.mock("../lib/api", async (orig) => {
  const mod = await orig<typeof import("../lib/api")>();
  return {
    ...mod,
    apiFetch: (...a: unknown[]) => apiFetch(...a),
    apiFetchBlob: (...a: unknown[]) => apiFetchBlob(...a),
  };
});

import { developerApi, WEBHOOK_EVENT_OPTIONS } from "../lib/developerApi";
import { emergencyApi } from "../lib/emergencyApi";
import { gradingApi, webNfcSupported } from "../lib/gradingApi";
import { groupGradingApi } from "../lib/groupGradingApi";
import { liquidityApi } from "../lib/liquidityApi";
import { reportsApi } from "../lib/reportsApi";
import { verificationApi } from "../lib/verificationApi";
import {
  saveTextFile,
  syndicationApi,
  triggerArtifactDownload,
} from "../lib/syndicationApi";
import { cacheContainerTag, lookupContainerTag } from "../lib/containerTagOffline";
import { stubAnchorDownload, stubContainerTagsIndexedDB } from "./testIdb";

beforeEach(() => {
  apiFetch.mockReset().mockResolvedValue({});
  apiFetchBlob.mockReset().mockResolvedValue(new Blob(["x"]));
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("liquidityApi", () => {
  it("hits liquidity endpoints with query strings and encoded ids", async () => {
    await liquidityApi.listSkus();
    await liquidityApi.listDeals();
    await liquidityApi.listDeals("ASE 1oz");
    await liquidityApi.listDealers();
    await liquidityApi.listDealers({ state: "TX", postal_code: "75001", specialty: "Bullion" });
    await liquidityApi.createQuote("it/1", "CONSIGNMENT");
    await liquidityApi.listQuotes();
    await liquidityApi.acceptQuote("req/1", "resp/2");

    const calls = apiFetch.mock.calls.map(([path, init]) => [path, init?.method ?? "GET", init?.body]);
    expect(calls).toEqual([
      ["/liquidity/skus", "GET", undefined],
      ["/liquidity/deals", "GET", undefined],
      ["/liquidity/deals?sku=ASE%201oz", "GET", undefined],
      ["/liquidity/dealers", "GET", undefined],
      ["/liquidity/dealers?state=TX&postal_code=75001&specialty=Bullion", "GET", undefined],
      ["/liquidity/quotes", "POST", JSON.stringify({ item_id: "it/1", quote_type: "CONSIGNMENT" })],
      ["/liquidity/quotes", "GET", undefined],
      ["/liquidity/quotes/req%2F1/accept/resp%2F2", "POST", undefined],
    ]);
  });
});

describe("groupGradingApi", () => {
  it("covers batch CRUD and join paths", async () => {
    await groupGradingApi.listBatches();
    await groupGradingApi.createBatch({ title: "Club" });
    await groupGradingApi.join("tok en", { item_id: "i1", declared_value: "100" });
    await groupGradingApi.listEntries("b/1");

    expect(apiFetch.mock.calls.map(([p, i]) => [p, i?.method ?? "GET"])).toEqual([
      ["/group-grading/batches", "GET"],
      ["/group-grading/batches", "POST"],
      ["/group-grading/join/tok%20en", "POST"],
      ["/group-grading/batches/b%2F1/entries", "GET"],
    ]);
  });
});

describe("emergencyApi", () => {
  it("covers beneficiaries, tags, encryption, and public portal", async () => {
    const click = stubAnchorDownload();

    await emergencyApi.listBeneficiaries();
    await emergencyApi.createBeneficiary({ name: "A", email: "a@x.com", waiting_period_days: 14 });
    await emergencyApi.deleteBeneficiary("b/1");
    await emergencyApi.listAccessRequests();
    await emergencyApi.rejectAccessRequest("r/1");
    await emergencyApi.listTags();
    await emergencyApi.createTag({ container_id: "c1", label: "Safe" });
    await emergencyApi.getTag("t/1");
    await emergencyApi.downloadStickerPdf("t/1");
    await emergencyApi.getVaultEncryption();
    await emergencyApi.putVaultEncryption({ enabled: true });
    await emergencyApi.requestAccessPublic("inv/ite");

    expect(click).toHaveBeenCalled();
    const publicCall = apiFetch.mock.calls.find(([path]) =>
      String(path).includes("/public/emergency/request/"),
    );
    expect(publicCall?.[1]).toEqual({ method: "POST", auth: false, workspace: false });
    expect(apiFetchBlob).toHaveBeenCalledWith("/emergency/tags/t%2F1/sticker.pdf");
  });
});

describe("gradingApi", () => {
  it("covers batch lifecycle and blob packing list", async () => {
    await gradingApi.listBatches();
    await gradingApi.createBatch({ service: "PCGS" });
    await gradingApi.setStatus("b1", "SHIPPED", { shipped_date: "2026-12-01" });
    await gradingApi.updateBatch("b1", { notes: "updated" });
    await gradingApi.deleteBatch("b1");
    await gradingApi.addLine("b1", { item_id: "i2", declared_value: "100", grading_fee: "20" });
    await gradingApi.removeLine("b1", "ln/1");
    await gradingApi.returnLine("b1", "ln/1", {
      returned_grade: "MS65",
      returned_cert_number: "123",
    });
    await gradingApi.packingList("b/1");
    await gradingApi.patchVariety("it/1", { variety: "VAM-1" });
    await gradingApi.classifySerial("88888888");
    await gradingApi.resolveNfc("https://pcgs.com/nfc/x");

    expect(apiFetchBlob).toHaveBeenCalledWith("/grading/batches/b%2F1/packing-list");
    expect(webNfcSupported()).toBe(typeof window !== "undefined" && "NDEFReader" in window);
  });
});

describe("reportsApi", () => {
  it("covers profile CRUD and download triggers", async () => {
    const click = stubAnchorDownload();

    await reportsApi.getInsuranceProfile();
    await reportsApi.putInsuranceProfile({ carrier_preset: "CHUBB" });
    await reportsApi.getEstateContacts();
    await reportsApi.putEstateContacts({ spouse_name: "Sam" });
    await reportsApi.downloadInsurancePacket();
    await reportsApi.downloadExecutorGuide();
    await reportsApi.downloadStepUp("2026-01-15");

    expect(click).toHaveBeenCalledTimes(3);
    expect(apiFetchBlob.mock.calls.map(([p, i]) => [p, i?.method])).toEqual([
      ["/reports/insurance-packet", "POST"],
      ["/reports/executor-guide", "POST"],
      ["/reports/step-up-basis", "POST"],
    ]);

  });
});

describe("developerApi", () => {
  it("covers keys, webhooks, accounting, and CDN sync", async () => {
    expect(WEBHOOK_EVENT_OPTIONS).toContain("item.sold");

    await developerApi.listKeys();
    await developerApi.createKey({ name: "Bot", scopes: ["items:read"], rate_limit_rpm: 60 });
    await developerApi.revokeKey("k/1");
    await developerApi.listWebhooks();
    await developerApi.createWebhook({ url: "https://x/hook", events: ["item.created"] });
    await developerApi.deleteWebhook("w/1");
    await developerApi.listDeliveries("w/2");
    await developerApi.listAccounting();
    await developerApi.connectAccounting({
      provider: "QBO",
      access_token: "tok",
      realm_id: "r1",
    });
    await developerApi.syncAccounting("a/1", [{ id: "sale1" }]);
    await developerApi.getCdn();
    await developerApi.upsertCdn({ api_key: "cdn" });
    await developerApi.syncCdn();
    await developerApi.syncCdn([{ sku: "ASE" }]);

    const paths = apiFetch.mock.calls.map(([p]) => p);
    expect(paths).toContain("/developer/api-keys");
    expect(paths).toContain("/integrations/accounting/a%2F1/sync");
    expect(paths).toContain("/integrations/cdn-exchange/sync");
  });
});

describe("verificationApi", () => {
  it("lists and creates verification logs", async () => {
    await verificationApi.list("item/9");
    await verificationApi.create("item/9", { method: "SIGMA", passed: true });
    expect(apiFetch.mock.calls[0][0]).toBe("/catalog/items/item%2F9/verifications");
    expect(apiFetch.mock.calls[1][1]?.method).toBe("POST");
  });
});

describe("syndicationApi", () => {
  it("covers channel export/sync helpers and downloads", async () => {
    const click = stubAnchorDownload();
    const append = vi.spyOn(document.body, "appendChild").mockImplementation((node) => node);
    saveTextFile("hello", "out.csv", "text/csv");
    triggerArtifactDownload("", "skip");
    triggerArtifactDownload("https://files.example/x.csv", "x.csv");
    expect(click).toHaveBeenCalled();

    await syndicationApi.listChannels();
    await syndicationApi.preview({ channel: "WHATNOT_CSV", item_ids: ["i1"] });
    await syndicationApi.export({ channel: "WHATNOT_CSV", item_ids: ["i1"], options: { whatnot_type: "AUCTION" } });
    await syndicationApi.pmsforsale({ item_ids: ["i1"], username: "u/x" });
    await syndicationApi.sync({ channel: "EBAY_API", item_ids: ["i1"], pricing_mode: "FIXED" });
    await syndicationApi.listConnections();
    await syndicationApi.startOAuth("SHOPIFY", "shop.example");

    append.mockRestore();
  });
});

describe("containerTagOffline", () => {
  it("round-trips tags in IndexedDB by id and deep link", async () => {
    stubContainerTagsIndexedDB();
    const tag = {
      id: "tag-uuid-1",
      deep_link: "stackerstash://container/tag-uuid-1",
      label: "Safe #2",
      offline_snapshot: { container_id: "c-99" },
    };
    await cacheContainerTag(tag);
    expect(await lookupContainerTag("tag-uuid-1")).toEqual(tag);
    expect(await lookupContainerTag(tag.deep_link)).toEqual(tag);
    expect(await lookupContainerTag("missing")).toBeNull();
  });

  it("rejects when IndexedDB open or transactions fail", async () => {
    vi.stubGlobal("indexedDB", {
      open: () => {
        const req = {
          error: new Error("open failed"),
          onerror: null as (() => void) | null,
          onsuccess: null as (() => void) | null,
        };
        queueMicrotask(() => req.onerror?.());
        return req;
      },
    });
    await expect(cacheContainerTag({ id: "x", deep_link: "", label: "", offline_snapshot: {} })).rejects.toBeDefined();

    stubContainerTagsIndexedDB();
    vi.stubGlobal("indexedDB", {
      open: () => {
        const db = {
          objectStoreNames: { contains: () => true },
          createObjectStore: vi.fn(),
          close: vi.fn(),
          transaction: () => {
            const tx = {
              error: new DOMException("tx failed", "AbortError"),
              objectStore: () => ({ put: () => ({}) }),
              oncomplete: null as (() => void) | null,
              onerror: null as (() => void) | null,
            };
            queueMicrotask(() => tx.onerror?.());
            return tx;
          },
        };
        const req = {
          result: db,
          onupgradeneeded: null as (() => void) | null,
          onsuccess: null as (() => void) | null,
          onerror: null as (() => void) | null,
        };
        queueMicrotask(() => req.onsuccess?.());
        return req;
      },
    });
    await expect(cacheContainerTag({ id: "y", deep_link: "", label: "", offline_snapshot: {} })).rejects.toBeDefined();

    stubContainerTagsIndexedDB();
    vi.stubGlobal("indexedDB", {
      open: () => {
        const db = {
          objectStoreNames: { contains: () => true },
          createObjectStore: vi.fn(),
          close: vi.fn(),
          transaction: () => ({
            objectStore: () => ({
              get: () => {
                const req = {
                  result: undefined,
                  error: new DOMException("get failed", "AbortError"),
                  onsuccess: null as (() => void) | null,
                  onerror: null as (() => void) | null,
                };
                queueMicrotask(() => req.onerror?.());
                return req;
              },
            }),
            oncomplete: null,
            onerror: null,
          }),
        };
        const req = {
          result: db,
          onupgradeneeded: null as (() => void) | null,
          onsuccess: null as (() => void) | null,
          onerror: null as (() => void) | null,
        };
        queueMicrotask(() => req.onsuccess?.());
        return req;
      },
    });
    await expect(lookupContainerTag("missing-id")).rejects.toThrow();
  });
});