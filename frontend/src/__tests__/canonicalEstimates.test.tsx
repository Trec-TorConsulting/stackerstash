import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { NumismaticSpecsCard } from "../components/valuation/NumismaticSpecsCard";
import type { CollectionItem } from "../lib/api";

describe("kb-foundation-1 estimate labeling (web)", () => {
  it("labels survival values as estimates with optional source attribution", () => {
    const item = {
      id: "item-1",
      title: "1893-S Morgan Dollar",
      category: "COIN",
      mintage: 100000,
      survival_estimate_total: 10000,
      survival_estimate_ms65: 25,
      estimate_source: "PCGS CoinFacts",
    } as unknown as CollectionItem;

    render(<NumismaticSpecsCard item={item} />);
    expect(screen.getByText("Survival (Estimate — Total)")).toBeInTheDocument();
    expect(screen.getByText("Survival (Estimate — MS-65)")).toBeInTheDocument();
    expect(screen.getByText(/10,000 \(Estimate · PCGS CoinFacts\)/i)).toBeInTheDocument();
    expect(screen.getByText(/25 \(Estimate · PCGS CoinFacts\)/i)).toBeInTheDocument();
  });
});
