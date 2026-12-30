import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import * as apiModule from "../lib/api";

const pageMock = vi.hoisted(() => (label: string) => () => <div>{`page:${label}`}</div>);
vi.mock("../pages/ComingSoonPage", () => ({ ComingSoonPage: pageMock("ComingSoon") }));
vi.mock("../pages/MarketingPage", () => ({ MarketingPage: pageMock("Marketing") }));
vi.mock("../pages/DashboardPage", () => ({ DashboardPage: pageMock("Dashboard") }));
vi.mock("../pages/CollectionPage", () => ({ CollectionPage: pageMock("Collection") }));
vi.mock("../pages/ScanAddPage", () => ({ ScanAddPage: pageMock("ScanAdd") }));
vi.mock("../pages/ItemDetailPage", () => ({ ItemDetailPage: pageMock("ItemDetail") }));
vi.mock("../pages/ContainersPage", () => ({ ContainersPage: pageMock("Containers") }));
vi.mock("../pages/AdminPortalPage", () => ({ AdminPortalPage: pageMock("AdminPortal") }));
vi.mock("../pages/SpecificationsPage", () => ({ SpecificationsPage: pageMock("Specifications") }));
vi.mock("../pages/SettingsPage", () => ({ SettingsPage: pageMock("Settings") }));
vi.mock("../pages/InviteAcceptPage", () => ({ InviteAcceptPage: pageMock("InviteAccept") }));
vi.mock("../pages/AlertsPage", () => ({ AlertsPage: pageMock("Alerts") }));
vi.mock("../pages/DealerDeskPage", () => ({ DealerDeskPage: pageMock("DealerDesk") }));
vi.mock("../pages/AuthPage", () => ({
  AuthPage: ({ onAuth }: { onAuth: (u: apiModule.AuthUser) => void }) => {
    const loc = useLocation();
    return (
      <div>
        <span>page:Auth</span>
        <span data-testid="auth-search">{loc.search}</span>
        <button type="button" onClick={() => onAuth(USER)}>
          Mock Sign In
        </button>
      </div>
    );
  },
}));
vi.mock("../pages/ReportsPage", () => ({ ReportsPage: pageMock("Reports") }));

const USER: apiModule.AuthUser = {
  id: "u1",
  email: "u@example.com",
  display_name: "U",
  is_staff: true,
  is_superuser: false,
  workspace: { id: "ws-1", name: "Primary", slug: "primary", default_currency: "USD", role: "OWNER" },
  workspaces: [{ id: "ws-1", name: "Primary", slug: "primary", default_currency: "USD", role: "OWNER" }],
};

function mount(path: string) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
  vi.spyOn(apiModule.api, "listPendingInvites").mockResolvedValue([]);
});

describe("AppRoutes lazy route table", () => {
  it.each([
    ["/collection", "page:Collection"],
    ["/reports", "page:Reports"],
    ["/scan", "page:ScanAdd"],
    ["/containers", "page:Containers"],
    ["/items/9", "page:ItemDetail"],
    ["/settings", "page:Settings"],
    ["/admin", "page:AdminPortal"],
    ["/specs", "page:Specifications"],
    ["/specifications", "page:Specifications"],
    ["/features", "page:Marketing"],
    ["/coming-soon", "page:ComingSoon"],
    ["/nowhere", "page:Dashboard"],
  ])("renders %s for a signed-in user", async (path, label) => {
    apiModule.setAuthToken("tok");
    vi.spyOn(apiModule.api, "me").mockResolvedValue(USER);
    mount(path);
    expect(await screen.findByText(label)).toBeInTheDocument();
  });

  it.each([
    ["/collection", "page:Auth"],
    ["/settings", "page:Auth"],
    ["/dealer", "page:Auth"],
    ["/pos", "page:Auth"],
    ["/specs", "page:Specifications"],
    ["/register", "page:Auth"],
    ["/invite/abc", "page:InviteAccept"],
    ["/pricing", "page:Marketing"],
  ])("renders %s for a signed-out visitor", async (path, label) => {
    vi.spyOn(apiModule.api, "refresh").mockRejectedValue(new Error("no session"));
    mount(path);
    // private paths redirect to /login which renders the mocked auth page
    expect(await screen.findByText(label)).toBeInTheDocument();
  });

  it.each([
    ["/alerts", "page:Alerts"],
    ["/dealer", "page:DealerDesk"],
  ])("waits for cookie refresh and renders %s directly in a fresh tab", async (path, label) => {
    apiModule.setAuthToken(null);
    let resolveRefresh!: (res: { access_token: string; user: apiModule.AuthUser }) => void;
    vi.spyOn(apiModule.api, "refresh").mockImplementation(
      () => new Promise((r) => { resolveRefresh = r; }),
    );
    mount(path);
    expect(screen.getByText(/Unlocking vault/i)).toBeInTheDocument();
    await act(async () => {
      resolveRefresh({ access_token: "refreshed-tok", user: USER });
    });
    expect(await screen.findByText(label)).toBeInTheDocument();
  });

  it("preserves query string on signed-out /login?next= redirect and navigates there after login", async () => {
    apiModule.setAuthToken(null);
    vi.spyOn(apiModule.api, "refresh").mockRejectedValue(new Error("no session"));
    mount("/alerts?filter=gold");
    expect(await screen.findByText("page:Auth")).toBeInTheDocument();
    expect(screen.getByTestId("auth-search")).toHaveTextContent(
      "?next=%2Falerts%3Ffilter%3Dgold",
    );
    fireEvent.click(screen.getByRole("button", { name: "Mock Sign In" }));
    expect(await screen.findByText("page:Alerts")).toBeInTheDocument();
  });

  it("redirects /login without next to Dashboard when authenticated", async () => {
    apiModule.setAuthToken("tok");
    vi.spyOn(apiModule.api, "me").mockResolvedValue(USER);
    mount("/login");
    expect(await screen.findByText("page:Dashboard")).toBeInTheDocument();
  });

  it("ignores a late /refresh response after unmount on a private route", async () => {
    apiModule.setAuthToken(null);
    let resolveRefresh!: (res: { access_token: string; user: apiModule.AuthUser }) => void;
    vi.spyOn(apiModule.api, "refresh").mockImplementation(
      () => new Promise((r) => { resolveRefresh = r; }),
    );
    const view = mount("/alerts");
    expect(screen.getByText(/Unlocking vault/i)).toBeInTheDocument();
    view.unmount();
    await act(async () => {
      resolveRefresh({ access_token: "late-tok", user: USER });
    });
  });
});

