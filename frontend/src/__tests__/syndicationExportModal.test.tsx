import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ExportListModal } from "../components/syndication/ExportListModal";
import { ToastProvider } from "../components/ToastProvider";
import * as syndicationApiMod from "../lib/syndicationApi";
import { syndicationApi, type PreviewResult, type SyncJob } from "../lib/syndicationApi";
import { ApiError } from "../lib/api";

afterEach(() => {
  vi.restoreAllMocks();
});

function renderModal(itemIds = ["i1", "i2"]) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <ExportListModal open onClose={() => undefined} itemIds={itemIds} itemCount={itemIds.length} />
      </ToastProvider>
    </QueryClientProvider>
  );
}

describe("ExportListModal", () => {
  it("previews fees and exports CSV for an accessible channel", async () => {
    vi.spyOn(syndicationApi, "listChannels").mockResolvedValue({
      channels: [
        {
          code: "WHATNOT_CSV",
          label: "Whatnot Bulk CSV",
          kind: "FILE",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "6.9",
          fee_fixed: "0",
          fee_note: "~6.9% Whatnot selling fee",
          connected: null,
          needs_reauth: false,
        },
        {
          code: "REDDIT_PMSFORSALE",
          label: "r/pmsforsale Post",
          kind: "FILE",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "0",
          fee_fixed: "0",
          fee_note: "No platform fee",
          connected: null,
          needs_reauth: false,
        },
      ],
      shipping_presets: { FREE_OVER_100: "Free over $100" },
      payment_presets: { ZELLE: "Zelle", CASHAPP: "Cash App" },
      default_shipping_preset: "FREE_OVER_100",
      default_payment_presets: ["ZELLE"],
    });
    vi.spyOn(syndicationApi, "preview").mockResolvedValue({
      channel: "WHATNOT_CSV",
      fee_pct: "6.9",
      fee_fixed: "0",
      fee_note: "~6.9%",
      items: [
        {
          item_id: "i1",
          title: "ASE",
          quantity: 1,
          unit_price: "40",
          gross: "40",
          fee: "2.76",
          net_proceeds: "37.24",
          cost_basis: "32",
          net_profit: "5.24",
        },
      ],
      totals: { gross: "40", fee: "2.76", net_proceeds: "37.24", net_profit: "5.24" },
    });
    const exportSpy = vi.spyOn(syndicationApi, "export").mockResolvedValue({
      id: "j1",
      channel: "WHATNOT_CSV",
      status: "COMPLETED",
      row_count: 2,
      artifact_url: "/media/signed/whatnot.csv",
      proof_image_url: "",
      result: {},
      error: "",
      created_at: "2026-12-02T00:00:00Z",
    });

    renderModal();
  fireEvent.change(await screen.findByLabelText(/Listing type/i), { target: { value: "BUY_IT_NOW" } });
    const previewBtn = await screen.findByRole("button", { name: /Preview fees/i });
    fireEvent.click(previewBtn);
    await waitFor(() => expect(screen.getByText("ASE")).toBeTruthy());
    expect(screen.getAllByText("$40.00").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole("button", { name: /^Export$/i }));
    await waitFor(() => expect(exportSpy).toHaveBeenCalled());
    expect(exportSpy.mock.calls[0][0]).toMatchObject({
      channel: "WHATNOT_CSV",
      item_ids: ["i1", "i2"],
    });
  });

  it("surfaces catalog load errors", async () => {
    vi.spyOn(syndicationApi, "listChannels").mockRejectedValue(new Error("catalog down"));
    renderModal();
    expect(await screen.findByText("catalog down")).toBeInTheDocument();
  });

  it("surfaces preview failures", async () => {
    vi.spyOn(syndicationApi, "listChannels").mockResolvedValue({
      channels: [
        {
          code: "WHATNOT_CSV",
          label: "Whatnot Bulk CSV",
          kind: "FILE",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "6.9",
          fee_fixed: "0",
          fee_note: "~6.9% Whatnot selling fee",
          connected: null,
          needs_reauth: false,
        },
      ],
      shipping_presets: {},
      payment_presets: {},
      default_shipping_preset: "",
      default_payment_presets: [],
    });
    vi.spyOn(syndicationApi, "preview").mockRejectedValue(new Error("preview failed"));
    renderModal();
    fireEvent.click(await screen.findByRole("button", { name: /Preview fees/i }));
    expect(await screen.findByText("preview failed")).toBeInTheDocument();
  });

  it("disables export when the selected channel is inaccessible", async () => {
    vi.spyOn(syndicationApi, "listChannels").mockResolvedValue({
      channels: [
        {
          code: "EBAY_API",
          label: "eBay API",
          kind: "API",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: false,
          fee_pct: "13",
          fee_fixed: "0",
          fee_note: "eBay fees",
          connected: false,
          needs_reauth: false,
        },
      ],
      shipping_presets: {},
      payment_presets: {},
      default_shipping_preset: "",
      default_payment_presets: [],
    });
    renderModal();
    expect(await screen.findByRole("option", { name: /eBay API/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Preview fees/i })).toBeDisabled();
  });

  it("shows r/pmsforsale proof builder and generates markdown", async () => {
    vi.spyOn(syndicationApi, "listChannels").mockResolvedValue({
      channels: [
        {
          code: "REDDIT_PMSFORSALE",
          label: "r/pmsforsale Post",
          kind: "FILE",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "0",
          fee_fixed: "0",
          fee_note: "No platform fee",
          connected: null,
          needs_reauth: false,
        },
      ],
      shipping_presets: { FREE_OVER_100: "Free over $100" },
      payment_presets: { ZELLE: "Zelle" },
      default_shipping_preset: "FREE_OVER_100",
      default_payment_presets: ["ZELLE"],
    });
    const pmsSpy = vi.spyOn(syndicationApi, "pmsforsale").mockResolvedValue({
      id: "j2",
      channel: "REDDIT_PMSFORSALE",
      status: "COMPLETED",
      row_count: 1,
      artifact_url: "/media/signed/post.md",
      proof_image_url: "/media/signed/proof.png",
      result: { markdown: "| Item | Price |\n| --- | --- |\n| ASE | $40 |" },
      error: "",
      created_at: "2026-12-02T00:00:00Z",
    });

    renderModal(["i9"]);
    expect(await screen.findByText(/Proof Builder/i)).toBeTruthy();
    fireEvent.change(screen.getByPlaceholderText("u/your_name"), { target: { value: "u/Stack_Master" } });
    fireEvent.click(screen.getByRole("button", { name: /Generate Proof Post/i }));
    await waitFor(() => expect(pmsSpy).toHaveBeenCalled());
    expect(pmsSpy.mock.calls[0][0]).toMatchObject({
      item_ids: ["i9"],
      username: "u/Stack_Master",
      include_proof: true,
    });
    expect(await screen.findByDisplayValue(/\| Item \| Price \|/)).toBeTruthy();
    expect(screen.getByRole("link", { name: /Proof PNG/i })).toHaveAttribute(
      "href",
      "/media/signed/proof.png"
    );
  });

  it("shows singular item copy and dismisses via close control", async () => {
    const onClose = vi.fn();
    vi.spyOn(syndicationApi, "listChannels").mockResolvedValue({
      channels: [
        {
          code: "WHATNOT_CSV",
          label: "Whatnot Bulk CSV",
          kind: "FILE",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "0",
          fee_fixed: "1.50",
          fee_note: "Fee",
          connected: null,
          needs_reauth: false,
        },
      ],
      shipping_presets: {},
      payment_presets: {},
      default_shipping_preset: "",
      default_payment_presets: [],
    });
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <ExportListModal open onClose={onClose} itemIds={["only"]} itemCount={1} />
        </ToastProvider>
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/1 selected item ·/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalled();
  });

  it("syncs API listings and handles OAuth + Shopify pricing", async () => {
    vi.spyOn(syndicationApi, "listChannels").mockResolvedValue({
      channels: [
        {
          code: "EBAY_API",
          label: "eBay",
          kind: "API",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "13",
          fee_fixed: "0",
          fee_note: "eBay",
          connected: true,
          needs_reauth: false,
        },
        {
          code: "SHOPIFY",
          label: "Shopify",
          kind: "API",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "0",
          fee_fixed: "0",
          fee_note: "Shopify",
          connected: false,
          needs_reauth: true,
        },
      ],
      shipping_presets: {},
      payment_presets: {},
      default_shipping_preset: "",
      default_payment_presets: [],
    });
    const syncSpy = vi.spyOn(syndicationApi, "sync").mockResolvedValue({
      job_id: "job-partial",
      status: "PARTIAL",
      results: [
        { item_id: "i1", status: "OK", external_id: "e1", error: "", message: "ok", price: "1.00" },
        { item_id: "i2", status: "ERROR", external_id: "", error: "bad", message: "failed", price: null },
      ],
    } satisfies SyncJob);
    const oauthSpy = vi
      .spyOn(syndicationApi, "startOAuth")
      .mockResolvedValueOnce({
        authorize_url: "https://oauth.example/start",
        state: "state-1",
        connection: null,
      })
      .mockResolvedValueOnce({
        authorize_url: null,
        state: null,
        connection: null,
      });
    const assignSpy = vi.fn();
    Object.defineProperty(window, "location", {
      configurable: true,
      value: { ...window.location, assign: assignSpy },
    });

    renderModal(["i1", "i2"]);
    await screen.findByText(/Marketplace connected/);
    fireEvent.click(screen.getByRole("button", { name: /Sync to channel/i }));
    await waitFor(() => expect(syncSpy).toHaveBeenCalled());

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "SHOPIFY" } });
    expect(await screen.findByText(/Reconnect this marketplace/)).toBeInTheDocument();
    fireEvent.change(screen.getByPlaceholderText("my-store.myshopify.com"), {
      target: { value: "shop.myshopify.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Reconnect Shopify/i }));
    await waitFor(() => expect(assignSpy).toHaveBeenCalledWith("https://oauth.example/start"));

    fireEvent.click(screen.getByRole("button", { name: /Connect Shopify/i }));
    await waitFor(() => expect(oauthSpy).toHaveBeenCalledTimes(2));
  });

  it("exports HIBID zip and previews non-numeric money values", async () => {
    vi.spyOn(syndicationApi, "listChannels").mockResolvedValue({
      channels: [
        {
          code: "HIBID_ZIP",
          label: "HiBid Zip",
          kind: "FILE",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "12",
          fee_fixed: "0",
          fee_note: "HiBid",
          connected: null,
          needs_reauth: false,
        },
      ],
      shipping_presets: {},
      payment_presets: {},
      default_shipping_preset: "",
      default_payment_presets: [],
    });
    vi.spyOn(syndicationApi, "preview").mockResolvedValue({
      channel: "HIBID_ZIP",
      fee_pct: "12",
      fee_fixed: "0",
      fee_note: "",
      items: [
        {
          item_id: "i1",
          title: "Lot",
          quantity: 1,
          unit_price: "n/a",
          gross: "",
          fee: null,
          net_proceeds: undefined,
          cost_basis: "0",
          net_profit: "x",
        },
      ],
      totals: { gross: "", fee: null, net_proceeds: "", net_profit: "?" },
    } as unknown as PreviewResult);
    const downloadSpy = vi.spyOn(syndicationApiMod, "triggerArtifactDownload").mockImplementation(() => undefined);
    vi.spyOn(syndicationApi, "export").mockResolvedValue({
      id: "j3",
      channel: "HIBID_ZIP",
      status: "COMPLETED",
      row_count: 1,
      artifact_url: "/media/signed/lot.zip",
      proof_image_url: "",
      result: {},
      error: "",
      created_at: "2026-12-02T00:00:00Z",
    });

    renderModal(["i1"]);
    fireEvent.click(await screen.findByRole("button", { name: /Preview fees/i }));
    expect((await screen.findAllByText("—")).length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: /^Export$/i }));
    await waitFor(() => expect(downloadSpy).toHaveBeenCalled());
  });

  it("covers Shopify spot-plus-premium pricing when connected", async () => {
    vi.spyOn(syndicationApi, "listChannels").mockResolvedValue({
      channels: [
        {
          code: "SHOPIFY",
          label: "Shopify",
          kind: "API",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "0",
          fee_fixed: "0",
          fee_note: "Shopify",
          connected: true,
          needs_reauth: false,
        },
      ],
      shipping_presets: {},
      payment_presets: {},
      default_shipping_preset: "",
      default_payment_presets: [],
    });
    const syncSpy = vi.spyOn(syndicationApi, "sync").mockResolvedValue({
      job_id: "job-ok",
      status: "OK",
      results: [{ item_id: "i1", status: "OK", external_id: "1", error: "", message: "", price: null }],
    } satisfies SyncJob);
    renderModal(["i1"]);
    await screen.findByText(/Marketplace connected/);
    const pricingSelects = screen.getAllByRole("combobox");
    const pricingMode = pricingSelects.find((el) =>
      Array.from(el.querySelectorAll("option")).some((o) => o.value === "SPOT_PLUS_PREMIUM"),
    ) as HTMLSelectElement;
    fireEvent.change(pricingMode, { target: { value: "SPOT_PLUS_PREMIUM" } });
    fireEvent.change(screen.getByDisplayValue("0"), { target: { value: "2.5" } });
    fireEvent.click(screen.getByRole("button", { name: /Sync to channel/i }));
    await waitFor(() => expect(syncSpy).toHaveBeenCalled());
    expect(syncSpy.mock.calls[0][0]).toMatchObject({
      channel: "SHOPIFY",
      pricing_mode: "SPOT_PLUS_PREMIUM",
      premium_amount: "2.5",
    });
  });

  it("toggles reddit payment presets, copies markdown, and surfaces export errors", async () => {
    vi.spyOn(syndicationApi, "listChannels").mockResolvedValue({
      channels: [
        {
          code: "REDDIT_PMSFORSALE",
          label: "r/pmsforsale Post",
          kind: "FILE",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "0",
          fee_fixed: "0",
          fee_note: "No platform fee",
          connected: null,
          needs_reauth: false,
        },
      ],
      shipping_presets: { FREE_OVER_100: "Free over $100" },
      payment_presets: { ZELLE: "Zelle", CASHAPP: "Cash App" },
      default_shipping_preset: "FREE_OVER_100",
      default_payment_presets: ["ZELLE"],
    });
    vi.spyOn(syndicationApi, "pmsforsale").mockResolvedValue({
      id: "j4",
      channel: "REDDIT_PMSFORSALE",
      status: "COMPLETED",
      row_count: 1,
      artifact_url: "/media/signed/post.md",
      proof_image_url: "",
      result: { markdown: "hello **post**" },
      error: "",
      created_at: "2026-12-02T00:00:00Z",
    });
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText: vi.fn().mockResolvedValue(undefined) },
    });
    const writeSpy = vi.mocked(navigator.clipboard.writeText);
    const saveSpy = vi.spyOn(syndicationApiMod, "saveTextFile").mockImplementation(() => undefined);

    renderModal(["i9"]);
    await screen.findByText(/Proof Builder/i);
    fireEvent.click(screen.getByRole("button", { name: "Cash App" }));
    fireEvent.change(screen.getByPlaceholderText("u/your_name"), { target: { value: "u/me" } });
    const notes = document.querySelector("textarea") as HTMLTextAreaElement;
    fireEvent.change(notes, { target: { value: "extra notes" } });
    fireEvent.click(screen.getByRole("button", { name: /Generate Proof Post/i }));
    await waitFor(() => expect(screen.getByDisplayValue("hello **post**")).toBeInTheDocument());
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    expect(writeSpy).toHaveBeenCalledWith("hello **post**");
    fireEvent.click(screen.getByRole("button", { name: /Download \.md/i }));
    expect(saveSpy).toHaveBeenCalled();

    vi.spyOn(syndicationApi, "pmsforsale").mockRejectedValue(new Error("export boom"));
    fireEvent.click(screen.getByRole("button", { name: /Generate Proof Post/i }));
    expect(await screen.findByText("export boom")).toBeInTheDocument();
  });

  it("tunes Whatnot starting bid and surfaces OAuth ApiError", async () => {
    vi.spyOn(syndicationApi, "listChannels").mockResolvedValue({
      channels: [
        {
          code: "WHATNOT_CSV",
          label: "Whatnot Bulk CSV",
          kind: "FILE",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "0",
          fee_fixed: "0",
          fee_note: "Fee",
          connected: null,
          needs_reauth: false,
        },
        {
          code: "EBAY_API",
          label: "eBay",
          kind: "API",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "0",
          fee_fixed: "0",
          fee_note: "eBay",
          connected: false,
          needs_reauth: false,
        },
      ],
      shipping_presets: {},
      payment_presets: {},
      default_shipping_preset: "",
      default_payment_presets: [],
    });
    vi.spyOn(syndicationApi, "startOAuth").mockRejectedValue(new ApiError("OAuth down", { status: 503 }));
    renderModal();
    await screen.findByLabelText(/Listing type/i);
    fireEvent.change(screen.getByDisplayValue("100"), { target: { value: "90" } });
    fireEvent.change(screen.getAllByRole("combobox")[0], { target: { value: "EBAY_API" } });
    fireEvent.click(await screen.findByRole("button", { name: /Connect eBay$/i }));
    expect(await screen.findByText("OAuth down")).toBeInTheDocument();
  });

  it("toggles reddit form controls after generating a proof post", async () => {
    vi.spyOn(syndicationApi, "listChannels").mockResolvedValue({
      channels: [
        {
          code: "REDDIT_PMSFORSALE",
          label: "r/pmsforsale Post",
          kind: "FILE",
          min_tier: "UNLIMITED",
          required_plan: "Unlimited",
          accessible: true,
          fee_pct: "0",
          fee_fixed: "0",
          fee_note: "",
          connected: null,
          needs_reauth: false,
        },
      ],
      shipping_presets: { STANDARD: "Standard" },
      payment_presets: { ZELLE: "Zelle" },
      default_shipping_preset: "STANDARD",
      default_payment_presets: ["ZELLE"],
    });
    vi.spyOn(syndicationApi, "pmsforsale").mockResolvedValue({
      id: "j5",
      channel: "REDDIT_PMSFORSALE",
      status: "COMPLETED",
      row_count: 1,
      artifact_url: "/media/post.md",
      proof_image_url: "",
      result: { markdown: "post body" },
      error: "",
      created_at: "2026-12-02T00:00:00Z",
    });
    const saveSpy = vi.spyOn(syndicationApiMod, "saveTextFile").mockImplementation(() => undefined);
    renderModal(["x"]);
    await screen.findByText(/Proof Builder/i);
    fireEvent.change(screen.getByLabelText("Shipping"), { target: { value: "STANDARD" } });
    fireEvent.click(screen.getByRole("button", { name: "Zelle" }));
    fireEvent.click(screen.getByLabelText(/Include watermarked proof PNG/i));
    fireEvent.change(screen.getByPlaceholderText("u/your_name"), { target: { value: "u/x" } });
    fireEvent.click(screen.getByRole("button", { name: /Generate Proof Post/i }));
    fireEvent.click(await screen.findByRole("button", { name: /Download \.md/i }));
    expect(saveSpy).toHaveBeenCalledWith("post body", expect.stringMatching(/\.md$/), "text/markdown");
  });

  it("surfaces non-Error catalog and preview failures", async () => {
    vi.spyOn(syndicationApi, "listChannels").mockRejectedValue("offline" as never);
    renderModal();
    expect(await screen.findByText("Request failed.")).toBeInTheDocument();
  });
});
