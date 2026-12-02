import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import {
  convertHeicToJpegResult,
  normalizeImageFileForUpload,
  renderCroppedRotatedImage,
  validateImageMagicBytes,
} from "../lib/imageUtils";

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

// jsdom's Blob lacks arrayBuffer(); provide a FileReader-backed version for header sniffing.
if (typeof Blob.prototype.arrayBuffer !== "function") {
  Blob.prototype.arrayBuffer = function arrayBuffer(this: Blob) {
    return new Promise<ArrayBuffer>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result as ArrayBuffer);
      reader.onerror = () => reject(reader.error);
      reader.readAsArrayBuffer(this);
    });
  };
}

const fileOf = (head: number[] | string, name = "x.bin", type = "image/jpeg") => {
  const bytes =
    typeof head === "string" ? Array.from(head).map((c) => c.charCodeAt(0)) : head;
  const body = new Uint8Array(32);
  body.set(bytes);
  return new File([body], name, { type });
};

describe("validateImageMagicBytes", () => {
  it("accepts known raster signatures", async () => {
    expect(await validateImageMagicBytes(fileOf([0xff, 0xd8, 0xff, 0xe0]))).toBe(true); // JPEG
    expect(await validateImageMagicBytes(fileOf([0x89, 0x50, 0x4e, 0x47]))).toBe(true); // PNG
    expect(await validateImageMagicBytes(fileOf("GIF89a"))).toBe(true);
    expect(await validateImageMagicBytes(fileOf("BM"))).toBe(true);
    expect(await validateImageMagicBytes(fileOf([0x49, 0x49, 0x2a, 0x00]))).toBe(true); // TIFF LE
    expect(await validateImageMagicBytes(fileOf([0x4d, 0x4d, 0x00, 0x2a]))).toBe(true); // TIFF BE
    expect(await validateImageMagicBytes(fileOf("RIFF\u0001\u0001\u0001\u0001WEBP"))).toBe(true);
    expect(await validateImageMagicBytes(fileOf("\u0000\u0000\u0000\u0018ftypheic"))).toBe(true);
  });

  it("rejects svg/xml payloads, unknown bytes, empty and oversized files", async () => {
    expect(await validateImageMagicBytes(fileOf("<svg xmlns"))).toBe(false);
    expect(await validateImageMagicBytes(fileOf("<?xml vers"))).toBe(false);
    expect(await validateImageMagicBytes(fileOf("ZZZZZZZZZZZZ"))).toBe(false);
    expect(await validateImageMagicBytes(new Blob([]))).toBe(false);
    expect(await validateImageMagicBytes({ size: 11 * 1024 * 1024 } as Blob)).toBe(false);
  });

  it("falls back to type/extension checks for tiny files and blobs without slice", async () => {
    expect(await validateImageMagicBytes(new File(["tiny"], "a.png", { type: "image/png" }))).toBe(true);
    expect(await validateImageMagicBytes(new File(["tiny"], "a.txt", { type: "text/plain" }))).toBe(false);
    expect(await validateImageMagicBytes({ size: 100, type: "image/png" } as Blob)).toBe(true);
  });

  it("returns false when reading the header throws", async () => {
    const blob = new Blob([new Uint8Array(32)], { type: "image/png" });
    vi.spyOn(blob, "slice").mockReturnValue({
      arrayBuffer: () => Promise.reject(new Error("io")),
    } as unknown as Blob);
    expect(await validateImageMagicBytes(blob)).toBe(false);
  });
});

