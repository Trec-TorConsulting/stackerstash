import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { NumismaticSpecsCard } from "../components/valuation/NumismaticSpecsCard";
import type { CollectionItem } from "../lib/api";

describe("Mintage, Survival & Transition Variants (Web)", () => {
  it("displays survival estimates, conditional rarity ratio, cert pop, and transition variant", () => {
    const item = {
      id: "item-1",
      title: "1982 Lincoln Cent",
      category: "COIN",
      series: "Lincoln Cent",
      year: "1982",
      mintage: 10000000,
      is_key_date: true,
      key_date_tier: "CONDITIONAL_RARITY",
      survival_estimate_total: 25000,
      survival_estimate_ms65: 250,
      cert_population: 120,
      cert_population_higher: 14,
      transition_variant: "COPPER_SMALL_DATE",
      specs_provenance: {},
      attributes: {},
      catalog_numbers: {},
      photos: [],
      tags: [],
    } as unknown as CollectionItem;

    render(<NumismaticSpecsCard item={item} isSaving={false} />);

    expect(screen.getByText(/CONDITIONAL RARITY/i)).toBeInTheDocument();
    expect(screen.getByText("25,000")).toBeInTheDocument();
    expect(screen.getByText("250")).toBeInTheDocument();
    expect(screen.getByText("0.0025%")).toBeInTheDocument();
    expect(screen.getByText(/120 \(14 higher\)/i)).toBeInTheDocument();
    expect(screen.getByText(/COPPER SMALL DATE/i)).toBeInTheDocument();
  });
});
