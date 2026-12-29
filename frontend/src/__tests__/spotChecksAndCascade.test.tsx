import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ScanDetailsForm, type ScanItemFormState } from "../components/scan/ScanDetailsForm";
import { runLocalReferenceCascade, type OfflineCorpusBundle } from "../lib/offlineReferenceCascade";
import type { SpotCheckItem } from "../lib/api";

const SAMPLE_BUNDLE: OfflineCorpusBundle = {
  version: "test",
  chunks: {
    slab_and_barcode_rules: [
      {
        table_type: "slab_rule",
        series_or_issuer: "PCGS",
        attribution_code: "^[0-9]{7,8}$",
        diagnostic_prompt_or_rule: "7-8 digit PCGS cert number",
      },
    ],
    pmd_rules: [
      {
        table_type: "pmd_filter",
        variety_or_rule_title: "Machine Doubling",
        diagnostic_prompt_or_rule: "Flat shelf-like doubling is not a true doubled die.",
      },
    ],
    banknotes: [
      {
        note_or_series_type: "Federal Reserve Note (Small Size)",
        district_or_code_rules: "First letter A-L maps to FRB District 1-12.",
        fancy_serial_or_rarity_rules: "Check for Star suffix (*).",
        local_id_guardrails: "Verify serial letter matches District seal.",
      },
    ],
    fractional_cards: [
      {
        category: "Fractional_Grain_Cards",
        brand_or_issuer: "Benchmark_Strategic_Metals",
        metal: "Gold",
        labeled_weight: "1/8",
        unit_type: "grain",
        exact_troy_oz: "0.000260417",
        exact_grams: "0.00809986",
        ocr_keywords: "BENCHMARK;GRAIN;GOLD",
      },
    ],
    varieties_errors: [
      {
        Record_Type: "FS_VARIETY",
        Catalog_Code: "FS-901",
        Series_Name: "Wisconsin State Quarter",
        Year: "2004",
        Mint_Mark: "D",
        Variety_or_Error_Title: "Extra Leaf High",
        Diagnostic_Checkpoint: "Extra raised corn leaf curving upward on left husk.",
        Distinguishing_Markers: "Denver (D) mint only.",
        False_Alarm_PMD_Check: "Scratches are recessed, not raised.",
      },
    ],
    counterfeit_diagnostics: [],
    collector_sets: [
      {
        set_id: "SET-US-1C-LWC",
        set_name: "Lincoln Wheat Cent Album",
      },
    ],
  },
};

function makeForm(): ScanItemFormState {
  return {
    category: "COIN",
    title: "2004-D Wisconsin State Quarter",
    country: "United States",
    year: "2004",
    mint_or_refiner: "",
    denomination: "25 Cents",
    series: "50 State Quarters",
    quantity: 1,
    metal_type: "NONE",
    weight_value: "0",
    weight_unit: "OZ_T",
    purity: "0.999000",
    grading_service: "NONE",
    cert_number: "",
    grade: "",
    slab_designation: "",
    estimated_grade: "",
    ai_confidence: null,
    serial_number: "",
    container_id: "",
    purchase_price: "",
    purchase_date: "",
    vendor: "",
    market_value_unit: "0",
    valuation_source: "MANUAL",
    is_estimate: false,
    tagsText: "",
    notes: "",
    card_game: "",
    set_name: "",
    set_code: "",
    card_number: "",
    rarity: "",
    card_finish: "",
    card_edition: "",
    language: "",
    raw_condition: "",
    taxonomy_path: "",
    mint_mark: "D",
    mintage: null,
    is_key_date: false,
    composition: "",
    diameter_mm: null,
    thickness_mm: null,
    edge_type: "",
    designer: "",
    variety: "",
    variety_candidates: [],
    friedberg_number: "",
    pick_number: "",
    fancy_serial_tags: [],
    vam_number: "",
    fs_number: "",
    error_type: "",
    catalog_numbers: {},
  };
}

describe("offlineReferenceCascade", () => {
  it("matches fractional grain cards with grain-vs-gram guardrail", () => {
    const res = runLocalReferenceCascade("BENCHMARK 1/8 GRAIN GOLD ASSAY", SAMPLE_BUNDLE);
    expect(res.matched).toBe(true);
    expect(res.stage).toBe("FRACTIONAL_OR_BULLION");
    expect(res.spotChecks[0]?.title).toMatch(/Grain vs Gram/i);
    expect(res.fallbackToVisionAi).toBe(false);
  });

  it("matches 1944 Lincoln cent with magnet/steel check and collector set", () => {
    const res = runLocalReferenceCascade("1944 LINCOLN WHEAT CENT", SAMPLE_BUNDLE);
    expect(res.matched).toBe(true);
    expect(res.stage).toBe("US_COIN_SERIES");
    expect(res.spotChecks.some((c) => c.title.includes("1944"))).toBe(true);
    expect(res.setMatches.some((s) => s.set_id === "SET-US-1C-LWC")).toBe(true);
  });

  it("matches 2004-D Wisconsin quarter Extra Leaf High variety", () => {
    const res = runLocalReferenceCascade("2004-D WISCONSIN QUARTER", SAMPLE_BUNDLE);
    expect(res.matched).toBe(true);
    expect(res.spotChecks.some((c) => c.catalog_code === "FS-901")).toBe(true);
  });
});

describe("ScanDetailsForm Check your coin panel", () => {
  it("renders spot checks and calls onConfirmVariety without persisting spot_checks", () => {
    const checks: SpotCheckItem[] = [
      {
        kind: "VARIETY",
        title: "2004-D Wisconsin Extra Leaf High",
        how_to_check: ["Extra raised corn leaf curving upward on left husk."],
        pmd_check: "Scratches are recessed, not raised.",
        priority: 1,
        key_tier: "SEMI_KEY",
        error_type: "die_gouge",
        catalog_code: "FS-901",
      },
    ];
    const onConfirm = vi.fn();
    const onSubmit = vi.fn((e: React.FormEvent) => e.preventDefault());
    const form = makeForm();

    render(
      <ScanDetailsForm
        form={form}
        setForm={vi.fn()}
        flatContainers={[]}
        saving={false}
        onSubmit={onSubmit}
        spotChecks={checks}
        onConfirmVariety={onConfirm}
      />
    );

    expect(screen.getByRole("region", { name: "Check your coin" })).toBeInTheDocument();
    expect(screen.getByText("2004-D Wisconsin Extra Leaf High")).toBeInTheDocument();
    expect(screen.getByText(/Scratches are recessed/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Confirm variety" }));
    expect(onConfirm).toHaveBeenCalledWith(checks[0]);
    expect("spot_checks" in form).toBe(false);
  });
});
