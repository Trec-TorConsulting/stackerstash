import { describe, expect, it } from "vitest";
import { canonicalizeClientCandidate } from "../lib/canonicalIdentity";

describe("canonicalizeClientCandidate (platform standard)", () => {
  it("re-routes 1999-S 25C Pennsylvania Silver Proof mislabeled as ASE", () => {
    const out = canonicalizeClientCandidate(
      {
        category: "COIN",
        title: "1999-S American Silver Eagle",
        series: "American Silver Eagle",
        year: "1999",
        mint_mark: "S",
        denomination: "$1",
        grading_service: "PCGS",
        cert_number: "913000.69/54158729",
        grade: "PR69 DCAM",
        metal_type: "SILVER",
        weight_value: 1,
        weight_unit: "OZ_T",
        purity: 0.999,
        notes: "1999-S, Silver, 25C, PCGS PR69DCAM",
      },
      "1999-S 25C PCGS PR69DCAM Pennsylvania Silver",
    );

    expect(out.category).toBe("SLAB");
    expect(out.cert_number).toBe("54158729");
    expect(out.title).toBe("1999-S Pennsylvania State Quarter");
    expect(out.series).toBe("50 State Quarters");
    expect(out.denomination).toBe("25 Cents");
    expect(out.metal_type).toBe("SILVER");
    expect(out.weight_value).toBe(6.25);
    expect(out.weight_unit).toBe("G");
    expect(out.purity).toBe(0.9);
  });

  it("normalizes corrupted 1 oz ASE weights (0.01 ozt, 1 oz AVDP)", () => {
    const out = canonicalizeClientCandidate({
      category: "SLAB",
      title: "2026 American Silver Eagle",
      series: "American Silver Eagle",
      year: "2026",
      weight_value: 1,
      weight_unit: "OZ_AVDP",
      purity: 0.999,
    });
    expect(out.weight_unit).toBe("OZ_T");
    expect(out.weight_value).toBe(1);
    expect(out.metal_type).toBe("SILVER");
  });

  it("normalizes US circulating unit errors and Eisenhower 0.999 over-purity", () => {
    const qtr = canonicalizeClientCandidate({
      title: "1983-S Washington Quarter",
      year: "1983",
      denomination: "25 Cents",
      weight_value: 2.5,
      weight_unit: "OZ_T",
    });
    expect(qtr.weight_value).toBe(5.67);
    expect(qtr.weight_unit).toBe("G");
    expect(qtr.metal_type).toBe("NONE");

    const ike = canonicalizeClientCandidate({
      title: "1976 Eisenhower Dollar",
      year: "1976",
      denomination: "$1",
      metal_type: "SILVER",
      weight_value: 22.68,
      weight_unit: "G",
      purity: 0.999,
    });
    expect(ike.metal_type).toBe("NONE");
    expect(ike.purity).toBe(0);
    expect(ike.weight_value).toBe(22.68);
  });
});
