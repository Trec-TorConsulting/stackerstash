import { fireEvent, render, renderHook, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "../lib/api";
import { clearOfflineCache, enqueueScanOutbox, listScanOutbox } from "../lib/offlineCache";
import { replayScanOutbox, type ExtendedScanOutboxEntry } from "../lib/scanOutboxReplay";
import { computeTiltFromBetaGamma, useDeviceLevel } from "../hooks/useDeviceLevel";
import { GuidedCameraModal } from "../components/GuidedCameraModal";
import { ScanAddPage } from "../pages/ScanAddPage";
import { ItemPhotosPanel } from "../components/item/ItemPhotosPanel";

const mockScanBarcode = vi.hoisted(() => vi.fn(async () => null as string | null));
vi.mock("../lib/visionWorkerClient", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/visionWorkerClient")>();
  return {
    ...actual,
    evaluateFrameMetricsOffThread: vi.fn(async () => ({
      hasSubject: false,
      subjectBox: null,
      framingState: "none",
      detectedShape: "coin",
      quality: { label: "Place item", tone: "warn", isGood: false },
      hasGlare: false,
      hotspotFraction: 0,
      meanLuma: 120,
      innerLuma: 120,
      meanEdge: 5,
      innerEdge: 5,
      isSteady: false,
      ringEdge: 2,
      glareRatio: 0,
      meanFrameDiff: 0,
      recommendedZoom: 1,
    })),
    scanBarcodeOffThread: (...args: unknown[]) => mockScanBarcode(...(args as [])),
  };
});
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

