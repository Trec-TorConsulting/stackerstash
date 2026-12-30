import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PosRegister } from "../components/pos/PosRegister";
import { PosSalesShift } from "../components/pos/PosSalesShift";
import { ToastProvider } from "../components/ToastProvider";
import type { PlanSummary } from "../lib/api";
import { dealerApi, type DealerCustomer } from "../lib/dealerApi";
import { posApi, type PosCatalogItem, type PosSettings, type PosTransactionRow } from "../lib/posApi";
import { resetPosOfflineForTests } from "../lib/posOffline";
import type { StateTaxRule } from "../lib/posTax";
import { PosPage } from "../pages/PosPage";

const SETTINGS: PosSettings = {
  cost_cipher: "BLACKHORSE",
  default_state_code: "TX",
  local_tax_rate: "8.25",
  card_surcharge_pct: "3",
  receipt_footer: "Thanks",
  shop_name: "Keystone Coins",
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

const CUSTOMERS: DealerCustomer[] = [
  {
    id: "c-valid",
    name: "Valid Wholesale",
    phone: "555-1",
    email: "v@x.com",
    customer_type: "WHOLESALE",
    dl_number_last4: "",
    has_id_photo: false,
    notes: "",
    exempt_alert: null,
    can_apply_exemption: true,
    certificate_count: 1,
    created_at: "2026-12-01T00:00:00Z",
  },
  {
    id: "c-exp",
    name: "Expired Co",
    phone: "555-2",
    email: "e@x.com",
    customer_type: "WHOLESALE",
    dl_number_last4: "",
    has_id_photo: false,
    notes: "",
    exempt_alert: "EXEMPT_CERT_EXPIRED",
    can_apply_exemption: false,
    certificate_count: 1,
    created_at: "2026-12-01T00:00:00Z",
  },
  {
    id: "c-soon",
    name: "Expiring Co",
    phone: "555-3",
    email: "s@x.com",
    customer_type: "WHOLESALE",
    dl_number_last4: "",
    has_id_photo: false,
    notes: "",
    exempt_alert: "EXEMPT_CERT_EXPIRING",
    can_apply_exemption: true,
    certificate_count: 1,
    created_at: "2026-12-01T00:00:00Z",
  },
];

function makeCatalogItem(idx: number, over: Partial<PosCatalogItem> = {}): PosCatalogItem {
  return {
    id: `it-${idx}`,
    sku: `SKU-${idx}`,
    title: `Inventory Item ${idx}`,
    category: "COIN",
    metal_type: idx % 2 === 0 ? "GOLD" : "SILVER",
    tax_class: idx % 3 === 0 ? "BULLION" : idx % 3 === 1 ? "NUMISMATIC" : "CURRENCY",
    grading_service: idx === 1 ? "PCGS" : "",
    grade: idx === 1 ? "MS65" : "",
    cert_number: `C${idx}`,
    serial_number: "",
    quantity: 2,
    status: "IN_VAULT",
    ownership_type: "OWNED",
    price: "10.00",
    hold_until: idx === 2 ? "2999-01-01T00:00:00Z" : null,
    cost_code: idx === 1 ? "BCK" : "",
    ...over,
  };
}

const BIG_CATALOG = Array.from({ length: 15 }, (_, i) => makeCatalogItem(i + 1));

const TX_ROWS: PosTransactionRow[] = [
  {
    id: "tx1",
    client_tx_id: "client-11112222",
    status: "COMPLETED",
    staff_name: "Alice",
    state_code: "TX",
    subtotal: "100.00",
    tax_amount: "8.25",
    surcharge_amount: "3.00",
    trade_in_credit: "20.00",
    total: "91.25",
    flags: [],
    offline: false,
    synced_at: "2026-12-30T10:00:00Z",
    lines: [{ description: "Morgan, Dollar", quantity: 1, line_total: "100.00", conflict: "" }],
  },
  {
    id: "tx2",
    client_tx_id: "client-33334444",
    status: "NEEDS_REVIEW",
    staff_name: "",
    state_code: "",
    subtotal: "50.00",
    tax_amount: "bad",
    surcharge_amount: "0.00",
    trade_in_credit: "0.00",
    total: "50.00",
    flags: ["DOUBLE_SELL"],
    offline: true,
    synced_at: "2026-12-30T11:00:00Z",
    lines: [{ description: "Peace Dollar", quantity: 1, line_total: "50.00", conflict: "SOLD" }],
  },
];

beforeEach(() => {
  resetPosOfflineForTests();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  vi.stubGlobal("URL", {
    ...URL,
    createObjectURL: vi.fn(() => "blob:x"),
    revokeObjectURL: vi.fn(),
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("PosRegister enterprise workflows", () => {
  it("browses catalog grid, toggles cost codes, filters, parks/resumes, discounts, clears, and calculates cash change", async () => {
    const sync = vi.spyOn(posApi, "syncTransactions").mockImplementation(async (txs) => ({
      results: txs.map((t) => ({
        client_tx_id: t.client_tx_id,
        status: "CREATED" as const,
        transaction_id: "srv-1",
        transaction_status: "COMPLETED",
        flags: [],
        conflicts: [],
        detail: "",
      })),
    }));

    render(
      <ToastProvider>
        <PosRegister
          workspaceId="ws-ent"
          online
          settings={SETTINGS}
          rules={RULES}
          catalog={[...BIG_CATALOG, makeCatalogItem(99, { sku: "" })]}
          customers={CUSTOMERS}
          session={{ staffId: "s1", displayName: "Alice", role: "STAFF", token: "tok", signedInAt: "x" }}
          onQueueChanged={vi.fn()}
          onCatalogChanged={vi.fn()}
        />
      </ToastProvider>,
    );

    // Show all toggle (>12)
    fireEvent.click(screen.getByRole("button", { name: "Show all 16 items" }));
    expect(screen.getByText("Inventory Item 99")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show fewer" }));

    // Cost code visibility toggle
    expect(screen.queryByText("BCK")).not.toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Toggle dealer cost codes"));
    expect(screen.getByText("BCK")).toBeInTheDocument();
    expect(screen.getByText("Hold")).toBeInTheDocument();

    // Filter pills & search
    fireEvent.click(screen.getByRole("button", { name: "Bullion" }));
    fireEvent.click(screen.getByRole("button", { name: "Numismatic" }));
    fireEvent.click(screen.getByRole("button", { name: "Currency" }));
    fireEvent.click(screen.getByRole("button", { name: "Gold" }));
    fireEvent.click(screen.getByRole("button", { name: "Silver" }));
    fireEvent.click(screen.getByRole("button", { name: "All" }));
    fireEvent.change(screen.getByLabelText("Search POS catalog"), { target: { value: "zzzz" } });
    expect(screen.getByText("No inventory items match this filter.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search POS catalog"), { target: { value: "SKU-1" } });

    // One-tap add to cart
    fireEvent.click(screen.getByRole("button", { name: /SKU-1 — Inventory Item 1/ }));
    expect(await screen.findByText("Inventory Item 1")).toBeInTheDocument();

    // Discount & Park / Discard / Resume
    fireEvent.click(screen.getByRole("button", { name: "5% off" }));
    fireEvent.click(screen.getByRole("button", { name: "10% off" }));
    expect(await screen.findByText(/Applied 10% discount/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Park sale/i }));
    expect(await screen.findByText("Sale parked.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    expect(await screen.findByText("Inventory Item 1")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Park sale/i }));
    fireEvent.click(screen.getByRole("button", { name: "Discard" }));
    expect(screen.queryByText(/Parked sales/)).not.toBeInTheDocument();

    // Re-add, test Clear, then re-add for checkout
    fireEvent.click(screen.getByRole("button", { name: /SKU-1 — Inventory Item 1/ }));
    fireEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.getByText("Scan an item to begin a sale.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /SKU-1 — Inventory Item 1/ }));

    // Customer attachment with alert checks & valid cert auto-exempt
    fireEvent.change(screen.getByLabelText("Checkout customer"), { target: { value: "c-exp" } });
    expect(screen.getByText(/Resale cert expired/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Checkout customer"), { target: { value: "c-soon" } });
    expect(screen.getByText(/Resale cert expiring soon/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Checkout customer"), { target: { value: "c-valid" } });
    expect(screen.getByText(/Tax-exempt cert valid/)).toBeInTheDocument();

    // Quick cash Exact & $20 on $10 due -> change due $10.00
    fireEvent.click(screen.getByRole("button", { name: "Exact" }));
    fireEvent.click(screen.getByRole("button", { name: "Remove CASH tender" }));
    fireEvent.click(screen.getByRole("button", { name: "$20" }));
    expect(await screen.findByText("Change due: $10.00")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Cash received"), { target: { value: "50" } });
    expect(screen.getByText("Change due: $40.00")).toBeInTheDocument();
    // Apply $20 again when remaining is 0 is a safe no-op
    fireEvent.click(screen.getByRole("button", { name: "$20" }));

    fireEvent.click(screen.getByRole("button", { name: "Complete sale" }));
    await waitFor(() => expect(sync).toHaveBeenCalled());
    expect(sync.mock.calls[0][0][0]).toMatchObject({ customer_id: "c-valid", resale_exempt: true });
  });
});

describe("PosSalesShift & PosPage integration", () => {
  it("loads shift ledger, filters, exports CSV, downloads PDF, and handles errors/offline", async () => {
    vi.spyOn(posApi, "listTransactions").mockResolvedValueOnce(TX_ROWS).mockRejectedValueOnce(new Error("tx down"));
    vi.spyOn(posApi, "receiptPdf")
      .mockResolvedValueOnce(new Blob(["pdf"]))
      .mockRejectedValueOnce(new Error("pdf down"));

    const { unmount } = render(
      <ToastProvider>
        <PosSalesShift online />
      </ToastProvider>,
    );

    expect(await screen.findByText("Alice")).toBeInTheDocument();
    expect(screen.getByText("Owner")).toBeInTheDocument();
    expect(screen.getByText("$141.25")).toBeInTheDocument(); // 91.25 + 50.00 gross
    expect(screen.getByText("DOUBLE_SELL")).toBeInTheDocument();

    // Filter pills & search
    fireEvent.click(screen.getByRole("button", { name: /NEEDS REVIEW \(1\)/i }));
    expect(screen.queryByText("Alice")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /ALL \(2\)/i }));
    fireEvent.change(screen.getByLabelText("Search POS transactions"), { target: { value: "no-match" } });
    expect(screen.getByText("No synced POS transactions match this view.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search POS transactions"), { target: { value: "" } });

    // Export Shift CSV & PDF receipt (+ error)
    fireEvent.click(screen.getByRole("button", { name: /Export Shift CSV/i }));
    fireEvent.click(screen.getAllByRole("button", { name: "PDF" })[0]);
    await waitFor(() => expect(posApi.receiptPdf).toHaveBeenCalledWith("tx1"));
    fireEvent.click(screen.getAllByRole("button", { name: "PDF" })[0]);
    expect(await screen.findByText("pdf down")).toBeInTheDocument();

    // Refresh error state
    fireEvent.click(screen.getByRole("button", { name: /Refresh/i }));
    expect(await screen.findByText("tx down")).toBeInTheDocument();
    unmount();

    // Offline state
    render(
      <ToastProvider>
        <PosSalesShift online={false} />
      </ToastProvider>,
    );
    expect(await screen.findByText(/Shift ledger requires a connection/)).toBeInTheDocument();
  });

  it("renders Sales & Shift tab and shop name badge in PosPage even when customer preload fails", async () => {
    vi.spyOn(posApi, "getSettings").mockResolvedValue(SETTINGS);
    vi.spyOn(posApi, "listTaxRules").mockResolvedValue(RULES);
    vi.spyOn(posApi, "listStaff").mockResolvedValue([]);
    vi.spyOn(posApi, "catalog").mockResolvedValue(BIG_CATALOG.slice(0, 2));
    vi.spyOn(posApi, "listTransactions").mockResolvedValue(TX_ROWS);
    vi.spyOn(dealerApi, "listCustomers").mockRejectedValue(new Error("crm offline"));

    render(
      <ToastProvider>
        <MemoryRouter>
          <PosPage plan={{ tier: "DEALER_PRO", dealer_suite: true } as PlanSummary} />
        </MemoryRouter>
      </ToastProvider>,
    );

    expect(await screen.findByText("Keystone Coins")).toBeInTheDocument();
    expect(screen.getByText("2 items")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "Sales & Shift" }));
    expect(await screen.findByText("Synced Sales Ledger")).toBeInTheDocument();
  });
});
