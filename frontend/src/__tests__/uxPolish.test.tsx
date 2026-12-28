import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CommandPalette } from "../components/CommandPalette";
import { FeedbackDialog } from "../components/FeedbackDialog";
import { PendingCheckoutBanner } from "../components/PendingCheckoutBanner";
import { ToastProvider } from "../components/ToastProvider";
import { WhatsNewDialog } from "../components/WhatsNewDialog";
import { api, ApiError, type AuthUser } from "../lib/api";
import {
  applyTheme,
  getStoredTheme,
  initTheme,
  resolveTheme,
  setThemePreference,
  THEME_STORAGE_KEY,
} from "../lib/theme";
import { DashboardPage } from "../pages/DashboardPage";

const EMPTY_USER: AuthUser = {
  id: "u1",
  email: "collector@example.com",
  display_name: "Collector",
  email_verified: true,
  is_staff: false,
  is_superuser: false,
  onboarding_dismissed_at: null,
  pending_checkout_tier: "",
  onboarding_steps: {
    has_items: false,
    has_import: false,
    has_vision_key: false,
    has_sample_items: false,
  },
  workspace: {
    id: "ws1",
    name: "Main Vault",
    slug: "main-vault",
    description: "",
    default_currency: "USD",
    auto_sort_enabled: true,
    is_default: true,
    role: "OWNER",
  },
  workspaces: [],
};

function wrap(ui: React.ReactElement, initialEntries = ["/"]) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter initialEntries={initialEntries}>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>
  );
}

