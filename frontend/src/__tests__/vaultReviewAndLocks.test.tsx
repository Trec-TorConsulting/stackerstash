import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ItemPhotosPanel } from "../components/item/ItemPhotosPanel";
import { ToastProvider } from "../components/ToastProvider";
import { api, type CollectionItem, type ItemPhoto } from "../lib/api";
import { ReportsPage } from "../pages/ReportsPage";

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <ToastProvider>
        <MemoryRouter initialEntries={["/reports"]}>
          <Routes>
            <Route path="/reports" element={ui} />
            <Route path="/items/:id" element={<div>Item Route</div>} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>
  );
}

describe("Vault Review & Health and Photo Lock/Revert UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Vault Review & Health summary and actionable flags on ReportsPage", async () => {
    vi.spyOn(api, "getVaultReports").mockResolvedValue({
      comparison_label: "This is a comparison, not a sell instruction.",
      sell_comparison: [],
      metal_allocation: [],
      missing_weight: [],
      premium_gaps: [],
      cost_basis_gaps: [],
      containers: [],
      tax_export_path: "/tax",
      insurance_packet_path: "/insurance",
      vault_review: {
        last_reviewed_at: "2026-12-22T05:00:00Z",
        last_kb_synced_at: "2026-12-22T04:45:00Z",
        latest_run: {
          trigger: "DAILY_REVIEW",
          completed_at: "2026-12-22T05:00:00Z",
          items_scanned: 10,
          items_updated: 2,
          items_skipped_locked: 1,
          photos_scanned: 4,
          photos_cleaned: 1,
          photos_flagged: 1,
        },
        actionable_flags: [
          {
            item_id: "item-1",
            title: "1921 Morgan Dollar",
            flag_type: "missing_reverse_photo",
            detail: "Missing back/reverse photo",
          },
        ],
      },
    });

    wrap(<ReportsPage />);
    expect(await screen.findByTestId("vault-review-health")).toBeInTheDocument();
    expect(screen.getByText(/DAILY_REVIEW/)).toBeInTheDocument();
    expect(screen.getByText("1921 Morgan Dollar")).toBeInTheDocument();
    expect(screen.getByText(/Missing back\/reverse photo/)).toBeInTheDocument();
  });

  it("renders empty-state Vault Review & Health when no flags or runs exist", async () => {
    vi.spyOn(api, "getVaultReports").mockResolvedValue({
      comparison_label: "This is a comparison, not a sell instruction.",
      sell_comparison: [],
      metal_allocation: [],
      missing_weight: [],
      premium_gaps: [],
      cost_basis_gaps: [],
      containers: [],
      tax_export_path: "/tax",
      insurance_packet_path: "/insurance",
      vault_review: {
        last_reviewed_at: null,
        last_kb_synced_at: null,
        latest_run: null,
        actionable_flags: [],
      },
    });

    wrap(<ReportsPage />);
    expect(await screen.findByTestId("vault-review-health")).toBeInTheDocument();
    expect(screen.getByText(/Not yet run/)).toBeInTheDocument();
    expect(screen.getByText(/No actionable item or photo gaps detected/)).toBeInTheDocument();
  });

  it("invokes photo lock toggle and revert to original in ItemPhotosPanel", async () => {
    const onToggle = vi.fn();
    const onRevert = vi.fn();
    const photo: ItemPhoto = {
      id: "p1",
      url: "https://example.test/p1.jpg",
      label: "OBVERSE",
      is_primary: true,
      sort_order: 0,
      width: 400,
      height: 400,
      is_locked: false,
      has_reversible_original: true,
      cleanup_status: "CLEANED",
      created_at: "2026-12-22T00:00:00Z",
    };
    const item = {
      id: "i1",
      title: "1921 Morgan",
      category: "COIN",
      photos: [photo],
    } as CollectionItem;

    render(
      <MemoryRouter>
        <ItemPhotosPanel
          item={item}
          activePhoto={photo}
          displayUrl={photo.url}
          aspectClass="aspect-square"
          canEdit
          isOnline
          isRotating={false}
          uploadLabel="OBVERSE"
          onSelectPhoto={vi.fn()}
          onOpenLightbox={vi.fn()}
          onRotatePhoto={vi.fn()}
          onTogglePhotoLock={onToggle}
          onRevertPhoto={onRevert}
          onSetPrimaryPhoto={vi.fn()}
          onRequestDeletePhoto={vi.fn()}
          onAddPhoto={vi.fn()}
          onUploadLabelChange={vi.fn()}
          onRefreshUrl={vi.fn()}
        />
      </MemoryRouter>
    );

    fireEvent.click(screen.getByRole("button", { name: /Lock Photo/i }));
    expect(onToggle).toHaveBeenCalledWith("p1", true);

    fireEvent.click(screen.getByRole("button", { name: /Revert to Original/i }));
    expect(onRevert).toHaveBeenCalledWith("p1");
  });

  it("calls togglePhotoLock and revertPhoto endpoints in api client", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(
      async () => new Response(JSON.stringify({ id: "p1", is_locked: true }), { status: 200 })
    );
    await api.togglePhotoLock("i1", "p1", true);
    await api.revertPhoto("i1", "p1");
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
  });
});
