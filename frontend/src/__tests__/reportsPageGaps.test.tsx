import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ReportsPage } from "../pages/ReportsPage";
import * as apiModule from "../lib/api";

const fullReport = {
  comparison_label: "Comparison of retail and bid values against cost. Not a sell instruction.",
  sell_comparison: [
    { id: "i1", title: "Priced Silver Round", metal_type: "SILVER", liquidation_vs_cost: "5.00", retail_vs_cost: "20.00", rank_score: "25.00" },
  ],
  metal_allocation: [{ metal_type: "SILVER", fine_troy_oz: "0.9990", melt_value: "30.00" }],
  missing_weight: [{ id: "w1", title: "Unweighed Coin" }],
  premium_gaps: [{ id: "p1", title: "Premium Bullion", kind: "premium", gap: "12.00" }],
  cost_basis_gaps: [{ id: "c1", title: "No Cost Basis Coin" }],
  containers: [{ container: "Unassigned", count: 1, market_value: "40.00" }],
  tax_export_path: "/tax",
  insurance_packet_path: "/insurance",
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

describe("ReportsPage data sections", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("lists missing-weight, premium/under-melt, and cost-basis rows", async () => {
    vi.spyOn(apiModule.api, "getVaultReports").mockResolvedValue(fullReport as never);
    renderReports();
    expect(await screen.findByText("Unweighed Coin")).toBeInTheDocument();
    expect(screen.getByText(/Premium Bullion: premium 12\.00/)).toBeInTheDocument();
    expect(screen.getByText("No Cost Basis Coin")).toBeInTheDocument();
    expect(screen.getByText("Priced Silver Round: retail 20.00 vs cost, bid 5.00 vs cost")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Tax export" })).toHaveAttribute("href", "/tax");
  });

  it("shows an error when the reports cannot be loaded", async () => {
    vi.spyOn(apiModule.api, "getVaultReports").mockRejectedValue(new Error("offline"));
    renderReports();
    expect(await screen.findByText("Reports could not be loaded.")).toBeInTheDocument();
  });
});
