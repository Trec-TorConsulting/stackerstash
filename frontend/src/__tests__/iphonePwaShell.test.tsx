import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Layout } from "../components/Layout";
import { OfflineBanner } from "../components/OfflineBanner";
import { api, type AuthUser } from "../lib/api";
import { applyTheme, THEME_COLOR_DARK, THEME_COLOR_LIGHT } from "../lib/theme";
import { CollectionPage } from "../pages/CollectionPage";

const OWNER_USER: AuthUser = {
  id: "u-pwa-1",
  email: "stacker@example.com",
  display_name: "Alice Stacker",
  is_staff: false,
  is_superuser: false,
  workspace: {
    id: "ws-1",
    name: "Main Vault",
    slug: "main-vault",
    default_currency: "USD",
    is_shared: false,
    role: "OWNER",
  },
  workspaces: [
    {
      id: "ws-1",
      name: "Main Vault",
      slug: "main-vault",
      default_currency: "USD",
      is_shared: false,
      role: "OWNER",
    },
  ],
  plan: {
    slug: "collector",
    dealer_suite: false,
  },
} as unknown as AuthUser;

const VIEWER_USER: AuthUser = {
  ...OWNER_USER,
  workspace: {
    id: "ws-2",
    name: "Shared Family",
    slug: "shared-family",
    default_currency: "USD",
    is_shared: true,
    role: "VIEWER",
    owner_email: "owner@example.com",
  },
};

