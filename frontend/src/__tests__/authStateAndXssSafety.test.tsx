import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import {
  api,
  encodePathSegment,
  getActiveWorkspaceId,
  getWorkspaceRole,
  setActiveWorkspaceId,
  setAuthToken,
  type AuthUser,
  type BillingStatus,
  type PortfolioSummary,
} from "../lib/api";
import { getSafeNextPath, sanitizeExternalUrl } from "../lib/urlSafety";
import { WorkspaceProvider } from "../lib/workspaceContext";
import { DashboardPage } from "../pages/DashboardPage";
import { SettingsPage } from "../pages/SettingsPage";

const OWNER_USER: AuthUser = {
  id: "u1",
  email: "owner@example.com",
  display_name: "Owner",
  is_staff: false,
  is_superuser: false,
  workspace: {
    id: "ws-1",
    name: "Primary Safe",
    slug: "primary",
    default_currency: "USD",
    role: "OWNER",
    is_default: true,
    is_shared: false,
  },
  workspaces: [],
};

function renderWithApp(ui: React.ReactNode, initialEntries = ["/"]) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <ToastProvider>
      <QueryClientProvider client={qc}>
        <WorkspaceProvider value={OWNER_USER.workspace}>
          <MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>
        </WorkspaceProvider>
      </QueryClientProvider>
    </ToastProvider>,
  );
}

describe("Auth State, XSS/URL Safety, and Spot Throttling", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    setAuthToken(null);
    setActiveWorkspaceId(null);
  });

  it("validates external URLs and internal next paths safely", () => {
    expect(sanitizeExternalUrl("javascript:alert(1)")).toBeNull();
    expect(sanitizeExternalUrl("data:text/html,<script>alert(1)</script>")).toBeNull();
    expect(sanitizeExternalUrl("https://evil.com\\@stripe.com")).toBeNull();
    expect(sanitizeExternalUrl("https://evil.com/pay", ["checkout.stripe.com"])).toBeNull();
    expect(sanitizeExternalUrl("http://checkout.stripe.com/c/123", ["checkout.stripe.com"])).toBeNull();
    expect(
      sanitizeExternalUrl("https://checkout.stripe.com/c/pay_123", ["checkout.stripe.com"]),
    ).toBe("https://checkout.stripe.com/c/pay_123");
    expect(sanitizeExternalUrl("https://www.tcgplayer.com/product/123", ["tcgplayer.com"])).toBe(
      "https://www.tcgplayer.com/product/123",
    );

    expect(getSafeNextPath("//evil.com")).toBeNull();
    expect(getSafeNextPath("/\\evil.com")).toBeNull();
    expect(getSafeNextPath("/login")).toBeNull();
    expect(getSafeNextPath("/register")).toBeNull();
    expect(getSafeNextPath("/collection?view=grid")).toBe("/collection?view=grid");
  });

  it("rejects traversal segments in encodePathSegment and fails closed in getWorkspaceRole", () => {
    expect(() => encodePathSegment("")).toThrow();
    expect(() => encodePathSegment(".")).toThrow();
    expect(() => encodePathSegment("..")).toThrow();
    expect(encodePathSegment("ws/1?x=2")).toBe("ws%2F1%3Fx%3D2");

    expect(getWorkspaceRole(null)).toBe("VIEWER");
    expect(getWorkspaceRole(undefined)).toBe("VIEWER");
    expect(getWorkspaceRole({})).toBe("VIEWER");
    expect(getWorkspaceRole({ is_shared: false })).toBe("VIEWER");
    expect(getWorkspaceRole({ role: "OWNER" })).toBe("OWNER");
    expect(getWorkspaceRole({ role: "EDITOR" })).toBe("EDITOR");
  });

  it("preserves activeWorkspaceId on generic 403 and clears only on workspace revocation codes", async () => {
    setAuthToken("tok-1");
    setActiveWorkspaceId("ws-active");

    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce({
          ok: false,
          status: 403,
          json: async () => ({ detail: "Forbidden", code: "PERMISSION_DENIED" }),
        })
        .mockResolvedValueOnce({
          ok: false,
          status: 403,
          json: async () => ({ detail: "Revoked", code: "WORKSPACE_ACCESS_REVOKED" }),
        }),
    );

    await expect(api.getSummary()).rejects.toThrow("Forbidden");
    expect(getActiveWorkspaceId()).toBe("ws-active");

    await expect(api.getSummary()).rejects.toThrow("Revoked");
    expect(getActiveWorkspaceId()).toBeNull();
  });

  it("reconciles Stripe checkout return and renders past_due / cancel_at_period_end banners", async () => {
    const billingMock: BillingStatus = {
      tier: "PLUS",
      plan_name: "Plus",
      price_display: "$9.99/mo",
      source: "STRIPE",
      status: "past_due",
      enforce_tiers: true,
      max_vaults: 10,
      max_items: null,
      owned_vault_count: 1,
      active_item_count: 5,
      cancel_at_period_end: true,
      current_period_end: "2027-01-15T00:00:00Z",
      has_stripe_customer: true,
      checkout_configured: true,
      dedicated_instance: null,
    };

    const getBillingSpy = vi.spyOn(api, "getBillingStatus").mockResolvedValue(billingMock);
    vi.spyOn(api, "me").mockResolvedValue(OWNER_USER);
    vi.spyOn(api, "getWorkspaces").mockResolvedValue([OWNER_USER.workspace]);
    vi.spyOn(api, "getWorkspaceSettings").mockResolvedValue({
      ...OWNER_USER.workspace,
      auto_sort_enabled: true,
    });
    vi.spyOn(api, "getPlans").mockResolvedValue([]);
    vi.spyOn(api, "getCredentials").mockResolvedValue([]);
    vi.spyOn(api, "listWorkspaceMembers").mockResolvedValue([]);
    vi.spyOn(api, "listWorkspaceInvites").mockResolvedValue([]);

    renderWithApp(<SettingsPage currentUser={OWNER_USER} />, [
      "/settings?tab=billing&checkout=success",
    ]);

    expect(await screen.findByText(/Payment past due/i)).toBeInTheDocument();
    expect(screen.getByText(/Subscription scheduled to cancel/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(getBillingSpy).toHaveBeenCalled();
    });
  });

  it("does not call refreshSpots on DashboardPage mount and displays realized_pnl", async () => {
    const summary: PortfolioSummary = {
      total_items: 2,
      unique_entries: 2,
      total_market_value: "900.00",
      total_melt_value: "800.00",
      total_cost_basis: "1000.00",
      unrealized_pnl: "-100.00",
      realized_pnl: "250.00",
      gold_silver_ratio: "85.0",
      spot_prices: { GOLD: "2500.00", SILVER: "30.00" },
      metal_breakdown: [],
      category_breakdown: [],
      top_valuable_items: [],
    };

    vi.spyOn(api, "getSummary").mockResolvedValue(summary);
    const refreshSpy = vi.spyOn(api, "refreshSpots").mockResolvedValue({ GOLD: "2505.00" });

    renderWithApp(<DashboardPage activeWorkspace={OWNER_USER.workspace} />);

    expect(await screen.findByText("Portfolio Overview")).toBeInTheDocument();
    expect(screen.getByText(/Realized:/i)).toBeInTheDocument();
    expect(refreshSpy).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Refresh live spot prices" }));
    await waitFor(() => {
      expect(refreshSpy).toHaveBeenCalledTimes(1);
    });
  });
});
