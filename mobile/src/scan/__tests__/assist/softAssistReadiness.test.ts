import {
  evaluateSoftAssistReadiness,
  softAssistRisingEdge,
} from "../../assist/softAssistReadiness";

const good = {
  hasSubject: true,
  framingState: "locked" as const,
  hasGlare: false,
  meanLuma: 120,
  innerLuma: 125,
  isSharp: true,
};

describe("evaluateSoftAssistReadiness", () => {
  it("marks ready when subject, centered, sharp, and lit", () => {
    const r = evaluateSoftAssistReadiness(good);
    expect(r.ready).toBe(true);
    expect(r.reasons).toEqual([]);
  });

  it("fails without subject", () => {
    const r = evaluateSoftAssistReadiness({
      ...good,
      hasSubject: false,
      framingState: "none",
    });
    expect(r.ready).toBe(false);
    expect(r.reasons).toContain("no_subject");
  });

  it("stays ready when mildly off-center so the guide can turn green while fine-tuning", () => {
    const r = evaluateSoftAssistReadiness({ ...good, framingState: "off_center" });
    expect(r.ready).toBe(true);
    expect(r.reasons).toEqual([]);
  });

  it("still reports off_center as a reason when other gates fail", () => {
    const r = evaluateSoftAssistReadiness({
      ...good,
      framingState: "off_center",
      isSharp: false,
    });
    expect(r.ready).toBe(false);
    expect(r.reasons).toContain("off_center");
    expect(r.reasons).toContain("blurry");
  });

  it("does not hard-block ready on mild glare alone", () => {
    const r = evaluateSoftAssistReadiness({ ...good, hasGlare: true });
    expect(r.ready).toBe(true);
    expect(r.reasons).toEqual([]);
  });

  it("fails when blurry", () => {
    const r = evaluateSoftAssistReadiness({ ...good, isSharp: false });
    expect(r.ready).toBe(false);
    expect(r.reasons).toContain("blurry");
  });

  it("fails when too dark", () => {
    const r = evaluateSoftAssistReadiness({
      ...good,
      meanLuma: 20,
      innerLuma: 18,
    });
    expect(r.ready).toBe(false);
    expect(r.reasons).toContain("too_dark");
  });

});

describe("softAssistRisingEdge", () => {
  it("fires only on false→true", () => {
    expect(softAssistRisingEdge(false, true)).toBe(true);
    expect(softAssistRisingEdge(true, true)).toBe(false);
    expect(softAssistRisingEdge(true, false)).toBe(false);
    expect(softAssistRisingEdge(false, false)).toBe(false);
  });
});
