import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { GradingModifiersPanel } from "../components/valuation/GradingModifiersPanel";

describe("GradingModifiersPanel slab stickers", () => {
  it("renders detected secondary slab sticker badges with market impact", () => {
    render(
      <GradingModifiersPanel
        series="Indian Head Cent"
        title="1877 Indian Head Cent"
        grade="MS64RB"
        isSlabbed
        value={{
          cac_sticker: "GREEN",
          slab_stickers: [
            {
              service: "CAC",
              tier: "GREEN",
              comp_qualifier: "CAC",
              market_impact: "HIGH",
              name: "Certified Acceptance Corporation (CAC)",
            },
            {
              service: "EAGLE_EYE",
              tier: "STANDARD",
              comp_qualifier: "Eagle Eye",
              market_impact: "HIGH",
              name: "Eagle Eye Photo Seal (EEPS)",
            },
          ],
        }}
        onChange={vi.fn()}
      />,
    );

    expect(screen.getByText(/CAC · HIGH/i)).toBeInTheDocument();
    expect(screen.getByText(/Eagle Eye · HIGH/i)).toBeInTheDocument();
  });
});
