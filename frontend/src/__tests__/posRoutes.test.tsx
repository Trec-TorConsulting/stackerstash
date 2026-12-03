import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import * as apiModule from "../lib/api";

const pageMock = vi.hoisted(() => (label: string) => () => <div>{`page:${label}`}</div>);
vi.mock("../pages/PosPage", () => ({ PosPage: pageMock("Pos") }));
vi.mock("../pages/TvBoardPage", () => ({ TvBoardPage: pageMock("TvBoard") }));
vi.mock("../pages/DashboardPage", () => ({ DashboardPage: pageMock("Dashboard") }));

const WS = { id: "ws-1", name: "Primary", slug: "primary", default_currency: "USD", role: "OWNER" };
const user = (dealer: boolean): apiModule.AuthUser =>
  ({
    id: "u1",
    email: "u@example.com",
    display_name: "U",
    is_staff: false,
    is_superuser: false,
    workspace: WS,
    workspaces: [WS],
    plan: { tier: dealer ? "DEALER_PRO" : "FREE", dealer_suite: dealer },
  }) as unknown as apiModule.AuthUser;

function mount(path: string) {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

beforeEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
  vi.spyOn(apiModule.api, "listPendingInvites").mockResolvedValue([]);
});

describe("POS routes and navigation", () => {
  it("serves /pos inside the app shell with a POS nav item for Dealer Pro", async () => {
    apiModule.setAuthToken("tok");
    vi.spyOn(apiModule.api, "me").mockResolvedValue(user(true));
    mount("/pos");
    expect(await screen.findByText("page:Pos")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /POS/ }).length).toBeGreaterThan(0);
  });

  it("hides the POS nav item below Dealer Pro", async () => {
    apiModule.setAuthToken("tok");
    vi.spyOn(apiModule.api, "me").mockResolvedValue(user(false));
    mount("/");
    expect(await screen.findByText("page:Dashboard")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /POS/ })).toBeNull();
  });

  it("serves the public TV board without a login (query and path token), signed in or out", async () => {
    mount("/tv-board?board_id=abc");
    expect(await screen.findByText("page:TvBoard")).toBeInTheDocument();
  });

  it("serves the path-token TV board for signed-out visitors", async () => {
    mount("/tv-board/abc");
    expect(await screen.findByText("page:TvBoard")).toBeInTheDocument();
  });

  it("serves the TV board for signed-in sessions too", async () => {
    apiModule.setAuthToken("tok");
    vi.spyOn(apiModule.api, "me").mockResolvedValue(user(true));
    mount("/tv-board/abc");
    expect(await screen.findByText("page:TvBoard")).toBeInTheDocument();
  });
});
