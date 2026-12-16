import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Layout } from "../components/Layout";
import * as apiModule from "../lib/api";
import { ReportsPage } from "../pages/ReportsPage";

const viewer: apiModule.AuthUser = {
  id: "u-view",
  email: "viewer@example.com",
  display_name: "Viewer",
  is_staff: false,
  is_superuser: false,
  workspace: {
    id: "ws-1",
    name: "Shared",
    slug: "shared",
    default_currency: "USD",
    role: "VIEWER",
  },
  workspaces: [],
};

const report = {
  comparison_label: "This is a comparison, not a sell instruction.",
  sell_comparison: [
    {
      id: "1",
      title: "Priced Silver Round",
      metal_type: "SILVER",
      liquidation_vs_cost: "5.00",
      retail_vs_cost: "20.00",
      rank_score: "25.00",
    },
  ],
  metal_allocation: [{ metal_type: "SILVER", fine_troy_oz: "0.9990", melt_value: "30.00" }],
  missing_weight: [],
  premium_gaps: [],
  cost_basis_gaps: [],
  containers: [{ container: "Unassigned", count: 1, market_value: "40.00" }],
  tax_export_path: "/tax",
  insurance_packet_path: "/insurance",
  collection_completeness: {
    started_count: 1,
    unknown_set_keys: [],
    collections: [
      {
        set_key: "lincoln-wheat-cents",
        name: "Lincoln Wheat Cents",
        owned: 2,
        total: 5,
        progress: 0.4,
        missing: [{ slot_key: "1909-s", label: "1909-S" }],
        status: "partial",
      },
    ],
  },
};

describe("Reports page", () => {
  beforeEach(() => {
    vi.spyOn(apiModule.api, "listPendingInvites").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "getVaultReports").mockResolvedValue(report);
  });

  it("is linked for a viewer and labels the comparison as not a sell instruction", async () => {
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={["/reports"]}>
          <Routes>
            <Route element={<Layout user={viewer} onLogout={vi.fn()} onSwitchWorkspace={vi.fn()} />}>
              <Route path="/reports" element={<ReportsPage />} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByRole("link", { name: "Reports" })).toHaveAttribute("href", "/reports");
    expect(await screen.findByTestId("comparison-label")).toHaveTextContent("not a sell instruction");
    expect(screen.getByRole("link", { name: "Tax export" })).toHaveAttribute("href", "/tax");
    expect(screen.getByRole("link", { name: "Insurance packet" })).toHaveAttribute("href", "/insurance");
  });

  it("renders collection completeness when present", async () => {
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={["/reports"]}>
          <Routes>
            <Route path="/reports" element={<ReportsPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByTestId("collection-completeness")).toBeInTheDocument();
    expect(screen.getByText(/Lincoln Wheat Cents/i)).toBeInTheDocument();
    expect(screen.getByText(/Missing: 1909-S/i)).toBeInTheDocument();
  });

  it("hides collection completeness when omitted (toggle off)", async () => {
    const { collection_completeness: _omit, ...without } = report;
    vi.spyOn(apiModule.api, "getVaultReports").mockResolvedValue(without);
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={["/reports"]}>
          <Routes>
            <Route path="/reports" element={<ReportsPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByTestId("comparison-label")).toBeInTheDocument();
    expect(screen.queryByTestId("collection-completeness")).not.toBeInTheDocument();
  });
});
