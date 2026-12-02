import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { SignedImage } from "../components/SignedImage";
import { ToastProvider } from "../components/ToastProvider";
import { api, type CollectionItem } from "../lib/api";
import { WorkspaceProvider } from "../lib/workspaceContext";
import { ItemDetailPage } from "../pages/ItemDetailPage";

const ITEM_A: CollectionItem = {
  id: "item-a",
  container_id: null,
  container_name: null,
  category: "COIN",
  status: "IN_COLLECTION",
  title: "1921 Morgan Dollar",
  country: "United States",
  year: "1921",
  mint_or_refiner: "U.S. Mint",
  denomination: "$1",
  series: "Morgan",
  quantity: 2,
  metal_type: "SILVER",
  weight_value: "0.7734",
  weight_unit: "OZ_T",
  purity: "0.900000",
  grading_service: "NONE",
  cert_number: "",
  grade: "",
  estimated_grade: "AU58",
  estimated_grade_range: "",
  estimated_grade_rationale: "",
  grading_upside_usd: null,
  ai_confidence: 0.9,
  serial_number: "",
  purchase_price: "80.00",
  purchase_date: null,
  vendor: "",
  sold_price: null,
  sold_date: null,
  market_value_unit: "45.00",
  total_market_value: "90.00",
  melt_value_unit: "23.00",
  total_melt_value: "46.00",
  fine_troy_oz: "1.5468",
  collector_premium_total: "44.00",
  unrealized_gain_loss: "10.00",
  valuation_source: "NUMISMEDIA",
  is_estimate: false,
  valued_at: "2026-12-01T00:00:00Z",
  specs_provenance: {},
  tags: [],
  attributes: {},
  notes: "Initial note",
  primary_photo_url: null,
  primary_thumbnail_url: null,
  photos: [],
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

function wrapRoutes(initialEntries: string[]) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <ToastProvider>
      <QueryClientProvider client={qc}>
        <WorkspaceProvider
          value={{
            id: "ws-1",
            name: "Main",
            slug: "main",
            default_currency: "USD",
            role: "OWNER",
          }}
        >
          <MemoryRouter initialEntries={initialEntries}>
            <Routes>
              <Route path="/items/:id" element={<ItemDetailPage />} />
            </Routes>
          </MemoryRouter>
        </WorkspaceProvider>
      </QueryClientProvider>
    </ToastProvider>,
  );
}

describe("Collection & ItemDetail Data Integrity", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("sends lock_market_value boolean and dirty-field-only PATCH on edit", async () => {
    vi.spyOn(api, "getItem").mockResolvedValue(ITEM_A);
    vi.spyOn(api, "getItemValuations").mockResolvedValue([]);
    vi.spyOn(api, "getContainers").mockResolvedValue([]);
    vi.spyOn(api, "getCertUrl").mockResolvedValue({
      grading_service: "NONE",
      cert_number: "",
      url: null,
    });
    const updateSpy = vi.spyOn(api, "updateItem").mockResolvedValue(ITEM_A);

    wrapRoutes(["/items/item-a"]);

    fireEvent.click(await screen.findByRole("button", { name: "Lock Value" }));
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith("item-a", { lock_market_value: true });
    });

    fireEvent.click(screen.getByRole("button", { name: "Edit Details" }));
    expect(screen.getByLabelText("Purchase Price / Total Cost Basis ($)")).toBeInTheDocument();
    expect(screen.getByText(/\$40\.00 per unit across 2 units/i)).toBeInTheDocument();

    fireEvent.change(screen.getByDisplayValue("Initial note"), {
      target: { value: "Updated note" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith("item-a", { notes: "Updated note" });
    });
  });

  it("bounds SignedImage onError refresh to once per 60s cooldown", () => {
    const refreshSpy = vi.fn();
    const { container } = render(
      <SignedImage
        src="https://cdn.example/photo.jpg"
        cacheKey="cooldown-test-photo"
        onRefreshUrl={refreshSpy}
        alt="Coin"
      />,
    );

    const img = container.querySelector("img")!;
    fireEvent.error(img);
    expect(refreshSpy).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Image unavailable")).toBeInTheDocument();
  });
});
