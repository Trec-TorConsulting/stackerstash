import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as apiModule from "../lib/api";
import {
  buildReportsCsv,
  computeReportSummary,
  downloadReportsCsv,
  formatMetalLabel,
  formatOz,
  formatSignedUsd,
  formatUsd,
  metalColorClass,
  parseNum,
} from "../lib/reportsView";
import { ReportsPage } from "../pages/ReportsPage";

const fullReport: apiModule.VaultReports = {
  comparison_label: "Comparison of retail and bid values against cost. Not a sell instruction.",
  sell_comparison: [
    {
      id: "i1",
      title: "Priced Silver Round",
      metal_type: "SILVER",
      liquidation_vs_cost: "5.00",
      retail_vs_cost: "20.00",
      liquidation_vs_avg_cost: "-2.50",
      retail_vs_avg_cost: "10.00",
      rank_score: "25.00",
    },
    {
      id: "i2",
      title: "Flat Gold Coin",
      metal_type: "GOLD",
      liquidation_vs_cost: "-10.00",
      retail_vs_cost: "0.00",
      rank_score: "-10.00",
    },
  ],
  metal_allocation: [
    { metal_type: "SILVER", fine_troy_oz: "0.9990", melt_value: "30.00" },
    { metal_type: "GOLD", fine_troy_oz: "1.0000", melt_value: "2700.00" },
    { metal_type: "COPPER", fine_troy_oz: "16.0000", melt_value: "5.00" },
  ],
  missing_weight: [{ id: "w1", title: "Unweighed Coin", metal_type: "GOLD" }],
  premium_gaps: [
    { id: "p1", title: "Premium Bullion", kind: "premium", gap: "12.00" },
    { id: "p2", title: "Discount Bar", kind: "under_melt", gap: "-8.50" },
  ],
  cost_basis_gaps: [{ id: "c1", title: "No Cost Basis Coin" }],
  containers: [
    { container: "Home Safe", count: 2, market_value: "2800.00" },
    { container: "Unassigned", count: 1, market_value: "40.00" },
  ],
  tax_export_path: "/tax",
  insurance_packet_path: "/insurance",
  collection_completeness: {
    started_count: 1,
    unknown_set_keys: [],
    collections: [
      {
        set_key: "lincoln-wheat",
        name: "Lincoln Wheat",
        owned: 1,
        total: 10,
        progress: 0.1,
        status: "unknown_gaps",
        missing: Array.from({ length: 9 }, (_, i) => ({ slot_key: `s${i}`, label: `Slot ${i + 1}` })),
      },
      {
        set_key: "morgan-set",
        name: "Morgan Set",
        owned: 0,
        total: 0,
        progress: 0,
        status: "catalog_limited",
        missing: [],
      },
    ],
  },
  vault_review: {
    last_reviewed_at: "2026-12-22T05:00:00Z",
    last_kb_synced_at: "2026-12-22T04:45:00Z",
    latest_run: {
      trigger: "DAILY_REVIEW",
      completed_at: "2026-12-22T05:00:00Z",
      items_scanned: 10,
      items_updated: 2,
      items_skipped_locked: 1,
      photos_scanned: 4,
      photos_cleaned: 1,
      photos_flagged: 1,
    },
    actionable_flags: [
      { item_id: "i1", title: "", flag_type: "glare_or_blur", detail: "Photo glare detected" },
    ],
  },
};

const emptyReport: apiModule.VaultReports = {
  comparison_label: "This is a comparison, not a sell instruction.",
  sell_comparison: [],
  metal_allocation: [],
  missing_weight: [],
  premium_gaps: [],
  cost_basis_gaps: [],
  containers: [],
  tax_export_path: "/tax",
  insurance_packet_path: "/insurance",
  collection_completeness: {
    started_count: 0,
    unknown_set_keys: [],
    collections: [],
  },
};

function renderReports() {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter>
        <ReportsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("reportsView helpers", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("formats numbers, metals, colors, summaries, and CSV output", () => {
    expect(parseNum(null)).toBe(0);
    expect(parseNum("")).toBe(0);
    expect(parseNum("abc")).toBe(0);
    expect(parseNum(12.5)).toBe(12.5);
    expect(formatUsd(-0)).toBe("$0.00");
    expect(formatUsd("1234.5")).toBe("$1,234.50");
    expect(formatSignedUsd("20")).toBe("+$20.00");
    expect(formatSignedUsd("-5.25")).toBe("-$5.25");
    expect(formatSignedUsd("0")).toBe("$0.00");
    expect(formatOz("0.9990")).toBe("0.999 ozt");
    expect(formatOz("10.0000")).toBe("10.00 ozt");
    expect(formatMetalLabel("GOLD")).toBe("Gold");
    expect(formatMetalLabel("rhodium")).toBe("Rhodium");
    expect(formatMetalLabel("")).toBe("Other");
    expect(metalColorClass("PLATINUM").bar).toContain("sky");
    expect(metalColorClass("OTHER").bar).toContain("emerald");

    const summary = computeReportSummary(fullReport);
    expect(summary.totalVaultValue).toBeCloseTo(2840);
    expect(summary.totalItemCount).toBe(3);
    expect(summary.aboveCostRetailCount).toBe(1);
    expect(summary.aboveCostBidCount).toBe(1);
    expect(summary.premiumCount).toBe(1);
    expect(summary.underMeltCount).toBe(1);
    expect(summary.totalGapCount).toBe(4);

    const emptySummary = computeReportSummary(emptyReport);
    expect(emptySummary.totalGapCount).toBe(0);

    const csv = buildReportsCsv({
      ...fullReport,
      sell_comparison: [
        ...fullReport.sell_comparison,
        {
          id: "i3",
          title: 'Item, "Quoted"',
          metal_type: "SILVER",
          liquidation_vs_cost: "1.00",
          retail_vs_cost: "2.00",
          rank_score: "3.00",
        },
      ],
    });
    expect(csv).toContain('"Item, ""Quoted"""');
    expect(csv).toContain("Metal Allocation,Gold,GOLD");

    const revoke = vi.fn();
    vi.stubGlobal("URL", { createObjectURL: () => "blob:csv", revokeObjectURL: revoke });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    downloadReportsCsv(fullReport);
    expect(click).toHaveBeenCalled();
    expect(revoke).toHaveBeenCalledWith("blob:csv");
  });
});

