import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import { api, type PlanSummary, type WantListMatch } from "../lib/api";
import {
  dealerApi,
  type Consignment,
  type DealerCustomer,
  type DealerWant,
  type MemoRecord,
} from "../lib/dealerApi";
import { DealerDeskPage } from "../pages/DealerDeskPage";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const DEALER_PLAN: PlanSummary = {
  tier: "DEALER_PRO",
  name: "Dealer Pro",
  max_vaults: null,
  max_items: null,
  owned_vault_count: 1,
  active_item_count: 3,
  enforce_tiers: true,
  dealer_suite: true,
};

const CUSTOMER: DealerCustomer = {
  id: "c1",
  name: "Carl Consignor",
  phone: "555-0101",
  email: "carl@example.com",
  customer_type: "CONSIGNOR",
  dl_number_last4: "",
  has_id_photo: false,
  notes: "VIP",
  exempt_alert: null,
  can_apply_exemption: true,
  certificate_count: 1,
  created_at: "2026-12-01T00:00:00Z",
};

const MATCH: WantListMatch = {
  want_list_id: "w1",
  customer_id: "c1",
  customer_name: "Carl Consignor",
  customer_phone: "555-0101",
  customer_email: "carl@example.com",
  max_price: "500.00",
  within_budget: true,
  item_id: "i1",
  item_title: "1921 Morgan Dollar",
  notes: "",
};

function stubReads(overrides: Partial<Record<string, unknown>> = {}) {
  const values: Record<string, unknown> = {
    getSettings: {
      payout_pcts: { SCRAP_GOLD_14K: "82" },
      default_payout_pcts: { SCRAP_GOLD_14K: "80", STERLING: "75" },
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
    { id: "i1", title: "1921 Morgan Dollar", status: "IN_VAULT", ownership_type: "OWNED" },
  ] as never);
}

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <ToastProvider>
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <DealerDeskPage plan={DEALER_PLAN} />
        </MemoryRouter>
      </QueryClientProvider>
    </ToastProvider>,
  );
}

function openTab(name: string) {
  fireEvent.click(screen.getByRole("tab", { name }));
}

