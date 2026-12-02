import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../lib/autoCrop", () => ({ detectSubjectInRgba: vi.fn(() => ({ fallback: "subject" })) }));
vi.mock("../lib/cameraMetrics", () => ({ evaluateFrameMetrics: vi.fn(() => ({ fallback: "metrics" })) }));

class FakeWorker {
  static instances: FakeWorker[] = [];
  static throwOnConstruct = false;
  static throwOnTerminate = false;
  onmessage: ((e: { data: unknown }) => void) | null = null;
  onerror: (() => void) | null = null;
  postMessage = vi.fn();
  terminate = vi.fn(() => {
    if (FakeWorker.throwOnTerminate) throw new Error("terminate boom");
  });
  constructor() {
    if (FakeWorker.throwOnConstruct) throw new Error("no worker");
    FakeWorker.instances.push(this);
  }
}

async function loadClient() {
  vi.resetModules();
  return import("../lib/visionWorkerClient");
}
const lastWorker = () => FakeWorker.instances[FakeWorker.instances.length - 1];
const lastId = (w: FakeWorker) => (w.postMessage.mock.calls.at(-1)![0] as { id: number }).id;

beforeEach(() => {
  FakeWorker.instances = [];
  FakeWorker.throwOnConstruct = false;
  FakeWorker.throwOnTerminate = false;
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("visionWorkerClient without Worker support", () => {
  it("evaluates on the main thread", async () => {
    const client = await loadClient();
    expect(await client.evaluateFrameMetricsOffThread(new Float32Array(4), null, 2, 2, 1)).toEqual({ fallback: "metrics" });
    expect(await client.detectSubjectInRgbaOffThread(new Uint8ClampedArray(16), 2, 2)).toEqual({ fallback: "subject" });
  });
});

describe("visionWorkerClient with Worker", () => {
  beforeEach(() => vi.stubGlobal("Worker", FakeWorker));

  it("round-trips frame metrics through the worker, copying buffers and reusing the worker", async () => {
    const client = await loadClient();
    const p = client.evaluateFrameMetricsOffThread(
      new Float32Array(4),
      new Float32Array(4),
      2,
      2,
      1.5,
      new Uint8ClampedArray(16),
      null,
      0.7
    );
    const w = lastWorker();
    const [msg, transfer] = w.postMessage.mock.calls[0];
    expect(msg).toMatchObject({ type: "evaluateFrame", width: 2, currentZoom: 1.5, containerAspect: 0.7 });
    expect(transfer).toHaveLength(3);
    w.onmessage!({ data: { id: 9999, ok: true, result: "stale" } }); // unknown id ignored
    w.onmessage!({ data: { id: lastId(w), ok: true, result: { worker: true } } });
    expect(await p).toEqual({ worker: true });

    const p2 = client.evaluateFrameMetricsOffThread(new Float32Array(4), null, 2, 2, 1);
    expect(FakeWorker.instances).toHaveLength(1);
    expect(w.postMessage.mock.calls[1][1]).toHaveLength(1);
    w.onmessage!({ data: { id: lastId(w), ok: true, result: { second: true } } });
    expect(await p2).toEqual({ second: true });
  });

  it("round-trips subject detection", async () => {
    const client = await loadClient();
    const p = client.detectSubjectInRgbaOffThread(new Uint8ClampedArray(16), 2, 2);
    const w = lastWorker();
    expect(w.postMessage.mock.calls[0][0]).toMatchObject({ type: "detectSubject" });
    w.onmessage!({ data: { id: lastId(w), ok: true, result: { box: 1 } } });
    expect(await p).toEqual({ box: 1 });
  });

  it("falls back to the main thread when the worker reports an error", async () => {
    const client = await loadClient();
    const p = client.evaluateFrameMetricsOffThread(new Float32Array(4), null, 2, 2, 1);
    const w = lastWorker();
    w.onmessage!({ data: { id: lastId(w), ok: false, error: "bad frame" } });
    expect(await p).toEqual({ fallback: "metrics" });
    const p2 = client.detectSubjectInRgbaOffThread(new Uint8ClampedArray(16), 2, 2);
    w.onmessage!({ data: { id: lastId(w), ok: false, error: "bad" } });
    expect(await p2).toEqual({ fallback: "subject" });
  });

  it("times out, terminates the worker, and falls back (even if terminate throws)", async () => {
    vi.useFakeTimers();
    FakeWorker.throwOnTerminate = true;
    const client = await loadClient();
    const p = client.detectSubjectInRgbaOffThread(new Uint8ClampedArray(16), 2, 2);
    const w = lastWorker();
    await vi.advanceTimersByTimeAsync(1600);
    expect(await p).toEqual({ fallback: "subject" });
    expect(w.terminate).toHaveBeenCalled();
    // a fresh worker is created for the next request
    const p2 = client.detectSubjectInRgbaOffThread(new Uint8ClampedArray(16), 2, 2);
    expect(FakeWorker.instances).toHaveLength(2);
    await vi.advanceTimersByTimeAsync(1600);
    await p2;
  });

  it("rejects all pending requests when the worker crashes", async () => {
    const client = await loadClient();
    const a = client.evaluateFrameMetricsOffThread(new Float32Array(4), null, 2, 2, 1);
    const b = client.detectSubjectInRgbaOffThread(new Uint8ClampedArray(16), 2, 2);
    lastWorker().onerror!();
    expect(await a).toEqual({ fallback: "metrics" });
    expect(await b).toEqual({ fallback: "subject" });
    expect(lastWorker().terminate).toHaveBeenCalled();
  });

  it("falls back when the worker cannot be constructed", async () => {
    FakeWorker.throwOnConstruct = true;
    const client = await loadClient();
    expect(await client.evaluateFrameMetricsOffThread(new Float32Array(4), null, 2, 2, 1)).toEqual({ fallback: "metrics" });
    expect(await client.detectSubjectInRgbaOffThread(new Uint8ClampedArray(16), 2, 2)).toEqual({ fallback: "subject" });
  });
});

describe("vision.worker message handler", () => {
  it("handles evaluateFrame, detectSubject, unknown types, and errors", async () => {
    vi.resetModules();
    const post = vi.spyOn(self, "postMessage").mockImplementation(() => {});
    const metrics = await import("../lib/cameraMetrics");
    const crop = await import("../lib/autoCrop");
    await import("../lib/vision.worker");
    const handler = self.onmessage as unknown as (e: { data: unknown }) => void;

    handler({ data: { id: 1, type: "evaluateFrame", luma: new Float32Array(1), prevLuma: null, width: 1, height: 1, currentZoom: 1 } });
    expect(post).toHaveBeenLastCalledWith({ id: 1, ok: true, result: { fallback: "metrics" } });
    handler({ data: { id: 2, type: "detectSubject", rgba: new Uint8ClampedArray(4), width: 1, height: 1 } });
    expect(post).toHaveBeenLastCalledWith({ id: 2, ok: true, result: { fallback: "subject" } });
    post.mockClear();
    handler({ data: { id: 3, type: "other" } });
    expect(post).not.toHaveBeenCalled();

    vi.mocked(metrics.evaluateFrameMetrics).mockImplementationOnce(() => {
      throw new Error("kaput");
    });
    handler({ data: { id: 4, type: "evaluateFrame", luma: new Float32Array(1), prevLuma: null, width: 1, height: 1, currentZoom: 1 } });
    expect(post).toHaveBeenLastCalledWith({ id: 4, ok: false, error: "kaput" });
    vi.mocked(crop.detectSubjectInRgba).mockImplementationOnce(() => {
      throw "string-failure";
    });
    handler({ data: { id: 5, type: "detectSubject", rgba: new Uint8ClampedArray(4), width: 1, height: 1 } });
    expect(post).toHaveBeenLastCalledWith({ id: 5, ok: false, error: "Vision worker error" });
    post.mockRestore();
  });
});
