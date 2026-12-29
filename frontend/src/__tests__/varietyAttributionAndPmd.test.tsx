import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CollectionFilterModal } from "../components/collection/CollectionFilterModal";
import { DieMarkerOverlay } from "../components/numismatics/DieMarkerOverlay";
import { PmdTriageWizard } from "../components/numismatics/PmdTriageWizard";
import { ScanDetailsForm, type ScanItemFormState } from "../components/scan/ScanDetailsForm";
import { NumismaticSpecsCard } from "../components/valuation/NumismaticSpecsCard";
import type { CollectionItem } from "../lib/api";
import {
  findDieMarkerOverlay,
  findSpecificDieMarkerOverlay,
  isEligibleForCoinTriage,
  normalizeAttributionCode,
  routeCatalogCodeToField,
} from "../lib/attribution";

describe("attribution utilities", () => {
  it("normalizes codes across all catalogs", () => {
    expect(normalizeAttributionCode("fs", "")).toBe("");
    expect(normalizeAttributionCode("fs", "   #   ")).toBe("");
    expect(normalizeAttributionCode("fs", "fs 101")).toBe("FS-101");
    expect(normalizeAttributionCode("fs", "101")).toBe("FS-101");
    expect(normalizeAttributionCode("vam", "vam 14a")).toBe("VAM-14A");
    expect(normalizeAttributionCode("vam", "14.1")).toBe("VAM-14.1");
    expect(normalizeAttributionCode("overton", "overton 101")).toBe("O-101");
    expect(normalizeAttributionCode("overton", "o 102a")).toBe("O-102A");
    expect(normalizeAttributionCode("overton", "o116")).toBe("O-116");
    expect(normalizeAttributionCode("overton", "101")).toBe("O-101");
    expect(normalizeAttributionCode("sheldon", "sheldon 262")).toBe("S-262");
    expect(normalizeAttributionCode("sheldon", "nc 1")).toBe("NC-1");
    expect(normalizeAttributionCode("sheldon", "s 1")).toBe("S-1");
    expect(normalizeAttributionCode("sheldon", "s48")).toBe("S-48");
    expect(normalizeAttributionCode("sheldon", "295")).toBe("S-295");
    expect(normalizeAttributionCode("coneca", "ddo 1")).toBe("DDO-001");
    expect(normalizeAttributionCode("coneca", "custom var")).toBe("CUSTOM-VAR");
    expect(normalizeAttributionCode("breen", "breen 1234")).toBe("B-1234");
    expect(normalizeAttributionCode("breen", "b 1234")).toBe("B-1234");
    expect(normalizeAttributionCode("breen", "b1234")).toBe("B-1234");
    expect(normalizeAttributionCode("breen", "1234")).toBe("B-1234");
    expect(normalizeAttributionCode("snow", "snow s1 1")).toBe("S1-1");
    expect(normalizeAttributionCode("snow", "s 2")).toBe("S-2");
    expect(normalizeAttributionCode("snow", "3")).toBe("S-3");
    expect(normalizeAttributionCode("snow", "other")).toBe("OTHER");
    expect(normalizeAttributionCode("unknown", "ab cd")).toBe("AB-CD");
  });

  it("routes catalog codes to the matching column", () => {
    expect(routeCatalogCodeToField("")).toEqual({});
    expect(routeCatalogCodeToField("fs 101")).toEqual({ fs_number: "FS-101" });
    expect(routeCatalogCodeToField("vam 14")).toEqual({ vam_number: "VAM-14" });
    expect(routeCatalogCodeToField("o-101")).toEqual({ overton_number: "O-101" });
    expect(routeCatalogCodeToField("nc-1")).toEqual({ sheldon_number: "NC-1" });
    expect(routeCatalogCodeToField("s-1", "Early Large Cent")).toEqual({ sheldon_number: "S-1" });
    expect(routeCatalogCodeToField("ddo 1")).toEqual({ coneca_number: "DDO-001" });
    expect(routeCatalogCodeToField("XYZ")).toEqual({});
  });

  it("finds specific overlays and returns none when nothing matches", () => {
    expect(
      findDieMarkerOverlay({ series: "Lincoln Cent", year: 1955, mintMark: "P", catalogCode: "FS-101" })?.id
    ).toBe("lincoln_1955_ddo");
    expect(
      findDieMarkerOverlay({ series: "Capped Bust Half Dollar", catalogCode: "O-101" })?.id
    ).toBe("capped_bust_half_overton");
    expect(findDieMarkerOverlay({ series: "Lincoln Cent", year: 1955, mintMark: "P" })).toBeNull();
    expect(findDieMarkerOverlay({ series: "Unknown Series", year: 2020 })).toBeNull();
  });
});

