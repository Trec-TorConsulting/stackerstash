import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../components/ToastProvider";
import * as apiModule from "../lib/api";
import { WorkspaceProvider } from "../lib/workspaceContext";
import { ReleasesPage } from "../pages/ReleasesPage";

const mockReleases = [
  {
    id: "rel-1",
    source_slug: "us-mint-schedule",
    source_name: "U.S. Mint Product Schedule",
    producer_slug: "us-mint",
    producer_name: "U.S. Mint",
    title: "2027 American Gold Eagle Proof",
    summary: "1 oz gold proof coin",
    category: "gold",
    metal: "gold",
    tags: ["proof"],
    release_date: "2027-06-01",
    release_date_label: "2027-06-01",
    status: "upcoming",
    mintage_limit: "10,000",
    issue_price: "$3,100.00",
    source_url: "https://www.usmint.gov/eagle-2027",
    image_url: "",
    published_at: null,
    discovered_at: "2027-01-01T05:00:00Z",
  },
  {
    id: "rel-2",
    source_slug: "goldbacks-official",
    source_name: "Goldbacks",
    producer_slug: "goldback",
    producer_name: "Goldback",
    title: "Arizona Goldback Series",
    summary: "New state currency series",
    category: "currency",
    metal: "gold",
    tags: ["goldback"],
    release_date: null,
    release_date_label: "Q2 2027",
    status: "announced",
    mintage_limit: "",
    issue_price: "",
    source_url: "https://www.goldback.com/arizona",
    image_url: "",
    published_at: null,
    discovered_at: "2027-01-01T05:00:00Z",
  },
];

function renderReleasesPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <WorkspaceProvider
          value={{
            id: "ws-1",
            name: "Main Vault",
            slug: "main-vault",
            role: "OWNER",
          }}
        >
          <ToastProvider>
            <ReleasesPage />
          </ToastProvider>
        </WorkspaceProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("ReleasesPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(apiModule, "fetchReleases").mockResolvedValue({
      items: mockReleases,
      total: 2,
      page: 1,
      page_size: 24,
      total_pages: 1,
    });
    vi.spyOn(apiModule, "fetchReleaseProducers").mockResolvedValue([
      {
        producer_slug: "us-mint",
        producer_name: "U.S. Mint",
        total_count: 1,
        upcoming_count: 1,
        released_count: 0,
        announced_count: 0,
      },
    ]);
    vi.spyOn(apiModule, "fetchReleaseHighlights").mockResolvedValue({
      upcoming: [mockReleases[0]],
      announced: [mockReleases[1]],
      last_synced_at: "2027-01-01T05:00:00Z",
    });
  });

  it("renders releases, filters by producer chip, and adds to Want-List", async () => {
    const createWantSpy = vi
      .spyOn(apiModule.api, "createWantItem")
      .mockResolvedValue({} as apiModule.WantListItem);

    renderReleasesPage();

    expect(await screen.findByText("Arizona Goldback Series")).toBeInTheDocument();
    expect(screen.getAllByText("2027 American Gold Eagle Proof").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole("button", { name: "Goldbacks" }));
    await waitFor(() => {
      expect(apiModule.fetchReleases).toHaveBeenCalledWith(
        expect.objectContaining({ producer: "goldback" })
      );
    });

    const addButtons = await screen.findAllByRole("button", { name: /Add to Want-List/i });
    fireEvent.click(addButtons[0]);

    await waitFor(() => {
      expect(createWantSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          title_query: "2027 American Gold Eagle Proof",
        })
      );
    });
    expect(await screen.findByText("Added to Want-List")).toBeInTheDocument();
  });
});
