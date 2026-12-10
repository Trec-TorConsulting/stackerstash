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

  it("rejects grids that do not match the expected square size", () => {
    expect(sidesLookTheSame(new Float32Array(10), new Float32Array(48 * 48), 48)).toBe(false);
  });

  it("treats a blank side with no face detail as not the same side", () => {
    const flat = new Float32Array(48 * 48).fill(30);
    expect(sidesLookTheSame(flat, flat, 48)).toBe(false);
    expect(sidesLookTheSame(flat, makeCoinGrid("obverse"), 48)).toBe(false);
  });

  it("falls back to the centre box for sparse faces and still matches a duplicate", () => {
    const sparse = new Float32Array(48 * 48).fill(0);
    for (let y = 21; y <= 25; y += 1) {
      for (let x = 21; x <= 25; x += 1) sparse[y * 48 + x] = 200;
    }
    expect(sidesLookTheSame(sparse, Float32Array.from(sparse), 48)).toBe(true);
  });

  it("rejects a face region that is too narrow to sample", () => {
    const stripe = new Float32Array(48 * 48).fill(0);
    for (let y = 0; y < 48; y += 1) {
      for (let x = 20; x <= 22; x += 1) stripe[y * 48 + x] = 200;
    }
    expect(sidesLookTheSame(stripe, makeCoinGrid("obverse"), 48)).toBe(false);
  });

  it("rejects a face region whose sampled detail is perfectly flat", () => {
    const block = new Float32Array(48 * 48).fill(0);
    for (let y = 9; y <= 38; y += 1) {
      for (let x = 9; x <= 38; x += 1) block[y * 48 + x] = 100;
    }
    expect(sidesLookTheSame(block, makeCoinGrid("obverse"), 48)).toBe(false);
  });

  it("scores a shifted window with no relief as uncorrelated", () => {
    // A bright 2x2 corner in an otherwise flat face: shifted windows that avoid it have zero variance.
    const corner = new Float32Array(48 * 48).fill(0);
    for (let y = 4; y <= 43; y += 1) {
      for (let x = 4; x <= 43; x += 1) corner[y * 48 + x] = 100;
    }
    for (let y = 31; y <= 32; y += 1) {
      for (let x = 31; x <= 32; x += 1) corner[y * 48 + x] = 255;
    }
    expect(sidesLookTheSame(corner, makeCoinGrid("reverse"), 48)).toBe(false);
  });

  describe("photo decoding (canvas, bitmap, and image fallbacks)", () => {
    it("skips decoding for files too small to be a real photo", async () => {
      const tiny = new File([new Uint8Array(10)], "tiny.jpg", { type: "image/jpeg" });
      const photoFile = new File([new Uint8Array(128)], "back.jpg", { type: "image/jpeg" });

      await expect(capturesAreSameSide(tiny, photoFile)).resolves.toBe(false);
    });

    function lumaToRgba(grid: Float32Array): Uint8ClampedArray {
      const out = new Uint8ClampedArray(grid.length * 4);
      for (let i = 0; i < grid.length; i += 1) {
        out[i * 4] = grid[i];
        out[i * 4 + 1] = grid[i];
        out[i * 4 + 2] = grid[i];
        out[i * 4 + 3] = 255;
      }
      return out;
    }

    function stubCanvas(rgba: Uint8ClampedArray) {
      const ctx = {
        drawImage: vi.fn(),
        getImageData: vi.fn(() => ({ data: rgba })),
      };
      vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
      return ctx;
    }

    function photo(name: string): File {
      return new File([new Uint8Array(128)], name, { type: "image/jpeg" });
    }

    it("decodes both photos with createImageBitmap and reports the same side", async () => {
      const coin = lumaToRgba(makeCoinGrid("obverse"));
      const ctx = stubCanvas(coin);
      const close = vi.fn();
      vi.stubGlobal("createImageBitmap", vi.fn(async () => ({ close })));

      await expect(capturesAreSameSide(photo("front.jpg"), photo("back.jpg"))).resolves.toBe(true);
      expect(ctx.drawImage).toHaveBeenCalledTimes(2);
      expect(close).toHaveBeenCalledTimes(2);
    });

    it("falls back to an HTMLImageElement when createImageBitmap rejects", async () => {
      const coin = lumaToRgba(makeCoinGrid("obverse"));
      stubCanvas(coin);
      vi.stubGlobal("createImageBitmap", vi.fn(async () => {
        throw new Error("unsupported");
      }));
      vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:photo");
      const revoke = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
      class DecodingImage {
        onload: (() => void) | null = null;
        onerror: (() => void) | null = null;
        set src(_value: string) {
          queueMicrotask(() => this.onload?.());
        }
      }
      vi.stubGlobal("Image", DecodingImage);

      await expect(capturesAreSameSide(photo("front.jpg"), photo("back.jpg"))).resolves.toBe(true);
      expect(revoke).toHaveBeenCalledWith("blob:photo");
    });

    it("returns false when the fallback image fails to decode", async () => {
      stubCanvas(lumaToRgba(makeCoinGrid("obverse")));
      vi.stubGlobal("createImageBitmap", undefined);
      vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:bad");
      vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
      class BrokenImage {
        onload: (() => void) | null = null;
        onerror: (() => void) | null = null;
        set src(_value: string) {
          queueMicrotask(() => this.onerror?.());
        }
      }
      vi.stubGlobal("Image", BrokenImage);

      await expect(capturesAreSameSide(photo("front.jpg"), photo("back.jpg"))).resolves.toBe(false);
    });

    it("returns false when no decoder is available at all", async () => {
      stubCanvas(lumaToRgba(makeCoinGrid("obverse")));
      vi.stubGlobal("createImageBitmap", undefined);
      vi.stubGlobal("URL", undefined);

      await expect(capturesAreSameSide(photo("front.jpg"), photo("back.jpg"))).resolves.toBe(false);
    });

    it("returns false when the canvas has no 2D context", async () => {
      vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);

      await expect(capturesAreSameSide(photo("front.jpg"), photo("back.jpg"))).resolves.toBe(false);
    });

    it("returns false (fails open) when the canvas cannot be created", async () => {
      vi.spyOn(document, "createElement").mockImplementation(() => {
        throw new Error("canvas unavailable");
      });

      await expect(capturesAreSameSide(photo("front.jpg"), photo("back.jpg"))).resolves.toBe(false);
    });

    it("fails open on timeout when decoding never settles", async () => {
      vi.stubGlobal("createImageBitmap", vi.fn(() => new Promise(() => undefined)));
      stubCanvas(lumaToRgba(makeCoinGrid("obverse")));

      await expect(capturesAreSameSide(photo("front.jpg"), photo("back.jpg"), 20)).resolves.toBe(false);
    });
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
