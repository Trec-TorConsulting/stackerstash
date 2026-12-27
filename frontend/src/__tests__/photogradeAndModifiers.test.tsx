import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { GradingModifiersPanel } from "../components/valuation/GradingModifiersPanel";
import { PhotogradeComparisonModal } from "../components/valuation/PhotogradeComparisonModal";
import { getEligibleDesignations } from "../data/photogradePlates";

describe("Photograde & Strike/Surface Modifiers (Web)", () => {
  it("filters strike and color designations deterministically by series", () => {
    const cent = getEligibleDesignations("Lincoln Wheat Cent", "1955 Lincoln Cent");
    expect(cent.strike.map((o) => o.code)).not.toContain("FB");
    expect(cent.strike.map((o) => o.code)).not.toContain("FBL");
    expect(cent.color.map((o) => o.code)).toContain("RD");

    const merc = getEligibleDesignations("Mercury Dime", "1916-D Mercury Dime");
    expect(merc.strike.map((o) => o.code)).toContain("FB");
    expect(merc.strike.map((o) => o.code)).toContain("FSB");
    expect(merc.color.map((o) => o.code)).not.toContain("RD");
  });

  it("renders PhotogradeComparisonModal and saves selected milestone", async () => {
    const onSave = vi.fn().mockResolvedValue(undefined);
    const onClose = vi.fn();

    render(
      <PhotogradeComparisonModal
        open
        onClose={onClose}
        title="1881-S Morgan Dollar"
        series="Morgan Dollar"
        initialGrade="VF-20"
        onSavePhotograde={onSave}
      />,
    );

    expect(screen.getByText(/Photograde Comparison — Morgan Dollar/i)).toBeInTheDocument();
    expect(screen.getByText(/Hair Over Ear/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "AU-50" }));
    fireEvent.click(screen.getByRole("button", { name: /Save AU-50 Estimate/i }));

    expect(onSave).toHaveBeenCalledWith("AU-50");
  });

  it("hides invalid chips and toggles simultaneous Details surface problems", () => {
    const onChange = vi.fn();
    render(
      <GradingModifiersPanel
        series="Lincoln Wheat Cent"
        title="1955 Lincoln Cent"
        value={{ strike_designation: "NONE", surface_problems: ["CLEANED"] }}
        onChange={onChange}
      />,
    );

    expect(screen.queryByRole("button", { name: "FB" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "RD" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Scratched" }));
    expect(onChange).toHaveBeenCalledWith({
      surface_problems: ["CLEANED", "SCRATCHED"],
      is_details_grade: true,
      details_reason: "CLEANED",
    });
  });
});
