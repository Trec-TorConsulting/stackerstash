import { afterEach, describe, expect, it, vi } from "vitest";
import { capturesAreSameSide, sidesLookTheSame } from "../lib/sideDifference";

function makeCoinGrid(pattern: "obverse" | "reverse", size = 48): Float32Array {
  const grid = new Float32Array(size * size).fill(30);
  const cx = size / 2;
  const cy = size / 2;
  const r = size * 0.36;
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const dx = x - cx;
      const dy = y - cy;
      if (dx * dx + dy * dy <= r * r) {
        if (pattern === "obverse") {
          // Vertical relief bars
          grid[y * size + x] = x % 4 < 2 ? 210 : 120;
        } else {
          // Checkerboard + diagonal relief
          grid[y * size + x] = ((x + y) % 5 === 0 || (x - y + 48) % 5 === 0) ? 220 : 110;
        }
      }
    }
  }
  return grid;
}

describe("sideDifference (Web parity)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("detects identical front and back faces as same side", () => {
    const front = makeCoinGrid("obverse");
    const duplicate = Float32Array.from(front);
    expect(sidesLookTheSame(front, duplicate, 48)).toBe(true);
  });

  it("allows distinct obverse and reverse faces", () => {
    const front = makeCoinGrid("obverse");
    const back = makeCoinGrid("reverse");
    expect(sidesLookTheSame(front, back, 48)).toBe(false);
  });

  it("fails open when image decode exceeds timeout", async () => {
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:slow");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    vi.stubGlobal(
      "Image",
      vi.fn(function () {
        // Never calls onload or onerror
        return {};
      }),
    );
    const f1 = new File([new Uint8Array(128)], "front.jpg", { type: "image/jpeg" });
    const f2 = new File([new Uint8Array(128)], "back.jpg", { type: "image/jpeg" });
    const same = await capturesAreSameSide(f1, f2, 30);
    expect(same).toBe(false);
  });
});
