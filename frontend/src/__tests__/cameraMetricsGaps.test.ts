import { describe, expect, it } from "vitest";
import { computeGlareHotspot } from "../lib/cameraMetrics";

const NO_GLARE = { glareRatio: 0, hotspotFraction: 0, hasGlare: false };

function lumaFromRows(rows: string[], base = 100, bright = 250) {
  const height = rows.length;
  const width = rows[0].length;
  const luma = new Float32Array(width * height).fill(base);
  rows.forEach((row, y) => {
    [...row].forEach((cell, x) => {
      if (cell === "X") luma[y * width + x] = bright;
    });
  });
  return { luma, width, height };
}

describe("computeGlareHotspot edge cases", () => {
  it("returns no glare for an inverted region", () => {
    const luma = new Float32Array(20 * 20).fill(250);
    expect(computeGlareHotspot(luma, 20, 20, 10, 5, 9, 15)).toEqual(NO_GLARE);
  });

  it("returns no glare when the region lies entirely off-frame", () => {
    const luma = new Float32Array(20 * 20).fill(250);
    expect(computeGlareHotspot(luma, 20, 20, 25, 5, 30, 15)).toEqual(NO_GLARE);
  });

  it("counts only neutral specular pixels when colour data is supplied", () => {
    const w = 20;
    const h = 20;
    const luma = new Float32Array(w * h).fill(250);
    const rgba = new Uint8ClampedArray(w * h * 4);
    for (let y = 0; y < h; y += 1) {
      for (let x = 0; x < w; x += 1) {
        const i = (y * w + x) * 4;
        if (x < 10) {
          // neutral white glare
          rgba[i] = 250;
          rgba[i + 1] = 250;
          rgba[i + 2] = 250;
        } else {
          // saturated coloured label: channel spread well above the neutral threshold
          rgba[i] = 255;
          rgba[i + 1] = 200;
          rgba[i + 2] = 120;
        }
        rgba[i + 3] = 255;
      }
    }
    const res = computeGlareHotspot(luma, w, h, 0, 0, 19, 19, rgba);
    expect(res.glareRatio).toBeCloseTo(0.5);
    expect(res.hasGlare).toBe(true);
  });

  it("measures the largest 4-connected glare cluster through every neighbour direction", () => {
    const { luma, width, height } = lumaFromRows([
      "X.X....",
      "XXX....",
      ".......",
      "..X....",
      "XXX....",
      ".......",
      "XX.....",
    ]);
    const res = computeGlareHotspot(luma, width, height, 0, 0, 6, 6);
    expect(res.glareRatio).toBeCloseTo(11 / 49);
    // The U-shaped cluster in the top-left is the largest connected blob (5 px).
    expect(res.hotspotFraction).toBeCloseTo(5 / 49);
    expect(res.hasGlare).toBe(true);
  });
});
