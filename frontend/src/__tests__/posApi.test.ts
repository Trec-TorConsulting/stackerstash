import { beforeEach, describe, expect, it, vi } from "vitest";

const apiFetch = vi.fn();
const apiFetchBlob = vi.fn();
vi.mock("../lib/api", async (orig) => {
  const mod = await orig<typeof import("../lib/api")>();
  return { ...mod, apiFetch: (...a: unknown[]) => apiFetch(...a), apiFetchBlob: (...a: unknown[]) => apiFetchBlob(...a) };
});

import { TENDER_METHODS, posApi } from "../lib/posApi";

beforeEach(() => {
  apiFetch.mockReset().mockResolvedValue({});
  apiFetchBlob.mockReset().mockResolvedValue(new Blob());
});

describe("posApi", () => {
  it("targets the Dealer Pro POS endpoints with the right verbs and bodies", async () => {
    await posApi.getSettings();
    await posApi.updateSettings({ shop_name: "x" });
    await posApi.listTaxRules();
    await posApi.catalog();
    await posApi.lookup("A B&C");
    await posApi.listStaff();
    await posApi.createStaff({ display_name: "Sam", pin: "1234", role: "STAFF" });
    await posApi.updateStaff("s/1", { is_active: false });
    await posApi.verifyPin({ pin: "1234", staff_id: "s1" });
    await posApi.listAudit();
    await posApi.syncTransactions([], "why");
    await posApi.listTransactions();
    await posApi.listTransactions("NEEDS_REVIEW");
    await posApi.listBoards();
    await posApi.createBoard({ title: "t" });
    await posApi.updateBoard("b1", { theme: "light" });
    await posApi.rotateBoardToken("b1");
    await posApi.deleteBoard("b1");
    await posApi.publicBoard("tok/en");

    const calls = apiFetch.mock.calls.map(([path, init]) => [path, init?.method ?? "GET"]);
    expect(calls).toEqual([
      ["/pos/settings/", "GET"],
      ["/pos/settings/", "PUT"],
      ["/pos/tax-rules/", "GET"],
      ["/pos/catalog/", "GET"],
      ["/pos/items/lookup/?code=A%20B%26C", "GET"],
      ["/pos/staff/", "GET"],
      ["/pos/staff/", "POST"],
      ["/pos/staff/s%2F1/", "PATCH"],
      ["/pos/staff/verify-pin/", "POST"],
      ["/pos/audit/", "GET"],
      ["/pos/transactions/sync/", "POST"],
      ["/pos/transactions/", "GET"],
      ["/pos/transactions/?status=NEEDS_REVIEW", "GET"],
      ["/pos/tv-boards/", "GET"],
      ["/pos/tv-boards/", "POST"],
      ["/pos/tv-boards/b1/", "PATCH"],
      ["/pos/tv-boards/b1/rotate-token/", "POST"],
      ["/pos/tv-boards/b1/", "DELETE"],
      ["/pos/tv-board/tok%2Fen/", "GET"],
    ]);
    expect(JSON.parse(apiFetch.mock.calls[10][1].body)).toEqual({ transactions: [], override_reason: "why" });
    // The public feed must never send credentials or a workspace header.
    expect(apiFetch.mock.calls[18][1]).toEqual({ auth: false, workspace: false });
  });

  it("passes the signed staff token header and renders blobs", async () => {
    await posApi.appendAudit({ action: "X" }, "tok");
    expect(apiFetch.mock.calls[0][1].headers).toEqual({ "X-Staff-Token": "tok" });
    await posApi.resolveTransaction("t1", "ok", "tok");
    expect(apiFetch.mock.calls[1][1].headers).toEqual({ "X-Staff-Token": "tok" });
    await posApi.resolveTransaction("t1", "ok");
    expect(apiFetch.mock.calls[2][1].headers).toBeUndefined();
    await posApi.renderLabels({ items: [], size: "SLAB", format: "PDF" });
    expect(apiFetchBlob.mock.calls[0][0]).toBe("/pos/labels/render/");
    await posApi.receiptPdf("t 1");
    expect(apiFetchBlob.mock.calls[1][0]).toBe("/pos/transactions/t%201/receipt/");
    expect(TENDER_METHODS).toContain("ZELLE");
  });
});
