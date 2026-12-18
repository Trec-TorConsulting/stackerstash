import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import { CollectionPage } from "../pages/CollectionPage";
import { makeItem } from "./collectionFixtures";

const WS: apiModule.UserWorkspace = {
  id: "ws-1",
  name: "Main",
  slug: "main",
  default_currency: "USD",
  role: "OWNER",
};

const page = (items: apiModule.CollectionItem[], over: Record<string, unknown> = {}) => ({
  items,
  total_count: items.length,
  limit: 100,
  offset: 0,
  next_offset: null,
  has_more: false,
  ...over,
});

function mount() {
  return render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider>
        <MemoryRouter>
          <CollectionPage activeWorkspace={WS} />
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.spyOn(apiModule.api, "getContainers").mockResolvedValue([]);
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:export");
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("CollectionPage server pagination and exports", () => {
  it("loads further pages, refreshes expired image URLs, and prunes selections hidden by filters", async () => {
    const pageSpy = vi.spyOn(apiModule.api, "getItemsPage").mockImplementation(async (params = {}) => {
      if (params.q === "zzz") return page([makeItem("only", { title: "Zzz Coin" })]);
      if (params.offset === "1") return page([makeItem("b", { title: "Beta" })], { offset: 1, total_count: 2 });
      return page([makeItem("a", { title: "Alpha", primary_photo_url: "https://cdn.example/a.jpg" })], {
        total_count: 2,
        next_offset: 1,
        has_more: true,
      });
    });
    mount();
    expect(await screen.findByText("Alpha")).toBeInTheDocument();

    // expired signed URL triggers a refetch of the list
    const calls = pageSpy.mock.calls.length;
    fireEvent.error(screen.getByAltText("Alpha"));
    await waitFor(() => expect(pageSpy.mock.calls.length).toBeGreaterThan(calls));

    fireEvent.click(await screen.findByRole("button", { name: /Load More \(1 of 2\)/ }));
    expect(await screen.findByText("Beta")).toBeInTheDocument();

    // select an item, then narrow the search so it disappears -> selection is pruned
    fireEvent.click(screen.getByRole("button", { name: "Select Alpha" }));
    expect(screen.getByRole("button", { name: "Select Alpha" })).toHaveAttribute("aria-pressed", "true");
    fireEvent.change(screen.getByPlaceholderText("Search title, cert #, serial #, mint..."), {
      target: { value: "zzz" },
    });
    expect(await screen.findByText("Zzz Coin", {}, { timeout: 3000 })).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText("Alpha")).toBeNull());
    expect(screen.queryByText(/selected/i)).toBeNull();
  });

  it("refreshes expired image URLs inside grouped category sections", async () => {
    const pageSpy = vi.spyOn(apiModule.api, "getItemsPage").mockResolvedValue(
      page([
        makeItem("g1", {
          title: "Grouped Coin",
          sort_category: "COIN",
          sort_subcategory: "Silver Eagles",
          primary_photo_url: "https://cdn.example/g1.jpg",
        }),
      ]) as never,
    );
    mount();
    await screen.findByText("Grouped Coin");
    fireEvent.click(screen.getByRole("button", { name: "Grouped by category view" }));
    const img = await screen.findByAltText("Grouped Coin");
    const calls = pageSpy.mock.calls.length;
    fireEvent.error(img);
    await waitFor(() => expect(pageSpy.mock.calls.length).toBeGreaterThan(calls));
  });

  it("downloads CSV, JSON and insurance exports and releases the object URL later", async () => {
    vi.spyOn(apiModule.api, "getItemsPage").mockResolvedValue(page([makeItem("a")]) as never);
    const csv = vi.spyOn(apiModule.api, "exportCsv").mockResolvedValue(new Blob(["c"]));
    const json = vi.spyOn(apiModule.api, "exportJson").mockResolvedValue(new Blob(["j"]));
    const pdf = vi.spyOn(apiModule.api, "exportInsuranceReport").mockResolvedValue(new Blob(["p"]));
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    mount();
    await screen.findByText("Item a");

    vi.useFakeTimers({ shouldAdvanceTime: true });
    fireEvent.click(screen.getByRole("button", { name: "Vault tools menu" }));
    fireEvent.click(screen.getByRole("menuitem", { name: /Export CSV/i }));
    await waitFor(() => expect(csv).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "Vault tools menu" }));
    fireEvent.click(screen.getByRole("menuitem", { name: /Export JSON/i }));
    await waitFor(() => expect(json).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "Vault tools menu" }));
    fireEvent.click(screen.getByRole("menuitem", { name: /Insurance Report/i }));
    await waitFor(() => expect(pdf).toHaveBeenCalled());
    await waitFor(() => expect(clickSpy).toHaveBeenCalledTimes(3));
    expect(await screen.findByText("Exported insurance report.")).toBeInTheDocument();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_500);
    });
    expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:export");
  });

  it("can cancel the bulk 'mark raw' confirmation", async () => {
    vi.spyOn(apiModule.api, "getItemsPage").mockResolvedValue(page([makeItem("a")]) as never);
    mount();
    fireEvent.click(await screen.findByRole("button", { name: "Select Item a" }));
    fireEvent.click(screen.getByRole("button", { name: /Mark Raw \(Remove Slab\)/ }));
    expect(await screen.findByText("Remove Slab & Mark Raw?")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByText("Remove Slab & Mark Raw?")).toBeNull());
  });
});
