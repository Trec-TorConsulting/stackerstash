import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { type ReactNode } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GetQuotesModal } from "../components/liquidity/GetQuotesModal";
import { DeveloperIntegrationsSection } from "../components/settings/DeveloperIntegrationsSection";
import { VerificationLabPanel } from "../components/VerificationLabPanel";
import { ToastProvider } from "../components/ToastProvider";
import { ApiError, api } from "../lib/api";
import * as developerApiMod from "../lib/developerApi";
import * as emergencyApiMod from "../lib/emergencyApi";
import type { ContainerTag } from "../lib/emergencyApi";
import * as gradingApiMod from "../lib/gradingApi";
import * as groupGradingApiMod from "../lib/groupGradingApi";
import * as liquidityApiMod from "../lib/liquidityApi";
import * as reportsApiMod from "../lib/reportsApi";
import * as verificationApiMod from "../lib/verificationApi";
import { cacheContainerTag } from "../lib/containerTagOffline";
import { ContainerTagRedirectPage } from "../pages/ContainerTagRedirectPage";
import { DealFinderPage } from "../pages/DealFinderPage";
import { EmergencyAccessPage } from "../pages/EmergencyAccessPage";
import { GroupGradingPage } from "../pages/GroupGradingPage";
import { InsuranceEstatePage } from "../pages/InsuranceEstatePage";
import { SubmissionsPage } from "../pages/SubmissionsPage";
import { VerificationLabPage } from "../pages/VerificationLabPage";
import { ResetPasswordPage } from "../pages/ResetPasswordPage";
import { VerifyEmailPage } from "../pages/VerifyEmailPage";
import * as apiModule from "../lib/api";
import { stubContainerTagsIndexedDB } from "./testIdb";

function renderWithProviders(ui: ReactNode, route = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter initialEntries={[route]}>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

const ITEM = { id: "i1", title: "1921 Morgan", physically_verified: false };

beforeEach(() => {
  stubContainerTagsIndexedDB();
  vi.spyOn(api, "getItems").mockResolvedValue([ITEM] as never);
  vi.spyOn(api, "getContainers").mockResolvedValue([{ id: "c1", name: "Home Safe" }] as never);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("DealFinderPage", () => {
  it("shows an em dash when cash price is missing", async () => {
    vi.spyOn(liquidityApiMod.liquidityApi, "listSkus").mockResolvedValue([{ code: "ASE_1OZ", label: "ASE" }]);
    vi.spyOn(liquidityApiMod.liquidityApi, "listDeals").mockResolvedValue([
      {
        id: "d-empty",
        dealer_name: "Dealer",
        canonical_sku: "ASE_1OZ",
        metal_type: "Ag",
        fine_ozt: "1",
        ask_price_cash: "",
        ask_price_card: null,
        spot_price: "30",
        premium_per_ozt: "0",
        premium_pct: "0",
        in_stock: true,
        affiliate_url: "",
        fetched_at: "2026-01-01T12:00:00Z",
      },
    ]);
    vi.spyOn(liquidityApiMod.liquidityApi, "listDealers").mockResolvedValue([]);
    renderWithProviders(<DealFinderPage />);
    expect(await screen.findByText(/Cash —/)).toBeInTheDocument();
  });

  it("formats non-numeric cash prices via money()", async () => {
    vi.spyOn(liquidityApiMod.liquidityApi, "listSkus").mockResolvedValue([{ code: "ASE_1OZ", label: "ASE" }]);
    vi.spyOn(liquidityApiMod.liquidityApi, "listDeals").mockResolvedValue([
      {
        id: "d-call",
        dealer_name: "Dealer",
        canonical_sku: "ASE_1OZ",
        metal_type: "Ag",
        fine_ozt: "1",
        ask_price_cash: "CALL",
        ask_price_card: null,
        spot_price: "30",
        premium_per_ozt: "0",
        premium_pct: "0",
        in_stock: true,
        affiliate_url: "",
        fetched_at: "2026-01-01T12:00:00Z",
      },
    ]);
    vi.spyOn(liquidityApiMod.liquidityApi, "listDealers").mockResolvedValue([]);
    renderWithProviders(<DealFinderPage />);
    expect(await screen.findByText(/Cash CALL/)).toBeInTheDocument();
  });

  it("renders deals, empty state, and dealer filters with tab switch", async () => {
    vi.spyOn(liquidityApiMod.liquidityApi, "listSkus").mockResolvedValue([
      { code: "ASE_1OZ", label: "ASE" },
      { code: "MAPLE_1OZ", label: "Maple" },
    ]);
    const deal = {
      id: "d1",
      dealer_name: "APMEX",
      canonical_sku: "ASE_1OZ",
      metal_type: "Ag",
      fine_ozt: "1",
      ask_price_cash: "32.5",
      ask_price_card: null,
      spot_price: "28",
      premium_per_ozt: "4.5",
      premium_pct: "16",
      in_stock: true,
      affiliate_url: "",
      fetched_at: "2026-01-01T12:00:00Z",
    };
    const dealsSpy = vi.spyOn(liquidityApiMod.liquidityApi, "listDeals");
    dealsSpy.mockResolvedValueOnce([deal]);
    vi.spyOn(liquidityApiMod.liquidityApi, "listDealers").mockResolvedValue([
      {
        id: "l1",
        business_name: "Local Coin Shop",
        city: "Dallas",
        state: "TX",
        postal_code: "75001",
        specialties: ["Bullion"],
        hours: "9-5",
        buyback_spread_note: "Fair spreads",
        is_verified: true,
        accepts_quotes: true,
        distance_miles: 12,
      },
    ]);

    renderWithProviders(<DealFinderPage />);
    expect(await screen.findByText("APMEX")).toBeInTheDocument();
    dealsSpy.mockResolvedValue([]);
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "MAPLE_1OZ" } });
    expect(await screen.findByText(/No fresh in-stock offers/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Verified LCS" }));
    expect(await screen.findByText("Local Coin Shop")).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText("State (TX)"), { target: { value: "tx" } });
    expect(screen.getByPlaceholderText("State (TX)")).toHaveValue("TX");

    vi.spyOn(liquidityApiMod.liquidityApi, "listDealers").mockResolvedValue([]);
    fireEvent.change(screen.getByPlaceholderText("Specialty"), { target: { value: "Rare" } });
    await waitFor(() => expect(liquidityApiMod.liquidityApi.listDealers).toHaveBeenCalled());
    expect(await screen.findByText(/No verified dealers match/i)).toBeInTheDocument();

    dealsSpy.mockResolvedValueOnce([
      { ...deal, ask_price_cash: "CALL", ask_price_card: "33.00", affiliate_url: "https://buy.example/ase" },
    ]);
    fireEvent.click(screen.getByRole("button", { name: "Best premiums" }));
    expect(await screen.findByText(/Card /)).toBeInTheDocument();
    expect(screen.getByText(/Cash CALL/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Buy/i })).toHaveAttribute("href", "https://buy.example/ase");
  });
});

