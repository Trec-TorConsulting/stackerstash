import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import {
  dilateMask,
  erodeMask,
  extractComponents2D,
  fillMaskHoles,
  medianByteHistogram,
} from "../lib/vision/morphology";
import { evaluateFrameMetrics } from "../lib/cameraMetrics";
import {
  MAX_CANVAS_AREA,
  MAX_UPLOAD_FILE_BYTES,
  MAX_VISION_FILES,
  validateImageMagicBytes,
} from "../lib/imageUtils";
import { WorkspaceProvider } from "../lib/workspaceContext";

const mockCreateItem = vi.fn();
const mockUploadPhoto = vi.fn();
const mockIdentifyImages = vi.fn();

vi.mock("../lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/api")>();
  return {
    ...actual,
    api: {
      ...actual.api,
      getContainers: vi.fn().mockResolvedValue([]),
      createItem: (...args: unknown[]) => mockCreateItem(...args),
      uploadPhoto: (...args: unknown[]) => mockUploadPhoto(...args),
      identifyImages: (...args: unknown[]) => mockIdentifyImages(...args),
    },
  };
});

vi.mock("../lib/imageUtils", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/imageUtils")>();
  return {
    ...actual,
    normalizeImageFileForUpload: vi.fn(async (file: File) => file),
    convertHeicToJpegResult: vi.fn(async (file: File) => ({ ok: true, file })),
  };
});

vi.mock("../lib/autoCrop", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/autoCrop")>();
  return {
    ...actual,
    autoCropImageFile: vi.fn(async (file: File) => ({
      file,
      cropped: false,
      aspectRatio: 1,
      centerOffset: { x: 0, y: 0 },
    })),
  };
});

import { ScanAddPage } from "../pages/ScanAddPage";

describe("Change 3: morphology & cameraMetrics", () => {
  it("computes O(N) medianByteHistogram accurately", () => {
    const data = new Uint8Array([10, 200, 30, 50, 40]);
    expect(medianByteHistogram(data)).toBe(40);
    expect(medianByteHistogram(new Uint8Array())).toBe(0);
  });

  it("performs morphological dilate, erode, hole-fill, and connected component extraction", () => {
    // 5x5 grid with a 3x3 ring having a center hole at (2,2)
    const w = 5;
    const h = 5;
    const mask = new Uint8Array(w * h);
    for (let y = 1; y <= 3; y++) {
      for (let x = 1; x <= 3; x++) {
        if (x === 2 && y === 2) continue;
        mask[y * w + x] = 1;
      }
    }
    const filled = fillMaskHoles(mask, w, h);
    expect(filled[2 * w + 2]).toBe(1);

    const eroded = erodeMask(filled, w, h, 1);
    expect(eroded[2 * w + 2]).toBe(1);
    expect(eroded[1 * w + 1]).toBe(0);

    const dilated = dilateMask(eroded, w, h, 1);
    expect(dilated[1 * w + 1]).toBe(1);

    const comps = extractComponents2D(filled, w, h, 5);
    expect(comps).toHaveLength(1);
    expect(comps[0].area).toBe(9);
  });

  it("evaluates frame metrics with portrait containerAspect without distortion", () => {
    const w = 90;
    const h = 120;
    const luma = new Float32Array(w * h);
    const rgba = new Uint8ClampedArray(w * h * 4);
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const pIdx = y * w + x;
        const idx = pIdx * 4;
        const inSubject = x >= 25 && x < 65 && y >= 25 && y < 95;
        const val = inSubject ? 210 : 25;
        luma[pIdx] = val;
        rgba[idx] = val;
        rgba[idx + 1] = val;
        rgba[idx + 2] = val;
        rgba[idx + 3] = 255;
      }
    }
    const metrics = evaluateFrameMetrics(luma, null, w, h, 1, rgba, null, 0.75);
    expect(metrics.hasSubject).toBe(true);
    expect(metrics.meanLuma).toBeGreaterThan(20);
  });
});

