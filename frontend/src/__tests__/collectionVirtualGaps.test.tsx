import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import { CollectionPage } from "../pages/CollectionPage";
import { makeItem } from "./collectionFixtures";

const measureElementMock = vi.fn();
const measureMock = vi.fn();

// jsdom has no layout, so expose every row to exercise the virtualised render paths.
vi.mock("@tanstack/react-virtual", () => ({
  useVirtualizer: ({
    count,
    getScrollElement,
    estimateSize,
  }: {
    count: number;
    getScrollElement: () => unknown;
    estimateSize: () => number;
  }) => {
    getScrollElement();
    const rowSize = estimateSize();
    return {
      getTotalSize: () => count * rowSize,
      measureElement: measureElementMock,
      measure: measureMock,
      getVirtualItems: () =>
        Array.from({ length: count }, (_, index) => ({ index, key: index, start: index * 100, size: 100 })),
    };
  },
}));

afterEach(() => vi.restoreAllMocks());

describe("CollectionPage virtualised views", () => {
  it("renders large grids and tables through the virtualiser, wiring URL refresh on image errors", async () => {
    const items = Array.from({ length: 45 }, (_, i) =>
      makeItem(`v${i}`, { title: `Vitem ${i}`, primary_photo_url: i === 0 ? "https://cdn.example/v0.jpg" : null }),
    );
    const pageSpy = vi.spyOn(apiModule.api, "getItemsPage").mockResolvedValue({
      items,
      total_count: 45,
      limit: 100,
      offset: 0,
      next_offset: null,
      has_more: false,
    });
    vi.spyOn(apiModule.api, "getContainers").mockResolvedValue([]);
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <ToastProvider>
          <MemoryRouter>
            <CollectionPage
              activeWorkspace={{ id: "ws", name: "W", slug: "w", default_currency: "USD", role: "OWNER" }}
            />
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>,
    );
    expect(await screen.findByText("Vitem 44")).toBeInTheDocument();
    const calls = pageSpy.mock.calls.length;
    fireEvent.error(screen.getByAltText("Vitem 0"));
    await vi.waitFor(() => expect(pageSpy.mock.calls.length).toBeGreaterThan(calls));

    fireEvent.click(screen.getByRole("button", { name: "Table view" }));
    expect(await screen.findByText("Vitem 44")).toBeInTheDocument();
    expect(screen.getAllByRole("row").length).toBeGreaterThan(40);
  });

  it("wires dynamic row measurement and responsive column counts on the virtualised grid", async () => {
    measureElementMock.mockClear();
    const originalWidth = window.innerWidth;
    Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 1280 });

    const items = Array.from({ length: 45 }, (_, i) =>
      makeItem(`r${i}`, { title: `Ritem ${i}`, primary_photo_url: null }),
    );
    vi.spyOn(apiModule.api, "getItemsPage").mockResolvedValue({
      items,
      total_count: 45,
      limit: 100,
      offset: 0,
      next_offset: null,
      has_more: false,
    });
    vi.spyOn(apiModule.api, "getContainers").mockResolvedValue([]);

    try {
      render(
        <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
          <ToastProvider>
            <MemoryRouter>
              <CollectionPage
                activeWorkspace={{ id: "ws", name: "W", slug: "w", default_currency: "USD", role: "OWNER" }}
              />
            </MemoryRouter>
          </ToastProvider>
        </QueryClientProvider>,
      );

      expect(await screen.findByText("Ritem 44")).toBeInTheDocument();
      // 45 items at 4 columns = 12 rows (indices 0..11)
      expect(document.querySelectorAll('[data-index]').length).toBe(12);
      expect(measureElementMock).toHaveBeenCalled();

      // Resize to mobile/tablet (2 columns -> 23 rows)
      Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: 768 });
      fireEvent(window, new Event("resize"));
      await vi.waitFor(() => {
        expect(document.querySelectorAll('[data-index]').length).toBe(23);
      });
    } finally {
      Object.defineProperty(window, "innerWidth", { writable: true, configurable: true, value: originalWidth });
    }
  });
});
