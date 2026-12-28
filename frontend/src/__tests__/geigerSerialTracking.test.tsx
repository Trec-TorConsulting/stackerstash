import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { isGeigerSilverBar, normalizeSerialForCompare } from "../lib/geigerSerial";
import { ScanDetailsForm, type ScanItemFormState } from "../components/scan/ScanDetailsForm";

const baseForm: ScanItemFormState = {
  title: "Geiger Edelmetalle 1 oz Silver Square",
  category: "BAR",
  country: "Germany",
  year: "",
  mint_or_refiner: "Geiger Edelmetalle",
  denomination: "",
  series: "Geiger Original",
  metal_type: "SILVER",
  weight_value: "1",
  weight_unit: "OZ_T",
  purity: "0.999",
  quantity: 1,
  container_id: "",
  grading_service: "NONE",
  cert_number: "",
  grade: "",
  slab_designation: "",
  estimated_grade: "",
  serial_number: "",
  purchase_price: "",
  purchase_date: "",
  vendor: "",
  market_value_unit: "40",
  notes: "",
  tagsText: "",
  card_game: "",
  set_name: "",
  set_code: "",
  card_number: "",
  rarity: "",
  card_finish: "",
  card_edition: "",
  language: "",
  raw_condition: "",
  mintage: null,
  is_key_date: false,
  variety: "",
  variety_candidates: [],
  mint_mark: "",
  composition: "",
  diameter_mm: null,
  thickness_mm: null,
  edge_type: "",
  designer: "",
  friedberg_number: "",
  pick_number: "",
  fs_number: "",
  vam_number: "",
  breen_number: "",
  overton_number: "",
  sheldon_number: "",
  coneca_number: "",
  snow_number: "",
  error_type: "",
  ai_confidence: null,
  valuation_source: "MANUAL",
  is_estimate: false,
  taxonomy_path: "",
  fancy_serial_tags: [],
  catalog_numbers: {},
};

describe("Geiger Silver Bar serial tracking (web PWA)", () => {
  it("normalizes serial numbers and detects Geiger Silver Bars", () => {
    expect(normalizeSerialForCompare("A 1234567")).toBe("A1234567");
    expect(normalizeSerialForCompare("a-123-4567")).toBe("A1234567");
    expect(normalizeSerialForCompare(null)).toBe("");

    expect(
      isGeigerSilverBar({
        title: "Geiger Edelmetalle 100g Silver Bar",
        metal_type: "SILVER",
        category: "BAR",
      }),
    ).toBe(true);
    expect(
      isGeigerSilverBar({
        title: "Geiger 1 oz Feinsilber",
        metal_type: "NONE",
        category: "BAR",
      }),
    ).toBe(true);
    expect(
      isGeigerSilverBar({
        title: "Geiger 1 oz Gold Bar",
        metal_type: "GOLD",
        category: "BAR",
      }),
    ).toBe(false);
    expect(
      isGeigerSilverBar({
        title: "Geiger Silver Note",
        metal_type: "SILVER",
        category: "PAPER",
      }),
    ).toBe(false);
  });

  it("shows required back-serial banner and highlights input when geigerSerialRequired is true", () => {
    render(
      <ScanDetailsForm
        form={baseForm}
        setForm={vi.fn()}
        flatContainers={[]}
        saving={false}
        onSubmit={vi.fn()}
        geigerSerialRequired
        hasReversePhoto={false}
      />,
    );

    const banner = screen.getByTestId("geiger-serial-required-banner");
    expect(banner.textContent).toMatch(/Geiger Silver Bars have a serial number stamped on the back/i);
    expect(banner.textContent).toMatch(/Attach a back \(reverse\) photo/i);
    expect(screen.getByLabelText(/Required — stamped on back/i)).toBeTruthy();
  });
});