describe("convertHeicToJpegResult fallbacks", () => {
  it("rejects oversized HEIC files (File and Blob inputs)", async () => {
    const big = { size: 11 * 1024 * 1024, type: "image/heic" } as unknown as Blob;
    const res = await convertHeicToJpegResult(big);
    expect(res.converted).toBe(false);
    expect(res.error).toMatch(/10 MB/);
    expect(res.file.name).toBe("photo.heic");

    const bigFile = new File([new Uint8Array(1)], "real.heic", { type: "image/heic" });
    Object.defineProperty(bigFile, "size", { value: 11 * 1024 * 1024 });
    expect((await convertHeicToJpegResult(bigFile)).file).toBe(bigFile);
  });

  it("reports server failures and empty conversions", async () => {
    vi.spyOn(console, "warn").mockImplementation(() => {});
    const blob = new Blob(["h"], { type: "image/heic" });
    vi.spyOn(api, "convertImageToJpeg").mockRejectedValueOnce(new Error("server says no"));
    const failed = await convertHeicToJpegResult(blob);
    expect(failed).toMatchObject({ converted: false, error: "server says no" });
    expect(failed.file.name).toBe("photo.heic");

    vi.spyOn(api, "convertImageToJpeg").mockRejectedValueOnce("weird");
    expect((await convertHeicToJpegResult(blob)).error).toBe("HEIC conversion failed on the server.");

    vi.spyOn(api, "convertImageToJpeg").mockResolvedValueOnce(new File([], "empty.jpg"));
    const empty = await convertHeicToJpegResult(blob);
    expect(empty).toMatchObject({ converted: false, error: "HEIC conversion returned an empty image." });
    const named = new File(["h"], "n.heic", { type: "image/heic" });
    vi.spyOn(api, "convertImageToJpeg").mockResolvedValueOnce(null as never);
    expect((await convertHeicToJpegResult(named)).file).toBe(named);
  });
});

function canvasFactory(opts: { ctxAfterProbe?: boolean } = {}) {
  const ctx = { drawImage: vi.fn(), scale: vi.fn(), translate: vi.fn(), rotate: vi.fn() };
  let calls = 0;
  const original = document.createElement.bind(document);
  vi.spyOn(document, "createElement").mockImplementation(((tag: string) => {
    if (tag !== "canvas") return original(tag);
    calls += 1;
    return {
      width: 0,
      height: 0,
      getContext: () => (calls === 1 || opts.ctxAfterProbe !== false ? ctx : null),
      toBlob: (cb: (b: Blob | null) => void, type: string) => cb(new Blob(["x"], { type })),
    } as unknown as HTMLCanvasElement;
  }) as typeof document.createElement);
  return ctx;
}

describe("canvas size guards", () => {
  it("scales oversized crops down to the canvas area cap", async () => {
    const ctx = canvasFactory();
    vi.stubGlobal("createImageBitmap", vi.fn().mockResolvedValue({ width: 9000, height: 9000, close: vi.fn() }));
    const out = await renderCroppedRotatedImage(
      new Blob(["x"], { type: "image/jpeg" }),
      { x: 0, y: 0, width: 9000, height: 9000 },
      0,
      "huge.jpg",
      20_000,
    );
    expect(out).not.toBeNull();
    expect(ctx.drawImage).toHaveBeenCalled();
  });

  it("scales oversized originals during normalisation", async () => {
    canvasFactory();
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:x");
    vi.stubGlobal("createImageBitmap", vi.fn().mockResolvedValue({ width: 9000, height: 9000, close: vi.fn() }));
    const file = new File([new Uint8Array(400_000)], "photo.jpg", { type: "image/jpeg" });
    const out = await normalizeImageFileForUpload(file, 20_000);
    expect(out.name).toBe("photo.webp");
  });

  it("returns the original when the drawing context is unavailable after the probe", async () => {
    canvasFactory({ ctxAfterProbe: false });
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:x");
    vi.stubGlobal("createImageBitmap", vi.fn().mockResolvedValue({ width: 100, height: 100, close: vi.fn() }));
    const file = new File([new Uint8Array(400_000)], "photo.jpg", { type: "image/jpeg" });
    expect(await normalizeImageFileForUpload(file)).toBe(file);
  });

  it("times out when the fallback image never loads", async () => {
    canvasFactory();
    vi.useFakeTimers();
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:x");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    vi.stubGlobal("createImageBitmap", undefined);
    vi.stubGlobal("Image", vi.fn(function () { return {}; }));
    const file = new File([new Uint8Array(400_000)], "photo.jpg", { type: "image/jpeg" });
    const pending = normalizeImageFileForUpload(file);
    await vi.advanceTimersByTimeAsync(3100);
    expect(await pending).toBe(file);
  });
});
