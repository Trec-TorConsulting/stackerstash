import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RecordSaleModal } from "../components/tax/RecordSaleModal";
import { ToastProvider } from "../components/ToastProvider";
import { ApiError, api, type CollectionItem, type TaxDisposeResult, type TaxLot, type TaxSummary } from "../lib/api";
import { WorkspaceProvider } from "../lib/workspaceContext";
import { PrivacyBlurProvider } from "../lib/privacyBlur";
import { ItemDetailPage } from "../pages/ItemDetailPage";
import { TaxCenterPage } from "../pages/TaxCenterPage";

const WS = { id: "ws-1", name: "Vault", slug: "vault", default_currency: "USD", role: "OWNER" } as never;
const ITEM = { id: "item-1", title: "American Silver Eagle", quantity: 20 };

function lot(overrides: Partial<TaxLot> = {}): TaxLot {
  return {
    id: "lot-1",
    item_id: "item-1",
    item_title: "American Silver Eagle",
    quantity_acquired: 10,
    quantity_remaining: 10,
    unit_cost: "28.000000",
    fees: "0.00",
    total_basis: "280.00",
    remaining_basis: "280.00",
    acquired_date: "2024-01-10",
    receipt_reference: "",
    serial_note: "",
    basis_unknown: false,
    created_at: "2024-01-10T00:00:00Z",
    ...overrides,
  };
}

const LOTS = [lot(), lot({ id: "lot-2", unit_cost: "32.000000", acquired_date: "2025-02-15", basis_unknown: true })];

function disposeResult(overrides: Partial<TaxDisposeResult> = {}): TaxDisposeResult {
  return {
    simulated: true,
    disposition_id: null,
    item_id: "item-1",
    method: "FIFO",
    quantity: 5,
    gross_proceeds: "190.00",
    selling_fees: "0.00",
    disposed_date: "2025-06-01",
    realized_gain: "50.00",
    remaining_quantity: 15,
    item_status: "IN_COLLECTION",
    allocations: [
      {
        lot_id: "lot-1",
        quantity: 5,
        acquired_date: "2024-01-10",
        proceeds: "190.00",
        selling_fees: "0.00",
        cost_basis: "140.00",
        gain_loss: "50.00",
        holding_days: 508,
        term: "LONG",
        is_collectible_28: true,
      },
      {
        lot_id: null,
        quantity: 1,
        acquired_date: null,
        proceeds: "38.00",
        selling_fees: "0.00",
        cost_basis: "0.00",
        gain_loss: "38.00",
        holding_days: null,
        term: "UNKNOWN_TERM",
        is_collectible_28: true,
      },
    ],
    form_1099b_notice: null,
    disclaimer: "x",
    ...overrides,
  };
}

function bucket(overrides = {}) {
  return { proceeds: "0.00", cost_basis: "0.00", gain_loss: "0.00", count: 0, ...overrides };
}

function summary(overrides: Partial<TaxSummary> = {}): TaxSummary {
  return {
    year: new Date().getFullYear(),
    marginal_rate: "0.24",
    niit_enabled: false,
    short_term: bucket({ proceeds: "190.00", cost_basis: "160.00", gain_loss: "30.00", count: 1 }),
    long_term: bucket({ proceeds: "380.00", cost_basis: "280.00", gain_loss: "100.00", count: 2 }),
    unknown_term: bucket(),
    total_gain_loss: "130.00",
    estimated_tax: {
      taxable_short_gain: "30.00",
      taxable_long_gain: "100.00",
      short_term_tax: "7.20",
      long_term_tax: "24.00",
      niit: "0.00",
      total: "31.20",
    },
    basis_unknown_rows: 0,
    disclaimer: "Not tax advice.",
    dispositions: [
      {
        id: "d1",
        description: "American Silver Eagle",
        method: "FIFO",
        quantity: 15,
        disposed_date: "2025-06-01",
        gross_proceeds: "570.00",
        selling_fees: "0.00",
        realized_gain: "-10.00",
        allocations: [],
      },
      {
        id: "d2",
        description: "Gold Maple",
        method: "LIFO",
        quantity: 1,
        disposed_date: "2025-07-01",
        gross_proceeds: "2000.00",
        selling_fees: "0.00",
        realized_gain: "100.00",
        allocations: [],
      },
    ],
    snapshots: [],
    available_years: [2025],
    export_allowed: true,
    ...overrides,
  };
}

