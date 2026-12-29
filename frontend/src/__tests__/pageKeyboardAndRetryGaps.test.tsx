import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import { AdminPortalPage } from "../pages/AdminPortalPage";
import { InviteAcceptPage } from "../pages/InviteAcceptPage";
import { SpecificationsPage } from "../pages/SpecificationsPage";

afterEach(() => vi.restoreAllMocks());

function shell(ui: React.ReactNode, path = "/") {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider>
        <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("SpecificationsPage tab keyboard navigation", () => {
  it("supports arrows, Home, End and ignores other keys", () => {
    shell(<SpecificationsPage />);
    const tabs = screen.getAllByRole("tab");
    const first = tabs[0];
    first.focus();
    fireEvent.keyDown(first, { key: "ArrowRight" });
    expect(screen.getAllByRole("tab")[1]).toHaveAttribute("aria-selected", "true");
    expect(document.activeElement).toBe(screen.getAllByRole("tab")[1]);
    fireEvent.keyDown(screen.getAllByRole("tab")[1], { key: "ArrowLeft" });
    expect(screen.getAllByRole("tab")[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(screen.getAllByRole("tab")[0], { key: "End" });
    const last = screen.getAllByRole("tab").at(-1)!;
    expect(last).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(last, { key: "Home" });
    expect(screen.getAllByRole("tab")[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(screen.getAllByRole("tab")[0], { key: "x" });
    expect(screen.getAllByRole("tab")[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getAllByRole("tab")[2]);
    expect(screen.getAllByRole("tab")[2]).toHaveAttribute("aria-selected", "true");
  });
});

const STAFF: apiModule.AuthUser = {
  id: "a",
  email: "admin@example.com",
  display_name: "Admin",
  is_staff: true,
  is_superuser: false,
  workspace: { id: "w", name: "Admin", slug: "admin", default_currency: "USD", role: "OWNER" },
  workspaces: [],
};

describe("AdminPortalPage keyboard tabs", () => {
  it("moves between tabs with arrow keys", async () => {
    vi.spyOn(apiModule.api, "adminOverview").mockResolvedValue({} as never);
    vi.spyOn(apiModule.api, "adminUsers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "adminWorkspaces").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "adminBillingSettings").mockResolvedValue({
      can_edit: true,
      readiness: {
        stripe_live_mode: null,
        stripe_monthly_tiers_ready: [],
        stripe_annual_tiers_ready: [],
        stripe_checkout_ready: false,
        stripe_webhook_ready: false,
        apple_iap_ready: false,
        google_play_ready: false,
        enforce_tiers: true,
        app_base_url: "https://stackerstash.com",
        webhook_urls: {
          stripe: "https://stackerstash.com/api/v1/billing/webhook",
          apple_asn: "https://stackerstash.com/api/v1/billing/iap/apple-notifications",
          google_rtdn: "https://stackerstash.com/api/v1/billing/iap/google-rtdn",
        },
      },
      settings: [],
    });
    shell(<AdminPortalPage currentUser={STAFF} />);
    const tablist = await screen.findByRole("tablist", { name: "Admin sections" });
    const tabs = screen.getAllByRole("tab");

    fireEvent.keyDown(tablist, { key: "ArrowRight" }); // focus is not on a tab -> ignored
    fireEvent.keyDown(tablist, { key: "Enter" });
    tabs[0].focus();
    fireEvent.keyDown(tablist, { key: "ArrowRight" });
    expect(tabs[1]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(tablist, { key: "ArrowLeft" });
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(tablist, { key: "ArrowLeft" }); // wraps to last tab
    expect(tabs.at(-1)).toHaveAttribute("aria-selected", "true");
  });
});

describe("InviteAcceptPage load failure retry", () => {
  it("offers Retry for server errors", async () => {
    const preview = vi
      .spyOn(apiModule.api, "previewInvite")
      .mockRejectedValueOnce(new apiModule.ApiError("Server exploded", { status: 500 }))
      .mockResolvedValue({
        id: "i",
        workspace_id: "w",
        workspace_name: "Recovered Vault",
        owner_email: "o@e.com",
        invited_by_email: "o@e.com",
        email: "me@e.com",
        role: "VIEWER",
        status: "PENDING",
        expires_at: new Date(Date.now() + 86_400_000).toISOString(),
        is_expired: false,
      });
    shell(
      <Routes>
        <Route path="/invite/:token" element={<InviteAcceptPage currentUser={null} />} />
      </Routes>,
      "/invite/tok",
    );
    expect(await screen.findByText("Server exploded")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Recovered Vault")).toBeInTheDocument();
    await waitFor(() => expect(preview).toHaveBeenCalledTimes(2));
  });
});
