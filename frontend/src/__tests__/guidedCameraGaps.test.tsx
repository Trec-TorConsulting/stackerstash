import { act, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GuidedCameraModal } from "../components/GuidedCameraModal";

const mockEval = vi.hoisted(() => vi.fn());
vi.mock("../lib/visionWorkerClient", () => ({
  evaluateFrameMetricsOffThread: (...args: unknown[]) => mockEval(...args),
  detectSubjectInRgbaOffThread: vi.fn(),
}));

type FakeTrack = MediaStreamTrack & { onended: (() => void) | null; readyState: string };
let track: FakeTrack;

function useStream() {
  track = {
    stop: vi.fn(),
    readyState: "live",
    onended: null,
    getCapabilities: vi.fn(() => ({})),
  } as unknown as FakeTrack;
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

function setVisibility(state: "hidden" | "visible") {
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => state });
  document.dispatchEvent(new Event("visibilitychange"));
}

beforeEach(() => {
  useStream();
  mockEval.mockReset();
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue(undefined);
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(() => {});
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(
    (() => ({
      drawImage: vi.fn(),
      getImageData: vi.fn(() => ({ data: new Uint8ClampedArray(160 * 160 * 4).fill(100) })),
    })) as unknown as typeof HTMLCanvasElement.prototype.getContext,
  );
});
afterEach(() => {
  vi.restoreAllMocks();
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "visible" });
});

async function openReady() {
  const view = render(<GuidedCameraModal open onClose={vi.fn()} onComplete={vi.fn()} />);
  await waitFor(() => expect(screen.getByRole("button", { name: /Capture Front/i })).toBeEnabled());
  return view;
}

describe("GuidedCameraModal stream lifecycle", () => {
  it("reports an interrupted stream", async () => {
    await openReady();
    act(() => track.onended!());
    expect(await screen.findByText(/Camera stream interrupted/)).toBeInTheDocument();
  });

  it("pauses when hidden, resumes when visible, and flags ended streams", async () => {
    await openReady();
    const pause = HTMLMediaElement.prototype.pause as ReturnType<typeof vi.fn>;
    const play = HTMLMediaElement.prototype.play as ReturnType<typeof vi.fn>;
    act(() => setVisibility("hidden"));
    expect(pause).toHaveBeenCalled();
    play.mockClear();
    play.mockRejectedValueOnce(new Error("autoplay blocked"));
    act(() => setVisibility("visible"));
    expect(play).toHaveBeenCalled();
    await act(async () => {});

    track.readyState = "ended";
    act(() => setVisibility("visible"));
    expect(await screen.findByText(/Camera stream paused in background/)).toBeInTheDocument();
  });

  it("ignores the spacebar when a control has focus", async () => {
    await openReady();
    const btn = screen.getByRole("button", { name: /Capture Front/i });
    const ev = new KeyboardEvent("keydown", { key: " ", code: "Space", bubbles: true, cancelable: true });
    btn.dispatchEvent(ev);
    expect(ev.defaultPrevented).toBe(false);
  });
});

describe("GuidedCameraModal live metrics loop", () => {
  it("skips overlapping evaluations and drops results from closed sessions", async () => {
    let resolveMetrics!: (v: unknown) => void;
    mockEval.mockImplementation(() => new Promise((r) => { resolveMetrics = r; }));
    const { container, rerender } = await openReady();
    const video = container.querySelector("video") as HTMLVideoElement;
    Object.defineProperty(video, "readyState", { configurable: true, value: 4 });
    Object.defineProperty(video, "videoWidth", { configurable: true, value: 640 });
    Object.defineProperty(video, "videoHeight", { configurable: true, value: 480 });

    await waitFor(() => expect(mockEval).toHaveBeenCalledTimes(1), { timeout: 2000 });
    await act(async () => {
      await new Promise((r) => setTimeout(r, 450)); // two more ticks while the first is in flight
    });
    expect(mockEval).toHaveBeenCalledTimes(1);

    rerender(<GuidedCameraModal open={false} onClose={vi.fn()} onComplete={vi.fn()} />);
    await act(async () => {
      resolveMetrics({
        subjectBox: null,
        hasSubject: false,
        framingState: "none",
        quality: { level: "poor", label: "x" },
        hasGlare: false,
        meanLuma: 100,
        meanEdge: 0,
        innerEdge: 0,
      });
    });
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
