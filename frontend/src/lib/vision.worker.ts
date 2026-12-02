import { detectSubjectInRgba } from "./autoCrop";
import { evaluateFrameMetrics, type FrameMetricsResult, type SubjectBox } from "./cameraMetrics";

export type VisionWorkerRequest =
  | {
      id: number;
      type: "evaluateFrame";
      luma: Float32Array;
      prevLuma: Float32Array | null;
      width: number;
      height: number;
      currentZoom: number;
      rgbaData?: Uint8ClampedArray | null;
      prevSubjectBox?: SubjectBox | null;
      containerAspect?: number;
    }
  | {
      id: number;
      type: "detectSubject";
      rgba: Uint8ClampedArray;
      width: number;
      height: number;
    };

export type VisionWorkerResponse =
  | { id: number; ok: true; result: FrameMetricsResult | ReturnType<typeof detectSubjectInRgba> }
  | { id: number; ok: false; error: string };

if (typeof self !== "undefined") {
  self.onmessage = (event: MessageEvent<VisionWorkerRequest>) => {
    const msg = event.data;
    try {
      if (msg.type === "evaluateFrame") {
        const result = evaluateFrameMetrics(
          msg.luma,
          msg.prevLuma,
          msg.width,
          msg.height,
          msg.currentZoom,
          msg.rgbaData,
          msg.prevSubjectBox,
          msg.containerAspect
        );
        self.postMessage({ id: msg.id, ok: true, result } satisfies VisionWorkerResponse);
      } else if (msg.type === "detectSubject") {
        const result = detectSubjectInRgba(msg.rgba, msg.width, msg.height);
        self.postMessage({ id: msg.id, ok: true, result } satisfies VisionWorkerResponse);
      }
    } catch (err) {
      self.postMessage({
        id: msg.id,
        ok: false,
        error: err instanceof Error ? err.message : "Vision worker error",
      } satisfies VisionWorkerResponse);
    }
  };
}
