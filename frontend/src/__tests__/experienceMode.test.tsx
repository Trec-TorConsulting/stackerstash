import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { ExperienceModeSwitcher } from "../components/ExperienceModeSwitcher";
import { TOP_10_PMD_FALSE_ALARMS, formatBeginnerCallouts } from "../lib/experienceMode";

describe("Progressive Disclosure Collector Modes (Web)", () => {
  it("generates plain-English melt, key date, and 1982 transition scale callouts", () => {
    const cent = formatBeginnerCallouts({
      title: "1982 Lincoln Cent",
      series: "Lincoln Cent",
      year: "1982",
      denomination: "1 Cent",
      metal_type: "COPPER",
      mintage: 500000,
      is_key_date: true,
    });
    expect(cent.some((c) => c.title.includes("1982 Cent Scale Check"))).toBe(true);
    expect(cent.some((c) => c.body.includes("3.11 g"))).toBe(true);
    expect(cent.some((c) => c.title.includes("Low-mintage key date"))).toBe(true);

    const morgan = formatBeginnerCallouts({
      title: "1881-S Morgan Dollar",
      series: "Morgan Dollar",
      year: "1881",
      metal_type: "SILVER",
      purity: "0.900",
    });
    expect(morgan.some((c) => c.title.includes("90% Silver"))).toBe(true);
    expect(TOP_10_PMD_FALSE_ALARMS).toHaveLength(10);
  });

  it("renders ExperienceModeSwitcher and invokes onChange without losing labels", () => {
    const onChange = vi.fn();
    render(<ExperienceModeSwitcher value="BEGINNER" onChange={onChange} />);

    fireEvent.click(screen.getByRole("button", { name: /Dealer View/i }));
    expect(onChange).toHaveBeenCalledWith("DEALER");

    fireEvent.click(screen.getByRole("button", { name: /Advanced/i }));
    expect(onChange).toHaveBeenCalledWith("ADVANCED");
  });
});