describe("DieMarkerOverlay", () => {
  it("renders schematic shapes, toggles obverse/reverse, and zooms user photo", () => {
    render(
      <DieMarkerOverlay
        obverseImageUrl="https://example.com/obv.jpg"
        reverseImageUrl="https://example.com/rev.jpg"
        overlay={{
          id: "test",
          series: "Test",
          catalog_code: "FS-101",
          title: "Test Overlay",
          zones: [
            { side: "OBVERSE", shape: "circle", clock_face: "12", label: "C", cue: "Circle cue" },
            { side: "OBVERSE", shape: "arc", clock_face: "1-2", label: "A", cue: "Arc cue" },
            { side: "OBVERSE", shape: "rect", clock_face: "4", label: "R", cue: "Rect cue" },
            { side: "REVERSE", shape: "polygon", clock_face: "6", label: "P", cue: "Poly cue" },
          ],
        }}
      />
    );
    expect(screen.getByText("Circle cue")).toBeInTheDocument();
    const slider = screen.getByLabelText("Loupe zoom level");
    fireEvent.change(slider, { target: { value: "3" } });
    expect(screen.getByText("Loupe (3.0x)")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Reverse" }));
    expect(screen.getByText("Poly cue")).toBeInTheDocument();
  });

  it("renders reverse-only overlay without photos", () => {
    render(<DieMarkerOverlay series="Buffalo Nickel" year={1937} mintMark="D" catalogCode="FS-901" />);
    expect(screen.getByText("Front Right Leg")).toBeInTheDocument();
  });

  it("hides the overlay when no marker matches", () => {
    const { container } = render(<DieMarkerOverlay series="Morgan Dollar" year={1901} mintMark="P" />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("PmdTriageWizard", () => {
  it("triages machine doubling as PMD_RULED_OUT and supports back/reset/close", () => {
    const onApply = vi.fn();
    const onClose = vi.fn();
    render(<PmdTriageWizard onApplyOutcome={onApply} onClose={onClose} />);

    fireEvent.click(screen.getByText("Doubled letters, date, or mintmark"));
    fireEvent.click(screen.getByText("Back"));
    fireEvent.click(screen.getByText("Doubled letters, date, or mintmark"));
    fireEvent.click(screen.getByText("Flat, shelf-like doubling affecting the mint mark"));
    expect(screen.getByText(/Machine \/ Strike Doubling/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Apply Triage Result" }));
    expect(onApply).toHaveBeenCalledWith({
      attribution_status: "PMD_RULED_OUT",
      error_classification: "PMD",
      pmd_type: "MACHINE_DOUBLING",
    });

    fireEvent.click(screen.getByText("Back"));
    fireEvent.click(screen.getByText("Reset"));
    fireEvent.click(screen.getByText("Close"));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("confirms true die variety with optional FS catalog code", () => {
    const onApply = vi.fn();
    render(<PmdTriageWizard seriesHint="Lincoln Cent" onApplyOutcome={onApply} />);

    fireEvent.click(screen.getByText("Doubled letters, date, or mintmark"));
    fireEvent.click(screen.getByText(/Rounded, raised doubling on primary design devices/i));
    fireEvent.change(screen.getByPlaceholderText("FS-101"), { target: { value: "fs 101" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply Triage Result" }));

    expect(onApply).toHaveBeenCalledWith({
      attribution_status: "CONFIRMED",
      error_classification: "DIE_VARIETY",
      pmd_type: "NONE",
      fs_number: "FS-101",
    });
  });
});

describe("NumismaticSpecsCard & ScanDetailsForm & CollectionFilterModal attribution integration", () => {
  const BASE_ITEM = {
    id: "item-1",
    title: "1955 Lincoln Cent",
    category: "COIN",
    series: "Lincoln Cent",
    year: "1955",
    mint_mark: "P",
    fs_number: "FS-101",
    vam_number: "",
    overton_number: "O-101",
    sheldon_number: "S-1",
    coneca_number: "DDO-001",
    breen_number: "B-2219",
    snow_number: "S1-1",
    attribution_status: "CONFIRMED",
    error_classification: "DIE_VARIETY",
    pmd_type: "NONE",
    specs_provenance: { fs_number: "USER" },
  } as unknown as CollectionItem;

  it("toggles die markers and PMD triage and saves attribution fields in NumismaticSpecsCard", async () => {
    const onSaveSpecs = vi.fn().mockResolvedValue(undefined);
    render(<NumismaticSpecsCard item={BASE_ITEM} onSaveSpecs={onSaveSpecs} />);

    expect(screen.getByText("FS-101")).toBeInTheDocument();
    expect(screen.getByText("O-101")).toBeInTheDocument();
    expect(screen.getByText("S-1")).toBeInTheDocument();
    expect(screen.getByText("DDO-001")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Die Markers/i }));
    expect(screen.getByTestId("die-marker-overlay")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /PMD Triage/i }));
    fireEvent.click(screen.getByText("Unusual rim, edge, collar, or stretched shape"));
    fireEvent.click(screen.getByText("Smaller diameter with thick, rolled, smooth rim"));
    fireEvent.click(screen.getByRole("button", { name: "Apply Triage Result" }));
    await waitFor(() =>
      expect(onSaveSpecs).toHaveBeenCalledWith({
        attribution_status: "PMD_RULED_OUT",
        error_classification: "PMD",
        pmd_type: "DRYER_COIN",
      })
    );
  });

  it("renders attribution inputs, overlay, and triage in ScanDetailsForm", () => {
    const baseForm: ScanItemFormState = {
      category: "COIN",
      title: "1955 Lincoln Cent",
      country: "United States",
      year: "1955",
      mint_or_refiner: "",
      denomination: "1 Cent",
      series: "Lincoln Cent",
      quantity: 1,
      metal_type: "COPPER",
      weight_value: "3.11",
      weight_unit: "G",
      purity: "0.95",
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
      market_value_unit: "",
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
      mint_mark: "P",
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
      fs_number: "FS-101",
      error_type: "",
      catalog_numbers: {},
    };
    const setForm = vi.fn();
    render(
      <ScanDetailsForm
        form={baseForm}
        setForm={setForm}
        flatContainers={[]}
        saving={false}
        onSubmit={vi.fn()}
        spotChecks={[
          {
            kind: "VARIETY",
            title: "1955 DDO",
            how_to_check: ["Check LIBERTY"],
            priority: 1,
            catalog_code: "FS-101",
          },
        ]}
      />
    );
    expect(screen.getByTestId("die-marker-overlay")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /PMD vs Error Triage/i }));
    fireEvent.click(screen.getByText("Doubled letters, date, or mintmark"));
    fireEvent.click(screen.getByText("Flat, shelf-like doubling affecting the mint mark"));
    fireEvent.click(screen.getByRole("button", { name: "Apply Triage Result" }));
    expect(setForm).toHaveBeenCalled();
  });

  it("renders attribution filters and sort options in CollectionFilterModal", () => {
    const onFsChange = vi.fn();
    const onSortChange = vi.fn();
    render(
      <CollectionFilterModal
        open
        onClose={vi.fn()}
        sort="-created_at"
        onSortChange={onSortChange}
        sortCategory=""
        onSortCategoryChange={vi.fn()}
        sortSubcategory=""
        onSortSubcategoryChange={vi.fn()}
        subcategoryOptions={[]}
        gradedFilter=""
        onGradedFilterChange={vi.fn()}
        category=""
        onCategoryChange={vi.fn()}
        containerId=""
        onContainerIdChange={vi.fn()}
        flatContainers={[]}
        metalType=""
        onMetalTypeChange={vi.fn()}
        status=""
        onStatusChange={vi.fn()}
        taxonomyPath=""
        onTaxonomyPathChange={vi.fn()}
        fsNumber=""
        onFsNumberChange={onFsChange}
        vamNumber=""
        onVamNumberChange={vi.fn()}
        overtonNumber=""
        onOvertonNumberChange={vi.fn()}
        sheldonNumber=""
        onSheldonNumberChange={vi.fn()}
        conecaNumber=""
        onConecaNumberChange={vi.fn()}
        errorClassification=""
        onErrorClassificationChange={vi.fn()}
        attributionStatus=""
        onAttributionStatusChange={vi.fn()}
        hasAttribution=""
        onHasAttributionChange={vi.fn()}
        activeFilterCount={0}
        onClearAll={vi.fn()}
      />
    );
    fireEvent.change(screen.getByLabelText("Filter by FS number"), { target: { value: "FS-101" } });
    expect(onFsChange).toHaveBeenCalledWith("FS-101");
    fireEvent.change(screen.getByLabelText("Sort items"), { target: { value: "fs_number" } });
    expect(onSortChange).toHaveBeenCalledWith("fs_number");
  });

  it("gates Die Markers and PMD Triage to relevant coin items and renders triage context", () => {
    expect(
      findSpecificDieMarkerOverlay({
        title: "2024 US Mint 50c Clad Proof Set",
        series: "Kennedy Half Dollar",
        year: "2024",
      })
    ).toBeNull();
    expect(
      findSpecificDieMarkerOverlay({
        title: "2024 Lincoln Shield Cent",
        series: "Lincoln Cent",
        year: "2024",
      })
    ).toBeNull();
    expect(
      findSpecificDieMarkerOverlay({
        title: "1955 Lincoln Cent",
        series: "Lincoln Cent",
        year: "1955",
        mintMark: "P",
        catalogCode: "FS-101",
      })?.id
    ).toBe("lincoln_1955_ddo");

    expect(
      isEligibleForCoinTriage({
        category: "COIN",
        title: "2024 US Mint 50c Clad Proof Set",
        series: "Kennedy Half Dollar",
      })
    ).toBe(false);
    expect(
      isEligibleForCoinTriage({
        category: "COIN",
        title: "2024 US Mint 50c Clad Proof Set",
        series: "Kennedy Half Dollar",
        error_type: "Broadstrike",
      })
    ).toBe(true);
    expect(isEligibleForCoinTriage({ category: "PAPER", title: "$1 Note" })).toBe(false);
    expect(isEligibleForCoinTriage({ category: "BAR", title: "1 oz Gold Bar" })).toBe(false);
    expect(isEligibleForCoinTriage({ category: "CARD", title: "Pikachu" })).toBe(false);
    expect(isEligibleForCoinTriage({ category: "COIN", title: "2024 Kennedy Half Dollar" })).toBe(true);

    const proofSetItem = {
      id: "proof-set-2024",
      title: "2024 US Mint 50c Clad Proof Set",
      category: "COIN",
      series: "Kennedy Half Dollar",
      year: "2024",
      mint_mark: "S",
      error_classification: "NONE",
      pmd_type: "NONE",
      attribution_status: "UNATTRIBUTED",
      specs_provenance: {},
    } as unknown as CollectionItem;

    render(<NumismaticSpecsCard item={proofSetItem} onSaveSpecs={vi.fn()} />);
    expect(screen.queryByRole("button", { name: /Die Markers/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /PMD Triage/i })).not.toBeInTheDocument();

    render(
      <PmdTriageWizard
        itemTitle="2024 Kennedy Half Dollar"
        knownVarietyTitle={null}
        onApplyOutcome={vi.fn()}
      />
    );
    expect(screen.getByText("Triaging: 2024 Kennedy Half Dollar")).toBeInTheDocument();
    expect(screen.getByText(/No cataloged die varieties for this date/)).toBeInTheDocument();
  });
});