describe("ReportsPage data sections", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders KPIs, structured tables, clickable links, filters, search, and exports", async () => {
    vi.spyOn(apiModule.api, "getVaultReports").mockResolvedValue(fullReport);
    const printSpy = vi.spyOn(window, "print").mockImplementation(() => {});
    const revoke = vi.fn();
    vi.stubGlobal("URL", { createObjectURL: () => "blob:csv", revokeObjectURL: revoke });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    renderReports();
    expect(await screen.findByText("Vault Reports & Analytics")).toBeInTheDocument();
    expect(screen.getByText("$2,840.00")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Priced Silver Round" })).toHaveAttribute("href", "/items/i1");
    expect(screen.getByRole("link", { name: "Unweighed Coin" })).toHaveAttribute("href", "/items/w1");
    expect(screen.getByRole("link", { name: "No Cost Basis Coin" })).toHaveAttribute("href", "/items/c1");
    expect(screen.getByRole("link", { name: "Tax export" })).toHaveAttribute("href", "/tax");
    expect(screen.getByRole("link", { name: "Insurance packet" })).toHaveAttribute("href", "/insurance");
    expect(screen.getByText("+$20.00")).toBeInTheDocument();
    expect(screen.getByText("+$5.00")).toBeInTheDocument();
    expect(screen.getByText("+$10.00 / -$2.50")).toBeInTheDocument();
    expect(screen.getByText(/Checklist unknown/i)).toBeInTheDocument();
    expect(screen.getByText(/Catalog coverage is limited/i)).toBeInTheDocument();
    expect(screen.getByText(/Slot 8…/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "i1" })).toHaveAttribute("href", "/items/i1");

    // Export CSV & Print
    fireEvent.click(screen.getByRole("button", { name: /Export CSV/i }));
    expect(click).toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: /Print \/ PDF/i }));
    expect(printSpy).toHaveBeenCalled();

    // Premium/Under-melt filter pills
    fireEvent.click(screen.getByRole("button", { name: /Under Melt \(1\)/i }));
    expect(screen.getByText("Discount Bar")).toBeInTheDocument();
    expect(screen.queryByText("Premium Bullion")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Premium \(1\)/i }));
    expect(screen.getByText("Premium Bullion")).toBeInTheDocument();

    // Section tabs & search filter
    fireEvent.click(screen.getByRole("tab", { name: "Collections" }));
    expect(screen.getByTestId("collection-completeness")).toBeInTheDocument();
    expect(screen.queryByText("Market vs. Cost Comparison")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "All Sections" }));

    fireEvent.change(screen.getByLabelText("Filter report items"), { target: { value: "Discount" } });
    expect(screen.getByText("No items match this melt-spread filter.")).toBeInTheDocument();
  });

  it("handles empty vault state and >15 sell comparison preview toggle", async () => {
    vi.spyOn(apiModule.api, "getVaultReports").mockResolvedValue(emptyReport);
    const { unmount } = renderReports();
    expect(await screen.findByText("All clear")).toBeInTheDocument();
    expect(screen.getByText(/No weighted bullion items match/)).toBeInTheDocument();
    expect(screen.getByText(/No storage containers match/)).toBeInTheDocument();
    expect(screen.getByText(/Every metal item has a recorded fine weight/)).toBeInTheDocument();
    expect(screen.getByText(/Every owned item has a recorded purchase price/)).toBeInTheDocument();
    expect(screen.getByText(/No started collections yet/)).toBeInTheDocument();
    unmount();

    const manySell = Array.from({ length: 18 }, (_, i) => ({
      id: `s${i}`,
      title: `Coin ${i + 1}`,
      metal_type: "SILVER",
      liquidation_vs_cost: "1.00",
      retail_vs_cost: "2.00",
      rank_score: String(18 - i),
    }));
    vi.spyOn(apiModule.api, "getVaultReports").mockResolvedValue({ ...emptyReport, sell_comparison: manySell });
    renderReports();
    expect(await screen.findByRole("button", { name: "Show all 18 items" })).toBeInTheDocument();
    expect(screen.queryByText("Coin 18")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show all 18 items" }));
    expect(screen.getByText("Coin 18")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show fewer" }));
    expect(screen.queryByText("Coin 18")).not.toBeInTheDocument();
  });

  it("shows an error when the reports cannot be loaded", async () => {
    vi.spyOn(apiModule.api, "getVaultReports").mockRejectedValue(new Error("offline"));
    renderReports();
    expect(await screen.findByText("Reports could not be loaded.")).toBeInTheDocument();
  });
});