describe("GroupGradingPage", () => {
  it("creates batches, joins with invite, and shows entries", async () => {
    const batch = {
      id: "b1",
      title: "Club submission",
      grading_service: "PCGS",
      status: "OPEN",
      split_mode: "PROPORTIONAL_VALUE",
      shared_shipping_fee: "25",
      shared_insurance_fee: "0",
      invite_token: "tok123",
      entry_count: 1,
      shared_total: "25.00",
    };
    vi.spyOn(groupGradingApiMod.groupGradingApi, "listBatches").mockResolvedValue([batch]);
    vi.spyOn(groupGradingApiMod.groupGradingApi, "createBatch").mockResolvedValue(batch);
    vi.spyOn(groupGradingApiMod.groupGradingApi, "join").mockResolvedValue({
      id: "e1",
      title_snapshot: "Morgan",
      declared_value: "200",
      grading_fee: "30",
      allocated_shared_fee: "5",
      is_paid: false,
      result_grade: "",
      result_cert_number: "",
      is_mine: true,
    });
    vi.spyOn(groupGradingApiMod.groupGradingApi, "listEntries").mockResolvedValue([
      {
        id: "e1",
        title_snapshot: "Morgan",
        declared_value: "200",
        grading_fee: "30",
        allocated_shared_fee: "5",
        is_paid: false,
        result_grade: "",
        result_cert_number: "",
        is_mine: true,
      },
    ]);

    renderWithProviders(<GroupGradingPage />);
    fireEvent.change(screen.getByDisplayValue("Club submission"), { target: { value: "October club" } });
    fireEvent.change(screen.getByPlaceholderText("Shared shipping $"), { target: { value: "30" } });
    fireEvent.click(screen.getByRole("button", { name: "Create batch" }));
    expect(await screen.findByText(/Batch created/i)).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Invite token"), { target: { value: "tok123" } });
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "i1" } });
    fireEvent.click(screen.getByRole("button", { name: "Submit item" }));
    expect(await screen.findByText(/Joined group batch/i)).toBeInTheDocument();

    fireEvent.click(screen.getByText("Club submission"));
    expect(await screen.findByText(/Morgan \(you\)/)).toBeInTheDocument();
  });

  it("surfaces create-batch failures", async () => {
    vi.spyOn(groupGradingApiMod.groupGradingApi, "listBatches").mockResolvedValue([]);
    vi.spyOn(groupGradingApiMod.groupGradingApi, "createBatch").mockRejectedValue(new Error("create boom"));
    renderWithProviders(<GroupGradingPage />);
    fireEvent.click(screen.getByRole("button", { name: "Create batch" }));
    expect(await screen.findByText("Failed")).toBeInTheDocument();
  });

  it("surfaces join failures", async () => {
    vi.spyOn(groupGradingApiMod.groupGradingApi, "listBatches").mockResolvedValue([]);
    vi.spyOn(groupGradingApiMod.groupGradingApi, "join").mockRejectedValue(new ApiError("Bad token", { status: 400 }));
    renderWithProviders(<GroupGradingPage />);
    fireEvent.change(screen.getByPlaceholderText("Invite token"), { target: { value: "bad" } });
    const itemSelect = screen.getByRole("combobox");
    await waitFor(() => expect(itemSelect.querySelector('option[value="i1"]')).toBeTruthy());
    fireEvent.change(itemSelect, { target: { value: "i1" } });
    fireEvent.click(screen.getByRole("button", { name: "Submit item" }));
    expect(await screen.findByText("Bad token")).toBeInTheDocument();
  });
});