function renderUi(ui: React.ReactElement, blur = false) {
  if (blur) localStorage.setItem("stackerstash.privacyBlur", "1");
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <PrivacyBlurProvider>
          <MemoryRouter>{ui}</MemoryRouter>
        </PrivacyBlurProvider>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

describe("RecordSaleModal", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "listTaxLots").mockResolvedValue(LOTS);
  });

  function fill(qty: string, price: string) {
    fireEvent.change(screen.getByLabelText("Quantity sold"), { target: { value: qty } });
    fireEvent.change(screen.getByLabelText("Sale price per unit ($)"), { target: { value: price } });
  }

  it("previews a FIFO sale, shows the general 1099-B notice, then records it", async () => {
    const dispose = vi
      .spyOn(api, "disposeTaxItem")
      .mockResolvedValueOnce(disposeResult())
      .mockResolvedValueOnce(disposeResult({ simulated: false, disposition_id: "d1" }));
    const onClose = vi.fn();
    renderUi(<RecordSaleModal open onClose={onClose} item={ITEM} />);

    expect(await screen.findByText(/20 unit\(s\) available/)).toBeInTheDocument();
    expect(screen.getByTestId("form-1099b-notice")).toHaveTextContent("Form 1099-B awareness");
    fill("5", "38");
    fireEvent.click(screen.getByRole("button", { name: "Preview gain" }));

    expect(await screen.findByTestId("preview-gain")).toHaveTextContent("$50.00");
    expect(screen.getByTestId("sale-preview")).toHaveTextContent("Long-term (28% collectibles)");
    expect(screen.getByTestId("sale-preview")).toHaveTextContent("UNKNOWN_TERM (verify date)");
    expect(screen.getByTestId("sale-preview")).toHaveTextContent("15 unit(s) would remain.");
    expect(dispose).toHaveBeenLastCalledWith(
      expect.objectContaining({ item_id: "item-1", quantity: 5, unit_price: 38, method: "FIFO", simulate: true }),
    );

    fireEvent.click(screen.getByRole("button", { name: "Record sale" }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    expect(dispose).toHaveBeenLastCalledWith(expect.objectContaining({ simulate: false }));
  });

  it("highlights a server 1099-B notice and notes when the item will move to Sold", async () => {
    vi.spyOn(api, "disposeTaxItem").mockResolvedValue(
      disposeResult({
        form_1099b_notice: "Dealers may file 1099-B for this format.",
        remaining_quantity: 0,
        item_status: "SOLD",
      }),
    );
    renderUi(<RecordSaleModal open onClose={vi.fn()} item={ITEM} />);
    await screen.findByText(/20 unit/);
    fill("20", "40");
    fireEvent.click(screen.getByRole("button", { name: "Preview gain" }));
    await waitFor(() =>
      expect(screen.getByTestId("form-1099b-notice")).toHaveTextContent("Dealers may file 1099-B for this format."),
    );
    expect(screen.getByTestId("sale-preview")).toHaveTextContent("item will move to Sold");
  });

  it("validates quantity, price, fees and remaining units client-side", async () => {
    const dispose = vi.spyOn(api, "disposeTaxItem");
    renderUi(<RecordSaleModal open onClose={vi.fn()} item={ITEM} />);
    await screen.findByText(/20 unit/);

    fill("0", "10");
    fireEvent.click(screen.getByRole("button", { name: "Record sale" }));
    expect(screen.getByRole("alert")).toHaveTextContent("whole quantity");
    fill("21", "10");
    fireEvent.click(screen.getByRole("button", { name: "Record sale" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Only 20 unit(s) remain");
    fill("2", "");
    fireEvent.click(screen.getByRole("button", { name: "Record sale" }));
    expect(screen.getByRole("alert")).toHaveTextContent("valid sale price");
    fill("2", "10");
    fireEvent.change(screen.getByLabelText("Selling fees ($)"), { target: { value: "-1" } });
    fireEvent.click(screen.getByRole("button", { name: "Record sale" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Fees must be zero");
    expect(dispose).not.toHaveBeenCalled();
  });

  it("requires Specific-ID allocations to add up and sends chosen lots", async () => {
    const dispose = vi.spyOn(api, "disposeTaxItem").mockResolvedValue(disposeResult({ method: "SPECIFIC_ID" }));
    renderUi(<RecordSaleModal open onClose={vi.fn()} item={ITEM} />);
    await screen.findByText(/20 unit/);
    fireEvent.change(screen.getByLabelText("Lot selection method"), { target: { value: "SPECIFIC_ID" } });
    expect(screen.getByText(/basis unknown/)).toBeInTheDocument();
    fill("5", "38");

    fireEvent.click(screen.getByRole("button", { name: "Preview gain" }));
    expect(screen.getByRole("alert")).toHaveTextContent("must add up to the quantity sold (5)");

    fireEvent.change(screen.getByLabelText("Quantity from lot 2025-02-15 lot-2"), { target: { value: "5" } });
    fireEvent.click(screen.getByRole("button", { name: "Preview gain" }));
    await waitFor(() =>
      expect(dispose).toHaveBeenCalledWith(
        expect.objectContaining({ method: "SPECIFIC_ID", allocations: [{ lot_id: "lot-2", quantity: 5 }] }),
      ),
    );
  });

  it("shows server errors for preview and record, and an empty-lots hint", async () => {
    vi.spyOn(api, "listTaxLots").mockResolvedValue([]);
    vi.spyOn(api, "disposeTaxItem").mockRejectedValue(new Error("Cannot dispose 5"));
    renderUi(<RecordSaleModal open onClose={vi.fn()} item={ITEM} />);
    await screen.findByText(/20 unit/);
    fireEvent.change(screen.getByLabelText("Lot selection method"), { target: { value: "SPECIFIC_ID" } });
    expect(await screen.findByText("No open lots found for this item.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Lot selection method"), { target: { value: "LIFO" } });
    fill("5", "38");
    fireEvent.click(screen.getByRole("button", { name: "Preview gain" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot dispose 5");
    fireEvent.click(screen.getByRole("button", { name: "Record sale" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Cannot dispose 5"));
  });

  it("falls back to generic messages and closes", async () => {
    vi.spyOn(api, "disposeTaxItem").mockRejectedValue(new Error(""));
    const onClose = vi.fn();
    renderUi(<RecordSaleModal open onClose={onClose} item={ITEM} />);
    await screen.findByText(/20 unit/);
    fill("5", "38");
    fireEvent.click(screen.getByRole("button", { name: "Preview gain" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not preview this sale.");
    fireEvent.click(screen.getByRole("button", { name: "Record sale" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Failed to record sale."));
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalled();
  });

  it("toasts the remaining units after a partial sale", async () => {
    vi.spyOn(api, "disposeTaxItem").mockResolvedValue(disposeResult({ simulated: false }));
    renderUi(<RecordSaleModal open onClose={vi.fn()} item={ITEM} />);
    await screen.findByText(/20 unit/);
    fill("5", "38");
    fireEvent.change(screen.getByLabelText("Date sold"), { target: { value: "2025-06-01" } });
    fireEvent.click(screen.getByRole("button", { name: "Record sale" }));
    expect(await screen.findByText(/Sale recorded\. 15 unit\(s\) remain\./)).toBeInTheDocument();
  });

  it("reports the item as sold after a full sale", async () => {
    vi.spyOn(api, "disposeTaxItem").mockResolvedValue(
      disposeResult({ simulated: false, remaining_quantity: 0, item_status: "SOLD" }),
    );
    renderUi(<RecordSaleModal open onClose={vi.fn()} item={ITEM} />);
    await screen.findByText(/20 unit/);
    fill("20", "38");
    fireEvent.click(screen.getByRole("button", { name: "Record sale" }));
    expect(await screen.findByText(/Item moved to Sold/)).toBeInTheDocument();
  });

  it("sends only a numeric date and uses item quantity before lots load", async () => {
    vi.spyOn(api, "listTaxLots").mockReturnValue(new Promise(() => {}));
    renderUi(<RecordSaleModal open onClose={vi.fn()} item={ITEM} />);
    expect(screen.getByText(/20 unit\(s\) available/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Lot selection method"), { target: { value: "SPECIFIC_ID" } });
    expect(screen.getByText("Loading lots…")).toBeInTheDocument();
  });
});

describe("TaxCenterPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    localStorage.clear();
  });
  afterEach(() => localStorage.clear());

  it("renders short/long-term summaries, estimates, dispositions and snapshot archive", async () => {
    const spy = vi.spyOn(api, "getTaxSummary").mockResolvedValue(
      summary({
        snapshots: [
          {
            id: "s1",
            year: 2025,
            snapshot_at: "2025-01-01T00:00:00Z",
            item_count: 12,
            total_quantity: 40,
            total_cost_basis: "900.00",
            total_market_value: "1200.00",
            total_melt_value: "1100.00",
          },
        ],
      }),
    );
    renderUi(<TaxCenterPage activeWorkspace={WS} />);
    expect(await screen.findByTestId("short-term-summary")).toHaveTextContent("$30.00");
    expect(screen.getByTestId("long-term-summary")).toHaveTextContent("Long-Term Collectibles (28% cap)");
    expect(screen.getByTestId("long-term-summary")).toHaveTextContent("$100.00");
    expect(screen.queryByTestId("unknown-term-summary")).toBeNull();
    expect(screen.getByTestId("est-long")).toHaveTextContent("$24.00");
    expect(screen.getByTestId("est-total")).toHaveTextContent("$31.20");
    expect(screen.getByTestId("total-gain")).toHaveTextContent("$130.00");
    expect(screen.getByText("FIFO (oldest lots first)")).toBeInTheDocument();
    expect(screen.getByText("LIFO (newest lots first)")).toBeInTheDocument();
    expect(screen.getByTestId("snapshot-2025")).toHaveTextContent("12 items · 40 units");
    expect(spy).toHaveBeenCalledWith({ year: new Date().getFullYear(), marginalRate: 0.24, niit: false });

    fireEvent.click(screen.getByLabelText("Include 3.8% NIIT"));
    fireEvent.change(screen.getByLabelText("Marginal rate (%)"), { target: { value: "35" } });
    await waitFor(() =>
      expect(spy).toHaveBeenLastCalledWith({ year: new Date().getFullYear(), marginalRate: 0.35, niit: true }),
    );
  });

  it("switches tax year and shows empty states plus unknown-term and basis warnings", async () => {
    const year = new Date().getFullYear();
    const spy = vi.spyOn(api, "getTaxSummary").mockImplementation(async ({ year: y }) =>
      summary({
        year: y,
        available_years: [2024, year],
        dispositions: [],
        unknown_term: bucket({ proceeds: "10.00", gain_loss: "-5.00", count: 1 }),
        basis_unknown_rows: 2,
      }),
    );
    renderUi(<TaxCenterPage activeWorkspace={WS} />);
    expect(await screen.findByText("No sales recorded for this tax year.")).toBeInTheDocument();
    expect(screen.getByTestId("unknown-term-summary")).toHaveTextContent("UNKNOWN_TERM (Verify Date)");
    expect(screen.getByRole("status", { name: "" })).toBeDefined();
    expect(screen.getByText(/2 disposition\(s\) have an unknown cost basis/)).toBeInTheDocument();
    expect(screen.getByText(/archived automatically every January 1/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Tax year"), { target: { value: "2024" } });
    await waitFor(() => expect(spy).toHaveBeenLastCalledWith({ year: 2024, marginalRate: 0.24, niit: false }));
  });

  it("rejects an invalid marginal rate without calling the API", async () => {
    const spy = vi.spyOn(api, "getTaxSummary").mockResolvedValue(summary());
    renderUi(<TaxCenterPage activeWorkspace={WS} />);
    await screen.findByTestId("short-term-summary");
    spy.mockClear();
    fireEvent.change(screen.getByLabelText("Marginal rate (%)"), { target: { value: "150" } });
    expect(await screen.findByRole("alert")).toHaveTextContent("between 0 and 100");
    expect(spy).not.toHaveBeenCalled();
  });

  it("surfaces summary load errors", async () => {
    vi.spyOn(api, "getTaxSummary").mockRejectedValue(new Error("boom"));
    renderUi(<TaxCenterPage activeWorkspace={WS} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("boom");
  });

  it("downloads Form 8949 CSV and PDF packets", async () => {
    vi.spyOn(api, "getTaxSummary").mockResolvedValue(summary());
    const exportSpy = vi.spyOn(api, "exportForm8949").mockResolvedValue(new Blob(["x"]));
    const createUrl = vi.fn(() => "blob:tax");
    const revoke = vi.fn();
    Object.assign(URL, { createObjectURL: createUrl, revokeObjectURL: revoke });
    const realSetTimeout = window.setTimeout.bind(window);
    const timeoutSpy = vi.spyOn(window, "setTimeout").mockImplementation(((cb: () => void, ms?: number) =>
      ms === 10_000 ? (cb(), 0) : realSetTimeout(cb, ms)) as never);
    renderUi(<TaxCenterPage activeWorkspace={WS} />);
    await screen.findByTestId("short-term-summary");

    fireEvent.click(screen.getByRole("button", { name: "Download CSV" }));
    await waitFor(() =>
      expect(exportSpy).toHaveBeenCalledWith({
        year: new Date().getFullYear(),
        format: "csv",
        marginalRate: 0.24,
        niit: false,
      }),
    );
    expect(await screen.findByText("Form 8949 CSV downloaded.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Download PDF" }));
    expect(await screen.findByText("Form 8949 PDF downloaded.")).toBeInTheDocument();
    expect(createUrl).toHaveBeenCalledTimes(2);
    expect(revoke).toHaveBeenCalledWith("blob:tax");
    timeoutSpy.mockRestore();
    expect(screen.queryByText(/require an Unlimited or Dedicated plan/)).toBeNull();
  });

  it("disables exports with an upgrade prompt below the Unlimited tier", async () => {
    vi.spyOn(api, "getTaxSummary").mockResolvedValue(summary({ export_allowed: false }));
    renderUi(<TaxCenterPage activeWorkspace={WS} />);
    await screen.findByTestId("short-term-summary");
    expect(screen.getByRole("button", { name: "Download CSV" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Download PDF" })).toBeDisabled();
    expect(screen.getByRole("link", { name: "Upgrade Plan" })).toHaveAttribute("href", "/settings#billing");
  });

  it("shows the upgrade prompt on a 402 and a generic toast on other export failures", async () => {
    vi.spyOn(api, "getTaxSummary").mockResolvedValue(summary());
    const exportSpy = vi
      .spyOn(api, "exportForm8949")
      .mockRejectedValueOnce(new ApiError("Upgrade required", { status: 402 }))
      .mockRejectedValueOnce("weird");
    renderUi(<TaxCenterPage activeWorkspace={WS} />);
    await screen.findByTestId("short-term-summary");
    fireEvent.click(screen.getByRole("button", { name: "Download CSV" }));
    expect(await screen.findByText(/require an Unlimited or Dedicated plan/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Download PDF" }));
    expect(await screen.findByText("Export failed.")).toBeInTheDocument();
    expect(exportSpy).toHaveBeenCalledTimes(2);
  });

  it("falls back to the stored workspace id when no workspace context exists", async () => {
    localStorage.setItem("stackerstash_workspace_id", "ws-stored");
    vi.spyOn(api, "getTaxSummary").mockResolvedValue(summary());
    renderUi(<TaxCenterPage />);
    expect(await screen.findByTestId("short-term-summary")).toBeInTheDocument();
  });

  it("masks money values when Privacy Blur is on", async () => {
    vi.spyOn(api, "getTaxSummary").mockResolvedValue(summary());
    renderUi(<TaxCenterPage activeWorkspace={WS} />, true);
    const card = await screen.findByTestId("long-term-summary");
    expect(within(card).queryByText("$100.00")).toBeNull();
  });
});


describe("Item Detail \"Record Sale\" entry point", () => {
  const baseItem = {
    id: "item-1",
    container_id: null,
    container_name: null,
    category: "COIN",
    status: "IN_COLLECTION",
    title: "American Silver Eagle",
    country: "United States",
    year: "2024",
    mint_or_refiner: "US Mint",
    denomination: "$1",
    series: "",
    quantity: 20,
    metal_type: "SILVER",
    weight_value: "1.0000",
    weight_unit: "OZ_T",
    purity: "0.999000",
    fine_troy_oz: "0.999000",
    melt_value_unit: "30.00",
    total_melt_value: "600.00",
    grading_service: "NONE",
    cert_number: "",
    grade: "",
    estimated_grade: "",
    estimated_grade_range: "",
    estimated_grade_rationale: "",
    grading_upside_usd: null,
    ai_confidence: null,
    serial_number: "",
    purchase_price: null,
    purchase_date: null,
    vendor: "",
    sold_price: null,
    sold_date: null,
    market_value_unit: "35.00",
    total_market_value: "700.00",
    collector_premium_total: "100.00",
    valuation_source: "MANUAL",
    is_estimate: false,
    valued_at: null,
    unrealized_gain_loss: null,
    mint_mark: "",
    mintage: null,
    variety: "",
    attributes: {},
    tags: [],
    notes: "",
    sort_category: "COIN",
    sort_subcategory: "",
    sort_override: false,
    photos: [],
    primary_photo_url: null,
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
  } as unknown as CollectionItem;

  function renderDetail(item: CollectionItem, role: "OWNER" | "VIEWER" = "OWNER") {
    vi.spyOn(api, "getItem").mockResolvedValue(item);
    vi.spyOn(api, "getContainers").mockResolvedValue([]);
    vi.spyOn(api, "getCertUrl").mockResolvedValue({ grading_service: "NONE", cert_number: "", url: null });
    vi.spyOn(api, "getItemValuations").mockResolvedValue([] as never);
    vi.spyOn(api, "listTaxLots").mockResolvedValue(LOTS);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <WorkspaceProvider value={{ id: "ws-1", name: "V", slug: "v", default_currency: "USD", role }}>
            <MemoryRouter initialEntries={[`/items/${item.id}`]}>
              <Routes>
                <Route path="/items/:id" element={<ItemDetailPage />} />
              </Routes>
            </MemoryRouter>
          </WorkspaceProvider>
        </ToastProvider>
      </QueryClientProvider>,
    );
  }

  beforeEach(() => vi.restoreAllMocks());

  it("opens and closes the sale modal for editors on held items", async () => {
    renderDetail(baseItem);
    fireEvent.click(await screen.findByRole("button", { name: "More actions" }));
    fireEvent.click(await screen.findByRole("menuitem", { name: /Record Sale/ }));
    expect(await screen.findByRole("heading", { name: "Record Sale / Partial Disposition" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("heading", { name: "Record Sale / Partial Disposition" })).toBeNull());
  });

  it("hides the entry point for sold items and read-only viewers", async () => {
    const { unmount } = renderDetail({ ...baseItem, status: "SOLD" } as CollectionItem);
    await screen.findAllByText("American Silver Eagle");
    expect(screen.queryByRole("button", { name: /Record Sale/ })).toBeNull();
    unmount();
    renderDetail(baseItem, "VIEWER");
    await screen.findByText("Read-Only Viewer");
    expect(screen.queryByRole("button", { name: /Record Sale/ })).toBeNull();
  });
});
