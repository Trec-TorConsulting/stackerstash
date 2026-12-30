import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { useState } from "react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ContainerAssignItemsModal } from "../components/containers/ContainerAssignItemsModal";
import { ScanDestinationContainerBar } from "../components/scan/ScanDestinationContainerBar";
import { ToastProvider } from "../components/ToastProvider";
import { api, type CollectionItem, type ContainerNode } from "../lib/api";
import { WorkspaceProvider } from "../lib/workspaceContext";
import { ContainersPage } from "../pages/ContainersPage";
import { ScanAddPage } from "../pages/ScanAddPage";

const SLAB_BOX: ContainerNode = {
  id: "c-slab-1",
  name: "Slab Box 01",
  container_type: "BOX",
  parent_id: null,
  location_notes: "Top shelf",
  direct_item_count: 1,
  total_item_count: 1,
  total_market_value: "250.00",
  total_melt_value: "30.00",
  children: [],
};

const HOME_SAFE: ContainerNode = {
  id: "c-safe-1",
  name: "Home Safe",
  container_type: "SAFE",
  parent_id: null,
  location_notes: "Office",
  direct_item_count: 1,
  total_item_count: 2,
  total_market_value: "500.00",
  total_melt_value: "60.00",
  children: [
    {
      ...SLAB_BOX,
      parent_id: "c-safe-1",
    },
  ],
};

function makeItem(overrides: Partial<CollectionItem>): CollectionItem {
  return {
    id: "item-1",
    title: "1921 Morgan Dollar",
    category: "COIN",
    year: "1921",
    country: "US",
    mint_or_refiner: "Philadelphia",
    denomination: "$1",
    series: "Morgan",
    quantity: 1,
    metal_type: "SILVER",
    weight_value: "0.859",
    weight_unit: "OZ_T",
    purity: "0.9000",
    fine_troy_oz: "0.7734",
    grading_service: "PCGS",
    cert_number: "12345678",
    grade: "MS64",
    serial_number: "",
    container_id: null,
    container_name: null,
    status: "IN_COLLECTION",
    purchase_price: "50.00",
    purchase_date: null,
    market_value_unit: "75.00",
    market_value_total: "75.00",
    melt_value_total: "25.00",
    valuation_source: "MANUAL",
    is_estimate: false,
    tags: [],
    notes: "",
    attributes: {},
    photos: [],
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  } as unknown as CollectionItem;
}

function LocationProbe() {
  const loc = useLocation();
  return <div data-testid="location-probe">{loc.pathname + loc.search}</div>;
}

