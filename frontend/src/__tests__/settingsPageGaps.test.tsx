import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import { SettingsPage } from "../pages/SettingsPage";

const USER: apiModule.AuthUser = {
  id: "u1",
  email: "owner@example.com",
  display_name: "Owner",
  is_staff: false,
  is_superuser: false,
  workspace: {
    id: "ws-1",
    name: "Primary",
    slug: "primary",
    default_currency: "USD",
    role: "OWNER",
    is_default: true,
    is_shared: false,
  },
  workspaces: [],
};

const billing = (over: Partial<apiModule.BillingStatus> = {}) =>
  ({
    tier: "FREE",
    plan_name: "Free",
    price_display: "$0",
    source: "default",
    status: "ACTIVE",
    enforce_tiers: true,
    max_vaults: 1,
    max_items: 50,
    owned_vault_count: 1,
    active_item_count: 1,
    cancel_at_period_end: false,
    current_period_end: null,
    has_stripe_customer: false,
    checkout_configured: true,
    dedicated_instance: null,
    ...over,
  }) as apiModule.BillingStatus;

function mount(search: string, props: Partial<React.ComponentProps<typeof SettingsPage>> = {}) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider>
        <MemoryRouter initialEntries={[`/settings${search}`]}>
          <SettingsPage currentUser={USER} {...props} />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.restoreAllMocks();
  vi.spyOn(apiModule.api, "getWorkspaces").mockResolvedValue([USER.workspace]);
  vi.spyOn(apiModule.api, "getWorkspaceSettings").mockResolvedValue(USER.workspace as never);
  vi.spyOn(apiModule.api, "getPlans").mockResolvedValue([]);
  vi.spyOn(apiModule.api, "getBillingStatus").mockResolvedValue(billing());
  vi.spyOn(apiModule.api, "getCredentials").mockResolvedValue([]);
  vi.spyOn(apiModule.api, "listWorkspaceMembers").mockResolvedValue([]);
  vi.spyOn(apiModule.api, "listWorkspaceInvites").mockResolvedValue([]);
  vi.spyOn(apiModule.api, "me").mockResolvedValue(USER);
});
afterEach(() => vi.useRealTimers());

describe("SettingsPage checkout return handling", () => {
  it("acknowledges a canceled checkout", async () => {
    mount("?checkout=canceled");
    expect(await screen.findByText("Checkout was canceled. No charges were made.")).toBeInTheDocument();
  });

  it("reconciles immediately when the subscription is already active", async () => {
    vi.spyOn(apiModule.api, "getBillingStatus").mockResolvedValue(billing({ tier: "PLUS", status: "active" }));
    const onUserUpdated = vi.fn();
    mount("?checkout=success", { onUserUpdated });
    expect(await screen.findByText("Subscription status updated.")).toBeInTheDocument();
    expect(onUserUpdated).toHaveBeenCalledWith(USER);
  });

  it("keeps polling (even through errors) when the subscription is not active yet", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const status = vi
      .spyOn(apiModule.api, "getBillingStatus")
      .mockResolvedValueOnce(billing())
      .mockRejectedValueOnce(new Error("flaky"))
      .mockResolvedValue(billing());
    mount("?checkout=success");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(4000);
    });
    expect(await screen.findByText("Subscription status updated.")).toBeInTheDocument();
    expect(status.mock.calls.length).toBeGreaterThanOrEqual(4);
  });

  it("stops polling when the page unmounts", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const status = vi.spyOn(apiModule.api, "getBillingStatus").mockResolvedValue(billing());
    const view = mount("?checkout=success");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(50);
    });
    view.unmount();
    const calls = status.mock.calls.length;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(status.mock.calls.length).toBe(calls);
  });

  it("abandons polling when unmounted while a status request is in flight", async () => {
    let resolveStatus!: (v: apiModule.BillingStatus) => void;
    const status = vi
      .spyOn(apiModule.api, "getBillingStatus")
      .mockImplementationOnce(() => Promise.resolve(billing()))
      .mockImplementation(() => new Promise((r) => { resolveStatus = r; }));
    const view = mount("?checkout=success");
    await waitFor(() => expect(status.mock.calls.length).toBeGreaterThanOrEqual(2));
    view.unmount();
    await act(async () => resolveStatus(billing()));
    const calls = status.mock.calls.length;
    await new Promise((r) => setTimeout(r, 700));
    expect(status.mock.calls.length).toBe(calls);
  });

  it("tolerates missing billing/me helpers during reconciliation", async () => {
    vi.spyOn(apiModule.api, "getBillingStatus").mockResolvedValue(billing({ tier: "PLUS" }));
    vi.spyOn(apiModule.api, "me").mockResolvedValue(null as never);
    mount("?checkout=success");
    expect(await screen.findByText("Subscription status updated.")).toBeInTheDocument();
  });
});

describe("SettingsPage tabs and retries", () => {
  it("navigates tabs with the arrow keys", async () => {
    mount("");
    const tablist = await screen.findByRole("tablist", { name: "Settings sections" });
    const tabs = screen.getAllByRole("tab");
    fireEvent.keyDown(tablist, { key: "ArrowRight" }); // focus outside -> ignored
    fireEvent.keyDown(tablist, { key: "a" });
    tabs[0].focus();
    fireEvent.keyDown(tablist, { key: "ArrowRight" });
    expect(tabs[1]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(tablist, { key: "ArrowLeft" });
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
    fireEvent.keyDown(tablist, { key: "ArrowLeft" });
    expect(tabs.at(-1)).toHaveAttribute("aria-selected", "true");
  });

  it("opens Billing & Plans when navigated with #billing hash", async () => {
    mount("#billing");
    expect(await screen.findByRole("tab", { name: /Billing & Plans/i })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(await screen.findByText("Plan & Billing")).toBeInTheDocument();
  });

  it("retries failed billing, vault and profile loads", async () => {
    const billingSpy = vi.spyOn(apiModule.api, "getBillingStatus").mockRejectedValue(new Error("billing down"));
    const vaultsSpy = vi.spyOn(apiModule.api, "getWorkspaces").mockRejectedValue(new Error("vaults down"));
    const meSpy = vi.spyOn(apiModule.api, "me").mockRejectedValue(new Error("profile down"));
    mount("", { currentUser: undefined });
    expect(await screen.findByText("profile down")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    fireEvent.click(screen.getByRole("tab", { name: /Vaults & Sharing/i }));
    expect(await screen.findByText("vaults down")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    fireEvent.click(screen.getByRole("tab", { name: /Billing & Plans/i }));
    expect(await screen.findByText("billing down")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    await waitFor(() => {
      expect(billingSpy.mock.calls.length).toBeGreaterThan(1);
      expect(vaultsSpy.mock.calls.length).toBeGreaterThan(1);
      expect(meSpy.mock.calls.length).toBeGreaterThan(1);
    });
  });
});
