import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GuidedCameraModal } from "../components/GuidedCameraModal";
import { capturesAreSameSide } from "../lib/sideDifference";

const mockEval = vi.hoisted(() => vi.fn());
vi.mock("../lib/visionWorkerClient", () => ({
  evaluateFrameMetricsOffThread: (...args: unknown[]) => mockEval(...args),
  detectSubjectInRgbaOffThread: vi.fn(),
  scanBarcodeOffThread: vi.fn(async () => null),
}));
vi.mock("../lib/sideDifference", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../lib/sideDifference")>();
  return { ...actual, capturesAreSameSide: vi.fn(async () => false) };
});

const sameSide = vi.mocked(capturesAreSameSide);
const SAME_SIDE_NOTICE = "That looks like the front — flip the item over for the back";

function metrics(overrides: Record<string, unknown> = {}) {
  return {
    hasSubject: true,
    subjectBox: null,
    framingState: "locked",
    detectedShape: "coin",
    quality: { label: "Hold steady", tone: "good", isGood: true },
    hasGlare: false,
    hotspotFraction: 0,
    meanLuma: 128,
    innerLuma: 128,
    meanEdge: 10,
    innerEdge: 10,
    isSteady: true,
    ...overrides,
  };
}

function useStream(torch: boolean) {
  const track = {
    stop: vi.fn(),
    readyState: "live",
    onended: null,
    getCapabilities: vi.fn(() => (torch ? { torch: true } : {})),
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
}

const photo = () => new Blob(["jpeg"], { type: "image/jpeg" });

function stubCamera() {
  const takePhoto = vi.fn(async () => photo());
  vi.stubGlobal(
    "ImageCapture",
    vi.fn(function () {
      return { takePhoto };
    }),
  );
  vi.stubGlobal("createImageBitmap", vi.fn().mockResolvedValue({ width: 800, height: 600, close: vi.fn() }));
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:cam-preview");
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(
    (() => ({
      drawImage: vi.fn(),
      translate: vi.fn(),
      rotate: vi.fn(),
      getImageData: vi.fn(() => ({ data: new Uint8ClampedArray(160 * 160 * 4).fill(128) })),
      imageSmoothingEnabled: true,
      imageSmoothingQuality: "high",
    })) as unknown as typeof HTMLCanvasElement.prototype.getContext,
  );
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation(function (cb) {
    cb(photo());
  });
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  return takePhoto;
}

async function openCamera(onComplete = vi.fn()) {
  const view = render(<GuidedCameraModal open onClose={vi.fn()} onComplete={onComplete} />);
  await waitFor(() => expect(screen.getByRole("button", { name: /Capture Front/i })).toBeEnabled());
  // The live metrics loop only samples frames once the video reports decoded pixels.
  const video = document.querySelector("video") as HTMLVideoElement;
  Object.defineProperty(video, "readyState", { configurable: true, value: 4 });
  Object.defineProperty(video, "videoWidth", { configurable: true, value: 640 });
  Object.defineProperty(video, "videoHeight", { configurable: true, value: 480 });
  return { ...view, onComplete };
}

const torchButton = () => screen.getByRole("button", { name: "Toggle flash light" });

beforeEach(() => {
  mockEval.mockReset();
  sameSide.mockReset();
  sameSide.mockResolvedValue(false);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("GuidedCameraModal torch and same-side coverage", () => {
  it("arms auto-torch from the torch context menu, lights in the dark, and switches off on glare", async () => {
    useStream(true);
    stubCamera();
    let glare = false;
    mockEval.mockImplementation(async () =>
      metrics({ meanLuma: 20, innerLuma: 20, hasGlare: glare, hotspotFraction: glare ? 0.2 : 0 }),
    );
    await openCamera();

    expect(fireEvent.contextMenu(torchButton())).toBe(false);
    await waitFor(() => expect(torchButton()).toHaveAttribute("aria-pressed", "true"));

    glare = true;
    await waitFor(() => expect(torchButton()).toHaveAttribute("aria-pressed", "false"));
  });

  it("suggests the torch in low light without switching it on by itself", async () => {
    useStream(true);
    stubCamera();
    mockEval.mockImplementation(async () => metrics({ meanLuma: 20, innerLuma: 20 }));
    await openCamera();

    await waitFor(() => expect(torchButton()).toHaveAttribute("title", "Low light — turn on torch"));
    expect(torchButton()).toHaveAttribute("aria-pressed", "false");
  });

  it("warns when the next Back capture is the same side as the Front, in the review flow", async () => {
    useStream(false);
    const takePhoto = stubCamera();
    mockEval.mockImplementation(async () => metrics({ hasSubject: false, framingState: "none" }));
    const { onComplete } = await openCamera();

    fireEvent.click(screen.getByText("Hands-Free"));
    fireEvent.click(screen.getByRole("button", { name: "Capture Front" }));
    fireEvent.click(await screen.findByRole("button", { name: /Confirm Front/ }));

    sameSide.mockResolvedValueOnce(true);
    fireEvent.click(await screen.findByRole("button", { name: "Capture Back" }));
    fireEvent.click(await screen.findByRole("button", { name: /Confirm Back & Finish/ }));

    expect(await screen.findByText(SAME_SIDE_NOTICE)).toBeInTheDocument();
    expect(sameSide).toHaveBeenCalledWith(expect.any(File), expect.any(File), 1500);
    expect(onComplete).not.toHaveBeenCalled();
    expect(takePhoto).toHaveBeenCalledTimes(2);
  });

  it("warns when an automatic Back capture is the same side as the Front", async () => {
    useStream(false);
    stubCamera();
    let fakeNow = 1_700_000_000_000;
    const nowSpy = vi.spyOn(Date, "now").mockImplementation(() => fakeNow);
    try {
      mockEval.mockImplementation(async () =>
        metrics({
          subjectBox: { x: 0.26, y: 0.26, width: 0.48, height: 0.48 },
          innerEdge: 22,
          meanEdge: 22,
        }),
      );
      sameSide.mockResolvedValue(true);
      const { onComplete } = await openCamera();

      const autoToggle = screen.getByRole("button", { name: /Auto-Capture/ });
      if (autoToggle.textContent?.includes("Off")) fireEvent.click(autoToggle);

      expect(await screen.findByText("Front saved! Flip item for Back", {}, { timeout: 8000 })).toBeInTheDocument();
      // Advance past the golden-standard 4.0s reverse flip arm window
      fakeNow += 4500;
      expect(await screen.findByText(SAME_SIDE_NOTICE, {}, { timeout: 8000 })).toBeInTheDocument();
      expect(onComplete).not.toHaveBeenCalled();
    } finally {
      nowSpy.mockRestore();
    }
  });
});
