import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import { formatEnteredWeight } from "../lib/format";

describe("formatEnteredWeight", () => {
  it("returns null when there is no item", () => {
    expect(formatEnteredWeight(null)).toBeNull();
    expect(formatEnteredWeight(undefined)).toBeNull();
  });

  it("returns null when the entered weight is missing or not positive", () => {
    expect(formatEnteredWeight({ weight_value: null, weight_unit: "g" })).toBeNull();
    expect(formatEnteredWeight({ weight_value: "0", weight_unit: "g" })).toBeNull();
  });
});

describe("api.getVaultReports", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("requests the vault reports endpoint", async () => {
    const fetchMock = vi.fn(
      async (_input: RequestInfo | URL, _init?: RequestInit) =>
        new Response(JSON.stringify({ comparison_label: "Comparison" }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const report = await api.getVaultReports();
    expect(report).toEqual({ comparison_label: "Comparison" });
    expect(String(fetchMock.mock.calls[0][0])).toContain("/valuation/reports");
  });
});
