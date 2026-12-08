import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { Layout } from "../components/Layout";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import {
  ApiError,
  api,
  setActiveWorkspaceId,
  setAuthToken,
  type AuthUser,
  type CollectionItem,
  type PlanSummary,
  type WantListMatch,
} from "../lib/api";
import {
  dealerApi,
  formatMoney,
  isOwnedInventory,
  notifyWantListMatches,
  saveBlob,
  type BuyTicket,
  type Consignment,
  type DealerCustomer,
  type DealerWant,
  type MemoRecord,
} from "../lib/dealerApi";
import { DealerDeskPage } from "../pages/DealerDeskPage";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  setAuthToken(null);
  setActiveWorkspaceId(null);
});

const DEALER_PLAN: PlanSummary = {
  tier: "DEALER_PRO",
  name: "Dealer Pro",
  max_vaults: null,
  max_items: null,
  owned_vault_count: 1,
  active_item_count: 3,
  enforce_tiers: true,
  dedicated_server: false,
  dealer_suite: true,
};

const MATCH: WantListMatch = {
  want_list_id: "w1",
  customer_id: "c1",
  customer_name: "Morgan Mike",
  customer_phone: "555",
  customer_email: "m@x.com",
  max_price: "450.00",
  within_budget: true,
  item_id: "i1",
  item_title: "1921-D Morgan Dollar",
  notes: "",
};

const CUSTOMER: DealerCustomer = {
  id: "c1",
  name: "Carl Consignor",
  phone: "555",
  email: "c@x.com",
  customer_type: "CONSIGNOR",
  dl_number_last4: "",
  has_id_photo: false,
  notes: "",
  exempt_alert: null,
  can_apply_exemption: true,
  certificate_count: 0,
  created_at: "2026-12-01T00:00:00Z",
};

function item(id: string, title: string, extra: Record<string, unknown> = {}): CollectionItem {
  return { id, title, status: "IN_VAULT", ownership_type: "OWNED", ...extra } as unknown as CollectionItem;
}

function consignment(extra: Partial<Consignment>): Consignment {
  return {
    id: "cg1",
    customer_id: "c1",
    customer_name: "Carl Consignor",
    item_id: "i1",
    item_title: "Morgan Dollar",
    commission_pct: "15",
    flat_fee: null,
    reserve_price: null,
    status: "ACTIVE",
    sale_price: null,
    dealer_commission: null,
    net_due_consignor: null,
    created_at: "2026-12-01T00:00:00Z",
    ...extra,
  };
}

function memo(extra: Partial<MemoRecord>): MemoRecord {
  return {
    id: "m1",
    customer_id: "c1",
    customer_name: "Other Dealer",
    item_id: "i1",
    item_title: "Peace Dollar",
    memo_price: "900",
    due_date: "2026-11-20",
    sight_seen: false,
    status: "OUT",
    is_overdue: true,
    days_overdue: 13,
    ...extra,
  };
}

function stubReads(overrides: Partial<Record<string, unknown>> = {}) {
  const values: Record<string, unknown> = {
    getSettings: {
      payout_pcts: {},
      default_payout_pcts: {},
      default_hold_days: 14,
      id_retention_days: 90,
      line_kinds: [],
    },
    listAlerts: [],
    listBuyTickets: [],
    listConsignments: [],
    listMemos: [],
    listCustomers: [CUSTOMER],
    listWantLists: [],
    ...overrides,
  };
  for (const [name, value] of Object.entries(values)) {
    vi.spyOn(dealerApi, name as keyof typeof dealerApi).mockResolvedValue(value as never);
  }
  vi.spyOn(api, "getItems").mockResolvedValue([
    item("i1", "Morgan Dollar"),
    item("i2", "Sold Coin", { status: "SOLD" }),
    item("i3", "Consigned Coin", { ownership_type: "CONSIGNED_IN" }),
    item("i4", "Legacy Coin", { ownership_type: undefined }),
  ]);
}

function renderPage(plan: PlanSummary | null | undefined = DEALER_PLAN) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <ToastProvider>
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <DealerDeskPage plan={plan} />
        </MemoryRouter>
      </QueryClientProvider>
    </ToastProvider>,
  );
}

function openTab(name: string) {
  fireEvent.click(screen.getByRole("tab", { name }));
}

