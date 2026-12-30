import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import {
  extractBrowserOnboardOcr,
  isBrowserOnboardOcrAvailable,
} from "../lib/onboardOcr";
import { ScanAddPage } from "../pages/ScanAddPage";

vi.mock("../components/ToastProvider", () => ({
  useToast: () => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }),
}));
vi.mock("../lib/workspaceContext", () => ({
  useWorkspacePermissions: () => ({
    workspace: { id: "ws-1", name: "Vault", role: "OWNER" },
    canEdit: true,
    isOwner: true,
  }),
}));
vi.mock("../lib/imageUtils", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/imageUtils")>();
  return { ...actual, normalizeImageFileForUpload: vi.fn(async (f: File) => f) };
});
vi.mock("../lib/cameraMetrics", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/cameraMetrics")>();
  return { ...actual, evaluateImageFileGlare: vi.fn(async () => ({ hasGlare: false, glareRatio: 0 })) };
});

describe("Browser onboard OCR (TextDetector) & ScanAddPage integration", () => {
  const origTextDetector = (globalThis as { TextDetector?: unknown }).TextDetector;
  const origCreateImageBitmap = globalThis.createImageBitmap;

  beforeEach(() => {
    vi.restoreAllMocks();
    delete (globalThis as { TextDetector?: unknown }).TextDetector;
  });

  afterEach(() => {
    if (origTextDetector === undefined) {
      delete (globalThis as { TextDetector?: unknown }).TextDetector;
    } else {
      (globalThis as { TextDetector?: unknown }).TextDetector = origTextDetector;
    }
    if (origCreateImageBitmap === undefined) {
      delete (globalThis as { createImageBitmap?: unknown }).createImageBitmap;
    } else {
      globalThis.createImageBitmap = origCreateImageBitmap;
    }
  });

  it("returns unavailable cleanly when TextDetector is absent or files are empty", async () => {
    expect(isBrowserOnboardOcrAvailable()).toBe(false);
    expect(await extractBrowserOnboardOcr([])).toEqual({ available: false, fullText: "" });
    expect(
      await extractBrowserOnboardOcr([new File(["a"], "a.jpg", { type: "image/jpeg" })]),
    ).toEqual({ available: false, fullText: "" });
  });

  it("extracts, deduplicates, and cleans up ImageBitmap across files", async () => {
    const closeSpy = vi.fn();
    globalThis.createImageBitmap = vi.fn(async () => ({ close: closeSpy }) as unknown as ImageBitmap);

    let callCount = 0;
    const detectMock = vi.fn(async () => {
      callCount += 1;
      if (callCount === 2) throw new Error("decode failed");
      return [
        { rawValue: "  PCGS MS65  " },
        { rawValue: "pcgs ms65" },
        { rawValue: "   " },
        { rawValue: "1921 Morgan Dollar" },
        {},
      ];
    });
    (globalThis as { TextDetector?: unknown }).TextDetector = class {
      detect = detectMock;
    };

    expect(isBrowserOnboardOcrAvailable()).toBe(true);
    const res = await extractBrowserOnboardOcr([
      new File(["1"], "1.jpg", { type: "image/jpeg" }),
      new File(["2"], "2.jpg", { type: "image/jpeg" }),
    ]);
    expect(res).toEqual({
      available: true,
      fullText: "PCGS MS65\n1921 Morgan Dollar",
    });
    expect(closeSpy).toHaveBeenCalledTimes(2);
  });

  it("works when createImageBitmap is unavailable", async () => {
    delete (globalThis as { createImageBitmap?: unknown }).createImageBitmap;
    const detectMock = vi.fn(async () => [{ rawValue: "NGC 6255905-034" }]);
    (globalThis as { TextDetector?: unknown }).TextDetector = class {
      detect = detectMock;
    };

    const file = new File(["1"], "1.jpg", { type: "image/jpeg" });
    const res = await extractBrowserOnboardOcr([file]);
    expect(res).toEqual({ available: true, fullText: "NGC 6255905-034" });
    expect(detectMock).toHaveBeenCalledWith(file);
  });

  it("sends ocr_text_hint in FormData from api.identifyImages only when non-empty", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(
        async () => new Response(JSON.stringify({ candidate: {} }), { status: 200 }),
      );

    const file = new File(["1"], "1.jpg", { type: "image/jpeg" });
    await api.identifyImages([file], undefined, "camera", "full", {
      ocrTextHint: "  PCGS MS65  ",
    });
    const sentWithHint = fetchSpy.mock.calls[0]?.[1]?.body as FormData;
    expect(sentWithHint.get("ocr_text_hint")).toBe("PCGS MS65");

    await api.identifyImages([file], undefined, "camera", "full", {
      ocrTextHint: "   ",
    });
    const sentEmpty = fetchSpy.mock.calls[1]?.[1]?.body as FormData;
    expect(sentEmpty.get("ocr_text_hint")).toBeNull();
  });

  it("runs TextDetector before api.identifyImages in ScanAddPage single and batch flows", async () => {
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:scan");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    vi.spyOn(api, "getContainers").mockResolvedValue([]);
    vi.spyOn(api, "getBillingStatus").mockResolvedValue({} as never);
    vi.spyOn(api, "getCredentials").mockResolvedValue([]);
    vi.spyOn(api, "createItem").mockResolvedValue({ id: "batch-1" } as never);
    vi.spyOn(api, "uploadPhoto").mockResolvedValue({ id: "photo-1" } as never);
    vi.spyOn(api, "appraiseItem").mockResolvedValue({ id: "job-1", status: "PENDING" } as never);

    const callOrder: string[] = [];
    delete (globalThis as { createImageBitmap?: unknown }).createImageBitmap;
    (globalThis as { TextDetector?: unknown }).TextDetector = class {
      async detect() {
        callOrder.push("ocr");
        return [{ rawValue: "ONBOARD_WEB_OCR_1921" }];
      }
    };
    const identifySpy = vi.spyOn(api, "identifyImages").mockImplementation(async () => {
      callOrder.push("ai");
      return {
        job_id: "j1",
        provider_used: "GEMINI",
        warning: null,
        candidate: { title: "1921 Morgan Dollar", category: "COIN" } as never,
      };
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <ScanAddPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const input = document.getElementById("scan-upload-input") as HTMLInputElement;
    fireEvent.change(input, {
      target: {
        files: [
          new File(["o"], "front.jpg", { type: "image/jpeg" }),
          new File(["r"], "back.jpg", { type: "image/jpeg" }),
        ],
      },
    });

    await waitFor(() =>
      expect(identifySpy).toHaveBeenCalledWith(
        expect.any(Array),
        undefined,
        "upload",
        "full",
        expect.objectContaining({ ocrTextHint: "ONBOARD_WEB_OCR_1921" }),
      ),
    );
    expect(callOrder.indexOf("ocr")).toBeGreaterThanOrEqual(0);
    expect(callOrder.indexOf("ai")).toBeGreaterThan(callOrder.indexOf("ocr"));

    // Batch mode (4 photos = 2 items)
    callOrder.length = 0;
    identifySpy.mockClear();
    fireEvent.change(input, {
      target: {
        files: [
          new File(["1"], "1.jpg", { type: "image/jpeg" }),
          new File(["2"], "2.jpg", { type: "image/jpeg" }),
          new File(["3"], "3.jpg", { type: "image/jpeg" }),
          new File(["4"], "4.jpg", { type: "image/jpeg" }),
        ],
      },
    });
    const batchBtn = await screen.findByRole("button", { name: /Catalog all/i });
    fireEvent.click(batchBtn);
    await waitFor(() =>
      expect(identifySpy).toHaveBeenCalledWith(
        expect.any(Array),
        undefined,
        "upload",
        "fast_local",
        { ocrTextHint: "ONBOARD_WEB_OCR_1921" },
      ),
    );
    expect(callOrder.indexOf("ocr")).toBeLessThan(callOrder.indexOf("ai"));
  });
});
