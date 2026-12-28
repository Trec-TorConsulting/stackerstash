import { describe, expect, it } from "vitest";
import {
  advanceGuidedLock,
  createInitialGuidedLockState,
  evaluateGuidedGates,
  REVERSE_ARM_MS,
  REVERSE_LOCK_CONFIG,
  subjectLeavesFrame,
  type GuidedFrameSample,
  type ScanShapeMode,
} from "../lib/guidedLock";
import { nearestZoomPreset, recommendOpticalZoom } from "../lib/captureZoom";
import { evaluateFrameMetrics } from "../lib/cameraMetrics";

function lockSample(
  mode: ScanShapeMode,
  overrides: Partial<GuidedFrameSample> = {},
): GuidedFrameSample {
  const box =
    mode === "note"
      ? { x: 0.16, y: 0.30, width: 0.68, height: 0.34 }
      : mode === "card"
        ? { x: 0.28, y: 0.18, width: 0.44, height: 0.62 }
        : mode === "slab"
          ? { x: 0.28, y: 0.14, width: 0.44, height: 0.70 }
          : { x: 0.26, y: 0.26, width: 0.48, height: 0.48 };
  return {
    timestampMs: 1_000,
    box,
    previewBox: box,
    shapeConfidence: 0.9,
    sharpness: 0.65,
    luma: 0.5,
    glareFraction: 0.02,
    hotspotFraction: 0.01,
    edgeClipped: false,
    handInFrame: false,
    ...overrides,
  };
}

describe("guidedLock (Web PWA golden-standard parity)", () => {
  it("uses 4.0s reverse arm window and requires full lock completion", () => {
    expect(REVERSE_ARM_MS).toBe(4000);
    let state = createInitialGuidedLockState();
    const cfg = { ...REVERSE_LOCK_CONFIG, sampleHz: 5 };
    const sample = lockSample("coin");
    // 1 tick at 5Hz / 400ms => 0.5 progress (not completed yet)
    state = advanceGuidedLock(state, sample, "coin", cfg);
    expect(state.completed).toBe(false);
    // 2nd tick => completes lock
    state = advanceGuidedLock(state, { ...sample, timestampMs: 1_200 }, "coin", cfg);
    expect(state.completed).toBe(true);
    expect(state.lockReady).toBe(true);
  });

  it("rejects off-center corner subjects and guides centering", () => {
    const cornerSlab = lockSample("slab", {
      box: { x: 0.02, y: 0.01, width: 0.43, height: 0.50 },
      previewBox: { x: 0.02, y: 0.01, width: 0.43, height: 0.50 },
    });
    expect(evaluateGuidedGates(cornerSlab, "slab", null).framing).toBe(false);
    expect(subjectLeavesFrame(cornerSlab.box!)).toBe(true);

    const tuckedCorner = lockSample("coin", {
      box: { x: 0.09, y: 0.09, width: 0.30, height: 0.30 },
      previewBox: { x: 0.09, y: 0.09, width: 0.30, height: 0.30 },
    });
    const gates = evaluateGuidedGates(tuckedCorner, "coin", null);
    expect(gates.framing).toBe(false);
    const next = advanceGuidedLock(createInitialGuidedLockState(), tuckedCorner, "coin");
    expect(next.guidance).toMatch(/center the item in the frame/i);
  });

  it("blocks Auto-Snap when hand/fingers are in frame", () => {
    const s = lockSample("coin", { handInFrame: true });
    const next = advanceGuidedLock(createInitialGuidedLockState(), s, "coin");
    expect(next.gates.framing).toBe(false);
    expect(next.completed).toBe(false);
    expect(next.guidance).toMatch(/fingers out of the frame/i);
  });

  it("recommends auto-zoom stepping for small subjects and steps out when clipped", () => {
    expect(nearestZoomPreset(1.1)).toBe(1);
    expect(nearestZoomPreset(1.7)).toBe(2);
    expect(nearestZoomPreset(2.8)).toBe(3);

    const smallCoin = lockSample("coin", {
      box: { x: 0.35, y: 0.35, width: 0.30, height: 0.30 },
      previewBox: { x: 0.35, y: 0.35, width: 0.30, height: 0.30 },
    });
    expect(recommendOpticalZoom(1, smallCoin)).toBe(2);

    const clipped = lockSample("coin", { edgeClipped: true });
    expect(recommendOpticalZoom(2, clipped)).toBe(1);
  });

  it("uses inset coreEdge so textured carbon-fiber desk mat cannot mask a blurry coin", () => {
    const w = 160;
    const h = 120;
    const luma = new Float32Array(w * h);
    // High-contrast checkerboard desk mat
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const dx = x - 80;
        const dy = y - 60;
        if (dx * dx + dy * dy <= 34 * 34) {
          // Smooth blurry flat bright coin interior
          luma[y * w + x] = 175;
        } else {
          // Noisy carbon-fiber weave desk
          luma[y * w + x] = ((x + y) % 2 === 0 ? 15 : 42);
        }
      }
    }
    const res = evaluateFrameMetrics(luma, luma, w, h, 1, null, null, w / h);
    expect(res.quality.isGood).toBe(false);
  });
});
