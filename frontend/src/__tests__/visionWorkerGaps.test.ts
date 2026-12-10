import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { registerEdgeSegmenter, type SubjectSegmenter } from "../lib/segmenter";

type Handler = (event: MessageEvent) => void;

function send(data: Record<string, unknown>) {
  const handler = (self as unknown as { onmessage: Handler | null }).onmessage;
  if (!handler) throw new Error("vision worker did not install a message handler");
  handler({ data } as MessageEvent);
}

function spyPost() {
  return vi.spyOn(self, "postMessage").mockImplementation(() => {});
}

function edgeMask(): SubjectSegmenter {
  return {
    name: "edge",
    isAvailable: () => true,
    segment: () => ({
      mask: new Uint8Array(64).map((_, i) => {
        const x = i % 8;
        const y = Math.floor(i / 8);
        return x >= 2 && x <= 5 && y >= 2 && y <= 5 ? 255 : 0;
      }),
      width: 8,
      height: 8,
      confidence: 0.9,
      latencyMs: 1,
    }),
  };
}

beforeAll(async () => {
  await import("../lib/vision.worker");
});

afterEach(() => {
  registerEdgeSegmenter(null);
  vi.restoreAllMocks();
});

describe("vision worker", () => {
  it("replaces the frame subject with the smoothed edge-segmenter box when one is found", () => {
    const postMessage = spyPost();
    registerEdgeSegmenter(edgeMask());
    send({
      id: 11,
      type: "evaluateFrame",
      luma: new Float32Array(64).fill(128),
      prevLuma: null,
      width: 8,
      height: 8,
      currentZoom: 1,
      rgbaData: null,
      prevSubjectBox: null,
      containerAspect: 1,
    });
    expect(postMessage).toHaveBeenCalledWith(
      expect.objectContaining({
        id: 11,
        ok: true,
        result: expect.objectContaining({ hasSubject: true, subjectBox: expect.any(Object) }),
      }),
    );
  });

  it("keeps the metrics result when no edge segmenter is registered", () => {
    const postMessage = spyPost();
    send({
      id: 12,
      type: "evaluateFrame",
      luma: new Float32Array(64).fill(128),
      prevLuma: null,
      width: 8,
      height: 8,
      currentZoom: 1,
      rgbaData: null,
      prevSubjectBox: null,
    });
    expect(postMessage).toHaveBeenCalledWith(expect.objectContaining({ id: 12, ok: true }));
  });

  it("reports a failure back to the caller instead of throwing inside the worker", () => {
    const postMessage = spyPost();
    send({
      id: 13,
      type: "evaluateFrame",
      luma: undefined,
      prevLuma: null,
      width: 8,
      height: 8,
      currentZoom: 1,
    });
    expect(postMessage).toHaveBeenCalledWith({
      id: 13,
      ok: false,
      error: expect.any(String),
    });
  });

  it("detects a subject in an RGBA frame", () => {
    const postMessage = spyPost();
    send({
      id: 14,
      type: "detectSubject",
      rgba: new Uint8ClampedArray(16 * 16 * 4).fill(255),
      width: 16,
      height: 16,
    });
    expect(postMessage).toHaveBeenCalledWith(expect.objectContaining({ id: 14, ok: true }));
  });
});
