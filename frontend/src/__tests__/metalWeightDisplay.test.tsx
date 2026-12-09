import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { CollectionItemCard } from "../components/collection/CollectionItemCard";
import * as apiModule from "../lib/api";
import { ItemDetailPage } from "../pages/ItemDetailPage";
import { makeItem } from "./collectionFixtures";

const silver = makeItem("ag", {
  title: "Silver Round",
  weight_value: "1",
  weight_unit: "OZ_T",
  fine_troy_oz: "0.999",
  metal_type: "SILVER",
});
const note = makeItem("note", {
  title: "One Dollar Note",
  category: "PAPER",
  metal_type: "NONE",
  weight_value: "0",
  fine_troy_oz: "0",
  purity: "0",
});

describe("vault weight display", () => {
  it("shows entered weight and fine ounces on a silver item and not on a fiat note", () => {
    render(
      <MemoryRouter>
        <CollectionItemCard item={silver} isSelected={false} canEdit={false} onToggleSelect={vi.fn()} />
        <CollectionItemCard item={note} isSelected={false} canEdit={false} onToggleSelect={vi.fn()} />
      </MemoryRouter>,
    );
    expect(screen.getByText("Silver Round").closest("article")).toHaveTextContent("1 ozt");
    expect(screen.getByText("Silver Round").closest("article")).toHaveTextContent("0.999 ozt fine");
    expect(screen.getByText("One Dollar Note").closest("article")).not.toHaveTextContent("ozt");
  });

  it("shows the weight on the item page", async () => {
    vi.spyOn(apiModule.api, "getItem").mockResolvedValue(silver);
    vi.spyOn(apiModule.api, "getContainers").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "getItemValuations").mockResolvedValue([]);
    vi.spyOn(apiModule.api, "getCertUrl").mockResolvedValue({
      url: null,
      grading_service: "NONE",
      cert_number: "",
    });
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <MemoryRouter initialEntries={["/items/ag"]}>
          <Routes>
            <Route path="/items/:id" element={<ItemDetailPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByTestId("item-weight")).toHaveTextContent("1 ozt");
  });
});