describe("Change 3: imageUtils upload security & iOS caps", () => {
  it("exports expected iOS canvas and upload safety limits", () => {
    expect(MAX_CANVAS_AREA).toBe(16_000_000);
    expect(MAX_UPLOAD_FILE_BYTES).toBe(10 * 1024 * 1024);
    expect(MAX_VISION_FILES).toBe(4);
  });

  it("rejects 0-byte files, SVG payloads, and unknown magic bytes, while accepting JPEG/PNG", async () => {
    const empty = new File([], "empty.jpg", { type: "image/jpeg" });
    expect(await validateImageMagicBytes(empty)).toBe(false);

    const svg = new File(['<svg xmlns="http://www.w3.org/2000/svg"></svg>'], "xss.svg", {
      type: "image/svg+xml",
    });
    expect(await validateImageMagicBytes(svg)).toBe(false);

    const fakeJpg = new File(["not-an-image-at-all"], "fake.jpg", { type: "image/jpeg" });
    expect(await validateImageMagicBytes(fakeJpg)).toBe(false);

    const validJpg = new File([new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0x00])], "ok.jpg", {
      type: "image/jpeg",
    });
    expect(await validateImageMagicBytes(validJpg)).toBe(true);

    const validPng = new File(
      [new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])],
      "ok.png",
      { type: "image/png" },
    );
    expect(await validateImageMagicBytes(validPng)).toBe(true);
  });
});

describe("Change 3: ScanAddPage viewer gating & idempotent retry", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    if (!URL.createObjectURL) {
      URL.createObjectURL = vi.fn(() => "blob:mock-url");
    } else {
      vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:mock-url");
    }
    URL.revokeObjectURL = vi.fn();
  });

  it("ignores global paste events when workspace role is VIEWER", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <WorkspaceProvider
            value={{ id: "ws-1", name: "Test Vault", slug: "test", default_currency: "USD", role: "VIEWER" }}
          >
            <ScanAddPage />
          </WorkspaceProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const jpegFile = new File([new Uint8Array([0xff, 0xd8, 0xff, 0xe0])], "coin.jpg", {
      type: "image/jpeg",
    });
    fireEvent.paste(window, {
      clipboardData: {
        items: [{ type: "image/jpeg", getAsFile: () => jpegFile }],
        files: [jpegFile],
      },
    });

    await waitFor(() => {
      expect(screen.queryByText("coin.jpg")).toBeNull();
    });
  });

  it("does not duplicate item creation when retrying after a failed photo upload", async () => {
    mockIdentifyImages.mockResolvedValue({
      candidate: { category: "COIN", title: "1921 Morgan Dollar" },
      verification_status: "VERIFIED",
      verification_warnings: [],
    });
    mockCreateItem.mockResolvedValue({ id: "item-123", appraisal_job_id: null });
    mockUploadPhoto
      .mockResolvedValueOnce({ id: "photo-1" })
      .mockRejectedValueOnce(new Error("Transient network error"))
      .mockResolvedValueOnce({ id: "photo-2" });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { container } = render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <WorkspaceProvider
            value={{ id: "ws-1", name: "Test Vault", slug: "test", default_currency: "USD", role: "OWNER" }}
          >
            <ScanAddPage />
          </WorkspaceProvider>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const jpegFile = new File([new Uint8Array([0xff, 0xd8, 0xff, 0xe0])], "front.jpg", {
      type: "image/jpeg",
    });
    const backFile = new File([new Uint8Array([0xff, 0xd8, 0xff, 0xe0])], "back.jpg", {
      type: "image/jpeg",
    });
    const fileInput = container.querySelector('input[type="file"][multiple]') as HTMLInputElement;
    fireEvent.change(fileInput, { target: { files: [jpegFile, backFile] } });

    const saveBtn = await screen.findByRole("button", { name: /Save Item to Vault/i });
    fireEvent.click(saveBtn);

    await screen.findByText(/Transient network error/i);
    expect(mockCreateItem).toHaveBeenCalledTimes(1);
    expect(mockUploadPhoto).toHaveBeenCalledTimes(2);

    fireEvent.click(screen.getByRole("button", { name: /Save Item to Vault/i }));
    await waitFor(() => {
      expect(mockUploadPhoto).toHaveBeenCalledTimes(3);
    });
    expect(mockCreateItem).toHaveBeenCalledTimes(1);
  });
});
