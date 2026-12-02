import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BillingPlansSection } from "../components/settings/BillingPlansSection";
import { ByokCredentialsSection } from "../components/settings/ByokCredentialsSection";
import { VaultSharingSection } from "../components/settings/VaultSharingSection";
import { ToastProvider, useToast } from "../components/ToastProvider";
import { api, type BillingStatus, type PlanInfo } from "../lib/api";

function wrap(ui: ReactNode) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider>{ui}</ToastProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.restoreAllMocks();
});
afterEach(() => {
  vi.useRealTimers();
});

const status = (over: Partial<BillingStatus> = {}): BillingStatus => ({
  tier: "FREE",
  plan_name: "Free",
  price_display: "$0",
  source: "default",
  status: "active",
  enforce_tiers: true,
  max_vaults: 1,
  max_items: 50,
  owned_vault_count: 1,
  active_item_count: 3,
  cancel_at_period_end: false,
  current_period_end: "not-a-date",
  has_stripe_customer: true,
  checkout_configured: true,
  dedicated_instance: null,
  ...over,
});
const plans: PlanInfo[] = [
  { tier: "FREE", name: "Free", monthly_price_cents: 0, price_display: "$0", max_vaults: 1, max_items: 50, dedicated_server: false, summary: "", checkout_enabled: false },
  { tier: "PLUS", name: "Plus", monthly_price_cents: 500, price_display: "$5", max_vaults: 3, max_items: 500, dedicated_server: false, summary: "More", checkout_enabled: true },
];

