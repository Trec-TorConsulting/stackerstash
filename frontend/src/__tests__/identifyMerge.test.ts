import { describe, expect, it } from "vitest";
import { mergeIdentifyFaces } from "../lib/identifyMerge";

describe("mergeIdentifyFaces", () => {
  it("takes cert from label face and title from design face", () => {
    const result = mergeIdentifyFaces(
      {
        title: "Slab",
        cert_number: "999",
        grading_service: "NGC",
        ai_confidence: 0.7,
        field_confidences: { cert_number: 0.95, title: 0.4 },
      },
      {
        title: "Silver Eagle",
        year: "2020",
        ai_confidence: 0.8,
        field_confidences: { title: 0.85, year: 0.8 },
      },
    );
    expect(result.merged.cert_number).toBe("999");
    expect(result.merged.title).toBe("Silver Eagle");
  });

  it("records year conflict on near-tie and resolves non-ties and single-face cases", () => {
    expect(mergeIdentifyFaces(null, null)).toEqual({
      merged: {},
      conflicts: [],
      field_confidences: {},
    });
    expect(mergeIdentifyFaces({ title: "FrontOnly" }, null).merged.title).toBe("FrontOnly");
    expect(mergeIdentifyFaces(null, { title: "BackOnly" }).merged.title).toBe("BackOnly");

    const nearTieBackWins = mergeIdentifyFaces(
      { year: "1921", ai_confidence: 0.69, field_confidences: { year: 0.69 } },
      { year: "1922", ai_confidence: 0.72, field_confidences: { year: 0.72 } },
    );
    expect(nearTieBackWins.conflicts.some((c) => c.field === "year")).toBe(true);
    expect(nearTieBackWins.merged.year).toBe("1922");

    const labelBackWins = mergeIdentifyFaces(
      {
        title: "Same",
        grade: "MS65",
        serial_number: "A123",
        set_name: "Base",
        country: "USA",
        ai_confidence: 0.9,
        field_confidences: { country: 0.95 },
      },
      {
        title: "Same",
        cert_number: "123456",
        grading_service: "PCGS",
        grade: "MS66",
        serial_number: "B456",
        country: "Canada",
        ai_confidence: 0.5,
        field_confidences: { grade: 0.4, country: 0.3 },
      },
    );
    expect(labelBackWins.merged.title).toBe("Same");
    expect(labelBackWins.merged.grade).toBe("MS66");
    expect(labelBackWins.merged.country).toBe("USA");

    const frontWinsLabelAndTie = mergeIdentifyFaces(
      {
        cert_number: "111222",
        grading_service: "PCGS",
        grade: "MS67",
        year: "1921",
        ai_confidence: 0.7,
        field_confidences: { grade: 0.4, year: 0.7 },
      },
      {
        grade: "MS65",
        year: "1922",
        ai_confidence: 0.68,
        field_confidences: { grade: 0.8, year: 0.68 },
      },
    );
    expect(frontWinsLabelAndTie.merged.grade).toBe("MS67");
    expect(frontWinsLabelAndTie.merged.year).toBe("1921");
  });
});
