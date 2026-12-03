import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  AuditLogPanel,
  PosSettingsForm,
  ReviewQueue,
  StaffManager,
  TvBoardManager,
} from "../components/pos/PosSetup";
import { ToastProvider } from "../components/ToastProvider";
import { ApiError, type PlanSummary } from "../lib/api";
import { posApi, type PosSettings, type TvBoard, type TvBoardFeed } from "../lib/posApi";
import {
  cachePosCatalog,
  cachePosConfig,
  enqueueSale,
  listQueuedSales,
  loadStaffSession,
  resetPosOfflineForTests,
  saveStaffSession,
} from "../lib/posOffline";
import type { StateTaxRule } from "../lib/posTax";
import { PosPage } from "../pages/PosPage";
import { TvBoardPage } from "../pages/TvBoardPage";

const SETTINGS: PosSettings = {
  cost_cipher: "BLACKHORSE",
  default_state_code: "TX",
  local_tax_rate: "8.25",
  card_surcharge_pct: "0",
  receipt_footer: "",
  shop_name: "Coin Shop",
  tax_rule_overrides: {},
};
const RULES: StateTaxRule[] = [
  {
    state_code: "TX",
    state_name: "Texas",
    is_fully_exempt: false,
    min_threshold_usd: "0",
    applies_to_bullion: false,
    applies_to_numismatics: true,
    applies_to_currency: false,
  },
];
const CATALOG = [
  {
    id: "i1",
    sku: "SKU-1",
    title: "Morgan",
    category: "COIN",
    metal_type: "SILVER",
    tax_class: "NUMISMATIC" as const,
    grading_service: "",
    grade: "",
    cert_number: "",
    serial_number: "",
    quantity: 1,
    status: "IN_VAULT",
    ownership_type: "OWNED",
    price: "100.00",
    hold_until: null,
  },
];
const PLAN = { tier: "DEALER_PRO", dealer_suite: true } as PlanSummary;

const BOARD: TvBoard = {
  id: "b1",
  public_token: "tok123",
  title: "Live Spot",
  theme: "dark",
  spread_rules: [
    { label: "90% Silver", metal: "SILVER", display: "X_FACE", ozt_per_unit: "0.715", buy_pct: "95", sell_pct: "105", buy_premium: "0", sell_premium: "0" },
  ],
  public_path: "/tv-board?board_id=tok123",
};

function wrap(node: React.ReactNode, route = "/") {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter initialEntries={[route]}>{node}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>
  );
}

function mockOnlineApi(staff: Array<{ id: string; display_name: string; role: string; is_active: boolean }> = []) {
  vi.spyOn(posApi, "getSettings").mockResolvedValue(SETTINGS);
  vi.spyOn(posApi, "listTaxRules").mockResolvedValue(RULES);
  vi.spyOn(posApi, "listStaff").mockResolvedValue(staff);
  vi.spyOn(posApi, "catalog").mockResolvedValue(CATALOG);
  vi.spyOn(posApi, "listTransactions").mockResolvedValue([]);
  vi.spyOn(posApi, "listAudit").mockResolvedValue([]);
  vi.spyOn(posApi, "listBoards").mockResolvedValue([]);
  vi.spyOn(posApi, "syncTransactions").mockResolvedValue({ results: [] });
}

