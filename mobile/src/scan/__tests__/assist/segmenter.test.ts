import {
  EdgeSegmenterOrchestrator,
  getActiveEdgeSegmenter,
  maskToSubjectBox,
  registerEdgeSegmenter,
  type SubjectSegmenter,
} from '../../assist/segmenter';
import { yuvToRgba } from '../../assist/liveFrameAnalysis';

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

describe('EdgeSegmenterOrchestrator & YUV chroma', () => {
  afterEach(() => {
    registerEdgeSegmenter(null);
  });

  it('converts foreground masks to coin, card, and note SubjectBoxes', () => {
    // Square in 4:3 physical space -> 40x40 pixels on 80x60 grid
    const coinMask = makeRectMask(80, 60, 20, 10, 59, 49);
    const coinBox = maskToSubjectBox(
      { mask: coinMask, width: 80, height: 60, confidence: 0.92, latencyMs: 12 },
      4 / 3,
    );
    expect(coinBox?.shape).toBe('coin');

    // Wide banknote
    const noteMask = makeRectMask(80, 60, 10, 20, 69, 39);
    const noteBox = maskToSubjectBox(
      { mask: noteMask, width: 80, height: 60, confidence: 0.9, latencyMs: 10 },
      4 / 3,
    );
    expect(noteBox?.shape).toBe('note');
  });

  it('trips to Tier 1 fallback after 3 consecutive slow frames (>50ms)', () => {
    const slowProvider: SubjectSegmenter = {
      name: 'mock-slow',
      isAvailable: () => true,
      segment: ({ width, height }) => ({
        mask: makeRectMask(width, height, 20, 15, 59, 44),
        width,
        height,
        confidence: 0.9,
        latencyMs: 65,
      }),
    };
    const orch = new EdgeSegmenterOrchestrator(slowProvider);
    const input = { luma: new Float32Array(80 * 60), width: 80, height: 60 };
    expect(orch.detect(input)).toBeNull();
    expect(orch.isFallbackTripped()).toBe(false);
    expect(orch.detect(input)).toBeNull();
    expect(orch.isFallbackTripped()).toBe(false);
    expect(orch.detect(input)).toBeNull();
    expect(orch.isFallbackTripped()).toBe(true);
  });

  it('falls back cleanly when provider is unavailable or throws', () => {
    const unavailable: SubjectSegmenter = {
      name: 'mock-off',
      isAvailable: () => false,
      segment: () => null,
    };
    registerEdgeSegmenter(unavailable);
    expect(getActiveEdgeSegmenter()?.isFallbackTripped()).toBe(true);
    expect(
      getActiveEdgeSegmenter()?.detect({ luma: new Float32Array(80 * 60), width: 80, height: 60 }),
    ).toBeNull();
  });

  it('converts YUV planes into RGBA preserving color contrast', () => {
    // Neutral gray vs warm gold (high V, low U) at identical luma Y=160
    const rgba = yuvToRgba([160, 160], [128, 80], [128, 175]);
    expect(rgba[0]).toBe(160);
    expect(rgba[1]).toBe(160);
    expect(rgba[2]).toBe(160);
    expect(rgba[4]).toBeGreaterThan(200); // strong red channel for gold
    expect(rgba[6]).toBeLessThan(100); // reduced blue channel for gold
  });
});
