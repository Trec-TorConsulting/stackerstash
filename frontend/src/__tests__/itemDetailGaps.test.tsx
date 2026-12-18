import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import * as offlineCache from "../lib/offlineCache";
import { ItemDetailPage } from "../pages/ItemDetailPage";
import { makeItem } from "./collectionFixtures";

const WS: apiModule.UserWorkspace = { id: "ws-1", name: "Vault", slug: "v", default_currency: "USD", role: "OWNER" };

const photo = (id: string, label: string): apiModule.ItemPhoto => ({
  id,
  label,
  url: `https://img.example/${id}.jpg`,
  thumbnail_url: `https://img.example/${id}-t.jpg`,
  is_primary: id === "g-1",
  sort_order: 0,
  width: 10,
  height: 10,
  created_at: "2026-01-01T00:00:00Z",
}) as apiModule.ItemPhoto;

const ITEM = makeItem("gap-1", {
  title: "Gap Coin",
  primary_photo_url: "https://img.example/g-1.jpg",
  photos: [photo("g-1", "OBVERSE"), photo("g-2", "REVERSE")],
  specs_provenance: {},
});

function mount() {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider>
        <MemoryRouter initialEntries={["/items/gap-1?job=job-9"]}>
          <Routes>
            <Route path="/items/:id" element={<ItemDetailPage activeWorkspace={WS} />} />
          </Routes>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.spyOn(offlineCache, "cacheItemSnapshot").mockResolvedValue(undefined);
  vi.spyOn(offlineCache, "getCachedItemSnapshot").mockResolvedValue(null);
  vi.spyOn(apiModule.api, "getContainers").mockResolvedValue([]);
  vi.spyOn(apiModule.api, "getItemValuations").mockResolvedValue([]);
  vi.spyOn(apiModule.api, "getCertUrl").mockResolvedValue({ url: null, grading_service: "NONE", cert_number: "" });
  vi.spyOn(apiModule.api, "getAppraisalJob").mockResolvedValue({
    id: "job-9",
    item_id: "gap-1",
    status: "FAILED",
    steps: {},
    error_message: "provider down",
    created_at: "2026-01-01T00:00:00Z",
    completed_at: null,
    item: null,
  });
});
afterEach(() => vi.restoreAllMocks());

describe("ItemDetailPage remaining interactions", () => {
  it("retries a failed appraisal from the banner, refreshes expired photo URLs, and skips no-op saves", async () => {
    const getItem = vi.spyOn(apiModule.api, "getItem").mockResolvedValue(ITEM);
    const appraise = vi.spyOn(apiModule.api, "appraiseItem").mockResolvedValue({
      id: "job-10",
      item_id: "gap-1",
      status: "PENDING",
      steps: {},
      error_message: "",
      created_at: "2026-01-01T00:00:00Z",
      completed_at: null,
      item: null,
    });
    const update = vi.spyOn(apiModule.api, "updateItem").mockResolvedValue(ITEM);
    mount();

    expect(await screen.findByText("provider down")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /^Retry$/ }));
    await waitFor(() => expect(appraise).toHaveBeenCalledWith("gap-1"));

    // expired signed URL on the main image and on a thumbnail each trigger a refetch
    let calls = getItem.mock.calls.length;
    fireEvent.error(await screen.findByAltText("Gap Coin"));
    await waitFor(() => expect(getItem.mock.calls.length).toBeGreaterThan(calls));
    calls = getItem.mock.calls.length;
    fireEvent.error(screen.getByAltText("REVERSE"));
    await waitFor(() => expect(getItem.mock.calls.length).toBeGreaterThan(calls));

    // saving an untouched edit form closes the editor without calling the API
    fireEvent.click(screen.getByRole("button", { name: "Edit Details" }));
    fireEvent.click(await screen.findByRole("button", { name: "Save Changes" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Save Changes" })).toBeNull());
    expect(update).not.toHaveBeenCalled();
  });

  it("opens and closes the get-quotes modal", async () => {
    vi.spyOn(apiModule.api, "getItem").mockResolvedValue(ITEM);
    mount();
    await screen.findByText("Gap Coin");
    fireEvent.click(screen.getByRole("button", { name: "More actions" }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Get 3 Quotes" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(dialog).toBeDefined();
  });
});