describe("Dealer Desk enterprise features", () => {
  it("parses DL barcode, submits optional buy-desk fields, and releases police hold", async () => {
    stubReads({
      listBuyTickets: [
        {
          id: "t1",
          customer_id: "c1",
          customer_name: "Jane Seller",
          subtotal: "500.00",
          trade_in_offset: "50.00",
          total_payout: "450.00",
          payment_method: "CASH",
          hold_days: 14,
          hold_until: "2027-01-10T00:00:00Z",
          has_id_photo: true,
          has_signature: true,
          compliance_complete: true,
          created_at: "2026-12-27T00:00:00Z",
          lines: [{ id: "l1", item_id: "i1", kind: "SCRAP_GOLD", description: "14K Ring", payout: "500.00" }],
          want_list_matches: [],
        },
      ],
    });
    const parseSpy = vi
      .spyOn(dealerApi, "parseBarcode")
      .mockResolvedValueOnce({ full_name: "Alice Seller", dl_number_last4: "4321" })
      .mockRejectedValueOnce(new Error("bad barcode"));
    const calcSpy = vi.spyOn(dealerApi, "calculate").mockResolvedValue({
      lines: [],
      subtotal: "0",
      trade_in_offset: "50",
      total_payout: "0",
      spot_prices: {},
    });
    const createSpy = vi.spyOn(dealerApi, "createBuyTicket").mockResolvedValue({
      id: "t2",
      customer_id: "c1",
      customer_name: "Alice Seller",
      subtotal: "100",
      trade_in_offset: "50",
      total_payout: "50.00",
      payment_method: "CASH",
      hold_days: 14,
      hold_until: null,
      has_id_photo: false,
      has_signature: false,
      compliance_complete: false,
      created_at: "2026-12-27T00:00:00Z",
      lines: [],
      want_list_matches: [],
    });
    const releaseSpy = vi
      .spyOn(dealerApi, "releaseHold")
      .mockResolvedValueOnce({ item_id: "i1", hold_until: null })
      .mockRejectedValueOnce(new Error("owner only"));

    renderPage();
    expect(await screen.findByText("Buy Volume")).toBeInTheDocument();
    expect((await screen.findAllByText("$450.00")).length).toBeGreaterThanOrEqual(1);

    fireEvent.change(screen.getByLabelText("Driver's license barcode"), { target: { value: "ANSI 123" } });
    fireEvent.click(screen.getByRole("button", { name: "Parse barcode" }));
    await waitFor(() => expect(parseSpy).toHaveBeenCalledWith("ANSI 123"));
    expect(await screen.findByLabelText("Seller name")).toHaveValue("Alice Seller");
    expect(screen.getByLabelText("DL last 4")).toHaveValue("4321");

    fireEvent.change(screen.getByLabelText("Driver's license barcode"), { target: { value: "BAD" } });
    fireEvent.click(screen.getByRole("button", { name: "Parse barcode" }));
    expect(await screen.findByText("bad barcode")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Trade-in offset"), { target: { value: "50" } });
    fireEvent.change(screen.getByLabelText("Payment method"), { target: { value: "CASH" } });
    fireEvent.change(screen.getByLabelText("DL last 4"), { target: { value: "9876" } });
    fireEvent.change(screen.getByLabelText("DL last 4"), { target: { value: "4321" } });
    fireEvent.change(screen.getByLabelText("Ticket notes"), { target: { value: "Walk-in" } });
    fireEvent.click(screen.getByRole("button", { name: "Calculate payout" }));
    await waitFor(() =>
      expect(calcSpy).toHaveBeenCalledWith({ lines: [{ kind: "SCRAP_GOLD" }], trade_in_offset: "50" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Commit ticket" }));
    await waitFor(() =>
      expect(createSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          trade_in_offset: "50",
          payment_method: "CASH",
          dl_number_last4: "4321",
          notes: "Walk-in",
        }),
      ),
    );

    // Release hold modal (cancel, confirm, error)
    fireEvent.click(screen.getByRole("button", { name: /Release hold/i }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: /Release hold/i }));
    fireEvent.change(screen.getByLabelText("Hold release reason"), { target: { value: "Verified with PD" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm release" }));
    await waitFor(() => expect(releaseSpy).toHaveBeenCalledWith("i1", "Verified with PD"));
    expect(await screen.findByText("Police hold released.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Release hold/i }));
    fireEvent.change(screen.getByLabelText("Hold release reason"), { target: { value: "Retry" } });
    fireEvent.click(screen.getByRole("button", { name: "Confirm release" }));
    expect(await screen.findByText("owner only")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Close modal"));
  });

  it("supports inline quick-add consignor, flat fee, notes, status filters, and batch settle", async () => {
    const newConsignor: DealerCustomer = { ...CUSTOMER, id: "c-new", name: "Dana New" };
    const rows: Consignment[] = [
      {
        id: "cg1",
        customer_id: "c1",
        customer_name: "Carl Consignor",
        item_id: "i1",
        item_title: "Active Coin",
        commission_pct: "15",
        flat_fee: "25",
        reserve_price: "1000",
        status: "ACTIVE",
        sale_price: null,
        dealer_commission: null,
        net_due_consignor: null,
        created_at: "2026-12-01T00:00:00Z",
      },
      {
        id: "cg2",
        customer_id: "c1",
        customer_name: "Carl Consignor",
        item_id: "i2",
        item_title: "Pending Coin",
        commission_pct: null,
        flat_fee: null,
        reserve_price: null,
        status: "PENDING_SETTLEMENT",
        sale_price: "2000",
        dealer_commission: "300",
        net_due_consignor: "1700.00",
        created_at: "2026-12-01T00:00:00Z",
      },
      {
        id: "cg3",
        customer_id: "c1",
        customer_name: "Carl Consignor",
        item_id: "i3",
        item_title: "Custom Coin",
        commission_pct: null,
        flat_fee: null,
        reserve_price: null,
        status: "CUSTOM_STATE",
        sale_price: null,
        dealer_commission: null,
        net_due_consignor: null,
        created_at: "2026-12-01T00:00:00Z",
      },
    ];
    stubReads({ listConsignments: rows });
    const createCustSpy = vi
      .spyOn(dealerApi, "createCustomer")
      .mockResolvedValueOnce(newConsignor)
      .mockRejectedValueOnce(new Error("cust fail"));
    const createConsSpy = vi.spyOn(dealerApi, "createConsignment").mockResolvedValue(rows[0]);
    const settleSpy = vi
      .spyOn(dealerApi, "settleConsignments")
      .mockResolvedValueOnce([rows[1]])
      .mockRejectedValueOnce(new Error("settle fail"));

    renderPage();
    openTab("Consignments");
    expect(await screen.findByText(/15% comm · \$25\.00 flat · reserve \$1,000\.00/)).toBeInTheDocument();

    // Quick-add consignor
    fireEvent.click(screen.getByRole("button", { name: /New consignor/i }));
    fireEvent.change(screen.getByLabelText("Quick add name"), { target: { value: "Dana New" } });
    fireEvent.change(screen.getByLabelText("Quick add phone"), { target: { value: "555-2222" } });
    fireEvent.change(screen.getByLabelText("Quick add email"), { target: { value: "dana@x.com" } });
    fireEvent.change(screen.getByLabelText("Quick add type"), { target: { value: "CONSIGNOR" } });
    fireEvent.change(screen.getByLabelText("Quick add notes"), { target: { value: "Show dealer" } });
    fireEvent.click(screen.getByRole("button", { name: /Save & select/i }));
    await waitFor(() => expect(createCustSpy).toHaveBeenCalled());
    expect(await screen.findByText("Added Dana New.")).toBeInTheDocument();

    // Error branch in quick-add
    fireEvent.click(screen.getByRole("button", { name: /New consignor/i }));
    fireEvent.change(screen.getByLabelText("Quick add name"), { target: { value: "Bad" } });
    fireEvent.click(screen.getByRole("button", { name: /Save & select/i }));
    expect(await screen.findByText("cust fail")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close modal" }));

    // Create consignment with flat fee & notes
    fireEvent.change(screen.getByLabelText("Consignor"), { target: { value: "c1" } });
    await waitFor(() => expect(within(screen.getByLabelText("Vault item")).getByText("1921 Morgan Dollar")).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("Vault item"), { target: { value: "i1" } });
    fireEvent.change(screen.getByLabelText("Flat fee"), { target: { value: "50" } });
    fireEvent.change(screen.getByLabelText("Consignment notes"), { target: { value: "30-day term" } });
    fireEvent.click(screen.getByRole("button", { name: "Create consignment" }));
    await waitFor(() =>
      expect(createConsSpy).toHaveBeenCalledWith(
        expect.objectContaining({ flat_fee: "50", notes: "30-day term" }),
      ),
    );

    // Batch settle bar
    fireEvent.change(screen.getByLabelText("Settlement method"), { target: { value: "CHECK" } });
    fireEvent.change(screen.getByLabelText("Settlement reference"), { target: { value: "CHK-101" } });
    fireEvent.click(screen.getByRole("button", { name: "Settle all pending" }));
    await waitFor(() =>
      expect(settleSpy).toHaveBeenCalledWith({
        consignment_ids: ["cg2"],
        payment_method: "CHECK",
        reference: "CHK-101",
      }),
    );
    expect(await screen.findByText("Settled 1 consignment(s).")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Settle all pending" }));
    expect(await screen.findByText("settle fail")).toBeInTheDocument();

    // Status filter pills
    fireEvent.click(screen.getByRole("button", { name: /^Active \(1\)/i }));
    expect(screen.getByText("Active Coin")).toBeInTheDocument();
    expect(screen.queryByText("Pending Coin")).not.toBeInTheDocument();
  });

  it("supports memo quick-add dealer and status filter pills", async () => {
    const memos: MemoRecord[] = [
      {
        id: "m1",
        customer_id: "c1",
        customer_name: "Carl",
        item_id: "i1",
        item_title: "Overdue Coin",
        memo_price: "900",
        due_date: "2026-11-01",
        sight_seen: false,
        status: "OUT",
        is_overdue: true,
        days_overdue: 5,
      },
      {
        id: "m2",
        customer_id: "c1",
        customer_name: "Carl",
        item_id: "i2",
        item_title: "Returned Coin",
        memo_price: null,
        due_date: "2026-12-01",
        sight_seen: true,
        status: "RETURNED",
        is_overdue: false,
        days_overdue: 0,
      },
    ];
    stubReads({ listMemos: memos });
    vi.spyOn(dealerApi, "createCustomer").mockResolvedValue({ ...CUSTOMER, id: "d-new", name: "Wholesale Co" });

    renderPage();
    openTab("Memos");
    expect(await screen.findByText("Overdue Coin")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /New dealer/i }));
    fireEvent.change(screen.getByLabelText("Quick add name"), { target: { value: "Wholesale Co" } });
    fireEvent.click(screen.getByRole("button", { name: /Save & select/i }));
    expect(await screen.findByText("Added Wholesale Co.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Overdue" }));
    expect(screen.getByText("Overdue Coin")).toBeInTheDocument();
    expect(screen.queryByText("Returned Coin")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Returned" }));
    expect(screen.getByText("Returned Coin")).toBeInTheDocument();
  });

  it("supports customer search, edit modal, detail modal, and resale certificates", async () => {
    stubReads({
      listCustomers: [
        CUSTOMER,
        { ...CUSTOMER, id: "c2", name: "Bob Buyer", customer_type: "BUYER", phone: "", email: "" },
      ],
    });
    const updateSpy = vi
      .spyOn(dealerApi, "updateCustomer")
      .mockResolvedValueOnce({ ...CUSTOMER, name: "Carl Updated" })
      .mockRejectedValueOnce(new Error("update fail"));
    vi.spyOn(dealerApi, "getCustomer").mockResolvedValue({
      ...CUSTOMER,
      certificates: [
        {
          id: "cert1",
          customer_id: "c1",
          state_code: "PA",
          cert_number: "PA-99",
          expires_at: "2027-06-01",
          has_document: false,
          alert: null,
          created_at: "2026-12-01T00:00:00Z",
        },
      ],
      history: [
        {
          kind: "CONSIGNMENT",
          id: "h1",
          label: "Morgan Dollar",
          amount: "1500.00",
          status: "SETTLED",
          at: "2026-12-01T00:00:00Z",
        },
      ],
      want_list_count: 1,
    });
    const addCertSpy = vi
      .spyOn(dealerApi, "createCertificate")
      .mockResolvedValueOnce({
        id: "cert2",
        customer_id: "c1",
        state_code: "NJ",
        cert_number: "NJ-1",
        expires_at: null,
        has_document: false,
        alert: null,
        created_at: "2026-12-01T00:00:00Z",
      })
      .mockRejectedValueOnce(new Error("bad cert"));
    const delCertSpy = vi
      .spyOn(dealerApi, "deleteCertificate")
      .mockResolvedValueOnce(undefined)
      .mockRejectedValueOnce(new Error("del cert fail"));

    renderPage();
    openTab("Customers");
    expect(await screen.findByText("Carl Consignor")).toBeInTheDocument();

    // Notes input on add
    fireEvent.change(screen.getByLabelText("Customer notes"), { target: { value: "VIP note" } });
    fireEvent.change(screen.getByLabelText("Customer name"), { target: { value: "Test" } });
    const createCustSpy = vi.spyOn(dealerApi, "createCustomer").mockResolvedValue(CUSTOMER);
    fireEvent.click(screen.getByRole("button", { name: "Add customer" }));
    await waitFor(() =>
      expect(createCustSpy).toHaveBeenCalledWith(expect.objectContaining({ notes: "VIP note" })),
    );

    // Filter & Search
    fireEvent.click(screen.getByRole("button", { name: "BUYER" }));
    expect(screen.getByText("Bob Buyer")).toBeInTheDocument();
    expect(screen.queryByText("Carl Consignor")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "ALL" }));
    fireEvent.change(screen.getByLabelText("Search customers"), { target: { value: "Carl" } });
    expect(screen.queryByText("Bob Buyer")).not.toBeInTheDocument();

    // Edit modal
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("Edit customer name"), { target: { value: "Carl Updated" } });
    fireEvent.change(screen.getByLabelText("Edit customer phone"), { target: { value: "555-9999" } });
    fireEvent.change(screen.getByLabelText("Edit customer email"), { target: { value: "u@x.com" } });
    fireEvent.change(screen.getByLabelText("Edit customer type"), { target: { value: "WHOLESALE" } });
    fireEvent.change(screen.getByLabelText("Edit customer notes"), { target: { value: "Updated" } });
    fireEvent.click(screen.getByRole("button", { name: "Save customer" }));
    await waitFor(() => expect(updateSpy).toHaveBeenCalled());
    expect(await screen.findByText("Customer updated.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.click(screen.getByRole("button", { name: "Save customer" }));
    expect(await screen.findByText("update fail")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Close modal"));
    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    // Detail & Resale Certs modal
    fireEvent.click(screen.getByRole("button", { name: /Certs & History/i }));
    expect(await screen.findByText(/PA #PA-99/)).toBeInTheDocument();
    expect(screen.getByText(/CONSIGNMENT: Morgan Dollar/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Cert state"), { target: { value: "nj" } });
    fireEvent.change(screen.getByLabelText("Cert number"), { target: { value: "NJ-1" } });
    fireEvent.change(screen.getByLabelText("Cert expires"), { target: { value: "2027-01-01" } });
    fireEvent.click(screen.getByRole("button", { name: "Add certificate" }));
    await waitFor(() =>
      expect(addCertSpy).toHaveBeenCalledWith("c1", {
        state_code: "NJ",
        cert_number: "NJ-1",
        expires_at: "2027-01-01",
      }),
    );
    expect(await screen.findByText("Resale certificate added.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Cert state"), { target: { value: "XX" } });
    fireEvent.change(screen.getByLabelText("Cert number"), { target: { value: "BAD" } });
    fireEvent.click(screen.getByRole("button", { name: "Add certificate" }));
    expect(await screen.findByText("bad cert")).toBeInTheDocument();

    fireEvent.click(screen.getByLabelText("Delete certificate PA-99"));
    await waitFor(() => expect(delCertSpy).toHaveBeenCalledWith("cert1"));
    expect(await screen.findByText("Certificate removed.")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Delete certificate PA-99"));
    expect(await screen.findByText("del cert fail")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Close modal"));
  });

  it("handles want-list quick-add, pause/resume, match reserve, and empty customer detail fallback", async () => {
    const wants: DealerWant[] = [
      {
        id: "w1",
        customer_id: "c1",
        customer_name: "Carl",
        criteria: { series: "Morgan" },
        max_price: "500.00",
        is_active: true,
        notes: "",
        reserved_item_id: null,
        last_matched_at: null,
      },
      {
        id: "w2",
        customer_id: "c1",
        customer_name: "Carl",
        criteria: { series: "Peace" },
        max_price: null,
        is_active: false,
        notes: "",
        reserved_item_id: null,
        last_matched_at: null,
      },
    ];
    stubReads({ listWantLists: wants });
    vi.spyOn(dealerApi, "createCustomer").mockResolvedValue({ ...CUSTOMER, id: "wc", name: "Want Wendy" });
    const createWantSpy = vi.spyOn(dealerApi, "createWantList").mockResolvedValue(wants[0]);
    const toggleSpy = vi
      .spyOn(dealerApi, "updateWantList")
      .mockResolvedValueOnce(wants[1])
      .mockRejectedValueOnce(new Error("toggle fail"));
    vi.spyOn(dealerApi, "scanWantListMatches").mockResolvedValue([MATCH]);
    const reserveSpy = vi
      .spyOn(dealerApi, "reserveWantList")
      .mockRejectedValueOnce(new Error("reserve fail"))
      .mockResolvedValueOnce(wants[0]);

    renderPage();
    openTab("Want Lists");
    expect(await screen.findByText("series: Morgan · up to $500.00")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /New customer/i }));
    fireEvent.change(screen.getByLabelText("Quick add name"), { target: { value: "Want Wendy" } });
    fireEvent.click(screen.getByRole("button", { name: /Save & select/i }));
    expect(await screen.findByText("Added Want Wendy.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Customer"), { target: { value: "c1" } });
    fireEvent.change(screen.getByLabelText("Want notes"), { target: { value: "Call ASAP" } });
    fireEvent.click(screen.getByRole("button", { name: "Save want" }));
    await waitFor(() =>
      expect(createWantSpy).toHaveBeenCalledWith(expect.objectContaining({ notes: "Call ASAP" })),
    );

    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    await waitFor(() => expect(toggleSpy).toHaveBeenCalledWith("w1", { is_active: false }));
    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    expect(await screen.findByText("toggle fail")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Scan vault for matches" }));
    expect(await screen.findByRole("button", { name: "Reserve item" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reserve item" }));
    expect(await screen.findByText("reserve fail")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Reserve item" }));
    await waitFor(() => expect(reserveSpy).toHaveBeenCalledWith("w1", "i1"));
    expect(await screen.findByText(/Reserved "1921 Morgan Dollar"/)).toBeInTheDocument();
  });

  it("saves dealer settings defaults and surfaces errors", async () => {
    stubReads();
    const updateSpy = vi
      .spyOn(dealerApi, "updateSettings")
      .mockResolvedValueOnce({
        payout_pcts: { SCRAP_GOLD_14K: "85" },
        default_payout_pcts: { SCRAP_GOLD_14K: "80", STERLING: "75" },
        default_hold_days: 21,
        id_retention_days: 120,
        line_kinds: [],
      })
      .mockRejectedValueOnce(new Error("settings fail"));

    renderPage();
    openTab("Settings");
    const holdInput = await screen.findByLabelText("Default police hold days");
    fireEvent.change(holdInput, { target: { value: "21" } });
    fireEvent.change(screen.getByLabelText("Seller ID retention days"), { target: { value: "120" } });
    fireEvent.change(screen.getByLabelText("SCRAP GOLD 14K %"), { target: { value: "85" } });
    fireEvent.click(screen.getByRole("button", { name: "Save dealer settings" }));
    await waitFor(() =>
      expect(updateSpy).toHaveBeenCalledWith({
        payout_pcts: { SCRAP_GOLD_14K: "85", STERLING: "75" },
        default_hold_days: 21,
        id_retention_days: 120,
      }),
    );
    expect(await screen.findByText("Dealer settings saved.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Save dealer settings" }));
    expect(await screen.findByText("settings fail")).toBeInTheDocument();
  });

  it("exercises new dealerApi client methods", async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 200,
      headers: { get: () => null },
      text: async () => "{}",
      json: async () => ({}),
      blob: async () => new Blob(["x"]),
    }));
    vi.stubGlobal("fetch", fetchMock);

    await dealerApi.updateSettings({ default_hold_days: 10 });
    await dealerApi.parseBarcode("ANSI 123");
    await dealerApi.releaseHold("i/1", "Cleared");
    await dealerApi.getCustomer("c/1");
    await dealerApi.updateCustomer("c/1", { name: "Updated" });
    await dealerApi.createCertificate("c/1", { state_code: "PA", cert_number: "123" });
    await dealerApi.deleteCertificate("cert/1");
    await dealerApi.updateWantList("w/1", { is_active: false });
    await dealerApi.reserveWantList("w/1", "i1");

    expect(fetchMock).toHaveBeenCalledTimes(9);
  });
});
