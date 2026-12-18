import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import { ApiError } from "../lib/api";
import * as imageUtils from "../lib/imageUtils";
import { ScanAddPage } from "../pages/ScanAddPage";

const EDITOR_WS: apiModule.UserWorkspace = {
  id: "ws-1",
  name: "Vault",
  slug: "vault",
  default_currency: "USD",
  role: "OWNER",
};

describe("ScanAddPage platform vision allowance", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  function renderScan() {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MemoryRouter initialEntries={["/scan"]}>
            <Routes>
              <Route path="/scan" element={<ScanAddPage activeWorkspace={EDITOR_WS} />} />
            </Routes>
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );
  }

  it("renders remaining platform scan count and upgrade toast on 402", async () => {
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:test");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    vi.spyOn(imageUtils, "normalizeImageFileForUpload").mockImplementation(async (f) => f);
    vi.spyOn(apiModule.api, "getContainers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "getCredentials").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "getBillingStatus").mockResolvedValue({
      tier: "FREE",
      plan_name: "Collector Vault (Free)",
      price_display: "Free",
      source: "DEFAULT",
      status: "ACTIVE",
      enforce_tiers: true,
      max_vaults: 1,
      max_items: 100,
      owned_vault_count: 1,
      active_item_count: 0,
      cancel_at_period_end: false,
      current_period_end: null,
      has_stripe_customer: false,
      checkout_configured: false,
      platform_vision_configured: true,
      platform_vision_enforced: true,
      platform_vision_limit: 10,
      platform_vision_used: 3,
      platform_vision_remaining: 7,
      platform_vision_reset_at: "2026-04-01T00:00:00+00:00",
    });
    vi.spyOn(apiModule.api, "identifyImages").mockRejectedValue(
      new ApiError("Quota exhausted", {
        status: 402,
        code: "PLATFORM_VISION_QUOTA",
        current_usage: 10,
        limit: 10,
        current_tier: "FREE",
        reset_at: "2026-04-01T00:00:00+00:00",
      }),
    );

    renderScan();
    expect(await screen.findByTestId("platform-scans-remaining")).toHaveTextContent(
      /7 platform scans left this month/i,
    );

    const file = new File([new Uint8Array([1, 2, 3])], "coin.jpg", { type: "image/jpeg" });
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.click(await screen.findByRole("button", { name: "Skip Back" }));
    const identifyBtn = await screen.findByRole("button", { name: /Identify with AI/i });
    fireEvent.click(identifyBtn);

    await waitFor(() => {
      expect(screen.getAllByText(/Platform scan allowance used/i).length).toBeGreaterThan(0);
    });
    expect(screen.getAllByText(/upgrade or add a BYOK/i).length).toBeGreaterThan(0);
  });
});
