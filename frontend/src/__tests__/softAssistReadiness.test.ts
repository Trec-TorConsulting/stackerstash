import { describe, expect, it } from "vitest";
import {
  evaluateSoftAssistReadiness,
  softAssistRisingEdge,
} from "../lib/softAssistReadiness";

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

  it("fails when off-center", () => {
    const r = evaluateSoftAssistReadiness({ ...good, framingState: "off_center" });
    expect(r.ready).toBe(false);
    expect(r.reasons).toContain("off_center");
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

  it("fails on glare", () => {
    const r = evaluateSoftAssistReadiness({ ...good, hasGlare: true });
    expect(r.ready).toBe(false);
    expect(r.reasons).toContain("glare");
  });

  it("fails when too_small, edge_clipped, or too_bright", () => {
    const small = evaluateSoftAssistReadiness({ ...good, framingState: "too_small" });
    expect(small.ready).toBe(false);
    expect(small.reasons).toContain("too_small");

    const clipped = evaluateSoftAssistReadiness({ ...good, framingState: "edge_clipped" });
    expect(clipped.ready).toBe(false);
    expect(clipped.reasons).toContain("edge_clipped");

    const bright = evaluateSoftAssistReadiness({ ...good, meanLuma: 245, innerLuma: 245 });
    expect(bright.ready).toBe(false);
    expect(bright.reasons).toContain("too_bright");
  });

  it("blocks on localized hotspotFraction >= 0.08 and applies dim-light hysteresis", () => {
    const hotspot = evaluateSoftAssistReadiness({ ...good, hasGlare: false, hotspotFraction: 0.1 });
    expect(hotspot.ready).toBe(false);
    expect(hotspot.reasons).toContain("glare");

    // Dim room (< 56) sets suggestTorch; stays suggested until >= 71 via hysteresis
    const dim = evaluateSoftAssistReadiness({ ...good, meanLuma: 50, innerLuma: 50 });
    expect(dim.suggestTorch).toBe(true);
    const hysteresisHold = evaluateSoftAssistReadiness({
      ...good,
      meanLuma: 64,
      innerLuma: 64,
      prevSuggestTorch: true,
    });
    expect(hysteresisHold.suggestTorch).toBe(true);
    const hysteresisExit = evaluateSoftAssistReadiness({
      ...good,
      meanLuma: 75,
      innerLuma: 75,
      prevSuggestTorch: true,
    });
    expect(hysteresisExit.suggestTorch).toBe(false);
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
