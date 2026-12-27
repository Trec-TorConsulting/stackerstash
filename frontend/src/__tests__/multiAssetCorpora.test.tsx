import { beforeEach, describe, expect, it } from "vitest";
import { GOLDBACK_STATES, decodeFrbDistrict, getGoldbackWeightOzt } from "../lib/banknoteUtils";
import {
  listInstalledTcgPacks,
  lookupCardInInstalledPacks,
  removeInstalledTcgPack,
  saveInstalledTcgPack,
} from "../lib/tcgPacks";

describe("Multi-Asset Static Corpora (Web)", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("decodes FRB A1-L12 districts and enforces exact 12-state Goldback weights", () => {
    expect(decodeFrbDistrict("PB00050123*")).toEqual({ code: "B2", bank: "New York" });
    expect(decodeFrbDistrict("L12")).toEqual({ code: "L12", bank: "San Francisco" });
    expect(GOLDBACK_STATES).toHaveLength(12);
    expect(getGoldbackWeightOzt("1/4")).toBe(0.00025);
    expect(getGoldbackWeightOzt("1/2")).toBe(0.0005);
    expect(getGoldbackWeightOzt("1")).toBe(0.001);
  });

  it("installs, searches, and removes opt-in TCG franchise packs", () => {
    saveInstalledTcgPack({
      meta: {
        id: "pokemon",
        name: "Pokémon TCG Index",
        file: "pokemon.json",
        sha256: "abc",
        size_bytes: 540,
        card_count: 1,
        source: "PokemonTCG/pokemon-tcg-data",
        license: "CC0",
      },
      tuples: [["base1", "4/102", "Charizard", "Rare Holo"]],
      installedAt: "2026-12-27T00:00:00Z",
    });

    expect(listInstalledTcgPacks()).toEqual(["pokemon"]);
    expect(lookupCardInInstalledPacks("base1", "4/102")?.card_name).toBe("Charizard");

    removeInstalledTcgPack("pokemon");
    expect(listInstalledTcgPacks()).toEqual([]);
    expect(lookupCardInInstalledPacks("base1", "4/102")).toBeNull();
  });
});
