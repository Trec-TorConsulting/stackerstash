import { detectSubjectBox } from '../../assist/cameraMetrics';

/**
 * Synthetic desk + portrait card with a bright circular inset (novelty coin card).
 * With DEFAULT_VIEWFINDER_ASPECT (4/3), a ~0.40×0.75 box maps to physicalAspect ≈ 0.71 (card).
 */
function makeInsetCoinCardLuma(width = 160, height = 240): Float32Array {
  // cameraMetrics expects 0–255 luma (same scale as Vision Camera frames).
  const luma = new Float32Array(width * height);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      luma[y * width + x] = 28 + (((x >> 2) + (y >> 2)) % 2) * 8;
    }
  }
  const cardL = Math.floor(width * 0.3);
  const cardR = Math.floor(width * 0.7);
  const cardT = Math.floor(height * 0.12);
  const cardB = Math.floor(height * 0.87);
  for (let y = cardT; y <= cardB; y++) {
    for (let x = cardL; x <= cardR; x++) {
      luma[y * width + x] = 140;
    }
  }
  const cx = Math.floor((cardL + cardR) / 2);
  const cy = Math.floor(cardT + (cardB - cardT) * 0.62);
  const r = Math.floor(Math.min(cardR - cardL, cardB - cardT) * 0.22);
  for (let y = cy - r; y <= cy + r; y++) {
    for (let x = cx - r; x <= cx + r; x++) {
      if (x < 0 || y < 0 || x >= width || y >= height) continue;
      if ((x - cx) * (x - cx) + (y - cy) * (y - cy) <= r * r) {
        luma[y * width + x] = 235;
      }
    }
  }
  return luma;
}

describe('inset-coin novelty card classification', () => {
  it('keeps outer card shape instead of collapsing to the inset coin', () => {
    const width = 160;
    const height = 240;
    const luma = makeInsetCoinCardLuma(width, height);
    const box = detectSubjectBox(luma, width, height, null);
    expect(box).not.toBeNull();
    expect(box!.shape).toBe('card');
    // Outer card should remain taller than a coin disk (~0.22 of card height)
    expect(box!.height).toBeGreaterThan(0.45);
    expect(box!.width / box!.height).toBeLessThan(0.95);
  });
});