describe("SubmissionsPage", () => {
  it("creates batches, prints packing list, completes return, and handles NFC", async () => {
    const batch = {
      id: "gb1",
      service: "PCGS",
      submission_number: "SUB1",
      tier_name: "Regular",
      status: "OPEN",
      shipped_date: null,
      expected_return_date: null,
      shipping_fee: "15",
      insurance_fee: "0",
      handling_fee: "0",
      notes: "",
      created_at: "2026-01-01T00:00:00Z",
      lines: [
        {
          id: "ln1",
          item_id: "i1",
          item_title: "Morgan",
          declared_value: "200",
          grading_fee: "35",
          variety_fee: "0",
          crossover_fee: "0",
          allocated_batch_fee: "0",
          returned_grade: "",
          returned_cert_number: "",
          status: "SUBMITTED",
        },
      ],
    };
    vi.spyOn(gradingApiMod.gradingApi, "listBatches").mockResolvedValue([batch]);
    vi.spyOn(gradingApiMod.gradingApi, "createBatch").mockResolvedValue(batch);
    vi.spyOn(gradingApiMod.gradingApi, "returnLine").mockResolvedValue(batch);
    vi.spyOn(gradingApiMod.gradingApi, "packingList").mockResolvedValue(new Blob(["pdf"]));
    vi.spyOn(gradingApiMod, "webNfcSupported").mockReturnValue(false);
    const open = vi.fn();
    vi.stubGlobal("URL", { createObjectURL: () => "blob:pack", revokeObjectURL: vi.fn() });
    vi.stubGlobal("open", open);

    renderWithProviders(<SubmissionsPage />);
    const newBatch = screen.getByText("New batch").closest("div")!;
    await waitFor(() => expect(within(newBatch).getAllByRole("combobox").length).toBe(2));
    const [, itemSelect] = within(newBatch).getAllByRole("combobox");
    await waitFor(() => expect(itemSelect.querySelector('option[value="i1"]')).toBeTruthy());
    fireEvent.change(itemSelect, { target: { value: "i1" } });
    await waitFor(() => expect(itemSelect).toHaveValue("i1"));
    const createBtn = within(newBatch).getByRole("button", { name: "Create" });
    expect(createBtn).not.toBeDisabled();
    fireEvent.click(createBtn);
    await waitFor(() => expect(gradingApiMod.gradingApi.createBatch).toHaveBeenCalled());
    expect(await screen.findByText(/Submission batch created/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Packing list/i }));
    await waitFor(() => expect(open).toHaveBeenCalled());

    fireEvent.click(screen.getByRole("button", { name: /NFC unsupported/i }));
    expect(screen.getByText(/Web NFC is not supported/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Complete return" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    fireEvent.click(screen.getByRole("button", { name: "Complete return" }));
    fireEvent.change(screen.getByPlaceholderText("MS65"), { target: { value: "MS65" } });
    fireEvent.change(screen.getByPlaceholderText("Cert number"), { target: { value: "12345" } });
    fireEvent.click(screen.getByRole("button", { name: "Save return" }));
    expect(await screen.findByText(/Return recorded/i)).toBeInTheDocument();
  });

  it("resolves NFC taps when supported", async () => {
    vi.spyOn(gradingApiMod.gradingApi, "listBatches").mockResolvedValue([]);
    vi.spyOn(gradingApiMod, "webNfcSupported").mockReturnValue(true);
    vi.spyOn(gradingApiMod.gradingApi, "resolveNfc").mockResolvedValue({
      cert_number: "888",
      matches: [{ id: "i1", title: "Morgan" }],
    });
    let readerRef: { onreading: ((event: unknown) => void) | null } | null = null;
    class NDEFReader {
      onreading: ((event: unknown) => void) | null = null;
      async scan() {
        readerRef = this;
        await new Promise<void>((r) => {
          setTimeout(r, 0);
        });
      }
    }
    vi.stubGlobal("NDEFReader", NDEFReader);

    renderWithProviders(<SubmissionsPage />);
    fireEvent.click(screen.getByRole("button", { name: /Scan Gold Shield/i }));
    await waitFor(() => expect(readerRef?.onreading).toBeTruthy());
    const bytes = new TextEncoder().encode("https://pcgs.com/nfc/x");
    const data = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
    await readerRef!.onreading!({
      message: { records: [{ recordType: "url", data: new DataView(data) }] },
    });
    await waitFor(() => expect(gradingApiMod.gradingApi.resolveNfc).toHaveBeenCalled());
    expect(await screen.findByText(/PCGS 888/i)).toBeInTheDocument();
  });

  it("handles create/return failures, fee edits, paginated items, and NFC scan errors", async () => {
    vi.spyOn(gradingApiMod.gradingApi, "listBatches").mockResolvedValue([
      {
        id: "gb1",
        service: "PCGS",
        submission_number: "SUB1",
        tier_name: "Regular",
        status: "OPEN",
        shipped_date: null,
        expected_return_date: null,
        shipping_fee: "15",
        insurance_fee: "0",
        handling_fee: "0",
        notes: "",
        created_at: "2026-01-01T00:00:00Z",
        lines: [
          {
            id: "ln1",
            item_id: "i1",
            item_title: "Morgan",
            declared_value: "200",
            grading_fee: "35",
            variety_fee: "0",
            crossover_fee: "0",
            allocated_batch_fee: "0",
            returned_grade: "",
            returned_cert_number: "",
            status: "SUBMITTED",
          },
        ],
      },
    ]);
    vi.spyOn(gradingApiMod.gradingApi, "createBatch").mockRejectedValue(new ApiError("batch denied", { status: 403 }));
    vi.spyOn(gradingApiMod.gradingApi, "returnLine").mockRejectedValue(new ApiError("return fail", { status: 400 }));
    vi.spyOn(gradingApiMod, "webNfcSupported").mockReturnValue(true);
    class NDEFReader {
      async scan() {
        throw new Error("nfc err");
      }
    }
    vi.stubGlobal("NDEFReader", NDEFReader);

    renderWithProviders(<SubmissionsPage />);
    const newBatch = screen.getByText("New batch").closest("div")!;
    await waitFor(() => expect(within(newBatch).getAllByRole("combobox").length).toBe(2));
    const [serviceSelect, itemSelect] = within(newBatch).getAllByRole("combobox");
    await waitFor(() => expect(itemSelect.querySelector('option[value="i1"]')).toBeTruthy());
    fireEvent.change(serviceSelect, { target: { value: "NGC" } });
    fireEvent.change(itemSelect, { target: { value: "i1" } });
    fireEvent.change(screen.getByPlaceholderText("Grade $"), { target: { value: "40" } });
    fireEvent.change(screen.getByPlaceholderText("Ship $"), { target: { value: "20" } });
    fireEvent.click(within(newBatch).getByRole("button", { name: "Create" }));
    expect(await screen.findByText("batch denied")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Scan Gold Shield/i }));
    expect(await screen.findByText("nfc err")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Complete return" }));
    fireEvent.change(screen.getByPlaceholderText("MS65"), { target: { value: "MS65" } });
    fireEvent.change(screen.getByPlaceholderText("Cert number"), { target: { value: "99" } });
    fireEvent.click(screen.getByRole("button", { name: "Save return" }));
    expect(await screen.findByText("return fail")).toBeInTheDocument();
  });
});

