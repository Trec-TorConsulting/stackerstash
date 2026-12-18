import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CollectionItemCard } from "../components/collection/CollectionItemCard";
import { Layout } from "../components/Layout";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import {
  PRIVACY_BLUR_KEY,
  PRIVACY_LOCATION_MASK,
  PRIVACY_MASK,
  PrivacyBlurProvider,
  usePrivacyBlur,
} from "../lib/privacyBlur";
import { WorkspaceProvider } from "../lib/workspaceContext";
import { CollectionPage } from "../pages/CollectionPage";
import { ContainersPage } from "../pages/ContainersPage";
import { DashboardPage } from "../pages/DashboardPage";
import { ItemDetailPage } from "../pages/ItemDetailPage";
import { makeItem } from "./collectionFixtures";

const WS = {
  id: "ws-1",
  name: "Vault",
  slug: "vault",
  default_currency: "USD",
  role: "OWNER",
} as never;

const USER: apiModule.AuthUser = {
  id: "u1",
  email: "owner@example.com",
  display_name: "Owner",
  is_staff: false,
  is_superuser: false,
  workspace: { ...(WS as object), is_shared: false } as apiModule.UserWorkspace,
  workspaces: [],
};

function qcWrap(ui: React.ReactElement, route = "/") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

function summary(): apiModule.PortfolioSummary {
  return {
    total_items: 1,
    unique_entries: 1,
    currency: "USD",
    valuation_mode: "RETAIL",
    fx_rate: "1",
    total_market_value: "123456.00",
    total_melt_value: "99999.00",
    total_cost_basis: "88888.00",
    unrealized_pnl: "34568.00",
    realized_pnl: "777.00",
    gold_silver_ratio: "80.00",
    spot_prices: { GOLD: "2400", SILVER: "30", PLATINUM: "900", PALLADIUM: "1000", COPPER: "4" },
    metal_breakdown: [
      {
        metal_type: "SILVER",
        fine_troy_oz: "10",
        market_value: "55555.00",
        melt_value: "44444.00",
        avg_cost_per_troy_oz: "22.22",
      } as never,
    ],
    category_breakdown: [{ category: "COIN", count: 1, market_value: "66666.00" } as never],
    top_valuable_items: [],
  } as apiModule.PortfolioSummary;
}

const CONTAINER: apiModule.ContainerNode = {
  id: "c1",
  name: "Liberty Safe",
  container_type: "SAFE",
  parent_id: null,
  location_notes: "Behind the closet at 12 Elm St",
  direct_item_count: 1,
  total_item_count: 1,
  total_market_value: "7777.00",
  total_melt_value: "6666.00",
  children: [],
};

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
});

function Probe() {
  const p = usePrivacyBlur();
  return (
    <div>
      <span data-testid="state">{String(p.enabled)}</span>
      <span data-testid="money">{p.maskMoney("$5.00")}</span>
      <span data-testid="loc">{p.maskLocation("Safe")}</span>
      <button onClick={p.toggle}>toggle</button>
      <button onClick={() => p.setEnabled(false)}>off</button>
    </div>
  );
}

describe("PrivacyBlurContext", () => {
  it("defaults to unmasked without a provider", () => {
    render(<Probe />);
    expect(screen.getByTestId("state")).toHaveTextContent("false");
    expect(screen.getByTestId("money")).toHaveTextContent("$5.00");
    fireEvent.click(screen.getByText("toggle")); // no-op outside a provider
    fireEvent.click(screen.getByText("off"));
    expect(screen.getByTestId("state")).toHaveTextContent("false");
  });

  it("toggles, masks, and persists to localStorage", () => {
    render(
      <PrivacyBlurProvider>
        <Probe />
      </PrivacyBlurProvider>,
    );
    expect(screen.getByTestId("loc")).toHaveTextContent("Safe");
    fireEvent.click(screen.getByText("toggle"));
    expect(screen.getByTestId("state")).toHaveTextContent("true");
    expect(screen.getByTestId("money")).toHaveTextContent(PRIVACY_MASK);
    expect(screen.getByTestId("loc")).toHaveTextContent(PRIVACY_LOCATION_MASK);
    expect(localStorage.getItem(PRIVACY_BLUR_KEY)).toBe("1");
    fireEvent.click(screen.getByText("off"));
    expect(localStorage.getItem(PRIVACY_BLUR_KEY)).toBeNull();
  });

  it("restores the persisted state, syncs across tabs, and supports the keyboard shortcut", () => {
    localStorage.setItem(PRIVACY_BLUR_KEY, "1");
    render(
      <PrivacyBlurProvider>
        <Probe />
      </PrivacyBlurProvider>,
    );
    expect(screen.getByTestId("state")).toHaveTextContent("true");

    act(() => {
      window.dispatchEvent(new StorageEvent("storage", { key: PRIVACY_BLUR_KEY, newValue: null }));
    });
    expect(screen.getByTestId("state")).toHaveTextContent("false");

    fireEvent.keyDown(window, { code: "KeyP", altKey: true, shiftKey: true });
    expect(screen.getByTestId("state")).toHaveTextContent("true");
    fireEvent.keyDown(window, { code: "KeyP" }); // missing modifiers is ignored
    expect(screen.getByTestId("state")).toHaveTextContent("true");
  });

  it("survives unavailable localStorage", () => {
    const getSpy = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("denied");
    });
    const setSpy = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("denied");
    });
    render(
      <PrivacyBlurProvider>
        <Probe />
      </PrivacyBlurProvider>,
    );
    fireEvent.click(screen.getByText("toggle"));
    expect(screen.getByTestId("state")).toHaveTextContent("true");
    getSpy.mockRestore();
    setSpy.mockRestore();
  });
});