describe("ScanDestinationContainerBar", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("handles unassigned state, selecting, fallback label, clearing, and quick-create", async () => {
    const createSpy = vi
      .spyOn(api, "createContainer")
      .mockRejectedValueOnce(new Error("Boom create"))
      .mockRejectedValueOnce(new Error(""))
      .mockResolvedValueOnce({ ...SLAB_BOX, id: "c-new-1", name: "Gold Tube #1" });

    function Harness({ initial = "" }: { initial?: string }) {
      const [id, setId] = useState(initial);
      return (
        <ScanDestinationContainerBar
          containerId={id}
          flatContainers={[
            { id: "c-safe-1", label: "Home Safe" },
            { id: "c-slab-1", label: "— Slab Box 01" },
          ]}
          onChange={setId}
          activeWorkspaceId="ws-1"
        />
      );
    }

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { rerender } = render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <Harness initial="c-unknown" />
        </ToastProvider>
      </QueryClientProvider>
    );

    // Fallback label when containerId is not in flatContainers yet
    expect(screen.getByText("Scanning into: Selected container")).toBeInTheDocument();

    // Clear selection
    fireEvent.click(screen.getByRole("button", { name: "Clear destination container" }));
    expect(
      screen.getByText(/Optional — pick a box, tube, or safe before scanning/i)
    ).toBeInTheDocument();

    // Select nested container (strips leading em-dash prefix in pill and helper text)
    fireEvent.change(screen.getByLabelText("Destination container"), {
      target: { value: "c-slab-1" },
    });
    expect(screen.getByText("Scanning into: Slab Box 01")).toBeInTheDocument();
    expect(
      screen.getByText(/will be placed into "Slab Box 01" automatically\./i)
    ).toBeInTheDocument();

    // Toggle quick-create form and cancel
    fireEvent.click(screen.getByRole("button", { name: /\+ New container/i }));
    const createBtn = screen.getByRole("button", { name: "Create & Select" });
    expect(createBtn).toBeDisabled();
    fireEvent.submit(createBtn.closest("form")!);
    expect(createSpy).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("region", { name: "Create destination container" })).not.toBeInTheDocument();

    // Reopen, fill fields, test error with message, error without message, then success
    fireEvent.click(screen.getByRole("button", { name: /\+ New container/i }));
    fireEvent.change(screen.getByLabelText("Quick container name"), {
      target: { value: "  Gold Tube #1  " },
    });
    fireEvent.change(screen.getByLabelText("Quick container type"), {
      target: { value: "TUBE" },
    });
    fireEvent.change(screen.getByLabelText("Quick container parent"), {
      target: { value: "c-safe-1" },
    });

    fireEvent.click(screen.getByRole("button", { name: "Create & Select" }));
    expect(await screen.findByText("Boom create")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Create & Select" }));
    expect(await screen.findByText("Failed to create container.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Create & Select" }));
    expect(
      await screen.findByText('Created "Gold Tube #1" and selected it as destination.')
    ).toBeInTheDocument();
    expect(createSpy).toHaveBeenLastCalledWith({
      name: "Gold Tube #1",
      container_type: "TUBE",
      parent_id: "c-safe-1",
      location_notes: "",
    });
    expect(screen.queryByRole("region", { name: "Create destination container" })).not.toBeInTheDocument();

    rerender(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <Harness initial="" />
        </ToastProvider>
      </QueryClientProvider>
    );
  });
});

describe("ScanAddPage container integration", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "getContainers").mockResolvedValue([HOME_SAFE]);
    vi.spyOn(api, "getBillingStatus").mockResolvedValue({
      plan: "FREE",
      platform_vision_configured: false,
      platform_vision_enforced: false,
    } as unknown as Awaited<ReturnType<typeof api.getBillingStatus>>);
    vi.spyOn(api, "getCredentials").mockResolvedValue([]);
  });

  it("pre-selects container_id from URL, keeps it sticky on Save & Scan Next, and invalidates containers", async () => {
    const createItemSpy = vi
      .spyOn(api, "createItem")
      .mockResolvedValue(makeItem({ id: "saved-1", container_id: "c-slab-1" }));

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const invalidateSpy = vi.spyOn(qc, "invalidateQueries");

    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <WorkspaceProvider
            value={{ id: "ws1", name: "Main", slug: "main", default_currency: "USD", role: "OWNER" }}
          >
            <MemoryRouter initialEntries={["/scan?container_id=c-slab-1"]}>
              <Routes>
                <Route path="/scan" element={<ScanAddPage />} />
                <Route path="/items/:id" element={<LocationProbe />} />
              </Routes>
            </MemoryRouter>
          </WorkspaceProvider>
        </ToastProvider>
      </QueryClientProvider>
    );

    expect(await screen.findByText("Scanning into: Slab Box 01")).toBeInTheDocument();
    expect(screen.getByLabelText("Destination container")).toHaveValue("c-slab-1");

    // Expand Item Details and enter title, then click Save & Scan Next
    fireEvent.click(screen.getByRole("button", { name: /Item Details/i }));
    fireEvent.change(screen.getByLabelText(/Title/i), {
      target: { value: "1921 Morgan PCGS MS64" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Save & Scan Next/i }));

    await waitFor(() =>
      expect(createItemSpy).toHaveBeenCalledWith(
        expect.objectContaining({ container_id: "c-slab-1", title: "1921 Morgan PCGS MS64" })
      )
    );
    expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: ["containers"] });
    expect(
      await screen.findByText('Item saved to "Slab Box 01" — ready for next scan.')
    ).toBeInTheDocument();
    // Sticky box stays selected after Save & Scan Next
    expect(screen.getByLabelText("Destination container")).toHaveValue("c-slab-1");
  });

  it("navigates to filtered container view after batch cataloging with a destination container", async () => {
    vi.spyOn(api, "identifyImages").mockResolvedValue({
      candidate: { title: "Batch Coin", category: "COIN" },
      provider_used: "TEST",
    } as unknown as Awaited<ReturnType<typeof api.identifyImages>>);
    const createItemSpy = vi
      .spyOn(api, "createItem")
      .mockResolvedValue(makeItem({ id: "batch-1", container_id: "c-slab-1" }));
    vi.spyOn(api, "uploadPhoto").mockResolvedValue({} as Awaited<ReturnType<typeof api.uploadPhoto>>);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <WorkspaceProvider
            value={{ id: "ws1", name: "Main", slug: "main", default_currency: "USD", role: "OWNER" }}
          >
            <MemoryRouter initialEntries={["/scan?container_id=c-slab-1"]}>
              <Routes>
                <Route path="/scan" element={<ScanAddPage />} />
                <Route path="/collection" element={<LocationProbe />} />
              </Routes>
            </MemoryRouter>
          </WorkspaceProvider>
        </ToastProvider>
      </QueryClientProvider>
    );

    expect(await screen.findByText("Scanning into: Slab Box 01")).toBeInTheDocument();

    const fileInput = document.querySelector('input[type="file"][multiple]') as HTMLInputElement;
    const f1 = new File(["img1"], "front.jpg", { type: "image/jpeg" });
    const f2 = new File(["img2"], "back.jpg", { type: "image/jpeg" });
    const f3 = new File(["img3"], "front2.jpg", { type: "image/jpeg" });
    const f4 = new File(["img4"], "back2.jpg", { type: "image/jpeg" });
    fireEvent.change(fileInput, { target: { files: [f1, f2, f3, f4] } });

    const batchBtn = await screen.findByRole("button", { name: /Catalog all/i });
    fireEvent.click(batchBtn);

    await waitFor(() =>
      expect(screen.getByTestId("location-probe")).toHaveTextContent(
        "/collection?container_id=c-slab-1"
      )
    );
    expect(createItemSpy).toHaveBeenCalledWith(
      expect.objectContaining({ container_id: "c-slab-1" })
    );
  });
});