function typeInto(label: string | RegExp, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

describe("Dealer Desk plan gate and alerts", () => {
  it("shows an upgrade notice without calling the API when the plan lacks the dealer suite", () => {
    const settings = vi.spyOn(dealerApi, "getSettings");
    renderPage({ ...DEALER_PLAN, tier: "UNLIMITED", dealer_suite: false });
    expect(screen.getByText("Dealer Pro required")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View plans" })).toHaveAttribute("href", "/settings#billing");
    expect(settings).not.toHaveBeenCalled();
    expect(screen.queryByRole("tablist")).not.toBeInTheDocument();
  });

  it("falls back to an upgrade notice when the API replies 402 with a required tier", async () => {
    stubReads();
    vi.spyOn(dealerApi, "getSettings").mockRejectedValue(
      new ApiError("Upgrade required", { status: 402, code: "PLAN_LIMIT_REACHED", required_tier: "DEDICATED" }),
    );
    renderPage(null);
    expect(await screen.findByText("Dealer Pro required")).toBeInTheDocument();
    expect(screen.getByText(/part of the\s+DEDICATED plan/)).toBeInTheDocument();
  });

  it("defaults the required tier to Dealer Pro and ignores non-plan errors", async () => {
    stubReads();
    vi.spyOn(dealerApi, "getSettings").mockRejectedValueOnce(new ApiError("pay", { status: 402 }));
    const first = renderPage(undefined);
    expect(await screen.findByText(/part of the\s+Dealer Pro plan/)).toBeInTheDocument();
    first.unmount();

    vi.spyOn(dealerApi, "getSettings").mockRejectedValueOnce(new Error("network down"));
    renderPage();
    expect(await screen.findByRole("tablist")).toBeInTheDocument();
    expect(screen.queryByText("Dealer Pro required")).not.toBeInTheDocument();
  });

  it("lists overdue-memo and certificate alerts in a banner", async () => {
    stubReads({
      listAlerts: [
        { code: "MEMO_OVERDUE", severity: "warning", message: "Memo overdue 3 days", ref_id: "m1", days: 3 },
        { code: "EXEMPT_CERT_EXPIRING", severity: "info", message: "NJ certificate expires soon", ref_id: "r1", days: 9 },
      ],
    });
    const first = renderPage();
    expect(await screen.findByText("2 items need attention")).toBeInTheDocument();
    expect(screen.getByText("Memo overdue 3 days")).toBeInTheDocument();
    first.unmount();

    stubReads({
      listAlerts: [{ code: "MEMO_OVERDUE", severity: "warning", message: "One late memo", ref_id: "m2", days: 1 }],
    });
    renderPage();
    expect(await screen.findByText("1 item need attention")).toBeInTheDocument();
  });
});

describe("Dealer Desk Buy Desk", () => {
  it("builds lines per kind, previews the payout and commits a ticket with want-list toasts", async () => {
    stubReads({
      listBuyTickets: [
        {
          id: "t1",
          customer_id: "c9",
          customer_name: "Jane Seller",
          subtotal: "1000",
          trade_in_offset: "0",
          total_payout: "1000.00",
          payment_method: "cash",
          hold_days: 14,
          hold_until: "2026-12-17T00:00:00Z",
          has_id_photo: true,
          has_signature: true,
          compliance_complete: true,
          created_at: "2026-12-03T00:00:00Z",
          lines: [{ id: "l1", item_id: "i1", kind: "SCRAP_GOLD", description: "14K", payout: "1000" }],
          want_list_matches: [],
        } satisfies BuyTicket,
        {
          id: "t2",
          customer_id: null,
          customer_name: "",
          subtotal: "50",
          trade_in_offset: "0",
          total_payout: "50.00",
          payment_method: "",
          hold_days: 0,
          hold_until: null,
          has_id_photo: false,
          has_signature: false,
          compliance_complete: false,
          created_at: "2026-12-03T00:00:00Z",
          lines: [
            { id: "l2", item_id: null, kind: "JUNK_SILVER", description: "90%", payout: "25" },
            { id: "l3", item_id: null, kind: "STERLING", description: "Sterling", payout: "25" },
          ],
          want_list_matches: [],
        } satisfies BuyTicket,
      ],
    });
    const calc = vi.spyOn(dealerApi, "calculate").mockResolvedValue({
      lines: [{ kind: "SCRAP_GOLD", description: "14K scrap", quantity: 1, base_value: "1200", payout_pct: "82", payout: "984.00", detail: {} }],
      subtotal: "984.00",
      trade_in_offset: "0",
      total_payout: "984.00",
      spot_prices: { GOLD: "2000" },
    });
    const create = vi.spyOn(dealerApi, "createBuyTicket").mockResolvedValue({
      id: "t3",
      customer_id: "c1",
      customer_name: "Jane",
      subtotal: "984",
      trade_in_offset: "0",
      total_payout: "984.00",
      payment_method: "",
      hold_days: 14,
      hold_until: null,
      has_id_photo: false,
      has_signature: false,
      compliance_complete: false,
      created_at: "2026-12-03T00:00:00Z",
      lines: [],
      want_list_matches: [MATCH, { ...MATCH, max_price: "300.00", within_budget: false, item_title: "Peace Dollar" }],
    });
    renderPage();

    expect(await screen.findByText("Jane Seller · 1 line")).toBeInTheDocument();
    expect(screen.getByText("Hold until " + new Date("2026-12-17T00:00:00Z").toLocaleDateString())).toBeInTheDocument();
    expect(screen.getByText("Walk-in · 2 lines")).toBeInTheDocument();
    expect(screen.getByText("No hold · ID incomplete")).toBeInTheDocument();

    // Every line kind exposes its own fields.
    for (const [kind, label] of [
      ["STERLING", "Line 1 Weight (g)"],
      ["JUNK_SILVER", "Line 1 Face value ($)"],
      ["BULLION", "Line 1 Weight (ozt)"],
      ["SLAB", "Line 1 Bid ($)"],
      ["SCRAP_GOLD", "Line 1 Karat"],
    ] as const) {
      fireEvent.change(screen.getByLabelText("Line 1 type"), { target: { value: kind } });
      expect(screen.getByLabelText(label)).toBeInTheDocument();
    }

    typeInto("Line 1 Karat", "14");
    typeInto("Line 1 Weight (g)", "12.4");
    typeInto("Line 1 payout %", "82");
    typeInto("Line 1 Karat", "");
    fireEvent.click(screen.getByRole("button", { name: "Calculate payout" }));
    await waitFor(() =>
      expect(calc).toHaveBeenCalledWith({
        lines: [{ kind: "SCRAP_GOLD", weight_g: "12.4", payout_pct: "82" }],
      }),
    );
    typeInto("Line 1 Karat", "14");
    fireEvent.click(screen.getByRole("button", { name: "Add line" }));
    expect(screen.getByLabelText("Line 2 type")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Remove line" })[1]);
    expect(screen.queryByLabelText("Line 2 type")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove line" })).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: "Calculate payout" }));
    const preview = await screen.findByLabelText("Payout preview");
    expect(within(preview).getByText("14K scrap")).toBeInTheDocument();
    expect(within(preview).getAllByText("$984.00").length).toBeGreaterThan(0);
    expect(calc).toHaveBeenCalledWith({
      lines: [{ kind: "SCRAP_GOLD", karat: 14, weight_g: "12.4", payout_pct: "82" }],
    });

    // Seller name is required.
    fireEvent.click(screen.getByRole("button", { name: "Commit ticket" }));
    expect(await screen.findByText("Seller name is required.")).toBeInTheDocument();
    expect(create).not.toHaveBeenCalled();

    typeInto("Seller name", " Jane Seller ");
    typeInto("Seller phone", "555-0100");
    typeInto("Police hold days", "14");
    fireEvent.click(screen.getByRole("button", { name: "Commit ticket" }));
    await waitFor(() => expect(create).toHaveBeenCalled());
    expect(create).toHaveBeenCalledWith({
      lines: [{ kind: "SCRAP_GOLD", karat: 14, weight_g: "12.4", payout_pct: "82" }],
      customer: { name: "Jane Seller", phone: "555-0100", customer_type: "SELLER" },
      hold_days: 14,
    });
    expect(await screen.findByText("Buy ticket saved: $984.00 paid out.")).toBeInTheDocument();
    expect(
      await screen.findByText('Want-list match: "1921-D Morgan Dollar" fits Morgan Mike (within their $450.00 budget).'),
    ).toBeInTheDocument();
    expect(
      screen.getByText('Want-list match: "Peace Dollar" fits Morgan Mike (over their $300.00 budget).'),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("Payout preview")).not.toBeInTheDocument();

    // Blank hold days means "use the workspace default".
    typeInto("Line 1 Karat", "10");
    typeInto("Seller name", "Walk In");
    fireEvent.click(screen.getByRole("button", { name: "Commit ticket" }));
    await waitFor(() => expect(create).toHaveBeenCalledTimes(2));
    expect(create.mock.calls[1][0].hold_days).toBeNull();
  });

  it("reports calculator and commit failures", async () => {
    stubReads();
    vi.spyOn(dealerApi, "calculate").mockRejectedValueOnce(new Error("No live Gold spot price"));
    vi.spyOn(dealerApi, "createBuyTicket").mockRejectedValueOnce("nope");
    renderPage();
    await screen.findByRole("tablist");
    expect(await screen.findByText("No buy tickets yet.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Calculate payout" }));
    expect(await screen.findByText("No live Gold spot price")).toBeInTheDocument();
    typeInto("Seller name", "Jane");
    fireEvent.click(screen.getByRole("button", { name: "Commit ticket" }));
    expect(await screen.findByText("Unable to save buy ticket.")).toBeInTheDocument();
  });
});

describe("Dealer Desk consignments", () => {
  it("creates agreements and walks sale, return, settlement and statements", async () => {
    stubReads({
      listConsignments: [
        consignment({ id: "cg1", item_title: "Active Coin" }),
        consignment({
          id: "cg2",
          item_title: "Sold Coin",
          status: "PENDING_SETTLEMENT",
          net_due_consignor: "1700.00",
        }),
        consignment({ id: "cg3", item_title: "Done Coin", status: "SETTLED" }),
      ],
    });
    const create = vi.spyOn(dealerApi, "createConsignment").mockResolvedValue(consignment({}));
    const sell = vi.spyOn(dealerApi, "sellConsignment").mockResolvedValue(consignment({ net_due_consignor: "1700.00" }));
    const ret = vi.spyOn(dealerApi, "returnConsignment").mockResolvedValue(consignment({ status: "RETURNED" }));
    const settle = vi.spyOn(dealerApi, "settleConsignments").mockResolvedValue([consignment({ status: "SETTLED" })]);
    const statement = vi
      .spyOn(dealerApi, "consignorStatement")
      .mockResolvedValue(new Blob(["a,b"], { type: "text/csv" }));
    const createUrl = vi.fn(() => "blob:statement");
    vi.stubGlobal("URL", { ...URL, createObjectURL: createUrl, revokeObjectURL: vi.fn() });
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    renderPage();
    openTab("Consignments");

    expect(await screen.findByText("Active Coin")).toBeInTheDocument();
    expect(screen.getByText("Due $1,700.00")).toBeInTheDocument();

    // Create: only owned, unsold items are selectable.
    const itemSelect = await screen.findByLabelText("Vault item");
    await waitFor(() => expect(within(itemSelect).getByText("Morgan Dollar")).toBeInTheDocument());
    expect(within(itemSelect).queryByText("Sold Coin")).not.toBeInTheDocument();
    expect(within(itemSelect).queryByText("Consigned Coin")).not.toBeInTheDocument();
    expect(within(itemSelect).getByText("Legacy Coin")).toBeInTheDocument();
    const createBtn = screen.getByRole("button", { name: "Create consignment" });
    expect(createBtn).toBeDisabled();
    await waitFor(() => expect(within(screen.getByLabelText("Consignor")).getByText("Carl Consignor")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("Consignor"), { target: { value: "c1" } });
    fireEvent.change(itemSelect, { target: { value: "i1" } });
    typeInto("Commission %", "15");
    typeInto("Reserve price", "1800");
    fireEvent.click(createBtn);
    await waitFor(() =>
      expect(create).toHaveBeenCalledWith({
        customer_id: "c1",
        item_id: "i1",
        commission_pct: "15",
        reserve_price: "1800",
      }),
    );
    expect(await screen.findByText("Consignment agreement created.")).toBeInTheDocument();

    // Minimal create omits blank commission / reserve.
    fireEvent.change(screen.getByLabelText("Vault item"), { target: { value: "i1" } });
    fireEvent.click(screen.getByRole("button", { name: "Create consignment" }));
    await waitFor(() => expect(create).toHaveBeenCalledTimes(2));
    expect(create.mock.calls[1][0]).toEqual({
      customer_id: "c1",
      item_id: "i1",
      commission_pct: undefined,
      reserve_price: undefined,
    });

    // Sell the active item.
    const recordSale = screen.getByRole("button", { name: "Record sale" });
    expect(recordSale).toBeDisabled();
    typeInto("Sale price for Active Coin", "2000");
    fireEvent.click(recordSale);
    await waitFor(() => expect(sell).toHaveBeenCalledWith("cg1", { sale_price: "2000" }));
    expect(await screen.findByText("Sold. Net due consignor: $1,700.00.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Return to consignor" }));
    await waitFor(() => expect(ret).toHaveBeenCalledWith("cg1"));
    expect(await screen.findByText("Returned to consignor.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Settle payout" }));
    await waitFor(() => expect(settle).toHaveBeenCalledWith({ consignment_ids: ["cg2"] }));
    expect(await screen.findByText("Consignor settled.")).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: "Statement CSV" })[0]);
    await waitFor(() => expect(statement).toHaveBeenCalledWith({ customer_id: "c1", format: "csv" }));
    await waitFor(() => expect(createUrl).toHaveBeenCalled());
    fireEvent.click(screen.getAllByRole("button", { name: "Statement PDF" })[0]);
    await waitFor(() => expect(statement).toHaveBeenCalledWith({ customer_id: "c1", format: "pdf" }));
  });

  it("surfaces hold, sale, settle, return, create and statement errors", async () => {
    stubReads({
      listConsignments: [
        consignment({ id: "cg1", item_title: "Active Coin" }),
        consignment({ id: "cg2", item_title: "Sold Coin", status: "PENDING_SETTLEMENT" }),
      ],
    });
    vi.spyOn(dealerApi, "createConsignment").mockRejectedValue(new Error("Item is already consigned"));
    vi.spyOn(dealerApi, "sellConsignment").mockRejectedValue(
      new ApiError("Police hold active until Dec 17", { status: 409, code: "HOLD_PERIOD_ACTIVE" }),
    );
    vi.spyOn(dealerApi, "returnConsignment").mockRejectedValue(new Error(""));
    vi.spyOn(dealerApi, "settleConsignments").mockRejectedValue(new Error("not pending"));
    vi.spyOn(dealerApi, "consignorStatement").mockRejectedValue(new Error("pdf failed"));
    renderPage();
    openTab("Consignments");
    await screen.findByText("Active Coin");

    typeInto("Sale price for Active Coin", "100");
    fireEvent.click(screen.getByRole("button", { name: "Record sale" }));
    expect(await screen.findByText("Police hold active until Dec 17")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Return to consignor" }));
    expect(await screen.findByText("Unable to return consignment.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Settle payout" }));
    expect(await screen.findByText("not pending")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Statement PDF" })[0]);
    expect(await screen.findByText("pdf failed")).toBeInTheDocument();

    await waitFor(() => expect(within(screen.getByLabelText("Consignor")).getByText("Carl Consignor")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("Consignor"), { target: { value: "c1" } });
    await waitFor(() => expect(within(screen.getByLabelText("Vault item")).getByText("Morgan Dollar")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("Vault item"), { target: { value: "i1" } });
    fireEvent.click(screen.getByRole("button", { name: "Create consignment" }));
    expect(await screen.findByText("Item is already consigned")).toBeInTheDocument();
  });

  it("shows an empty state when nothing is consigned", async () => {
    stubReads();
    renderPage();
    openTab("Consignments");
    expect(await screen.findByText("No consignments yet.")).toBeInTheDocument();
  });
});

describe("Dealer Desk memos", () => {
  it("sends items out and walks sight-seen, return and invoice with overdue badges", async () => {
    stubReads({
      listMemos: [
        memo({ id: "m1", item_title: "Peace Dollar" }),
        memo({ id: "m2", item_title: "Seen Coin", sight_seen: true, is_overdue: false, days_overdue: 0 }),
        memo({ id: "m3", item_title: "Back Coin", status: "RETURNED", is_overdue: false }),
      ],
    });
    const create = vi.spyOn(dealerApi, "createMemo").mockResolvedValue(memo({}));
    const sight = vi.spyOn(dealerApi, "markMemoSightSeen").mockResolvedValue(memo({ sight_seen: true }));
    const ret = vi.spyOn(dealerApi, "returnMemo").mockResolvedValue(memo({ status: "RETURNED" }));
    const invoice = vi.spyOn(dealerApi, "invoiceMemo").mockResolvedValue(memo({ status: "INVOICED" }));
    renderPage();
    openTab("Memos");

    expect(await screen.findByText("Peace Dollar")).toBeInTheDocument();
    expect(screen.getByText("13d overdue")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sight seen" })).toBeDisabled();

    await waitFor(() => expect(within(screen.getByLabelText("Memo dealer")).getByText("Carl Consignor")).toBeInTheDocument());
    await waitFor(() => expect(within(screen.getByLabelText("Vault item")).getByText("Morgan Dollar")).toBeInTheDocument());
    const send = screen.getByRole("button", { name: "Send on memo" });
    expect(send).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Memo dealer"), { target: { value: "c1" } });
    fireEvent.change(screen.getByLabelText("Vault item"), { target: { value: "i1" } });
    typeInto("Memo due date", "2026-12-20");
    typeInto("Memo price", "850");
    fireEvent.click(send);
    await waitFor(() =>
      expect(create).toHaveBeenCalledWith({
        customer_id: "c1",
        item_id: "i1",
        due_date: "2026-12-20",
        memo_price: "850",
      }),
    );
    expect(await screen.findByText("Item sent out on memo.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Vault item"), { target: { value: "i1" } });
    fireEvent.click(screen.getByRole("button", { name: "Send on memo" }));
    await waitFor(() => expect(create).toHaveBeenCalledTimes(2));
    expect(create.mock.calls[1][0].memo_price).toBeUndefined();

    fireEvent.click(screen.getByRole("button", { name: "Mark sight-seen" }));
    await waitFor(() => expect(sight).toHaveBeenCalledWith("m1"));
    expect(await screen.findByText("Marked sight-seen.")).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: "Mark returned" })[0]);
    await waitFor(() => expect(ret).toHaveBeenCalledWith("m1"));
    expect(await screen.findByText("Memo returned.")).toBeInTheDocument();

    const invoiceBtn = screen.getAllByRole("button", { name: "Invoice" })[0];
    expect(invoiceBtn).toBeDisabled();
    typeInto("Invoice price for Peace Dollar", "950");
    fireEvent.click(invoiceBtn);
    await waitFor(() => expect(invoice).toHaveBeenCalledWith("m1", { sold_price: "950" }));
    expect(await screen.findByText("Memo invoiced.")).toBeInTheDocument();
  });

  it("reports memo failures and empty ledgers", async () => {
    stubReads({ listMemos: [memo({ id: "m1" })] });
    vi.spyOn(dealerApi, "createMemo").mockRejectedValue(new Error("Item is already out"));
    vi.spyOn(dealerApi, "markMemoSightSeen").mockRejectedValue(new Error("sight failed"));
    renderPage();
    openTab("Memos");
    fireEvent.click(await screen.findByRole("button", { name: "Mark sight-seen" }));
    expect(await screen.findByText("sight failed")).toBeInTheDocument();

    await waitFor(() => expect(within(screen.getByLabelText("Memo dealer")).getByText("Carl Consignor")).toBeInTheDocument());
    await waitFor(() => expect(within(screen.getByLabelText("Vault item")).getByText("Morgan Dollar")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("Memo dealer"), { target: { value: "c1" } });
    fireEvent.change(screen.getByLabelText("Vault item"), { target: { value: "i1" } });
    typeInto("Memo due date", "2026-12-20");
    fireEvent.click(screen.getByRole("button", { name: "Send on memo" }));
    expect(await screen.findByText("Item is already out")).toBeInTheDocument();
  });

  it("shows an empty memo ledger", async () => {
    stubReads();
    renderPage();
    openTab("Memos");
    expect(await screen.findByText("No memos yet.")).toBeInTheDocument();
  });
});

describe("Dealer Desk customers", () => {
  it("adds and removes customers and flags certificate alerts", async () => {
    stubReads({
      listCustomers: [
        { ...CUSTOMER, id: "c1", name: "Expired Ed", exempt_alert: "EXEMPT_CERT_EXPIRED", certificate_count: 1 },
        { ...CUSTOMER, id: "c2", name: "Soon Sue", exempt_alert: "EXEMPT_CERT_EXPIRING", certificate_count: 2 },
        { ...CUSTOMER, id: "c3", name: "Plain Pat" },
      ],
    });
    const create = vi.spyOn(dealerApi, "createCustomer").mockResolvedValue({ ...CUSTOMER, name: "New Nina" });
    const del = vi.spyOn(dealerApi, "deleteCustomer").mockResolvedValue(undefined);
    renderPage();
    openTab("Customers");

    expect(await screen.findByText("Expired Ed")).toBeInTheDocument();
    expect(screen.getByText("Certificate expired")).toBeInTheDocument();
    expect(screen.getByText("Certificate expiring")).toBeInTheDocument();
    expect(screen.getByText(/CONSIGNOR · 1 resale cert$/)).toBeInTheDocument();
    expect(screen.getByText(/CONSIGNOR · 2 resale certs$/)).toBeInTheDocument();

    const add = screen.getByRole("button", { name: "Add customer" });
    expect(add).toBeDisabled();
    typeInto("Customer name", " New Nina ");
    typeInto("Customer phone", "555-1");
    typeInto("Customer email", "n@x.com");
    fireEvent.change(screen.getByLabelText("Customer type"), { target: { value: "WHOLESALE" } });
    fireEvent.click(add);
    await waitFor(() =>
      expect(create).toHaveBeenCalledWith({
        name: "New Nina",
        phone: "555-1",
        email: "n@x.com",
        customer_type: "WHOLESALE",
      }),
    );
    expect(await screen.findByText("Added New Nina.")).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: "Remove" })[0]);
    await waitFor(() => expect(del).toHaveBeenCalledWith("c1"));
    expect(await screen.findByText("Customer removed.")).toBeInTheDocument();
  });

  it("reports customer failures and empty state", async () => {
    stubReads({ listCustomers: [] });
    vi.spyOn(dealerApi, "createCustomer").mockRejectedValue(new Error("Invalid customer_type"));
    renderPage();
    openTab("Customers");
    expect(await screen.findByText("No customers yet.")).toBeInTheDocument();
    typeInto("Customer name", "Bad");
    fireEvent.click(screen.getByRole("button", { name: "Add customer" }));
    expect(await screen.findByText("Invalid customer_type")).toBeInTheDocument();
  });

  it("reports delete failures", async () => {
    stubReads();
    vi.spyOn(dealerApi, "deleteCustomer").mockRejectedValue(new Error("Customer has open consignments"));
    renderPage();
    openTab("Customers");
    fireEvent.click(await screen.findByRole("button", { name: "Remove" }));
    expect(await screen.findByText("Customer has open consignments")).toBeInTheDocument();
  });
});