describe("InsuranceEstatePage", () => {
  it("saves profile, shows gap warning, contacts, and downloads", async () => {
    vi.spyOn(reportsApiMod.reportsApi, "getInsuranceProfile").mockResolvedValue({
      carrier_preset: "COLLECT_INSURE",
      policy_limit: "10000",
      itemization_threshold: "1000",
      policy_number: "",
      carrier_name: "",
      notes: "",
      acquisition_alert_days: 30,
      scheduled_items: [
        {
          id: "s1",
          title: "Morgan",
          cert_number: "",
          market_value: "15000",
          purchase_date: null,
          needs_schedule: true,
          has_cert: false,
          has_receipt_photo: false,
        },
      ],
      scheduled_total: "15000",
      coverage_gap: "5000",
      acquisition_flags: [],
    });
    vi.spyOn(reportsApiMod.reportsApi, "putInsuranceProfile").mockResolvedValue({} as never);
    vi.spyOn(reportsApiMod.reportsApi, "getEstateContacts").mockResolvedValue({
      spouse_name: "",
      spouse_phone: "",
      spouse_email: "",
      executor_name: "",
      executor_phone: "",
      executor_email: "",
      attorney_name: "",
      attorney_phone: "",
      attorney_email: "",
      cpa_name: "",
      cpa_phone: "",
      cpa_email: "",
      trusted_lcs_name: "",
      trusted_lcs_phone: "",
      trusted_lcs_notes: "",
      bullion_floor_pct_of_spot: "95",
      additional_instructions: "",
    });
    vi.spyOn(reportsApiMod.reportsApi, "putEstateContacts").mockResolvedValue({} as never);
    const dl = vi.spyOn(reportsApiMod.reportsApi, "downloadInsurancePacket").mockResolvedValue();
    vi.spyOn(reportsApiMod.reportsApi, "downloadExecutorGuide").mockResolvedValue();
    vi.spyOn(reportsApiMod.reportsApi, "downloadStepUp").mockResolvedValue();

    renderWithProviders(<InsuranceEstatePage />);
    expect(await screen.findByText(/Coverage gap warning/i)).toBeInTheDocument();
    expect(screen.getByText(/Needs cert\/receipt/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Save profile" }));
    expect(await screen.findByText(/Insurance profile saved/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Spouse name"), { target: { value: "Alex" } });
    fireEvent.click(screen.getByRole("button", { name: "Save contacts" }));
    expect(await screen.findByText(/Estate contacts saved/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Insurance packet ZIP" }));
    await waitFor(() => expect(dl).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "Step-up basis PDF+CSV" }));
    await waitFor(() => expect(reportsApiMod.reportsApi.downloadStepUp).toHaveBeenCalled());
  });

  it("handles save and download failures", async () => {
    vi.spyOn(reportsApiMod.reportsApi, "getInsuranceProfile").mockResolvedValue({
      carrier_preset: "CHUBB",
      policy_limit: "10000",
      itemization_threshold: "1000",
      policy_number: "",
      carrier_name: "",
      notes: "",
      acquisition_alert_days: 30,
      scheduled_items: [],
      scheduled_total: "0",
      coverage_gap: "0",
      acquisition_flags: [],
    });
    vi.spyOn(reportsApiMod.reportsApi, "putInsuranceProfile").mockRejectedValue(new ApiError("Profile rejected", { status: 400 }));
    vi.spyOn(reportsApiMod.reportsApi, "getEstateContacts").mockResolvedValue({
      spouse_name: "",
      spouse_phone: "",
      spouse_email: "",
      executor_name: "",
      executor_phone: "",
      executor_email: "",
      attorney_name: "",
      attorney_phone: "",
      attorney_email: "",
      cpa_name: "",
      cpa_phone: "",
      cpa_email: "",
      trusted_lcs_name: "",
      trusted_lcs_phone: "",
      trusted_lcs_notes: "",
      bullion_floor_pct_of_spot: "95",
      additional_instructions: "",
    });
    vi.spyOn(reportsApiMod.reportsApi, "downloadInsurancePacket").mockRejectedValue(new ApiError("Packet failed", { status: 500 }));
    renderWithProviders(<InsuranceEstatePage />);
    fireEvent.click(await screen.findByRole("button", { name: "Save profile" }));
    expect(await screen.findByText("Profile rejected")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Insurance packet ZIP" }));
    expect(await screen.findByText("Packet failed")).toBeInTheDocument();
  });

  it("covers carrier change, ready rows, empty schedule, contacts error, and executor guide", async () => {
    vi.spyOn(reportsApiMod.reportsApi, "getInsuranceProfile").mockResolvedValue({
      carrier_preset: "CHUBB",
      policy_limit: "50000",
      itemization_threshold: "1000",
      policy_number: "",
      carrier_name: "",
      notes: "",
      acquisition_alert_days: 30,
      scheduled_items: [
        {
          id: "s-ready",
          title: "Graded ASE",
          cert_number: "123",
          market_value: "500",
          purchase_date: null,
          needs_schedule: false,
          has_cert: true,
          has_receipt_photo: true,
        },
      ],
      scheduled_total: "500",
      coverage_gap: "0",
      acquisition_flags: [],
    });
    vi.spyOn(reportsApiMod.reportsApi, "putInsuranceProfile").mockResolvedValue({} as never);
    vi.spyOn(reportsApiMod.reportsApi, "getEstateContacts").mockResolvedValue({
      spouse_name: "",
      spouse_phone: "",
      spouse_email: "",
      executor_name: "",
      executor_phone: "",
      executor_email: "",
      attorney_name: "",
      attorney_phone: "",
      attorney_email: "",
      cpa_name: "",
      cpa_phone: "",
      cpa_email: "",
      trusted_lcs_name: "",
      trusted_lcs_phone: "",
      trusted_lcs_notes: "",
      bullion_floor_pct_of_spot: "95",
      additional_instructions: "",
    });
    vi.spyOn(reportsApiMod.reportsApi, "putEstateContacts").mockRejectedValue(new Error("contacts fail"));
    vi.spyOn(reportsApiMod.reportsApi, "downloadExecutorGuide").mockRejectedValue(
      new ApiError("exec fail", { status: 500 }),
    );
    vi.spyOn(reportsApiMod.reportsApi, "downloadStepUp").mockRejectedValue(new Error("step fail"));

    renderWithProviders(<InsuranceEstatePage />);
    expect(await screen.findByText("Ready")).toBeInTheDocument();
    expect(screen.queryByText(/Coverage gap warning/i)).not.toBeInTheDocument();

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "COLLECT_INSURE" } });
    fireEvent.click(screen.getByRole("button", { name: "Save profile" }));
    expect(await screen.findByText(/Insurance profile saved/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Save contacts" }));
    expect(await screen.findByText("Save failed")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Additional instructions"), {
      target: { value: "Leave keys with executor." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Executor guide PDF" }));
    expect(await screen.findByText("exec fail")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Step-up valuation date"), { target: { value: "2026-01-02" } });
    fireEvent.click(screen.getByRole("button", { name: "Step-up basis PDF+CSV" }));
    expect(await screen.findByText("Download failed")).toBeInTheDocument();
  });
});

describe("EmergencyAccessPage", () => {
  it("exercises beneficiaries, tags, NFC, offline lookup, and vault controls", async () => {
    vi.spyOn(emergencyApiMod.emergencyApi, "listBeneficiaries").mockResolvedValue([
      {
        id: "b1",
        name: "Pat",
        email: "p@x.com",
        waiting_period_days: 14,
        is_active: true,
        invite_token: "invite-token-xyz",
      },
    ]);
    vi.spyOn(emergencyApiMod.emergencyApi, "createBeneficiary").mockResolvedValue({
      id: "b2",
      name: "Sam",
      email: "s@x.com",
      waiting_period_days: 7,
      is_active: true,
      invite_token: "tok",
    });
    vi.spyOn(emergencyApiMod.emergencyApi, "listAccessRequests").mockResolvedValue([
      {
        id: "r1",
        beneficiary_id: "b1",
        beneficiary_name: "Pat",
        status: "PENDING",
        requested_at: "2026-01-01T00:00:00Z",
        expires_at: "2026-02-01T00:00:00Z",
        notes: "",
      },
    ]);
    vi.spyOn(emergencyApiMod.emergencyApi, "rejectAccessRequest").mockResolvedValue({ ok: true });
    vi.spyOn(emergencyApiMod.emergencyApi, "requestAccessPublic").mockResolvedValue({
      id: "r2",
      status: "PENDING",
      expires_at: "2026-02-01T00:00:00Z",
    });
    vi.spyOn(emergencyApiMod.emergencyApi, "listTags").mockResolvedValue([
      {
        id: "t1",
        container_id: "c1",
        label: "Safe tag",
        deep_link: "stackerstash://container/t1",
        nfc_payload: "stackerstash://container/t1",
        offline_snapshot: {},
      },
    ]);
    vi.spyOn(emergencyApiMod.emergencyApi, "createTag")
      .mockRejectedValueOnce(new ApiError("tag fail", { status: 400 }))
      .mockResolvedValue({
        id: "t2",
        container_id: "c1",
        label: "New",
        deep_link: "stackerstash://container/t2",
        nfc_payload: "stackerstash://container/t2",
        offline_snapshot: { container_id: "c1" },
      });
    vi.spyOn(emergencyApiMod.emergencyApi, "downloadStickerPdf").mockResolvedValue();
    vi.spyOn(emergencyApiMod.emergencyApi, "putVaultEncryption").mockResolvedValue({
      enabled: true,
      salt_b64: "",
      wrapped_dek_b64: "",
      decoy_wrapped_dek_b64: "",
      webauthn_credential_ids: [],
    });

    await cacheContainerTag({
      id: "cached-1",
      deep_link: "stackerstash://container/cached-1",
      label: "Cached",
      offline_snapshot: { note: "offline" },
    });

    renderWithProviders(<EmergencyAccessPage />);
    expect(await screen.findByText(/Pat </)).toBeInTheDocument();

    fireEvent.change(screen.getAllByRole("combobox")[0], { target: { value: "7" } });
    fireEvent.change(screen.getByPlaceholderText("Name"), { target: { value: "Sam" } });
    fireEvent.change(screen.getByPlaceholderText("Email"), { target: { value: "s@x.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(await screen.findByText(/Beneficiary added/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Deny" }));
    expect(await screen.findByText(/Request denied/i)).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Beneficiary invite token (test portal)"), {
      target: { value: "invite-token-xyz" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Beneficiary request portal" }));
    expect(await screen.findByText(/Test request submitted/i)).toBeInTheDocument();

    const containerSelect = screen.getByDisplayValue("Select container");
    fireEvent.change(containerSelect, { target: { value: "c1" } });
    fireEvent.click(screen.getByRole("button", { name: "Create tag" }));
    expect(await screen.findByText("tag fail")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Create tag" }));
    expect(await screen.findByText(/Container tag created/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Write NFC" }));
    expect(await screen.findByText(/Web NFC not supported/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "QR sticker PDF" }));
    await waitFor(() => expect(emergencyApiMod.emergencyApi.downloadStickerPdf).toHaveBeenCalled());

    fireEvent.change(screen.getByPlaceholderText("Offline lookup tag UUID"), {
      target: { value: "cached-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Offline IndexedDB lookup" }));
    expect(await screen.findByText(/Cached:/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Probe biometric app lock" }));
    expect(await screen.findByText(/Biometric app lock available|WebAuthn unavailable/)).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Decoy PIN"), { target: { value: "9999" } });
    fireEvent.click(screen.getByRole("button", { name: /Enable AES-256-GCM/i }));
    expect(await screen.findByText(/E2EE enabled/i)).toBeInTheDocument();
  });

  it("probes biometric app lock availability", async () => {
    vi.spyOn(emergencyApiMod.emergencyApi, "listBeneficiaries").mockResolvedValue([]);
    vi.spyOn(emergencyApiMod.emergencyApi, "listAccessRequests").mockResolvedValue([]);
    vi.spyOn(emergencyApiMod.emergencyApi, "listTags").mockResolvedValue([]);
    vi.stubGlobal("PublicKeyCredential", class PublicKeyCredential {});
    renderWithProviders(<EmergencyAccessPage />);
    fireEvent.click(screen.getByRole("button", { name: "Probe biometric app lock" }));
    expect(
      await screen.findByText(/Biometric app lock available on this device/),
    ).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("surfaces mutation and NFC write failures", async () => {
    vi.spyOn(emergencyApiMod.emergencyApi, "listBeneficiaries").mockResolvedValue([]);
    vi.spyOn(emergencyApiMod.emergencyApi, "listAccessRequests").mockResolvedValue([]);
    vi.spyOn(emergencyApiMod.emergencyApi, "listTags").mockResolvedValue([]);
    vi.spyOn(emergencyApiMod.emergencyApi, "createBeneficiary").mockRejectedValue(new ApiError("Denied", { status: 403 }));
    renderWithProviders(<EmergencyAccessPage />);
    fireEvent.change(screen.getByPlaceholderText("Name"), { target: { value: "X" } });
    fireEvent.change(screen.getByPlaceholderText("Email"), { target: { value: "x@x.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    expect(await screen.findByText("Denied")).toBeInTheDocument();
  });

  it("writes NFC when NDEFReader is present", async () => {
    vi.spyOn(emergencyApiMod.emergencyApi, "listBeneficiaries").mockResolvedValue([]);
    vi.spyOn(emergencyApiMod.emergencyApi, "listAccessRequests").mockResolvedValue([]);
    vi.spyOn(emergencyApiMod.emergencyApi, "listTags").mockResolvedValue([
      {
        id: "t1",
        container_id: "c1",
        label: "Safe tag",
        deep_link: "stackerstash://container/t1",
        nfc_payload: "https://x",
        offline_snapshot: {},
      },
    ]);
    class NDEFReader {
      async write() {}
    }
    vi.stubGlobal("NDEFReader", NDEFReader);
    renderWithProviders(<EmergencyAccessPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Write NFC" }));
    expect(await screen.findByText(/NFC tag written/i)).toBeInTheDocument();
  });

  it("surfaces NFC write errors", async () => {
    vi.spyOn(emergencyApiMod.emergencyApi, "listBeneficiaries").mockResolvedValue([]);
    vi.spyOn(emergencyApiMod.emergencyApi, "listAccessRequests").mockResolvedValue([]);
    vi.spyOn(emergencyApiMod.emergencyApi, "listTags").mockResolvedValue([
      {
        id: "t1",
        container_id: "c1",
        label: "Safe tag",
        deep_link: "stackerstash://container/t1",
        nfc_payload: "https://x",
        offline_snapshot: {},
      },
    ]);
    class NDEFReader {
      async write() {
        throw new Error("nfc boom");
      }
    }
    vi.stubGlobal("NDEFReader", NDEFReader);
    renderWithProviders(<EmergencyAccessPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Write NFC" }));
    expect(await screen.findByText("nfc boom")).toBeInTheDocument();
  });

  it("handles paginated containers, access errors, sticker PDF failure, and missing offline tags", async () => {
    vi.spyOn(api, "getContainers").mockResolvedValue({
      results: [{ id: "c-p", name: "Paginated safe" }],
    } as never);
    vi.spyOn(emergencyApiMod.emergencyApi, "listBeneficiaries").mockResolvedValue([]);
    vi.spyOn(emergencyApiMod.emergencyApi, "listAccessRequests").mockResolvedValue([
      {
        id: "r-mid",
        beneficiary_id: "b1",
        beneficiary_name: "Pat",
        status: "MIDPOINT_REMINDED",
        requested_at: "2026-01-01T00:00:00Z",
        expires_at: "2026-02-01T00:00:00Z",
        notes: "",
      },
    ]);
    vi.spyOn(emergencyApiMod.emergencyApi, "rejectAccessRequest").mockRejectedValue(new ApiError("Nope", { status: 400 }));
    vi.spyOn(emergencyApiMod.emergencyApi, "requestAccessPublic").mockRejectedValue(
      new ApiError("portal fail", { status: 400 }),
    );
    vi.spyOn(emergencyApiMod.emergencyApi, "listTags").mockResolvedValue([
      {
        id: "t1",
        container_id: "c-p",
        label: "Tag",
        deep_link: "stackerstash://container/t1",
        nfc_payload: "",
        offline_snapshot: {},
      },
    ]);
    vi.spyOn(emergencyApiMod.emergencyApi, "downloadStickerPdf").mockRejectedValue(new Error("pdf down"));
    vi.spyOn(emergencyApiMod.emergencyApi, "putVaultEncryption").mockRejectedValue(new Error("vault fail"));

    renderWithProviders(<EmergencyAccessPage />);
    expect(await screen.findByRole("option", { name: "Paginated safe" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Deny" }));
    expect(await screen.findByText("Nope")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Beneficiary invite token (test portal)"), {
      target: { value: "bad-token" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Beneficiary request portal" }));
    expect(await screen.findByText("portal fail")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "QR sticker PDF" }));
    expect(await screen.findByText("PDF failed")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Offline lookup tag UUID"), { target: { value: "ghost-id" } });
    fireEvent.click(screen.getByRole("button", { name: "Offline IndexedDB lookup" }));
    expect(await screen.findByText("Not found offline")).toBeInTheDocument();

    vi.stubGlobal("PublicKeyCredential", undefined);
    fireEvent.click(screen.getByRole("button", { name: "Probe biometric app lock" }));
    expect(await screen.findByText(/WebAuthn unavailable/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Enable AES-256-GCM/i }));
    expect(await screen.findByText("vault fail")).toBeInTheDocument();
  });
});

describe("ContainerTagRedirectPage", () => {
  function renderRedirect(tagId: string) {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <MemoryRouter initialEntries={[`/container/${tagId}`]}>
            <Routes>
              <Route path="/container/:tagId" element={<ContainerTagRedirectPage />} />
              <Route path="/containers" element={<div>Containers view</div>} />
            </Routes>
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );
  }

  it("ignores navigation after unmount during online resolve", async () => {
    let done!: (value: ContainerTag | PromiseLike<ContainerTag>) => void;
    vi.spyOn(emergencyApiMod.emergencyApi, "getTag").mockReturnValue(
      new Promise((resolve) => {
        done = resolve;
      }),
    );
    const { unmount } = render(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <MemoryRouter initialEntries={["/container/slow"]}>
            <Routes>
              <Route path="/container/:tagId" element={<ContainerTagRedirectPage />} />
              <Route path="/containers" element={<div>Containers view</div>} />
            </Routes>
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );
    unmount();
    done({
      id: "t1",
      container_id: "c9",
      label: "Tag",
      deep_link: "stackerstash://container/t1",
      nfc_payload: "",
      offline_snapshot: {},
    });
    await new Promise((r) => setTimeout(r, 10));
  });

  it("navigates online after caching the tag", async () => {
    vi.spyOn(emergencyApiMod.emergencyApi, "getTag").mockResolvedValue({
      id: "t1",
      container_id: "c9",
      label: "Tag",
      deep_link: "stackerstash://container/t1",
      nfc_payload: "",
      offline_snapshot: {},
    });
    renderRedirect("t-online");
    expect(await screen.findByText("Containers view")).toBeInTheDocument();
  });

  it("falls back to offline cache and surfaces missing tags", async () => {
    vi.spyOn(emergencyApiMod.emergencyApi, "getTag").mockRejectedValue(new Error("offline"));
    await cacheContainerTag({
      id: "t-off",
      deep_link: "stackerstash://container/t-off",
      label: "Cached safe",
      offline_snapshot: { container_id: "c-off" },
    });
    renderRedirect("t-off");
    expect(await screen.findByText("Containers view")).toBeInTheDocument();

    vi.spyOn(emergencyApiMod.emergencyApi, "getTag").mockRejectedValue(new Error("offline"));
    let offlineDone!: () => void;
    vi.spyOn(emergencyApiMod.emergencyApi, "getTag").mockReturnValue(
      new Promise((_, reject) => {
        offlineDone = () => reject(new Error("offline"));
      }),
    );
    const { unmount } = render(
      <QueryClientProvider client={new QueryClient()}>
        <ToastProvider>
          <MemoryRouter initialEntries={["/container/off-slow"]}>
            <Routes>
              <Route path="/container/:tagId" element={<ContainerTagRedirectPage />} />
              <Route path="/containers" element={<div>Containers view</div>} />
            </Routes>
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );
    unmount();
    offlineDone();
    await new Promise((r) => setTimeout(r, 10));

    vi.spyOn(emergencyApiMod.emergencyApi, "getTag").mockRejectedValue(new Error("offline"));
    renderRedirect("ghost");
    expect(await screen.findByText("Container tag not found")).toBeInTheDocument();

    await cacheContainerTag({
      id: "label-only",
      deep_link: "stackerstash://container/label-only",
      label: "Hall closet",
      offline_snapshot: { note: "no container id" },
    });
    renderRedirect("label-only");
    expect(await screen.findByText("Offline: Hall closet")).toBeInTheDocument();
  });
});

describe("VerificationLabPage and panel", () => {
  it("selects an item and saves verification logs", async () => {
    vi.spyOn(verificationApiMod.verificationApi, "list").mockResolvedValue([]);
    vi.spyOn(verificationApiMod.verificationApi, "create").mockResolvedValue({
      id: "v1",
      item_id: "i1",
      method: "SIGMA",
      passed: true,
      notes: "",
      measured_weight_g: null,
      measured_diameter_mm: null,
      measured_thickness_mm: null,
      measured_sg: null,
      resonance_hz: null,
      sigma_reading: "12",
      xrf_composition: {},
      evidence_photo_id: null,
      created_at: "2026-01-01T00:00:00Z",
    });

    const stop = vi.fn();
    vi.stubGlobal("navigator", {
      ...navigator,
      mediaDevices: {
        getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop }] }),
      },
    });

    class FakeAnalyser {
      fftSize = 16384;
      frequencyBinCount = 128;
      getByteFrequencyData(arr: Uint8Array) {
        arr.fill(200);
      }
    }
    class FakeAudioContext {
      sampleRate = 44100;
      createMediaStreamSource() {
        return { connect: vi.fn() };
      }
      createAnalyser() {
        return new FakeAnalyser();
      }
      async close() {}
    }
    vi.stubGlobal("AudioContext", FakeAudioContext);
    vi.useFakeTimers({ shouldAdvanceTime: true });

    renderWithProviders(<VerificationLabPage />);
    await waitFor(() => expect(api.getItems).toHaveBeenCalled());
    const picker = await screen.findByRole("combobox");
    await waitFor(() => expect(picker.querySelectorAll("option").length).toBeGreaterThan(1));
    fireEvent.change(picker, { target: { value: "i1" } });
    expect(await screen.findByText(/Open item detail/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Acoustic ping/i }));
    await vi.advanceTimersByTimeAsync(900);
    await waitFor(() => expect(stop).toHaveBeenCalled());
    vi.useRealTimers();

    fireEvent.change(screen.getByPlaceholderText("Sigma reading"), { target: { value: "12" } });
    fireEvent.click(screen.getByRole("button", { name: "Save hardware / SG log" }));
    expect(await screen.findByText(/Verification logged/i)).toBeInTheDocument();
  });

  it("covers BLE scale, XRF logging, and microphone errors", async () => {
    vi.spyOn(verificationApiMod.verificationApi, "list").mockResolvedValue([]);
    const createSpy = vi.spyOn(verificationApiMod.verificationApi, "create").mockResolvedValue({
      id: "v2",
      item_id: "i1",
      method: "XRF",
      passed: false,
      notes: "",
      measured_weight_g: null,
      measured_diameter_mm: null,
      measured_thickness_mm: null,
      measured_sg: null,
      resonance_hz: null,
      sigma_reading: "",
      xrf_composition: { notes: "Cu" },
      evidence_photo_id: null,
      created_at: "2026-01-01T00:00:00Z",
    });
    const denied = new DOMException("Permission denied", "NotAllowedError");
    vi.stubGlobal("navigator", {
      userAgent: navigator.userAgent,
      mediaDevices: { getUserMedia: vi.fn().mockRejectedValue(denied) },
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <ToastProvider>
          <VerificationLabPanel itemId="i1" physicallyVerified />
        </ToastProvider>
      </QueryClientProvider>,
    );
    expect(screen.getByRole("button", { name: /Acoustic ping/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /BLE unsupported/i }));
    expect(await screen.findByText(/not supported/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Acoustic ping/i }));
    expect(await screen.findByText(/Permission denied/i)).toBeInTheDocument();
    expect(createSpy).not.toHaveBeenCalledWith(
      expect.anything(),
      expect.objectContaining({ method: "ACOUSTIC_PING", passed: true }),
    );
    fireEvent.change(screen.getByPlaceholderText("XRF composition notes"), { target: { value: "Cu trace" } });
    fireEvent.click(screen.getByRole("button", { name: "Save hardware / SG log" }));
    expect(await screen.findByText(/Verification logged/i)).toBeInTheDocument();
  });

  it("shows physically verified badge from logs", async () => {
    vi.spyOn(verificationApiMod.verificationApi, "list").mockResolvedValue([
      {
        id: "v1",
        item_id: "i1",
        method: "SG",
        passed: true,
        notes: "",
        measured_weight_g: null,
        measured_diameter_mm: null,
        measured_thickness_mm: null,
        measured_sg: null,
        resonance_hz: null,
        sigma_reading: "",
        xrf_composition: {},
        evidence_photo_id: null,
        created_at: "2026-01-01T00:00:00Z",
      },
    ]);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <ToastProvider>
          <VerificationLabPanel itemId="i1" />
        </ToastProvider>
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/Physically verified/i)).toBeInTheDocument();
  });
});

describe("GetQuotesModal", () => {
  it("requests quotes and renders partner responses", async () => {
    vi.spyOn(liquidityApiMod.liquidityApi, "createQuote").mockResolvedValue({
      id: "q1",
      quote_type: "BUYBACK",
      status: "OPEN",
      item_snapshot: {},
      created_at: "2026-01-01T00:00:00Z",
      expires_at: null,
      responses: [{ id: "r1", partner_name: "Dealer A", offered_amount: "450", fee_terms: "", is_accepted: false }],
    });
    renderWithProviders(
      <GetQuotesModal open onClose={vi.fn()} item={{ id: "i1", title: "Morgan" }} />,
    );
    fireEvent.change(screen.getByRole("combobox"), { target: { value: "CONSIGNMENT" } });
    fireEvent.click(screen.getByRole("button", { name: "Request quotes" }));
    expect(await screen.findByText("Dealer A")).toBeInTheDocument();
    expect(liquidityApiMod.liquidityApi.createQuote).toHaveBeenCalledWith("i1", "CONSIGNMENT");
  });

  it("surfaces ApiError when quote creation fails", async () => {
    vi.spyOn(liquidityApiMod.liquidityApi, "createQuote").mockRejectedValue(
      new ApiError("Partner offline", { status: 503 }),
    );
    renderWithProviders(
      <GetQuotesModal open onClose={vi.fn()} item={{ id: "i1", title: "Morgan" }} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Request quotes" }));
    expect(await screen.findByText("Partner offline")).toBeInTheDocument();
  });

  it("shows waiting state when there are no responses yet", async () => {
    vi.spyOn(liquidityApiMod.liquidityApi, "createQuote").mockResolvedValue({
      id: "q1",
      quote_type: "BUYBACK",
      status: "OPEN",
      item_snapshot: {},
      created_at: "2026-01-01T00:00:00Z",
      expires_at: null,
      responses: [],
    });
    renderWithProviders(
      <GetQuotesModal open onClose={vi.fn()} item={{ id: "i1", title: "Morgan" }} />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Request quotes" }));
    expect(await screen.findByText(/Waiting for partner responses/i)).toBeInTheDocument();
  });
});

describe("DeveloperIntegrationsSection", () => {
  it("covers owner flows for keys, webhooks, QBO, and CDN", async () => {
    vi.spyOn(developerApiMod.developerApi, "listKeys").mockResolvedValue([
      {
        id: "k1",
        name: "Old",
        key_prefix: "abc",
        scopes: ["items:read"],
        rate_limit_rpm: 60,
        last_used_at: null,
        revoked_at: null,
        created_at: "2026-01-01T00:00:00Z",
      },
    ]);
    vi.spyOn(developerApiMod.developerApi, "createKey").mockResolvedValue({
      id: "k2",
      name: "Automation",
      key_prefix: "def",
      scopes: ["items:read"],
      rate_limit_rpm: 60,
      last_used_at: null,
      revoked_at: null,
      created_at: "2026-01-01T00:00:00Z",
      secret: "ss_live_secret",
    });
    vi.spyOn(developerApiMod.developerApi, "revokeKey").mockResolvedValue(undefined);
    vi.spyOn(developerApiMod.developerApi, "listWebhooks").mockResolvedValue([
      { id: "w1", url: "https://hooks.example/x", events: ["item.sold"], is_active: true, created_at: "" },
    ]);
    vi.spyOn(developerApiMod.developerApi, "createWebhook").mockResolvedValue({
      id: "w2",
      url: "https://hooks.example/y",
      events: ["item.created"],
      is_active: true,
      created_at: "",
      secret: "whsec",
    });
    vi.spyOn(developerApiMod.developerApi, "deleteWebhook").mockResolvedValue(undefined);
    vi.spyOn(developerApiMod.developerApi, "listDeliveries").mockResolvedValue([
      {
        id: "d1",
        endpoint_id: "w1",
        event: "item.sold",
        delivery_id: "del1",
        status: "OK",
        status_code: 200,
        attempt_count: 1,
        next_retry_at: null,
        last_error: "",
        created_at: "",
      },
    ]);
    vi.spyOn(developerApiMod.developerApi, "listAccounting").mockResolvedValue([
      {
        id: "a1",
        provider: "QBO",
        status: "ACTIVE",
        realm_id: "r1",
        account_mapping: {},
        last_synced_at: "2026-01-01T00:00:00Z",
        last_error: "",
      },
    ]);
    vi.spyOn(developerApiMod.developerApi, "connectAccounting").mockResolvedValue({
      id: "a2",
      provider: "QBO",
      status: "ACTIVE",
      realm_id: "r1",
      account_mapping: {},
      last_synced_at: null,
      last_error: "",
    });
    vi.spyOn(developerApiMod.developerApi, "getCdn").mockResolvedValue({
      id: "cdn1",
      has_credentials: true,
      last_sync_at: "2026-01-01T00:00:00Z",
      last_error: "",
    });
    vi.spyOn(developerApiMod.developerApi, "upsertCdn").mockResolvedValue({
      id: "cdn1",
      has_credentials: true,
      last_sync_at: null,
      last_error: "",
    });

    renderWithProviders(<DeveloperIntegrationsSection isOwner />);
    expect(await screen.findByText(/Old/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "items:write" }));
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    expect(await screen.findByText("ss_live_secret")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Revoke" }));
    expect(await screen.findByText(/API key revoked/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "item.updated" }));
    fireEvent.click(screen.getByRole("button", { name: "Add endpoint" }));
    expect(await screen.findByText(/Signing secret: whsec/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Logs" }));
    expect(await screen.findByText(/item.sold · OK/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(await screen.findByText(/Webhook removed/i)).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("QBO access token"), { target: { value: "qb-tok" } });
    fireEvent.click(screen.getByRole("button", { name: "Connect QBO" }));
    expect(await screen.findByText(/QuickBooks connection saved/i)).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Greysheet / CDN API key"), { target: { value: "cdn-key" } });
    fireEvent.click(screen.getByRole("button", { name: "Save credentials" }));
    expect(await screen.findByText(/CDN \/ Greysheet credentials saved/i)).toBeInTheDocument();
  });

  it("surfaces generic mutation errors and toggles scopes off", async () => {
    vi.spyOn(developerApiMod.developerApi, "listKeys").mockResolvedValue([
      {
        id: "k-err",
        name: "Legacy",
        key_prefix: "abc",
        scopes: ["items:read"],
        rate_limit_rpm: 60,
        last_used_at: null,
        revoked_at: null,
        created_at: "2026-01-01T00:00:00Z",
      },
    ]);
    vi.spyOn(developerApiMod.developerApi, "createKey").mockRejectedValue("plain failure" as never);
    vi.spyOn(developerApiMod.developerApi, "revokeKey").mockRejectedValue(new Error("revoke failed"));
    vi.spyOn(developerApiMod.developerApi, "createWebhook").mockRejectedValue(new Error("hook failed"));
    vi.spyOn(developerApiMod.developerApi, "deleteWebhook").mockRejectedValue(new Error("delete failed"));
    vi.spyOn(developerApiMod.developerApi, "connectAccounting").mockRejectedValue(new Error("acct failed"));
    vi.spyOn(developerApiMod.developerApi, "upsertCdn").mockRejectedValue(new Error("cdn failed"));
    vi.spyOn(developerApiMod.developerApi, "listWebhooks").mockResolvedValue([
      { id: "w1", url: "https://hooks.example/x", events: ["item.sold"], is_active: true, created_at: "" },
    ]);
    vi.spyOn(developerApiMod.developerApi, "listAccounting").mockResolvedValue([]);
    vi.spyOn(developerApiMod.developerApi, "getCdn").mockResolvedValue(null);
    renderWithProviders(<DeveloperIntegrationsSection isOwner />);
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    expect(await screen.findByText("Request failed.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Revoke" }));
    expect(await screen.findByText("revoke failed")).toBeInTheDocument();

    fireEvent.change(screen.getByDisplayValue("Automation"), { target: { value: "CI bot" } });
    fireEvent.click(screen.getByRole("button", { name: "items:read" }));
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    expect(await screen.findByText("Request failed.")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("https://example.com/hooks/stackers"), {
      target: { value: "https://hooks.example/z" },
    });
    fireEvent.click(screen.getByRole("button", { name: "item.updated" }));
    fireEvent.click(screen.getByRole("button", { name: "item.sold" }));
    fireEvent.click(screen.getByRole("button", { name: "Add endpoint" }));
    expect(await screen.findByText("hook failed")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("delete failed")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("QBO access token"), { target: { value: "tok" } });
    fireEvent.click(screen.getByRole("button", { name: "Connect QBO" }));
    expect(await screen.findByText("acct failed")).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("Greysheet / CDN API key"), { target: { value: "k" } });
    fireEvent.click(screen.getByRole("button", { name: "Save credentials" }));
    expect(await screen.findByText("cdn failed")).toBeInTheDocument();
  });

  it("surfaces ApiError messages from developer mutations", async () => {
    vi.spyOn(developerApiMod.developerApi, "listKeys").mockResolvedValue([
      {
        id: "k1",
        name: "Old",
        key_prefix: "abc",
        scopes: ["items:read"],
        rate_limit_rpm: 60,
        last_used_at: null,
        revoked_at: null,
        created_at: "2026-01-01T00:00:00Z",
      },
    ]);
    vi.spyOn(developerApiMod.developerApi, "listWebhooks").mockResolvedValue([
      { id: "w1", url: "https://hooks.example/x", events: ["item.sold"], is_active: true, created_at: "" },
    ]);
    vi.spyOn(developerApiMod.developerApi, "listAccounting").mockResolvedValue([]);
    vi.spyOn(developerApiMod.developerApi, "getCdn").mockResolvedValue(null);
    vi.spyOn(developerApiMod.developerApi, "createKey").mockRejectedValue(
      new ApiError("Key limit reached", { status: 402 }),
    );
    vi.spyOn(developerApiMod.developerApi, "deleteWebhook").mockRejectedValue(
      new ApiError("Webhook busy", { status: 409 }),
    );
    renderWithProviders(<DeveloperIntegrationsSection isOwner />);
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    expect(await screen.findByText("Key limit reached")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(await screen.findByText("Webhook busy")).toBeInTheDocument();
  });

  it("shows empty states for non-owner viewers", async () => {
    vi.spyOn(developerApiMod.developerApi, "listKeys").mockResolvedValue([]);
    vi.spyOn(developerApiMod.developerApi, "listWebhooks").mockResolvedValue([]);
    vi.spyOn(developerApiMod.developerApi, "listAccounting").mockResolvedValue([]);
    vi.spyOn(developerApiMod.developerApi, "getCdn").mockResolvedValue(null);
    renderWithProviders(<DeveloperIntegrationsSection isOwner={false} />);
    expect(await screen.findByText(/No active API keys/i)).toBeInTheDocument();
    expect(screen.getByText(/No CDN credentials yet/i)).toBeInTheDocument();
  });
});

describe("auth page validation gaps", () => {
  it("ResetPasswordPage validates mismatch and short passwords", async () => {
    render(
      <MemoryRouter initialEntries={["/reset-password?token=rst"]}>
        <Routes>
          <Route path="/reset-password" element={<ResetPasswordPage />} />
        </Routes>
      </MemoryRouter>,
    );
    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "short" } });
    fireEvent.change(screen.getByLabelText("Confirm password"), { target: { value: "other" } });
    fireEvent.click(screen.getByRole("button", { name: /Update password/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/do not match/i);

    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "short" } });
    fireEvent.change(screen.getByLabelText("Confirm password"), { target: { value: "short" } });
    fireEvent.click(screen.getByRole("button", { name: /Update password/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/at least 8 characters/i);
  });

  it("VerifyEmailPage surfaces verify API errors", async () => {
    vi.spyOn(apiModule.api, "verifyEmail").mockRejectedValue(new Error("Expired token"));
    render(
      <MemoryRouter initialEntries={["/verify-email?token=bad"]}>
        <Routes>
          <Route path="/verify-email" element={<VerifyEmailPage />} />
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Expired token")).toBeInTheDocument();
  });
});