describe("BillingPlansSection redirect hardening and states", () => {
  it("blocks unexpected checkout/portal URLs and ignores empty ones", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", { ...window.location, assign });
    vi.spyOn(api, "createCheckoutSession")
      .mockResolvedValueOnce({ url: "https://evil.example/pay" } as never)
      .mockResolvedValueOnce({ url: "" } as never)
      .mockResolvedValueOnce({ url: "https://checkout.stripe.com/c/1" } as never);
    vi.spyOn(api, "createPortalSession")
      .mockResolvedValueOnce({ url: "https://evil.example/portal" } as never)
      .mockResolvedValueOnce({ url: "https://billing.stripe.com/p/1" } as never);
    wrap(<BillingPlansSection billingStatus={status()} isLoading={false} isError={false} onRetry={vi.fn()} plans={plans} />);

    fireEvent.click(screen.getByRole("button", { name: "Upgrade to Plus" }));
    expect(await screen.findAllByText("Blocked unexpected checkout redirect URL.")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Upgrade to Plus" }));
    await waitFor(() => expect(api.createCheckoutSession).toHaveBeenCalledTimes(2));
    fireEvent.click(screen.getByRole("button", { name: "Upgrade to Plus" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://checkout.stripe.com/c/1"));

    fireEvent.click(screen.getByRole("button", { name: "Manage Subscription" }));
    await waitFor(() => expect(screen.getAllByText("Blocked unexpected checkout redirect URL.").length).toBeGreaterThan(0));
    fireEvent.click(screen.getByRole("button", { name: "Manage Subscription" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://billing.stripe.com/p/1"));
    vi.unstubAllGlobals();
  });

  it("retries on error and renders nothing without status", () => {
    const onRetry = vi.fn();
    const invalidate = vi.spyOn(QueryClient.prototype, "invalidateQueries").mockResolvedValue(undefined);
    const { unmount } = wrap(
      <BillingPlansSection isLoading={false} isError error={new Error("down")} onRetry={onRetry} plans={[]} />,
    );
    expect(screen.getByText("down")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(onRetry).toHaveBeenCalled();
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ["billing-plans"] });
    unmount();
    const { container } = wrap(<BillingPlansSection isLoading={false} isError={false} onRetry={vi.fn()} plans={[]} />);
    expect(container.querySelector("section")).toBeNull();
  });
});

describe("ByokCredentialsSection load errors", () => {
  it("shows the failure and retries", async () => {
    const spy = vi.spyOn(api, "getCredentials").mockRejectedValue(new Error("creds down"));
    wrap(<ByokCredentialsSection activeWorkspaceId="w" isOwner isSharedActive={false} showOllama={false} onNotice={vi.fn()} />);
    expect(await screen.findByText("creds down")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(spy.mock.calls.length).toBeGreaterThan(1));
  });

  it("removes a stored key after confirmation, handling cancel", async () => {
    vi.spyOn(api, "getCredentials").mockResolvedValue([
      { provider: "PSA_API_TOKEN", label: "PSA", is_configured: true, masked_hint: "••1234", updated_at: null },
    ] as never);
    const del = vi.spyOn(api, "deleteCredential").mockResolvedValue(undefined as never);
    const notice = vi.fn();
    wrap(<ByokCredentialsSection activeWorkspaceId="w" isOwner isSharedActive={false} showOllama={false} onNotice={notice} />);
    const remove = await screen.findByRole("button", { name: /remove|delete|clear/i });
    fireEvent.click(remove);
    fireEvent.click(await screen.findByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: /remove|delete|clear/i }));
    fireEvent.click(await screen.findByRole("button", { name: "Remove Key" }));
    await waitFor(() => expect(del).toHaveBeenCalledWith("PSA_API_TOKEN"));
    await waitFor(() => expect(notice).toHaveBeenCalledWith("Credential removed."));
  });
});

describe("VaultSharingSection retries", () => {
  it("retries failed owner and member loads", async () => {
    const members = vi.spyOn(api, "listWorkspaceMembers").mockRejectedValue(new Error("members down"));
    const invites = vi.spyOn(api, "listWorkspaceInvites").mockRejectedValue(new Error("invites down"));
    const { unmount } = wrap(
      <VaultSharingSection activeWorkspaceId="w" activeRole="OWNER" isOwner isSharedActive={false} />,
    );
    expect(await screen.findByText(/members down|invites down/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(members.mock.calls.length).toBeGreaterThan(1));
    expect(invites.mock.calls.length).toBeGreaterThan(1);
    unmount();

    members.mockClear();
    wrap(
      <VaultSharingSection
        activeWorkspaceId="w"
        activeRole="VIEWER"
        isOwner={false}
        isSharedActive
        activeWorkspaceObj={{ id: "w", name: "Shared", slug: "s", default_currency: "USD", role: "VIEWER" } as never}
      />,
    );
    expect(await screen.findByText("members down")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(members.mock.calls.length).toBeGreaterThan(1));
  });
});

describe("ToastProvider pause behaviour", () => {
  function Pusher() {
    const toast = useToast();
    return (
      <>
        <button onClick={() => toast.info("hello")}>info</button>
        <button onClick={() => { for (let i = 0; i < 6; i += 1) toast.success(`m${i}`); }}>many</button>
        <button onClick={() => toast.pushToast("")}>blank</button>
      </>
    );
  }

  it("pauses auto-dismiss while hovered/focused and resumes afterwards", () => {
    vi.useFakeTimers();
    const { container } = wrap(<Pusher />);
    fireEvent.click(screen.getByText("info"));
    expect(screen.getByText("hello")).toBeInTheDocument();
    const region = container.querySelector("div.fixed") as HTMLElement;

    fireEvent.mouseEnter(region);
    act(() => { vi.advanceTimersByTime(10_000); });
    expect(screen.getByText("hello")).toBeInTheDocument();
    fireEvent.mouseLeave(region);
    act(() => { vi.advanceTimersByTime(5_000); });
    expect(screen.queryByText("hello")).toBeNull();

    fireEvent.click(screen.getByText("info"));
    fireEvent.focus(region);
    fireEvent.click(screen.getByText("info")); // pushed while paused: no timer yet
    act(() => { vi.advanceTimersByTime(10_000); });
    expect(screen.getAllByText("hello")).toHaveLength(2);
    fireEvent.blur(region);
    act(() => { vi.advanceTimersByTime(5_000); });
    expect(screen.queryByText("hello")).toBeNull();
  });

  it("caps the stack, ignores blanks, and dismisses manually", () => {
    vi.useFakeTimers();
    wrap(<Pusher />);
    fireEvent.click(screen.getByText("blank"));
    fireEvent.click(screen.getByText("many"));
    expect(screen.queryByText("m0")).toBeNull();
    expect(screen.getByText("m5")).toBeInTheDocument();
    fireEvent.click(screen.getAllByLabelText("Dismiss notification")[0]);
    expect(screen.queryByText("m2")).toBeNull();
    act(() => { vi.advanceTimersByTime(5_000); });
    expect(screen.queryByText("m5")).toBeNull();
  });
});