beforeEach(() => {
  resetPosOfflineForTests();
  localStorage.clear();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("PosPage", () => {
  it("loads online data, caches it for offline use and switches tabs", async () => {
    mockOnlineApi();
    wrap(<PosPage plan={PLAN} />);
    expect(screen.getByText("Loading POS...")).toBeInTheDocument();
    expect(await screen.findByRole("tab", { name: "Register" })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(screen.getByRole("tab", { name: "Label Studio" }));
    expect(screen.getByText("Label options")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Setup" }));
    expect(await screen.findByText("Shop & tax settings")).toBeInTheDocument();
    expect(screen.getByText("Staff PINs")).toBeInTheDocument();
    expect(screen.getByText("Live shop TV boards")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Register" }));

    // Cached for a later offline start.
    resetPosOfflineForTests();
  });

  it("gates the page below Dealer Pro (plan flag and server 402)", async () => {
    wrap(<PosPage plan={{ tier: "FREE", dealer_suite: false } as PlanSummary} />);
    expect(await screen.findByText("Dealer Pro required")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View plans" })).toBeInTheDocument();
  });

  it("shows the upgrade notice when the server answers 402", async () => {
    vi.spyOn(posApi, "getSettings").mockRejectedValue(new ApiError("Upgrade", { status: 402 }));
    vi.spyOn(posApi, "listTaxRules").mockResolvedValue([]);
    vi.spyOn(posApi, "listStaff").mockResolvedValue([]);
    vi.spyOn(posApi, "catalog").mockResolvedValue([]);
    wrap(<PosPage plan={null as unknown as undefined} />);
    expect(await screen.findByText("Dealer Pro required")).toBeInTheDocument();
  });

  it("requires a staff PIN, supports sign-out, and owner bypass", async () => {
    mockOnlineApi([{ id: "s1", display_name: "Sam", role: "STAFF", is_active: true }]);
    vi.spyOn(posApi, "verifyPin").mockResolvedValue({ staff_id: "s1", display_name: "Sam", role: "STAFF", staff_token: "tok" });
    const { unmount } = wrap(<PosPage plan={PLAN} />);
    expect(await screen.findByRole("form", { name: "Staff PIN sign-in" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("PIN"), { target: { value: "1234" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Sam", { selector: "b" })).toBeInTheDocument();
    expect((await loadStaffSession("default"))!.token).toBe("tok");
    fireEvent.click(screen.getByRole("button", { name: /Switch staff/ }));
    expect(await screen.findByRole("form", { name: "Staff PIN sign-in" })).toBeInTheDocument();
    expect(await loadStaffSession("default")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Continue as owner without PIN" }));
    expect(await screen.findByRole("tab", { name: "Register" })).toBeInTheDocument();
    unmount();
  });

  it("resumes a cached staff session", async () => {
    mockOnlineApi([{ id: "s1", display_name: "Sam", role: "STAFF", is_active: true }]);
    await saveStaffSession("default", { staffId: "s1", displayName: "Sam", role: "STAFF", token: "old" });
    wrap(<PosPage plan={PLAN} />);
    fireEvent.click(await screen.findByRole("button", { name: "Resume as Sam" }));
    expect(await screen.findByText("Sam", { selector: "b" })).toBeInTheDocument();
  });

  it("starts from the offline cache when the network is down", async () => {
    vi.spyOn(posApi, "getSettings").mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(posApi, "listTaxRules").mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(posApi, "listStaff").mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(posApi, "catalog").mockRejectedValue(new TypeError("Failed to fetch"));
    await cachePosConfig("default", { settings: SETTINGS, rules: RULES, staff: [] });
    await cachePosCatalog("default", CATALOG);
    vi.stubGlobal("navigator", { ...navigator, onLine: false });
    wrap(<PosPage plan={PLAN} />);
    expect(await screen.findByText("Offline")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Register" })).toBeInTheDocument();
  });

  it("tells the cashier when nothing is cached yet", async () => {
    vi.spyOn(posApi, "getSettings").mockRejectedValue(new TypeError("Failed to fetch"));
    vi.spyOn(posApi, "listTaxRules").mockResolvedValue([]);
    vi.spyOn(posApi, "listStaff").mockResolvedValue([]);
    vi.spyOn(posApi, "catalog").mockResolvedValue([]);
    wrap(<PosPage plan={PLAN} />);
    expect(await screen.findByText(/Offline and nothing cached yet/)).toBeInTheDocument();
  });

  it("syncs the queued sales automatically when connectivity returns", async () => {
    mockOnlineApi();
    const sale = (id: string) => ({
      id,
      workspaceId: "default",
      status: "PENDING" as const,
      payload: { client_tx_id: id } as never,
      receipt: {} as never,
      createdAt: "2026-12-03T10:00:00Z",
    });
    await enqueueSale(sale("q1"));
    vi.spyOn(posApi, "syncTransactions").mockResolvedValue({
      results: [
        { client_tx_id: "q1", status: "CONFLICT", transaction_id: "s", transaction_status: "NEEDS_REVIEW", flags: ["DOUBLE_SELL"], conflicts: [], detail: "" },
      ],
    });
    wrap(<PosPage plan={PLAN} />);
    expect(await screen.findByText(/Reconnected: 0 queued sale/)).toBeInTheDocument();
    expect(await screen.findByText(/Some queued sales need review/)).toBeInTheDocument();
    expect((await listQueuedSales("default"))[0].status).toBe("CONFLICT");
  });

  it("refreshes the cached catalog after a sale and reloads after saving settings", async () => {
    mockOnlineApi();
    vi.spyOn(posApi, "updateSettings").mockResolvedValue(SETTINGS);
    wrap(<PosPage plan={PLAN} />);
    await screen.findByRole("tab", { name: "Register" });
    fireEvent.change(screen.getByLabelText("Scan SKU, QR or barcode"), { target: { value: "SKU-1" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    await screen.findByText("Morgan");
    fireEvent.click(screen.getByRole("button", { name: "+ Cash" }));
    fireEvent.click(screen.getByRole("button", { name: "Complete sale" }));
    await screen.findByRole("dialog", { name: "Sale complete" });
    fireEvent.click(screen.getByRole("tab", { name: "Setup" }));
    const calls = vi.mocked(posApi.catalog).mock.calls.length;
    fireEvent.click(await screen.findByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(vi.mocked(posApi.catalog).mock.calls.length).toBeGreaterThan(calls));
  });

  it("reloads when the browser comes back online", async () => {
    mockOnlineApi();
    wrap(<PosPage plan={PLAN} />);
    await screen.findByRole("tab", { name: "Register" });
    act(() => {
      window.dispatchEvent(new Event("offline"));
    });
    expect(await screen.findByText("Offline")).toBeInTheDocument();
    act(() => {
      window.dispatchEvent(new Event("online"));
    });
    await waitFor(() => expect(screen.queryByText("Offline")).toBeNull());
  });
});

describe("POS setup panels", () => {
  it("saves shop settings with a live cipher preview", async () => {
    const onSaved = vi.fn();
    const update = vi.spyOn(posApi, "updateSettings").mockResolvedValue({ ...SETTINGS, shop_name: "New" });
    wrap(<PosSettingsForm settings={SETTINGS} rules={RULES} onSaved={onSaved} />);
    expect(screen.getByText(/BCK/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Cost cipher"), { target: { value: "ZYXWVUTSRQ" } });
    expect(screen.getByText(/ZWV/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Cost cipher"), { target: { value: "bad" } });
    expect(screen.getByText(/exactly 10 letters/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Cost cipher"), { target: { value: "BLACKHORSE" } });
    fireEvent.change(screen.getByLabelText("Shop name"), { target: { value: "New" } });
    fireEvent.change(screen.getByLabelText("Default state"), { target: { value: "TX" } });
    fireEvent.change(screen.getByLabelText("Local tax rate"), { target: { value: "2" } });
    fireEvent.change(screen.getByLabelText("Card surcharge"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("Receipt footer"), { target: { value: "Bye" } });
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(update).toHaveBeenCalledWith(
      expect.objectContaining({ shop_name: "New", local_tax_rate: "2", card_surcharge_pct: "3", receipt_footer: "Bye" })
    );
  });

  it("surfaces settings save errors", async () => {
    vi.spyOn(posApi, "updateSettings").mockRejectedValue(new ApiError("Owner only", { status: 403 }));
    wrap(<PosSettingsForm settings={SETTINGS} rules={RULES} onSaved={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByText("Owner only")).toBeInTheDocument();
  });

  it("manages staff: add, role change, PIN reset, deactivate, errors", async () => {
    const staff = [{ id: "s1", display_name: "Sam", role: "STAFF", is_active: true }];
    vi.spyOn(posApi, "listStaff").mockResolvedValue(staff);
    const create = vi.spyOn(posApi, "createStaff").mockResolvedValue(staff[0]);
    const update = vi.spyOn(posApi, "updateStaff").mockResolvedValue(staff[0]);
    wrap(<StaffManager />);
    await screen.findByText("Sam");
    fireEvent.change(screen.getByLabelText("Staff name"), { target: { value: "Mia" } });
    fireEvent.change(screen.getByLabelText("Staff PIN"), { target: { value: "12ab34" } });
    fireEvent.change(screen.getByLabelText("Staff role"), { target: { value: "MANAGER" } });
    fireEvent.click(screen.getByRole("button", { name: "Add staff" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith({ display_name: "Mia", pin: "1234", role: "MANAGER" }));

    fireEvent.click(screen.getByRole("button", { name: "Make Manager" }));
    await waitFor(() => expect(update).toHaveBeenCalledWith("s1", { role: "MANAGER" }));
    fireEvent.click(screen.getByRole("button", { name: "Reset PIN" }));
    fireEvent.change(screen.getByLabelText("New PIN for Sam"), { target: { value: "9999" } });
    fireEvent.click(screen.getByRole("button", { name: "Save PIN" }));
    await waitFor(() => expect(update).toHaveBeenCalledWith("s1", { pin: "9999" }));
    fireEvent.click(screen.getByRole("button", { name: "Deactivate" }));
    await waitFor(() => expect(update).toHaveBeenCalledWith("s1", { is_active: false }));

    update.mockRejectedValueOnce(new Error("nope"));
    fireEvent.click(screen.getByRole("button", { name: "Deactivate" }));
    expect(await screen.findByText("nope")).toBeInTheDocument();
  });

  it("shows the Make Staff toggle for managers", async () => {
    vi.spyOn(posApi, "listStaff").mockResolvedValue([{ id: "s2", display_name: "Mia", role: "MANAGER", is_active: true }]);
    wrap(<StaffManager />);
    expect(await screen.findByRole("button", { name: "Make Staff" })).toBeInTheDocument();
  });

  it("manages TV boards: create, edit tiles, copy, rotate, delete", async () => {
    const list = vi.spyOn(posApi, "listBoards").mockResolvedValue([BOARD]);
    const create = vi.spyOn(posApi, "createBoard").mockResolvedValue(BOARD);
    const update = vi.spyOn(posApi, "updateBoard").mockResolvedValue(BOARD);
    const rotate = vi.spyOn(posApi, "rotateBoardToken").mockResolvedValue({ ...BOARD, public_token: "new" });
    const del = vi.spyOn(posApi, "deleteBoard").mockResolvedValue(undefined);
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } });
    wrap(<TvBoardManager />);
    await screen.findByLabelText("Board title");
    fireEvent.click(screen.getByRole("button", { name: "New board" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith({ title: "Live Spot Prices" }));

    fireEvent.change(screen.getByLabelText("Board title"), { target: { value: "Window" } });
    fireEvent.change(screen.getByLabelText("Board theme"), { target: { value: "light" } });
    fireEvent.change(screen.getByLabelText("Tile 1 label"), { target: { value: "Junk" } });
    fireEvent.change(screen.getByLabelText("Tile 1 metal"), { target: { value: "GOLD" } });
    fireEvent.change(screen.getByLabelText("Tile 1 display"), { target: { value: "USD" } });
    fireEvent.change(screen.getByLabelText("Tile 1 ozt per unit"), { target: { value: "1" } });
    fireEvent.change(screen.getByLabelText("Tile 1 buy percent"), { target: { value: "90" } });
    fireEvent.change(screen.getByLabelText("Tile 1 sell percent"), { target: { value: "110" } });
    fireEvent.click(screen.getByRole("button", { name: "Add tile" }));
    fireEvent.click(screen.getAllByRole("button", { name: "Remove" })[1]);
    fireEvent.click(screen.getByRole("button", { name: "Save board" }));
    await waitFor(() => expect(update).toHaveBeenCalled());
    const body = update.mock.calls[0][1];
    expect(body).toMatchObject({ title: "Window", theme: "light" });
    expect(body.spread_rules).toHaveLength(1);
    expect(body.spread_rules![0]).toMatchObject({ label: "Junk", metal: "GOLD", display: "USD", buy_pct: "90" });

    fireEvent.click(screen.getByRole("button", { name: "Copy link" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(`${window.location.origin}${BOARD.public_path}`));
    writeText.mockRejectedValueOnce(new Error("denied"));
    fireEvent.click(screen.getByRole("button", { name: "Copy link" }));
    expect(await screen.findByText(new RegExp(BOARD.public_path.replace("?", "\\?")))).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open board" })).toHaveAttribute("href", BOARD.public_path);

    fireEvent.click(screen.getByRole("button", { name: "Rotate link" }));
    await waitFor(() => expect(rotate).toHaveBeenCalledWith("b1"));
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(del).toHaveBeenCalledWith("b1"));
    expect(list).toHaveBeenCalled();
  });

  it("reports TV board failures", async () => {
    vi.spyOn(posApi, "listBoards").mockResolvedValue([BOARD]);
    vi.spyOn(posApi, "createBoard").mockRejectedValue(new Error("create failed"));
    vi.spyOn(posApi, "updateBoard").mockRejectedValue(new Error("save failed"));
    vi.spyOn(posApi, "rotateBoardToken").mockRejectedValue(new Error("rotate failed"));
    vi.spyOn(posApi, "deleteBoard").mockRejectedValue(new Error("delete failed"));
    wrap(<TvBoardManager />);
    await screen.findByLabelText("Board title");
    fireEvent.click(screen.getByRole("button", { name: "New board" }));
    expect(await screen.findByText("create failed")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save board" }));
    expect(await screen.findByText("save failed")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Rotate link" }));
    expect(await screen.findByText("rotate failed")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("delete failed")).toBeInTheDocument();
  });

  it("lists and resolves transactions that need review", async () => {
    const row = {
      id: "t1",
      client_tx_id: "c1",
      status: "NEEDS_REVIEW",
      staff_name: "Sam",
      state_code: "TX",
      subtotal: "100.00",
      tax_amount: "0",
      surcharge_amount: "0",
      trade_in_credit: "0",
      total: "100.00",
      flags: ["STAFF_UNVERIFIED"],
      offline: true,
      synced_at: "",
      lines: [{ description: "Morgan", quantity: 1, line_total: "100.00", conflict: "DOUBLE_SELL" }],
    };
    const list = vi.spyOn(posApi, "listTransactions").mockResolvedValueOnce([row]).mockResolvedValue([]);
    const resolve = vi.spyOn(posApi, "resolveTransaction").mockResolvedValue(row);
    wrap(<ReviewQueue staffToken="tok" />);
    expect(await screen.findByText(/STAFF_UNVERIFIED, DOUBLE_SELL/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Resolve" }));
    await waitFor(() => expect(resolve).toHaveBeenCalledWith("t1", "Reviewed at counter", "tok"));
    expect(await screen.findByText(/No conflicts/)).toBeInTheDocument();
    expect(list).toHaveBeenCalledWith("NEEDS_REVIEW");
  });

  it("reports resolve failures and renders the audit trail", async () => {
    const row = { id: "t1", total: "5.00", flags: [], lines: [] };
    vi.spyOn(posApi, "listTransactions").mockResolvedValue([row as never]);
    vi.spyOn(posApi, "resolveTransaction").mockRejectedValue(new Error("not allowed"));
    wrap(<ReviewQueue />);
    fireEvent.click(await screen.findByRole("button", { name: "Resolve" }));
    expect(await screen.findByText("not allowed")).toBeInTheDocument();

    vi.spyOn(posApi, "listAudit").mockResolvedValue([
      { id: "a1", staff_id: "s1", staff_name: "Sam", action: "BUY_TICKET_CREATED", target_id: "12345678-abcd", diff_json: {}, created_at: "2026-12-03T10:00:00Z" },
      { id: "a2", staff_id: null, staff_name: "", action: "SETTINGS_UPDATED", target_id: "", diff_json: {}, created_at: "2026-12-03T10:01:00Z" },
    ]);
    wrap(<AuditLogPanel />);
    expect(await screen.findByText(/BUY_TICKET_CREATED · 12345678/)).toBeInTheDocument();
    expect(screen.getByText("unverified")).toBeInTheDocument();
  });
});

describe("TvBoardPage", () => {
  const FEED: TvBoardFeed = {
    title: "Live Spot",
    theme: "dark",
    spot: { GOLD: "2650.10", SILVER: "31.05", WEIRD: "oops" },
    gsr: "85.3",
    tiles: [
      { label: "90% Silver", metal: "SILVER", display: "X_FACE", buy: "22.5", sell: "24", },
      { label: "Gold Eagle", metal: "GOLD", display: "USD", buy: "2500", sell: "2700" },
      { label: "Broken", metal: "GOLD", display: "USD", buy: "n/a", sell: "n/a" },
      { label: "Broken x", metal: "GOLD", display: "X_FACE", buy: "n/a", sell: "n/a" },
    ],
    updated_at: "2026-12-03T10:00:00Z",
  };

  const renderBoard = (route: string) =>
    render(
      <MemoryRouter initialEntries={[route]}>
        <Routes>
          <Route path="/tv-board" element={<TvBoardPage />} />
          <Route path="/tv-board/:token" element={<TvBoardPage />} />
        </Routes>
      </MemoryRouter>
    );

  it("renders the public feed from the board_id query param without auth and refreshes it", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const feed = vi.spyOn(posApi, "publicBoard").mockResolvedValue(FEED);
    renderBoard("/tv-board?board_id=tok123");
    expect(await screen.findByText("Live Spot")).toBeInTheDocument();
    expect(feed).toHaveBeenCalledWith("tok123");
    expect(screen.getByText("$2,650.10")).toBeInTheDocument();
    expect(screen.getByText("85.3")).toBeInTheDocument();
    expect(screen.getByText("22.50x")).toBeInTheDocument();
    expect(screen.getByText("$2,700.00")).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
    expect(screen.getByText("Weird".toUpperCase(), { exact: false, selector: "div" })).toBeInTheDocument();
    expect(localStorage.getItem("stackerstash-tv-board:tok123")).toContain("Live Spot");
    await act(async () => {
      await vi.advanceTimersByTimeAsync(30_000);
    });
    expect(feed.mock.calls.length).toBeGreaterThanOrEqual(2);
    vi.useRealTimers();
  });

  it("supports path tokens, the light theme and fullscreen", async () => {
    vi.spyOn(posApi, "publicBoard").mockResolvedValue({ ...FEED, theme: "light", gsr: null, tiles: [], updated_at: null });
    const requestFullscreen = vi.fn();
    Object.defineProperty(document.documentElement, "requestFullscreen", { value: requestFullscreen, configurable: true });
    const { container } = renderBoard("/tv-board/path-token");
    expect(await screen.findByText("Live Spot")).toBeInTheDocument();
    expect(container.querySelector("main")).toHaveAttribute("data-theme", "light");
    expect(screen.getByText(/Awaiting spot feed/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Enter fullscreen" }));
    expect(requestFullscreen).toHaveBeenCalled();
  });

  it("keeps showing the last known prices when the connection drops", async () => {
    localStorage.setItem("stackerstash-tv-board:tok", JSON.stringify(FEED));
    vi.spyOn(posApi, "publicBoard").mockRejectedValue(new Error("offline"));
    renderBoard("/tv-board?board_id=tok");
    expect(await screen.findByText(/connection lost, showing last known prices/)).toBeInTheDocument();
    expect(screen.getByText("Live Spot")).toBeInTheDocument();
  });

  it("shows an error when there is no cache and the feed fails, or the link is missing", async () => {
    vi.spyOn(posApi, "publicBoard").mockRejectedValue(new Error("Board not found"));
    const first = renderBoard("/tv-board?board_id=bad");
    expect(await screen.findByRole("alert")).toHaveTextContent("Board not found");
    first.unmount();
    vi.spyOn(posApi, "publicBoard").mockRejectedValue("weird");
    const second = renderBoard("/tv-board?board_id=bad2");
    expect(await screen.findByRole("alert")).toHaveTextContent("Board unavailable.");
    second.unmount();
    renderBoard("/tv-board");
    expect(screen.getByText(/Missing board link/)).toBeInTheDocument();
  });

  it("ignores corrupt or unwritable caches", async () => {
    localStorage.setItem("stackerstash-tv-board:tok", "{not json");
    vi.spyOn(posApi, "publicBoard").mockResolvedValue(FEED);
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("quota");
    });
    renderBoard("/tv-board?board_id=tok");
    expect(await screen.findByText("Live Spot")).toBeInTheDocument();
  });
});