describe("AppRoutes session synchronisation", () => {
  async function signedIn() {
    apiModule.setAuthToken("tok");
    const me = vi.spyOn(apiModule.api, "me").mockResolvedValue(USER);
    mount("/collection");
    await screen.findByText("page:Collection");
    return me;
  }
  const storage = (init: StorageEventInit) => act(async () => { window.dispatchEvent(new StorageEvent("storage", init)); });

  it("logs out when the token is removed in another tab", async () => {
    await signedIn();
    await storage({ key: apiModule.TOKEN_KEY, oldValue: "tok", newValue: null });
    expect(await screen.findByText("page:Auth")).toBeInTheDocument();
  });

  it("refreshes when another tab signs in with a new token, and logs out if that fails", async () => {
    const me = await signedIn();
    await storage({ key: apiModule.TOKEN_KEY, oldValue: "tok", newValue: "tok2" });
    await waitFor(() => expect(me).toHaveBeenCalledTimes(2));
    me.mockRejectedValue(new Error("revoked"));
    await storage({ key: apiModule.TOKEN_KEY, oldValue: "tok2", newValue: "tok3" });
    expect(await screen.findByText("page:Auth")).toBeInTheDocument();
  });

  it("follows workspace changes from another tab (and ignores failures or unrelated keys)", async () => {
    const me = await signedIn();
    await storage({ key: "unrelated", oldValue: "a", newValue: "b" });
    await storage({ key: apiModule.WORKSPACE_ID_KEY, oldValue: "ws-1", newValue: "ws-2" });
    await waitFor(() => expect(me).toHaveBeenCalledTimes(2));
    me.mockRejectedValue(new Error("nope"));
    await storage({ key: apiModule.WORKSPACE_ID_KEY, oldValue: "ws-2", newValue: null });
    await waitFor(() => expect(me).toHaveBeenCalledTimes(3));
    expect(screen.getByText("page:Collection")).toBeInTheDocument();
  });

  it("reacts to auth events", async () => {
    const me = await signedIn();
    await act(async () => apiModule.authEvents.emit("workspace_revoked"));
    await waitFor(() => expect(me).toHaveBeenCalledTimes(2));
    me.mockRejectedValue(new Error("gone"));
    await act(async () => apiModule.authEvents.emit("workspace_revoked"));
    expect(await screen.findByText("page:Auth")).toBeInTheDocument();
  });

  it("logs out on unauthorized events", async () => {
    await signedIn();
    await act(async () => apiModule.authEvents.emit("unauthorized"));
    expect(await screen.findByText("page:Auth")).toBeInTheDocument();
  });
});

describe("AppRoutes session bootstrap", () => {
  it("ignores a late /me response after unmount", async () => {
    apiModule.setAuthToken("tok");
    let resolveMe!: (u: apiModule.AuthUser) => void;
    vi.spyOn(apiModule.api, "me").mockImplementation(() => new Promise((r) => { resolveMe = r; }));
    const view = mount("/");
    expect(screen.getByText(/Unlocking vault/i)).toBeInTheDocument();
    view.unmount();
    await act(async () => resolveMe(USER));
  });
});