describe("Layout header toggle masks views and persists across navigation", () => {
  it("masks Dashboard totals and Container location notes until toggled off", async () => {
    vi.spyOn(apiModule.api, "listPendingInvites").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "getSummary").mockResolvedValue(summary());
    vi.spyOn(apiModule.api, "getContainers").mockResolvedValue([CONTAINER]);

    qcWrap(
      <Routes>
        <Route element={<Layout user={USER} onLogout={vi.fn()} />}>
          <Route path="/" element={<DashboardPage activeWorkspace={WS} />} />
          <Route path="/containers" element={<ContainersPage activeWorkspace={WS} />} />
        </Route>
      </Routes>,
    );

    expect(await screen.findByText("$123,456.00")).toBeInTheDocument();
    expect(screen.getByText("$88,888.00")).toBeInTheDocument();

    const toggles = screen.getAllByRole("button", { name: /Privacy Blur off/i });
    fireEvent.click(toggles[0]);

    await waitFor(() => expect(screen.queryByText("$123,456.00")).toBeNull());
    for (const hidden of ["$99,999.00", "$88,888.00", "$34,568.00", "$55,555.00", "$66,666.00"]) {
      expect(screen.queryByText(hidden, { exact: false })).toBeNull();
    }
    expect(screen.getAllByText(PRIVACY_MASK).length).toBeGreaterThanOrEqual(5);
    // Live spot prices are public data and stay visible so appraisals remain usable.
    expect(screen.getByText("$2,400.00")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /Privacy Blur on/i }).length).toBeGreaterThan(0);

    // Route navigation keeps the blur active.
    fireEvent.click(screen.getByRole("button", { name: "Tools" }));
    fireEvent.click(screen.getAllByRole("link", { name: /Containers/i })[0]);
    expect(await screen.findByText("Liberty Safe")).toBeInTheDocument();
    expect(screen.queryByText(/Behind the closet/)).toBeNull();
    expect(screen.queryByText("$7,777.00")).toBeNull();
    expect(screen.getByText(PRIVACY_LOCATION_MASK)).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: /Privacy Blur on/i })[0]);
    expect(await screen.findByText("Behind the closet at 12 Elm St")).toBeInTheDocument();
    expect(screen.getByText("$7,777.00")).toBeInTheDocument();
    expect(localStorage.getItem(PRIVACY_BLUR_KEY)).toBeNull();
  });
});

