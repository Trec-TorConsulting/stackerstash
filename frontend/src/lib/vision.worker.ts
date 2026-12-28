import { detectSubjectInRgba } from "./autoCrop";
import {
  evaluateFrameMetrics,
  evaluateFramingState,
  smoothSubjectBox,
  type FrameMetricsResult,
  type SubjectBox,
} from "./cameraMetrics";
import { getActiveEdgeSegmenter } from "./segmenter";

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
    }
  | {
      id: number;
      type: "scanBarcode";
      rgba: Uint8ClampedArray;
      width: number;
      height: number;
    };

export type VisionWorkerResponse =
  | {
      id: number;
      ok: true;
      result: FrameMetricsResult | ReturnType<typeof detectSubjectInRgba> | string | null;
    }
  | { id: number; ok: false; error: string };

type JsQrFn = (data: Uint8ClampedArray, width: number, height: number) => { data: string } | null;
let cachedJsQr: JsQrFn | null = null;

if (typeof self !== "undefined") {
  self.onmessage = async (event: MessageEvent<VisionWorkerRequest>) => {
    const msg = event.data;
    try {
      if (msg.type === "evaluateFrame") {
        let result = evaluateFrameMetrics(
          msg.luma,
          msg.prevLuma,
          msg.width,
          msg.height,
          msg.currentZoom,
          msg.rgbaData,
          msg.prevSubjectBox,
          msg.containerAspect
        );
        const edgeRaw = getActiveEdgeSegmenter()?.detect(
          { luma: msg.luma, width: msg.width, height: msg.height, rgbaData: msg.rgbaData },
          msg.containerAspect ?? 4 / 3,
        );
        if (edgeRaw) {
          const smoothed = smoothSubjectBox(msg.prevSubjectBox ?? null, edgeRaw);
          result = {
            ...result,
            hasSubject: smoothed !== null,
            subjectBox: smoothed,
            framingState: evaluateFramingState(smoothed),
            detectedShape: smoothed?.shape ?? result.detectedShape,
          };
        }
        self.postMessage({ id: msg.id, ok: true, result } satisfies VisionWorkerResponse);
      } else if (msg.type === "detectSubject") {
        const result = detectSubjectInRgba(msg.rgba, msg.width, msg.height);
        self.postMessage({ id: msg.id, ok: true, result } satisfies VisionWorkerResponse);
      } else if (msg.type === "scanBarcode") {
        if (!cachedJsQr) {
          const mod = await import("jsqr");
          cachedJsQr = mod.default as unknown as JsQrFn;
        }
        const decoded = cachedJsQr ? cachedJsQr(msg.rgba, msg.width, msg.height) : null;
        self.postMessage({
          id: msg.id,
          ok: true,
          result: decoded?.data ? decoded.data.trim() : null,
        } satisfies VisionWorkerResponse);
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
