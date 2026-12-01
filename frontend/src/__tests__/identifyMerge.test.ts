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

  it("records year conflict on near-tie", () => {
    const result = mergeIdentifyFaces(
      { year: "1921", ai_confidence: 0.7, field_confidences: { year: 0.7 } },
      { year: "1922", ai_confidence: 0.69, field_confidences: { year: 0.69 } },
    );
    expect(result.conflicts.some((c) => c.field === "year")).toBe(true);
  });
});