describe("API-first parity helpers (outbox replay & device level)", () => {
  beforeEach(async () => {
    vi.restoreAllMocks();
    await clearOfflineCache();
  });

  it("replays queued offline scans in canonical 3-step order without duplicating uploaded photos", async () => {
    const order: string[] = [];
    vi.spyOn(api, "createItem").mockImplementation(async (payload) => {
      order.push(`create:${String(payload.auto_appraise)}`);
      return { id: "queued-item-1" } as never;
    });
    vi.spyOn(api, "uploadPhoto").mockImplementation(async (_id, _f, label, _p, opts) => {
      order.push(`upload:${label}:key=${opts?.idempotencyKey}:hint=${opts?.shapeHint}`);
      return { id: `photo-${label}` } as never;
    });
    vi.spyOn(api, "appraiseItem").mockImplementation(async (id) => {
      order.push(`appraise:${id}`);
      return { id: "job-1", status: "PENDING" } as never;
    });

    const entry: ExtendedScanOutboxEntry = {
      id: "ob-1",
      workspaceId: "ws-1",
      idempotencyKey: "ob-1",
      payload: { title: "1921 Morgan Dollar", category: "COIN" },
      createdAt: new Date().toISOString(),
      photos: [
        {
          blob: new Blob(["rev"], { type: "image/jpeg" }),
          filename: "rev.jpg",
          label: "REVERSE",
          isPrimary: false,
          shapeHint: "coin",
          autoCrop: true,
          idempotencyKey: "k-rev",
        },
        {
          blob: new Blob(["obv"], { type: "image/jpeg" }),
          filename: "obv.jpg",
          label: "OBVERSE",
          isPrimary: true,
          shapeHint: "coin",
          autoCrop: true,
          idempotencyKey: "k-obv",
        },
      ],
    };
    await enqueueScanOutbox(entry);
    const res = await replayScanOutbox("ws-1");
    expect(res.synced).toBe(1);
    expect(res.remaining).toBe(0);
    expect(order).toEqual([
      "create:false",
      "upload:OBVERSE:key=k-obv:hint=coin",
      "upload:REVERSE:key=k-rev:hint=coin",
      "appraise:queued-item-1",
    ]);
    expect(await listScanOutbox("ws-1")).toHaveLength(0);
  });

  it("resumes partial outbox entries skipping already-created item and uploaded OBVERSE", async () => {
    const createSpy = vi.spyOn(api, "createItem");
    const uploadSpy = vi.spyOn(api, "uploadPhoto").mockResolvedValue({ id: "p-rev" } as never);
    const appraiseSpy = vi.spyOn(api, "appraiseItem").mockResolvedValue({ id: "j-2" } as never);

    await enqueueScanOutbox({
      id: "ob-partial",
      workspaceId: "ws-1",
      idempotencyKey: "ob-partial",
      payload: { title: "Partial Item" },
      createdAt: new Date().toISOString(),
      createdItemId: "existing-id-1",
      photos: [
        {
          blob: new Blob(["o"]),
          filename: "o.jpg",
          label: "OBVERSE",
          isPrimary: true,
          autoCrop: true,
          idempotencyKey: "k-o",
          uploaded: true,
        },
        {
          blob: new Blob(["r"]),
          filename: "r.jpg",
          label: "REVERSE",
          isPrimary: false,
          autoCrop: true,
          idempotencyKey: "k-r",
          uploaded: false,
        },
      ],
    } as ExtendedScanOutboxEntry);

    const res = await replayScanOutbox("ws-1");
    expect(res.synced).toBe(1);
    expect(createSpy).not.toHaveBeenCalled();
    expect(uploadSpy).toHaveBeenCalledTimes(1);
    expect(uploadSpy).toHaveBeenCalledWith(
      "existing-id-1",
      expect.any(File),
      "REVERSE",
      false,
      expect.objectContaining({ idempotencyKey: "k-r" }),
    );
    expect(appraiseSpy).toHaveBeenCalledWith("existing-id-1");
  });

  it("omits overhead level indicator cleanly on desktop pointers and computes tilt accurately", () => {
    expect(computeTiltFromBetaGamma(1, 2)).toEqual({ tiltDeg: 2, isLevel: true, hint: "Level" });
    expect(computeTiltFromBetaGamma(10, 0).isLevel).toBe(false);
    const { result } = renderHook(() => useDeviceLevel(true));
    expect(result.current.available).toBe(false);
  });

  it("scans slab barcodes via fallback worker and resolves through api.parseCode", async () => {
    mockScanBarcode.mockResolvedValue("https://www.ngccoin.com/certlookup/6255905-034/");
    const parseSpy = vi.spyOn(api, "parseCode").mockResolvedValue({
      parsed: {
        grading_service: "NGC",
        cert_number: "6255905-034",
        barcode_format: "URL",
        candidate_services: ["NGC"],
        verification_url: "https://www.ngccoin.com/certlookup/6255905-034/",
      },
    });
    const track = {
      stop: vi.fn(),
      readyState: "live",
      onended: null,
      getCapabilities: vi.fn(() => ({})),
      applyConstraints: vi.fn().mockResolvedValue(undefined),
    };
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: {
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: () => [track],
          getVideoTracks: () => [track],
        }),
      },
    });
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(
      (() => ({
        drawImage: vi.fn(),
        getImageData: vi.fn(() => ({ data: new Uint8ClampedArray(160 * 120 * 4).fill(128) })),
      })) as unknown as typeof HTMLCanvasElement.prototype.getContext,
    );
    vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
    vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});

    render(<GuidedCameraModal open onClose={vi.fn()} onComplete={vi.fn()} />);
    await waitFor(() => expect(screen.getByRole("button", { name: /Capture Front/i })).toBeEnabled());
    const video = document.querySelector("video") as HTMLVideoElement;
    Object.defineProperty(video, "readyState", { configurable: true, value: 4 });
    Object.defineProperty(video, "videoWidth", { configurable: true, value: 640 });
    Object.defineProperty(video, "videoHeight", { configurable: true, value: 480 });

    expect(await screen.findByTestId("detected-cert-chip", {}, { timeout: 3000 })).toHaveTextContent(
      "NGC #6255905-034",
    );
    expect(parseSpy).toHaveBeenCalledWith("https://www.ngccoin.com/certlookup/6255905-034/", "SLAB");
  });

  it("exposes in-place Crop button in ItemPhotosPanel", () => {
    const onCrop = vi.fn();
    render(
      <ItemPhotosPanel
        item={{ id: "i1", title: "Morgan", photos: [{ id: "p1", label: "REVERSE", url: "https://x.test/r.png", is_primary: false }] } as never}
        activePhoto={{ id: "p1", label: "REVERSE", url: "https://x.test/r.png", is_primary: false } as never}
        displayUrl="https://x.test/r.png"
        aspectClass="aspect-square"
        canEdit
        isOnline
        isRotating={false}
        uploadLabel="AUTO"
        onSelectPhoto={vi.fn()}
        onOpenLightbox={vi.fn()}
        onCropPhoto={onCrop}
        onRotatePhoto={vi.fn()}
        onSetPrimaryPhoto={vi.fn()}
        onRequestDeletePhoto={vi.fn()}
        onAddPhoto={vi.fn()}
        onUploadLabelChange={vi.fn()}
        onRefreshUrl={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Crop photo" }));
    expect(onCrop).toHaveBeenCalledWith("p1");
  });

  it("supports Save & Scan Next on ScanAddPage without navigating away", async () => {
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:scan");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
    vi.spyOn(api, "getContainers").mockResolvedValue([]);
    vi.spyOn(api, "getBillingStatus").mockResolvedValue({} as never);
    vi.spyOn(api, "getCredentials").mockResolvedValue([]);
    vi.spyOn(api, "createItem").mockResolvedValue({ id: "saved-next-1" } as never);
    vi.spyOn(api, "uploadPhoto").mockResolvedValue({ id: "p-next" } as never);
    vi.spyOn(api, "appraiseItem").mockResolvedValue({ id: "j-next", status: "PENDING" } as never);
    vi.spyOn(api, "identifyImages").mockResolvedValue({
      job_id: "j1",
      provider_used: "mock",
      warning: null,
      candidate: { title: "1921 Morgan Dollar", category: "COIN" } as never,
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
    await waitFor(() => expect(api.identifyImages).toHaveBeenCalled());
    fireEvent.click(await screen.findByRole("button", { name: /Save & Scan Next/i }));

    await waitFor(() => expect(api.createItem).toHaveBeenCalled());
    await waitFor(() => expect(api.appraiseItem).toHaveBeenCalledWith("saved-next-1"));
    expect(await screen.findByRole("dialog", { name: /Guided Camera Capture/i })).toBeInTheDocument();
  });
});