describe("Collection masking", () => {
  it("masks card market/melt values and container name", () => {
    const item = makeItem("1", {
      title: "Morgan",
      container_name: "Home Safe",
      total_market_value: "4321.00",
      total_melt_value: "1234.00",
    });
    const view = (
      <MemoryRouter>
        <CollectionItemCard item={item} isSelected={false} canEdit onToggleSelect={vi.fn()} />
      </MemoryRouter>
    );
    const { unmount } = render(view);
    expect(screen.getByText("$4,321.00")).toBeInTheDocument();
    expect(screen.getByText(/Home Safe/)).toBeInTheDocument();
    unmount();

    localStorage.setItem(PRIVACY_BLUR_KEY, "1");
    render(<PrivacyBlurProvider>{view}</PrivacyBlurProvider>);
    expect(screen.queryByText("$4,321.00")).toBeNull();
    expect(screen.queryByText("$1,234.00")).toBeNull();
    expect(screen.queryByText(/Home Safe/)).toBeNull();
    expect(screen.getAllByText(PRIVACY_MASK).length).toBe(2);
    expect(screen.getByText(`• ${PRIVACY_LOCATION_MASK}`)).toBeInTheDocument();
    expect(screen.getByText("Morgan")).toBeInTheDocument();
  });

  it("masks table rows and group totals on CollectionPage", async () => {
    localStorage.setItem(PRIVACY_BLUR_KEY, "1");
    const items = [
      makeItem("a", {
        title: "Silver Eagle",
        container_name: "Secret Safe",
        total_market_value: "4321.00",
        total_melt_value: "1234.00",
        sort_category: "COIN",
        sort_subcategory: "Eagles",
      }),
    ];
    vi.spyOn(apiModule.api, "getContainers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "getItems").mockResolvedValue(items);
    qcWrap(
      <PrivacyBlurProvider>
        <CollectionPage activeWorkspace={WS} />
      </PrivacyBlurProvider>,
    );
    expect(await screen.findAllByText("Silver Eagle")).not.toHaveLength(0);
    expect(screen.queryByText(/4,321\.00/)).toBeNull();
    expect(screen.queryByText(/Secret Safe/)).toBeNull();
    expect(screen.getAllByText(PRIVACY_MASK).length).toBeGreaterThan(0);

    // Table view
    fireEvent.click(screen.getByRole("button", { name: "Table view" }));
    await waitFor(() => expect(screen.getAllByText(PRIVACY_LOCATION_MASK).length).toBeGreaterThan(0));
    expect(screen.queryByText(/Secret Safe/)).toBeNull();
    expect(screen.queryByText(/4,321\.00/)).toBeNull();
    expect(screen.queryByText(/1,234\.00/)).toBeNull();
  });
});

describe("Item Detail masking", () => {
  it("masks cost basis, vendor, P&L, and container while keeping appraisal visible", async () => {
    const item = makeItem("d1", {
      title: "1921 Morgan Dollar",
      container_name: "Basement Safe",
      purchase_price: "1111.00",
      vendor: "Sketchy Coins LLC",
      unrealized_gain_loss: "2222.00",
      total_market_value: "3333.00",
      grading_service: "PCGS",
      grade: "MS64",
      cert_number: "12345678",
    });
    vi.spyOn(apiModule.api, "getItem").mockResolvedValue(item);
    vi.spyOn(apiModule.api, "getContainers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "getCertUrl").mockResolvedValue({
      grading_service: "PCGS",
      cert_number: "12345678",
      url: null,
    } as never);
    vi.spyOn(apiModule.api, "getItemValuations").mockResolvedValue([] as never);

    const ui = (
      <WorkspaceProvider value={WS}>
        <Routes>
          <Route path="/items/:id" element={<ItemDetailPage />} />
        </Routes>
      </WorkspaceProvider>
    );

    // unmasked baseline
    const first = qcWrap(ui, "/items/d1");
    expect(await screen.findByText("Sketchy Coins LLC")).toBeInTheDocument();
    expect(screen.getByText("$1,111.00")).toBeInTheDocument();
    first.unmount();

    localStorage.setItem(PRIVACY_BLUR_KEY, "1");
    qcWrap(<PrivacyBlurProvider>{ui}</PrivacyBlurProvider>, "/items/d1");
    expect(await screen.findAllByText("1921 Morgan Dollar")).not.toHaveLength(0);
    await waitFor(() => expect(screen.queryByText("Sketchy Coins LLC")).toBeNull());
    expect(screen.queryByText("$1,111.00")).toBeNull();
    expect(screen.queryByText("$2,222.00")).toBeNull();
    expect(screen.queryByText("Basement Safe")).toBeNull();
    expect(screen.getByText(PRIVACY_LOCATION_MASK)).toBeInTheDocument();
    const costRow = screen.getByText("Cost Basis").parentElement as HTMLElement;
    expect(within(costRow).getByText(PRIVACY_MASK)).toBeInTheDocument();
    // Single-item appraisal and cert details stay usable.
    expect(screen.getByText("$3,333.00")).toBeInTheDocument();
    expect(screen.getAllByText(/12345678/).length).toBeGreaterThan(0);
  });
});

describe("privacyBlur storage guards", () => {
  it("tolerates localStorage read/write failures", () => {
    vi.stubGlobal("localStorage", {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {
        throw new Error("blocked");
      },
      removeItem: () => undefined,
    });
    qcWrap(
      <PrivacyBlurProvider>
        <Probe />
      </PrivacyBlurProvider>,
    );
    expect(screen.getByTestId("state")).toHaveTextContent("false");
    fireEvent.click(screen.getByText("toggle"));
    expect(screen.getByTestId("state")).toHaveTextContent("true");
    vi.unstubAllGlobals();
  });

  it("skips persisting when localStorage is undefined", () => {
    qcWrap(
      <PrivacyBlurProvider>
        <Probe />
      </PrivacyBlurProvider>,
    );
    vi.stubGlobal("localStorage", undefined);
    fireEvent.click(screen.getByText("toggle"));
    expect(screen.getByTestId("state")).toHaveTextContent("true");
    vi.unstubAllGlobals();
  });
});
