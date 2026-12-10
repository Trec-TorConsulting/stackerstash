import { afterEach, describe, expect, it } from "vitest";
import {
  EdgeSegmenterOrchestrator,
  getActiveEdgeSegmenter,
  isMemoryConstrainedWebBrowser,
  maskToSubjectBox,
  registerEdgeSegmenter,
  type SegmenterInput,
  type SubjectSegmentationMask,
  type SubjectSegmenter,
} from "../lib/segmenter";

const INPUT: SegmenterInput = { luma: new Float32Array(64), width: 8, height: 8 };

/** Filled rectangle, inclusive coordinates. */
function rectMask(
  w: number,
  h: number,
  [x0, y0, x1, y1]: [number, number, number, number],
  overrides: Partial<SubjectSegmentationMask> = {},
): SubjectSegmentationMask {
  const mask = new Uint8Array(w * h);
  for (let y = y0; y <= y1; y += 1) {
    for (let x = x0; x <= x1; x += 1) mask[y * w + x] = 255;
  }
  return { mask, width: w, height: h, confidence: 0.9, latencyMs: 5, ...overrides };
}

function provider(segment: SubjectSegmenter["segment"]): SubjectSegmenter {
  return { name: "test", isAvailable: () => true, segment };
}

describe("maskToSubjectBox", () => {
  it("classifies a square subject on a square frame as a coin", () => {
    const box = maskToSubjectBox(rectMask(100, 100, [10, 10, 59, 59]), 1);
    expect(box?.shape).toBe("coin");
  });

  it("classifies a wide subject as a note", () => {
    const box = maskToSubjectBox(rectMask(100, 100, [10, 20, 59, 63]));
    expect(box?.shape).toBe("note");
  });

  it("classifies a card-proportioned subject as a card", () => {
    const box = maskToSubjectBox(rectMask(100, 100, [10, 0, 59, 94]));
    expect(box?.shape).toBe("card");
  });

  it("classifies a tall subject as a slab", () => {
    const box = maskToSubjectBox(rectMask(100, 100, [10, 0, 59, 99]), 1);
    expect(box?.shape).toBe("slab");
  });

  it("rejects low-confidence, undersized, short, sparse, saturated, and empty masks", () => {
    expect(maskToSubjectBox(rectMask(100, 100, [10, 10, 59, 59], { confidence: 0.1 }))).toBeNull();
    expect(maskToSubjectBox({ mask: new Uint8Array(16), width: 4, height: 4, confidence: 0.9, latencyMs: 1 })).toBeNull();
    expect(maskToSubjectBox({ mask: new Uint8Array(10), width: 8, height: 8, confidence: 0.9, latencyMs: 1 })).toBeNull();
    const sparse = new Uint8Array(64);
    sparse[0] = 255;
    expect(maskToSubjectBox({ mask: sparse, width: 8, height: 8, confidence: 0.9, latencyMs: 1 })).toBeNull();
    expect(maskToSubjectBox({ mask: new Uint8Array(64).fill(255), width: 8, height: 8, confidence: 0.9, latencyMs: 1 })).toBeNull();
    expect(maskToSubjectBox({ mask: new Uint8Array(64), width: 8, height: 8, confidence: 0.9, latencyMs: 1 })).toBeNull();
  });
});

describe("isMemoryConstrainedWebBrowser", () => {
  it("flags iOS WebKit tabs but not Chrome or Firefox on iOS or desktop browsers", () => {
    expect(isMemoryConstrainedWebBrowser("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1")).toBe(true);
    expect(isMemoryConstrainedWebBrowser("Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15")).toBe(true);
    expect(isMemoryConstrainedWebBrowser("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) AppleWebKit/605.1.15 CriOS/120.0 Mobile/15E148 Safari/604.1")).toBe(false);
    expect(isMemoryConstrainedWebBrowser("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36")).toBe(false);
  });

  it("reads the navigator user agent when none is passed", () => {
    expect(isMemoryConstrainedWebBrowser()).toBe(false);
  });
});

describe("EdgeSegmenterOrchestrator", () => {
  afterEach(() => registerEdgeSegmenter(null));

  it("returns no box without a provider, and trips when the provider is unavailable", () => {
    expect(new EdgeSegmenterOrchestrator(null).detect(INPUT)).toBeNull();
    const unavailable = new EdgeSegmenterOrchestrator({
      name: "off",
      isAvailable: () => false,
      segment: () => rectMask(8, 8, [2, 2, 5, 5]),
    });
    expect(unavailable.isFallbackTripped()).toBe(true);
    expect(unavailable.detect(INPUT)).toBeNull();
  });

  it("returns no box when the provider yields nothing", () => {
    const orch = new EdgeSegmenterOrchestrator(provider(() => null));
    expect(orch.detect(INPUT)).toBeNull();
    expect(orch.isFallbackTripped()).toBe(false);
  });

  it("returns the subject box from a fast, confident mask", () => {
    const orch = new EdgeSegmenterOrchestrator(provider(() => rectMask(8, 8, [2, 2, 5, 5])));
    expect(orch.detect(INPUT, 1)?.shape).toBeDefined();
  });

  it("trips after consecutive slow frames, and a fast frame resets the streak", () => {
    const slow = rectMask(8, 8, [2, 2, 5, 5], { latencyMs: 500 });
    const fast = rectMask(8, 8, [2, 2, 5, 5], { latencyMs: 1 });
    const responses = [slow, slow, fast, slow, slow];
    const orch = new EdgeSegmenterOrchestrator(provider(() => responses.shift() ?? null), 50, 3);
    for (let i = 0; i < 5; i += 1) orch.detect(INPUT);
    expect(orch.isFallbackTripped()).toBe(false);
    orch.detect(INPUT);
    expect(orch.isFallbackTripped()).toBe(false);

    const slowOnly = new EdgeSegmenterOrchestrator(provider(() => slow), 50, 3);
    slowOnly.detect(INPUT);
    slowOnly.detect(INPUT);
    expect(slowOnly.detect(INPUT)).toBeNull();
    expect(slowOnly.isFallbackTripped()).toBe(true);
    slowOnly.reset();
    expect(slowOnly.isFallbackTripped()).toBe(false);
  });

  it("trips when the provider throws and returns to service after reset", () => {
    const orch = new EdgeSegmenterOrchestrator(
      provider(() => {
        throw new Error("wasm crashed");
      }),
    );
    expect(orch.detect(INPUT)).toBeNull();
    expect(orch.isFallbackTripped()).toBe(true);
    orch.reset();
    expect(orch.isFallbackTripped()).toBe(false);
  });
});

describe("registerEdgeSegmenter", () => {
  it("installs an orchestrator for a provider and clears it for null", () => {
    expect(getActiveEdgeSegmenter()).toBeNull();
    registerEdgeSegmenter(provider(() => null));
    expect(getActiveEdgeSegmenter()).toBeInstanceOf(EdgeSegmenterOrchestrator);
    registerEdgeSegmenter(null);
    expect(getActiveEdgeSegmenter()).toBeNull();
  });
});