describe("ContainersPage & ContainerAssignItemsModal", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders null when ContainerAssignItemsModal has no container", () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MemoryRouter>
            <ContainerAssignItemsModal container={null} onClose={vi.fn()} />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>
    );
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("exposes Scan into box link and Add Items modal with search, filter, select all, error retry, and bulk move", async () => {
    vi.spyOn(api, "getContainers").mockResolvedValue([HOME_SAFE]);
    const itemAlreadyInBox = makeItem({
      id: "i-already",
      title: "Already In Slab Box",
      container_id: "c-slab-1",
      container_name: "Slab Box 01",
    });
    const itemUnassigned = makeItem({
      id: "i-free",
      title: "1881-S Morgan Dollar",
      year: "1881",
      grading_service: "PCGS",
      grade: "MS65",
      cert_number: "99887766",
      container_id: null,
      container_name: null,
    });
    const itemInSafe = makeItem({
      id: "i-safe",
      title: "2024 Silver Eagle",
      year: "2024",
      grading_service: "NONE",
      grade: "",
      cert_number: "",
      container_id: "c-safe-1",
      container_name: "Home Safe",
    });

    const getItemsSpy = vi
      .spyOn(api, "getItems")
      .mockRejectedValueOnce(new Error("Items failed"))
      .mockResolvedValue([itemAlreadyInBox, itemUnassigned, itemInSafe]);

    const bulkSpy = vi
      .spyOn(api, "bulkUpdateItems")
      .mockRejectedValueOnce(new Error("Move boom"))
      .mockRejectedValueOnce(new Error(""))
      .mockResolvedValueOnce({ updated_count: 1 })
      .mockResolvedValueOnce({ updated_count: 2 });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MemoryRouter>
            <ContainersPage
              activeWorkspace={{ id: "ws1", name: "Main", slug: "main", default_currency: "USD", role: "OWNER" }}
            />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>
    );

    expect(await screen.findByText("Slab Box 01")).toBeInTheDocument();

    // Scan into box link points to /scan?container_id=c-slab-1
    const scanLink = screen.getByRole("link", { name: "Scan into Slab Box 01" });
    expect(scanLink).toHaveAttribute("href", "/scan?container_id=c-slab-1");

    // Open Add Items modal -> hits initial error then Retry
    fireEvent.click(screen.getByRole("button", { name: "Add items to Slab Box 01" }));
    expect(await screen.findByText("Could not load vault items.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));

    expect(await screen.findByText("1881-S Morgan Dollar")).toBeInTheDocument();
    expect(screen.getByText("2024 Silver Eagle")).toBeInTheDocument();
    expect(screen.queryByText("Already In Slab Box")).not.toBeInTheDocument();
    expect(screen.getByText("1881 • PCGS MS65 • #99887766")).toBeInTheDocument();
    expect(screen.getByText("Unassigned")).toBeInTheDocument();
    expect(screen.getByText("In: Home Safe")).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Scan new items into Slab Box 01/i })
    ).toHaveAttribute("href", "/scan?container_id=c-slab-1");

    // Search input triggers query with q param
    fireEvent.change(screen.getByLabelText("Search vault items to add"), {
      target: { value: "Morgan" },
    });
    await waitFor(() =>
      expect(getItemsSpy).toHaveBeenCalledWith({ q: "Morgan", limit: "100" })
    );
    fireEvent.change(screen.getByLabelText("Search vault items to add"), {
      target: { value: "" },
    });

    // Unassigned only filter hides items in Home Safe
    fireEvent.click(screen.getByLabelText("Unassigned only"));
    expect(screen.queryByText("2024 Silver Eagle")).not.toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Unassigned only"));
    expect(screen.getByText("2024 Silver Eagle")).toBeInTheDocument();

    // Select all, Clear, toggle individual on/off, select single item
    fireEvent.click(screen.getByRole("button", { name: "Select all (2)" }));
    expect(screen.getByRole("button", { name: "Clear (2)" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Move 2 items" })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "Clear (2)" }));
    expect(screen.getByRole("button", { name: "Move 0 items" })).toBeDisabled();

    const morganCheckbox = screen.getByLabelText(/1881-S Morgan Dollar/i);
    fireEvent.click(morganCheckbox);
    fireEvent.click(morganCheckbox);
    fireEvent.click(morganCheckbox);
    expect(screen.getByRole("button", { name: "Move 1 item" })).toBeEnabled();

    // Error with message, error without message, then single-item success
    fireEvent.click(screen.getByRole("button", { name: "Move 1 item" }));
    expect(await screen.findByText("Move boom")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Move 1 item" }));
    expect(await screen.findByText("Failed to move items into container.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Move 1 item" }));
    expect(
      await screen.findByText('Moved 1 item into "Slab Box 01".')
    ).toBeInTheDocument();
    expect(bulkSpy).toHaveBeenLastCalledWith({
      item_ids: ["i-free"],
      container_id: "c-slab-1",
    });

    // Reopen modal, test empty state and multi-item move success
    fireEvent.click(screen.getByRole("button", { name: "Add items to Slab Box 01" }));
    await screen.findByText("1881-S Morgan Dollar");
    fireEvent.click(screen.getByRole("button", { name: "Select all (2)" }));
    fireEvent.click(screen.getByRole("button", { name: "Move 2 items" }));
    expect(
      await screen.findByText('Moved 2 items into "Slab Box 01".')
    ).toBeInTheDocument();

    // Reopen with empty result list and close via X button
    getItemsSpy.mockResolvedValueOnce([]);
    fireEvent.click(screen.getByRole("button", { name: "Add items to Home Safe" }));
    expect(await screen.findByText("No matching items available to add.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Close add items modal" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("hides Scan into box and Add Items controls for read-only Viewer role", async () => {
    vi.spyOn(api, "getContainers").mockResolvedValue([HOME_SAFE]);
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ToastProvider>
          <MemoryRouter>
            <ContainersPage
              activeWorkspace={{ id: "ws1", name: "Main", slug: "main", default_currency: "USD", role: "VIEWER" }}
            />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>
    );

    expect(await screen.findByText("Slab Box 01")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "View Items" })[0]).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Scan into Slab Box 01" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add items to Slab Box 01" })).not.toBeInTheDocument();
  });
});