function renderLayout(user: AuthUser, initialEntry = "/collection", onLogout = vi.fn()) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Layout user={user} onLogout={onLogout} />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("iPhone PWA Shell & Theme Parity", () => {
  beforeEach(() => {
    localStorage.clear();
    document.head.innerHTML = '<meta name="theme-color" content="#0b0f19" />';
  });

  it("syncs meta[name='theme-color'] when applying light and dark themes", () => {
    const meta = document.querySelector('meta[name="theme-color"]')!;
    applyTheme("light");
    expect(meta.getAttribute("content")).toBe(THEME_COLOR_LIGHT);
    applyTheme("dark");
    expect(meta.getAttribute("content")).toBe(THEME_COLOR_DARK);
  });

  it("renders iOS-aligned 5-slot mobile bottom bar (Vault, Scan, Portfolio, More, Settings)", () => {
    renderLayout(OWNER_USER, "/collection");
    const mobileNav = screen.getByRole("navigation", { name: "Mobile navigation" });
    expect(within(mobileNav).getByRole("link", { name: "Vault" })).toHaveAttribute("href", "/collection");
    expect(within(mobileNav).getByRole("link", { name: "Scan" })).toHaveAttribute("href", "/scan");
    expect(within(mobileNav).getByRole("link", { name: "Portfolio" })).toHaveAttribute("href", "/");
    expect(within(mobileNav).getByRole("button", { name: "More" })).toBeInTheDocument();
    expect(within(mobileNav).getByRole("link", { name: "Settings" })).toHaveAttribute("href", "/settings");
  });

  it("swaps Scan for Alerts in mobile bottom bar for view-only shared vaults", () => {
    renderLayout(VIEWER_USER, "/");
    const mobileNav = screen.getByRole("navigation", { name: "Mobile navigation" });
    expect(within(mobileNav).queryByRole("link", { name: "Scan" })).not.toBeInTheDocument();
    expect(within(mobileNav).getByRole("link", { name: "Alerts" })).toHaveAttribute("href", "/alerts");
  });

  it("shows dynamic mobile header title for primary, secondary, item detail, and fallback routes", () => {
    const { unmount } = renderLayout(OWNER_USER, "/items/abc-123");
    expect(within(screen.getByRole("banner")).getByText("Collectible")).toBeInTheDocument();
    unmount();

    const u2 = renderLayout(OWNER_USER, "/albums");
    expect(within(screen.getByRole("banner")).getByText("Albums")).toBeInTheDocument();
    u2.unmount();

    const u3 = renderLayout(OWNER_USER, "/unknown-route");
    expect(within(screen.getByRole("banner")).getByText("Stacker Stash")).toBeInTheDocument();
    u3.unmount();
  });

  it("opens and closes MobileMoreSheet via More button, Close button, Escape, backdrop, nav link, and triggers Quick Search, Feedback, and Sign out", () => {
    const onLogout = vi.fn();
    const userNoDisplay = { ...OWNER_USER, display_name: "" };
    renderLayout(userNoDisplay, "/albums", onLogout);

    const moreBtn = within(screen.getByRole("navigation", { name: "Mobile navigation" })).getByRole("button", {
      name: "More",
    });
    fireEvent.click(moreBtn);

    const dialog = screen.getByRole("dialog", { name: "More tools and account" });
    expect(within(dialog).getByText("stacker@example.com")).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Albums" })).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Containers" })).toBeInTheDocument();

    // Close via Close button
    fireEvent.click(within(dialog).getByRole("button", { name: "Close More menu" }));
    expect(screen.queryByRole("dialog", { name: "More tools and account" })).not.toBeInTheDocument();

    // Re-open and press Escape (and non-Escape key first to cover both branches)
    fireEvent.click(moreBtn);
    fireEvent.keyDown(window, { key: "Enter" });
    expect(screen.getByRole("dialog", { name: "More tools and account" })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "More tools and account" })).not.toBeInTheDocument();

    // Re-open and click backdrop to close
    fireEvent.click(moreBtn);
    const dialog2 = screen.getByRole("dialog", { name: "More tools and account" });
    fireEvent.click(dialog2);
    expect(screen.queryByRole("dialog", { name: "More tools and account" })).not.toBeInTheDocument();

    // Re-open and click a NavLink to close
    fireEvent.click(moreBtn);
    fireEvent.click(within(screen.getByRole("dialog", { name: "More tools and account" })).getByRole("link", { name: "Containers" }));
    expect(screen.queryByRole("dialog", { name: "More tools and account" })).not.toBeInTheDocument();

    // Re-open and click Quick Search
    fireEvent.click(moreBtn);
    fireEvent.click(within(screen.getByRole("dialog", { name: "More tools and account" })).getByRole("button", { name: "Quick Search" }));
    expect(screen.queryByRole("dialog", { name: "More tools and account" })).not.toBeInTheDocument();

    // Re-open and click Send Feedback
    fireEvent.click(moreBtn);
    fireEvent.click(within(screen.getByRole("dialog", { name: "More tools and account" })).getByRole("button", { name: "Send Feedback" }));
    expect(screen.queryByRole("dialog", { name: "More tools and account" })).not.toBeInTheDocument();

    // Re-open and click Sign out
    fireEvent.click(moreBtn);
    fireEvent.click(within(screen.getByRole("dialog", { name: "More tools and account" })).getByRole("button", { name: "Sign out" }));
    expect(onLogout).toHaveBeenCalledTimes(1);
  });

  it("renders OfflineBanner when offline and hides when back online", () => {
    const originalOnLine = navigator.onLine;
    Object.defineProperty(navigator, "onLine", { value: false, configurable: true });
    render(<OfflineBanner />);
    expect(screen.getByRole("status")).toHaveTextContent(/Offline mode/i);

    act(() => {
      window.dispatchEvent(new Event("online"));
    });
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    act(() => {
      window.dispatchEvent(new Event("offline"));
    });
    expect(screen.getByRole("status")).toBeInTheDocument();

    Object.defineProperty(navigator, "onLine", { value: originalOnLine, configurable: true });
  });

  it("hides Vault action buttons and filters on mobile by default behind a Tools button next to Search", async () => {
    vi.spyOn(api, "getItems").mockResolvedValue([]);
    vi.spyOn(api, "getContainers").mockResolvedValue([]);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={["/collection"]}>
          <CollectionPage activeWorkspace={OWNER_USER.workspace} />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const mobileSearch = screen.getByRole("textbox", { name: "Search collection items (mobile)" });
    fireEvent.change(mobileSearch, { target: { value: "Morgan" } });
    expect(mobileSearch).toHaveValue("Morgan");

    const toggleBtn = screen.getByRole("button", { name: "Show filters and actions" });
    expect(toggleBtn).toHaveAttribute("aria-expanded", "false");
    expect(document.getElementById("vault-controls-panel")).toHaveClass("hidden");

    fireEvent.click(toggleBtn);
    expect(screen.getByRole("button", { name: "Hide filters and actions" })).toHaveAttribute("aria-expanded", "true");
    expect(document.getElementById("vault-controls-panel")).not.toHaveClass("hidden");

    fireEvent.change(screen.getByLabelText("Filter by metal"), { target: { value: "SILVER" } });
    expect(screen.getByRole("button", { name: "Hide filters and actions" })).toHaveTextContent("1");
  });

  it("toggles desktop advanced filters and clears active filters on Vault", async () => {
    vi.spyOn(api, "getItems").mockResolvedValue([]);
    vi.spyOn(api, "getContainers").mockResolvedValue([]);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={["/collection"]}>
          <CollectionPage activeWorkspace={OWNER_USER.workspace} />
        </MemoryRouter>
      </QueryClientProvider>
    );

    const filtersBtn = screen.getByRole("button", { name: "Filters" });
    expect(filtersBtn).toHaveAttribute("aria-expanded", "false");
    expect(document.getElementById("vault-advanced-filters")).toHaveClass("md:hidden");

    fireEvent.click(filtersBtn);
    expect(filtersBtn).toHaveAttribute("aria-expanded", "true");
    expect(document.getElementById("vault-advanced-filters")).not.toHaveClass("md:hidden");

    fireEvent.change(screen.getByLabelText("Filter by metal"), { target: { value: "SILVER" } });
    expect(filtersBtn).toHaveTextContent("1");

    fireEvent.click(screen.getByRole("button", { name: "Clear all filters" }));
    expect((screen.getByLabelText("Filter by metal") as HTMLSelectElement).value).toBe("");
  });

  it("shows Install App (PWA) in MobileMoreSheet and opens install guide modal when beforeinstallprompt is unavailable", async () => {
    renderLayout(OWNER_USER, "/collection");

    fireEvent.click(screen.getByRole("button", { name: /More/i }));
    const installBtn = await screen.findByRole("button", { name: /Install App \(PWA\)/i });
    fireEvent.click(installBtn);

    expect(await screen.findByRole("dialog", { name: /Install Stacker Stash App/i })).toBeInTheDocument();
  });
});
