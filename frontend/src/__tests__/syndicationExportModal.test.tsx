import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ExportListModal } from "../components/syndication/ExportListModal";
import { ToastProvider } from "../components/ToastProvider";
import { syndicationApi } from "../lib/syndicationApi";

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
});