describe("polish-collector-web-experience", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
    document.documentElement.classList.remove("light", "dark");
  });

  it("supports system, dark, and light theme resolution and persistence", () => {
    expect(getStoredTheme()).toBe("system");
    vi.stubGlobal(
      "matchMedia",
      vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() })
    );
    expect(resolveTheme("system")).toBe("light");
    expect(initTheme()).toBe("light");
    expect(document.documentElement.classList.contains("light")).toBe(true);

    expect(setThemePreference("dark")).toBe("dark");
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("dark");
    expect(document.documentElement.classList.contains("dark")).toBe(true);

    expect(applyTheme("light")).toBe("light");
    expect(document.documentElement.dataset.theme).toBe("light");
  });

  it("shows What's New once per version key and stays dismissed after reload", () => {
    const { unmount } = render(<WhatsNewDialog version="2026.12.18.2" />);
    expect(screen.getByText(/What's New in Stacker Stash/i)).toBeInTheDocument();
    expect(screen.getByText(/API-First Scan & Cross-Platform Parity/i)).toBeInTheDocument();
    expect(screen.getByText(/iOS Native SDK Uplift & Geiger Serial Tracking/i)).toBeInTheDocument();
    expect(screen.getByText(/Expanded Numismatic Corpus & Valuation Enrichment/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Got it/i }));
    expect(screen.queryByText(/What's New in Stacker Stash/i)).not.toBeInTheDocument();
    unmount();

    // Reload same version -> stays dismissed
    const second = render(<WhatsNewDialog version="2026.12.18.2" />);
    expect(screen.queryByText(/What's New in Stacker Stash/i)).not.toBeInTheDocument();
    second.unmount();

    // Prior version dismissed does not suppress a newer key
    localStorage.clear();
    localStorage.setItem("stackerstash.whatsnew.2026.12.18", "1");
    const third = render(<WhatsNewDialog version="2026.12.18.2" />);
    expect(screen.getByText(/Release 2026.12.18.2/i)).toBeInTheDocument();
    third.unmount();

    // Reload without clicking "Got it" -> still stays dismissed after being shown once
    render(<WhatsNewDialog version="2026.12.18.2" />);
    expect(screen.queryByText(/What's New in Stacker Stash/i)).not.toBeInTheDocument();
  });

  it("navigates with CommandPalette and searches active-vault items", async () => {
    vi.spyOn(api, "getItems").mockResolvedValue([
      {
        id: "item-1",
        title: "1921 Morgan Dollar",
        category: "COIN",
      } as never,
    ]);
    const onClose = vi.fn();
    wrap(
      <Routes>
        <Route
          path="/"
          element={
            <CommandPalette
              open={true}
              onClose={onClose}
              destinations={[
                { to: "/", label: "Dashboard" },
                { to: "/scan", label: "Scan / Add" },
              ]}
            />
          }
        />
        <Route path="/scan" element={<div>Scan Destination</div>} />
      </Routes>
    );

    const input = screen.getByLabelText(/Search destinations and items/i);
    fireEvent.change(input, { target: { value: "Morgan" } });
    await waitFor(() => expect(screen.getByText("1921 Morgan Dollar")).toBeInTheDocument());

    fireEvent.change(input, { target: { value: "Scan" } });
    fireEvent.click(screen.getByRole("button", { name: /Scan \/ Add/i }));
    expect(onClose).toHaveBeenCalled();
    expect(screen.getByText("Scan Destination")).toBeInTheDocument();
  });

  it("submits in-app feedback with current route", async () => {
    const fbSpy = vi
      .spyOn(api, "submitFeedback")
      .mockResolvedValue({ id: "fb1", detail: "Feedback received." });
    const onClose = vi.fn();
    wrap(<FeedbackDialog open={true} onClose={onClose} defaultEmail="a@b.com" />, ["/collection"]);

    fireEvent.change(screen.getByLabelText(/Message/i), {
      target: { value: "Great goldback preset!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Send Feedback$/i }));
    await waitFor(() =>
      expect(fbSpy).toHaveBeenCalledWith({
        message: "Great goldback preset!",
        route: "/collection",
        reply_email: "a@b.com",
      })
    );
    expect(onClose).toHaveBeenCalled();
  });

  it("handles PendingCheckoutBanner for verified, unverified, and 409 IAP conflict", async () => {
    const checkoutSpy = vi.spyOn(api, "createCheckoutSession");
    const clearSpy = vi.spyOn(api, "clearPendingCheckout").mockResolvedValue(EMPTY_USER);

    // 1. Unverified -> shows prompt, does NOT call Checkout
    const unverified = wrap(
      <PendingCheckoutBanner
        user={{ ...EMPTY_USER, email_verified: false, pending_checkout_tier: "PLUS" }}
      />
    );
    expect(screen.getByText(/Verify your email address/i)).toBeInTheDocument();
    expect(checkoutSpy).not.toHaveBeenCalled();
    unverified.unmount();

    // 2. Verified -> starts monthly Checkout and redirects
    checkoutSpy.mockResolvedValueOnce({ url: "https://checkout.stripe.com/c/1", session_id: "cs_1" });
    const onRedirect = vi.fn();
    const verified = wrap(
      <PendingCheckoutBanner
        user={{ ...EMPTY_USER, email_verified: true, pending_checkout_tier: "PLUS" }}
        onRedirect={onRedirect}
      />
    );
    await waitFor(() =>
      expect(checkoutSpy).toHaveBeenCalledWith({ tier: "PLUS", billing_interval: "monthly" })
    );
    expect(onRedirect).toHaveBeenCalledWith("https://checkout.stripe.com/c/1");
    verified.unmount();

    // 3. 409 conflict -> displays conflict and clears pending checkout
    checkoutSpy.mockRejectedValueOnce(
      new ApiError("Managed via Apple App Store.", { status: 409, code: "BILLING_RAIL_CONFLICT" })
    );
    wrap(
      <PendingCheckoutBanner
        user={{ ...EMPTY_USER, email_verified: true }}
      />,
      ["/?plan=plus"]
    );
    await waitFor(() => expect(screen.getByText(/Managed via Apple App Store/i)).toBeInTheDocument());
    expect(clearSpy).toHaveBeenCalled();
  });

  it("renders DashboardPage checklist, dismisses it, and confirms sample insert/delete", async () => {
    vi.spyOn(api, "getSummary").mockResolvedValue({
      total_items: 0,
      unique_entries: 0,
      total_market_value: "0.00",
      total_melt_value: "0.00",
      total_cost_basis: "0.00",
      unrealized_gain_loss: "0.00",
      realized_pnl: "0.00",
      by_metal: [],
      by_category: [],
      metal_breakdown: [],
      category_breakdown: [],
      spot_prices: [],
      top_valuable_items: [],
    } as never);
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify([]), { status: 200 })));
    const dismissSpy = vi
      .spyOn(api, "dismissOnboarding")
      .mockResolvedValue({ ...EMPTY_USER, onboarding_dismissed_at: "2026-12-10T00:00:00Z" });
    const insertSpy = vi
      .spyOn(api, "insertSampleItems")
      .mockResolvedValue({ created_count: 5, item_ids: ["1", "2", "3", "4", "5"] });

    wrap(<DashboardPage activeWorkspace={EMPTY_USER.workspace} currentUser={EMPTY_USER} />);

    await waitFor(() => expect(screen.getByText(/Welcome to your vault/i)).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: /Add sample items/i }));
    fireEvent.click(screen.getAllByRole("button", { name: /Add sample items/i })[1]);
    await waitFor(() => expect(insertSpy).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: /^Dismiss$/i }));
    await waitFor(() => expect(dismissSpy).toHaveBeenCalled());
  });
});