describe("Dealer Desk want lists", () => {
  const WANT: DealerWant = {
    id: "w1",
    customer_id: "c1",
    customer_name: "Morgan Mike",
    criteria: { series: "Morgan", year_min: 1921 },
    max_price: "450.00",
    is_active: true,
    notes: "",
    reserved_item_id: null,
    last_matched_at: null,
  };

  it("creates wants, scans the vault for matches and removes entries", async () => {
    stubReads({ listWantLists: [WANT, { ...WANT, id: "w2", max_price: null, criteria: { metal_type: "SILVER" } }] });
    const create = vi.spyOn(dealerApi, "createWantList").mockResolvedValue(WANT);
    const del = vi.spyOn(dealerApi, "deleteWantList").mockResolvedValue(undefined);
    const scan = vi.spyOn(dealerApi, "scanWantListMatches").mockResolvedValueOnce([MATCH]).mockResolvedValueOnce([]);
    renderPage();
    openTab("Want Lists");

    expect(await screen.findByText("series: Morgan, year_min: 1921 · up to $450.00")).toBeInTheDocument();
    expect(screen.getByText("metal_type: SILVER")).toBeInTheDocument();

    const save = screen.getByRole("button", { name: "Save want" });
    expect(save).toBeDisabled();
    await waitFor(() => expect(within(screen.getByLabelText("Customer")).getByText("Carl Consignor")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("Customer"), { target: { value: "c1" } });
    typeInto("Want series", " Morgan ");
    typeInto("Want year from", "1921");
    typeInto("Want year to", "1921");
    typeInto("Want minimum grade", "63");
    typeInto("Want max price", "450");
    fireEvent.click(save);
    await waitFor(() =>
      expect(create).toHaveBeenCalledWith({
        customer_id: "c1",
        criteria: { series: "Morgan", year_min: 1921, year_max: 1921, grade_min: 63 },
        max_price: "450",
      }),
    );
    expect(await screen.findByText("Want list saved. New intake will be matched automatically.")).toBeInTheDocument();

    // Only the series is required in the payload; blank optional criteria are dropped.
    typeInto("Want series", "Peace");
    fireEvent.click(screen.getByRole("button", { name: "Save want" }));
    await waitFor(() => expect(create).toHaveBeenCalledTimes(2));
    expect(create.mock.calls[1][0]).toEqual({
      customer_id: "c1",
      criteria: { series: "Peace" },
      max_price: undefined,
    });

    fireEvent.click(screen.getByRole("button", { name: "Scan vault for matches" }));
    await waitFor(() => expect(scan).toHaveBeenCalledTimes(1));
    expect(await screen.findByText(/Want-list match: "1921-D Morgan Dollar" fits Morgan Mike/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Scan vault for matches" }));
    expect(await screen.findByText("No vault items match your customers' want lists.")).toBeInTheDocument();

    fireEvent.click(screen.getAllByRole("button", { name: "Remove" })[0]);
    await waitFor(() => expect(del).toHaveBeenCalledWith("w1"));
    expect(await screen.findByText("Want list removed.")).toBeInTheDocument();
  });

  it("reports want-list failures and the empty state", async () => {
    stubReads({ listWantLists: [WANT] });
    vi.spyOn(dealerApi, "createWantList").mockRejectedValue(new Error("Unknown want-list criterion"));
    vi.spyOn(dealerApi, "deleteWantList").mockRejectedValue(new Error("delete failed"));
    vi.spyOn(dealerApi, "scanWantListMatches").mockRejectedValue(new Error("scan failed"));
    renderPage();
    openTab("Want Lists");
    await screen.findByText(/series: Morgan/);
    await waitFor(() => expect(within(screen.getByLabelText("Customer")).getByText("Carl Consignor")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("Customer"), { target: { value: "c1" } });
    fireEvent.click(screen.getByRole("button", { name: "Save want" }));
    expect(await screen.findByText("Unknown want-list criterion")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(await screen.findByText("delete failed")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Scan vault for matches" }));
    expect(await screen.findByText("scan failed")).toBeInTheDocument();
  });

  it("shows an empty want-list state", async () => {
    stubReads();
    renderPage();
    openTab("Want Lists");
    expect(await screen.findByText("No want lists yet.")).toBeInTheDocument();
  });
});

describe("dealerApi client", () => {
  function stubFetch(body: unknown = {}) {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 200,
      headers: { get: () => null },
      text: async () => JSON.stringify(body),
      json: async () => body,
      blob: async () => new Blob(["x"]),
    }));
    vi.stubGlobal("fetch", fetchMock);
    return fetchMock;
  }

  it("targets the dealer endpoints with the right verbs and payloads", async () => {
    const fetchMock = stubFetch([]);
    const calls: Array<[() => Promise<unknown>, string, string]> = [
      [() => dealerApi.getSettings(), "GET", "/api/v1/dealer/settings"],
      [() => dealerApi.calculate({ lines: [] }), "POST", "/api/v1/dealer/buy-desk/calculate"],
      [() => dealerApi.listBuyTickets(), "GET", "/api/v1/dealer/buy-tickets"],
      [() => dealerApi.createBuyTicket({ lines: [] }), "POST", "/api/v1/dealer/buy-tickets"],
      [() => dealerApi.listConsignments(), "GET", "/api/v1/dealer/consignments"],
      [() => dealerApi.listConsignments("ACTIVE"), "GET", "/api/v1/dealer/consignments?status=ACTIVE"],
      [
        () => dealerApi.createConsignment({ customer_id: "c", item_id: "i" }),
        "POST",
        "/api/v1/dealer/consignments",
      ],
      [() => dealerApi.sellConsignment("a b", { sale_price: "1" }), "POST", "/api/v1/dealer/consignments/a%20b/sell"],
      [() => dealerApi.returnConsignment("x"), "POST", "/api/v1/dealer/consignments/x/return"],
      [() => dealerApi.settleConsignments({ consignment_ids: ["x"] }), "POST", "/api/v1/dealer/consignments/settle"],
      [() => dealerApi.listMemos(), "GET", "/api/v1/dealer/memos"],
      [() => dealerApi.listMemos(true), "GET", "/api/v1/dealer/memos?overdue=true"],
      [
        () => dealerApi.createMemo({ customer_id: "c", item_id: "i", due_date: "2026-12-01" }),
        "POST",
        "/api/v1/dealer/memos",
      ],
      [() => dealerApi.markMemoSightSeen("m"), "POST", "/api/v1/dealer/memos/m/sight-seen"],
      [() => dealerApi.returnMemo("m"), "POST", "/api/v1/dealer/memos/m/return"],
      [() => dealerApi.invoiceMemo("m", { sold_price: "5" }), "POST", "/api/v1/dealer/memos/m/invoice"],
      [() => dealerApi.listCustomers(), "GET", "/api/v1/dealer/customers"],
      [() => dealerApi.listCustomers("jo"), "GET", "/api/v1/dealer/customers?q=jo"],
      [() => dealerApi.createCustomer({ name: "n" }), "POST", "/api/v1/dealer/customers"],
      [() => dealerApi.deleteCustomer("c"), "DELETE", "/api/v1/dealer/customers/c"],
      [() => dealerApi.listWantLists(), "GET", "/api/v1/dealer/want-lists"],
      [
        () => dealerApi.createWantList({ customer_id: "c", criteria: { series: "x" } }),
        "POST",
        "/api/v1/dealer/want-lists",
      ],
      [() => dealerApi.deleteWantList("w"), "DELETE", "/api/v1/dealer/want-lists/w"],
      [() => dealerApi.scanWantListMatches(), "GET", "/api/v1/dealer/want-lists/matches"],
      [() => dealerApi.listAlerts(), "GET", "/api/v1/dealer/alerts"],
    ];
    for (const [call, method, url] of calls) {
      fetchMock.mockClear();
      await call();
      const [calledUrl, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
      expect(calledUrl).toBe(url);
      expect(init.method ?? "GET").toBe(method);
    }
    fetchMock.mockClear();
    const blob = await dealerApi.consignorStatement({ customer_id: "c1", format: "pdf" });
    expect(blob).toBeInstanceOf(Blob);
    expect((fetchMock.mock.calls[0] as unknown as [string])[0]).toBe(
      "/api/v1/dealer/consignments/statement?customer_id=c1&format=pdf",
    );
  });

  it("formats money, ownership and want-list notifications", () => {
    expect(formatMoney("1234.5")).toBe("$1,234.50");
    expect(formatMoney(5)).toBe("$5.00");
    expect(formatMoney(null)).toBe("—");
    expect(formatMoney(undefined)).toBe("—");
    expect(formatMoney("")).toBe("—");
    expect(formatMoney("abc")).toBe("—");

    expect(isOwnedInventory(item("a", "A"))).toBe(true);
    expect(isOwnedInventory(item("a", "A", { ownership_type: undefined }))).toBe(true);
    expect(isOwnedInventory(item("a", "A", { ownership_type: "MEMO_OUT" }))).toBe(false);
    expect(isOwnedInventory(item("a", "A", { status: "SOLD" }))).toBe(false);

    const info = vi.fn();
    expect(notifyWantListMatches({ info }, undefined)).toBe(0);
    expect(notifyWantListMatches({ info }, null)).toBe(0);
    expect(info).not.toHaveBeenCalled();
    expect(notifyWantListMatches({ info }, [{ ...MATCH, max_price: null }])).toBe(1);
    expect(info).toHaveBeenCalledWith('Want-list match: "1921-D Morgan Dollar" fits Morgan Mike.');
  });

  it("saves blobs through a temporary download link", () => {
    const create = vi.fn(() => "blob:x");
    const revoke = vi.fn();
    vi.stubGlobal("URL", { ...URL, createObjectURL: create, revokeObjectURL: revoke });
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    saveBlob("statement.csv", new Blob(["x"]));
    expect(create).toHaveBeenCalled();
    expect(click).toHaveBeenCalled();
    expect(revoke).toHaveBeenCalledWith("blob:x");
  });
});

describe("Dealer Desk navigation", () => {
  const USER: AuthUser = {
    id: "u1",
    email: "dealer@example.com",
    display_name: "Dealer",
    is_staff: false,
    is_superuser: false,
    workspace: {
      id: "ws1",
      name: "Shop",
      slug: "shop",
      default_currency: "USD",
      role: "OWNER",
      is_shared: false,
    },
    workspaces: [],
    plan: DEALER_PLAN,
  };

  function renderLayout(user: AuthUser) {
    vi.spyOn(api, "listPendingInvites").mockResolvedValue([]);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MemoryRouter initialEntries={["/"]}>
            <Routes>
              <Route element={<Layout user={user} onLogout={vi.fn()} />}>
                <Route path="/" element={<div>Home</div>} />
              </Route>
            </Routes>
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );
  }

  it("shows the Dealer Desk link only on plans that include the dealer suite", () => {
    const first = renderLayout(USER);
    expect(screen.getAllByRole("link", { name: /Dealer Desk/ })[0]).toHaveAttribute("href", "/dealer");
    first.unmount();
    renderLayout({ ...USER, plan: { ...DEALER_PLAN, tier: "UNLIMITED", dealer_suite: false } });
    expect(screen.queryByRole("link", { name: /Dealer Desk/ })).not.toBeInTheDocument();
  });
});
