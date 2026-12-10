import { afterEach, describe, expect, it } from "vitest";
import {
  EdgeSegmenterOrchestrator,
  getActiveEdgeSegmenter,
  isMemoryConstrainedWebBrowser,
  maskToSubjectBox,
  registerEdgeSegmenter,
  type SubjectSegmenter,
} from "../lib/segmenter";

function makeRectMask(
  w: number,
  h: number,
  x0: number,
  y0: number,
  x1: number,
  y1: number,
): Uint8Array {
  const mask = new Uint8Array(w * h);
  for (let y = y0; y <= y1; y += 1) {
    for (let x = x0; x <= x1; x += 1) {
      mask[y * w + x] = 255;
    }
  }
  return mask;
}

describe("Web EdgeSegmenterOrchestrator", () => {
  afterEach(() => {
    registerEdgeSegmenter(null);
  });

  it("extracts SubjectBox from foreground mask within latency budget", () => {
    const provider: SubjectSegmenter = {
      name: "mock-onnx",
      isAvailable: () => true,
      segment: ({ width, height }) => ({
        mask: makeRectMask(width, height, 20, 10, 59, 49),
        width,
        height,
        confidence: 0.95,
        latencyMs: 14,
      }),
    };
    registerEdgeSegmenter(provider);
    const box = getActiveEdgeSegmenter()?.detect(
      { luma: new Float32Array(80 * 60), width: 80, height: 60 },
      4 / 3,
    );
    expect(box).not.toBeNull();
    expect(box?.shape).toBe("coin");
  });

  it("trips fallback after 3 consecutive frames exceeding 50ms", () => {
    const slow: SubjectSegmenter = {
      name: "mock-slow",
      isAvailable: () => true,
      segment: ({ width, height }) => ({
        mask: makeRectMask(width, height, 20, 15, 59, 44),
        width,
        height,
        confidence: 0.9,
        latencyMs: 80,
      }),
    };
    const orch = new EdgeSegmenterOrchestrator(slow);
    const input = { luma: new Float32Array(80 * 60), width: 80, height: 60 };
    orch.detect(input);
    orch.detect(input);
    expect(orch.isFallbackTripped()).toBe(false);
    orch.detect(input);
    expect(orch.isFallbackTripped()).toBe(true);
  });

  it("identifies memory-constrained iOS Safari user agents", () => {
    expect(
      isMemoryConstrainedWebBrowser(
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1",
      ),
    ).toBe(true);
    expect(
      isMemoryConstrainedWebBrowser(
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
      ),
    ).toBe(false);
  });

  it("returns null for low-confidence or empty masks", () => {
    expect(
      maskToSubjectBox({
        mask: new Uint8Array(80 * 60),
        width: 80,
        height: 60,
        confidence: 0.9,
        latencyMs: 5,
      }),
    ).toBeNull();
  });
});
