import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CardSpecsCard } from "../components/valuation/CardSpecsCard";
import { getEligibleDesignations } from "../data/photogradePlates";
import type { CollectionItem } from "../lib/api";

describe("kb-fix-5 and kb-fix-6 web guardrails", () => {
  it("uses whole-word matching and exclude_series_patterns in getEligibleDesignations", () => {
    const baseMetal = getEligibleDesignations("Base metal coin", "Base metal coin");
    expect(baseMetal.strike.map((s) => s.code)).not.toContain("DMPL");
    expect(baseMetal.strike.map((s) => s.code)).not.toContain("DPL");

    const ase = getEligibleDesignations("ASE", "2024 ASE Silver Bullion");
    expect(ase.strike.map((s) => s.code)).toContain("DMPL");

    const flyingEagle = getEligibleDesignations("Flying Eagle Cent", "1857 Flying Eagle Cent");
    expect(flyingEagle.color.map((c) => c.code)).not.toContain("RD");
    expect(flyingEagle.color.map((c) => c.code)).not.toContain("RB");
    expect(flyingEagle.color.map((c) => c.code)).not.toContain("BN");
  });

  it("never renders a pokemontcg.io link for legacy ids and links tcgdex_id to tcgdex.net", () => {
    const item = {
      id: "card-1",
      title: "1999 Base Set Charizard",
      category: "CARD",
      catalog_numbers: {
        pokemon_tcg_id: "base1-4",
        tcgdex_id: "sv01-25",
      },
      attributes: {
        card_game: "Pokémon",
        set_name: "Base Set",
        card_number: "4/102",
      },
      specs_provenance: {
        set_name: "POKEMON_TCG",
        rarity: "TCGDEX",
      },
    } as unknown as CollectionItem;

    const { container } = render(<CardSpecsCard item={item} />);
    const links = Array.from(container.querySelectorAll("a")).map((a) => a.getAttribute("href") || "");
    expect(links.some((href) => href.includes("pokemontcg.io"))).toBe(false);
    expect(links.some((href) => href.includes("tcgdex.net/cards/sv01-25"))).toBe(true);
    expect(screen.getByText(/POKEMON_TCG_ID: base1-4/i)).toBeInTheDocument();
  });
});
