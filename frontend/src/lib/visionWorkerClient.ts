import { detectSubjectInRgba } from "./autoCrop";
import { evaluateFrameMetrics, type FrameMetricsResult, type SubjectBox } from "./cameraMetrics";
import type { VisionWorkerRequest, VisionWorkerResponse } from "./vision.worker";

let workerInstance: Worker | null = null;
let nextRequestId = 1;
const pending = new Map<
  number,
  {
    resolve: (val: unknown) => void;
    reject: (err: Error) => void;
    timer: number;
  }
>();

function resetWorker(reason?: string) {
  if (workerInstance) {
    try {
      workerInstance.terminate();
    } catch {
      // ignore
    }
    workerInstance = null;
  }
  for (const [, entry] of pending) {
    window.clearTimeout(entry.timer);
    entry.reject(new Error(reason || "Vision worker terminated"));
  }
  pending.clear();
}

function getOrCreateWorker(): Worker | null {
  // Callers only reach this after confirming `Worker` exists (browser context).
  if (!workerInstance) {
    try {
      workerInstance = new Worker(new URL("./vision.worker.ts", import.meta.url), {
        type: "module",
      });
      workerInstance.onmessage = (event: MessageEvent<VisionWorkerResponse>) => {
        const msg = event.data;
        const entry = pending.get(msg.id);
        if (!entry) return;
        pending.delete(msg.id);
        window.clearTimeout(entry.timer);
        if (msg.ok) {
          entry.resolve(msg.result);
        } else {
          entry.reject(new Error(msg.error));
        }
      };
      workerInstance.onerror = () => {
        resetWorker("Vision worker crashed");
      };
    } catch {
      return null;
    }
  }
  return workerInstance;
}

type VisionWorkerPayload = VisionWorkerRequest extends infer R
  ? R extends VisionWorkerRequest
    ? Omit<R, "id">
    : never
  : never;

function postWithTimeout<T>(
  msg: VisionWorkerPayload,
  transfer: Transferable[] = [],
  timeoutMs = 1500
): Promise<T> {
  const worker = getOrCreateWorker();
  if (!worker) {
    return Promise.reject(new Error("Worker unavailable"));
  }
  const id = nextRequestId++;
  return new Promise<T>((resolve, reject) => {
    const timer = window.setTimeout(() => {
      pending.delete(id);
      resetWorker("Vision worker timed out");
      reject(new Error("Vision worker timed out"));
    }, timeoutMs);
    pending.set(id, {
      resolve: resolve as (val: unknown) => void,
      reject,
      timer,
    });
    worker.postMessage({ ...msg, id } as VisionWorkerRequest, transfer);
  });
}

export async function evaluateFrameMetricsOffThread(
  luma: Float32Array,
  prevLuma: Float32Array | null,
  width: number,
  height: number,
  currentZoom: number,
  rgbaData?: Uint8ClampedArray | null,
  prevSubjectBox?: SubjectBox | null,
  containerAspect?: number
): Promise<FrameMetricsResult> {
  if (typeof Worker === "undefined") {
    return evaluateFrameMetrics(
      luma,
      prevLuma,
      width,
      height,
      currentZoom,
      rgbaData,
      prevSubjectBox,
      containerAspect
    );
  }
  try {
    const lumaCopy = new Float32Array(luma);
    const prevCopy = prevLuma ? new Float32Array(prevLuma) : null;
    const rgbaCopy = rgbaData ? new Uint8ClampedArray(rgbaData) : null;
    const transfer: Transferable[] = [lumaCopy.buffer];
    if (prevCopy) transfer.push(prevCopy.buffer);
    if (rgbaCopy) transfer.push(rgbaCopy.buffer);
    return await postWithTimeout<FrameMetricsResult>(
      {
        type: "evaluateFrame",
        luma: lumaCopy,
        prevLuma: prevCopy,
        width,
        height,
        currentZoom,
        rgbaData: rgbaCopy,
        prevSubjectBox,
        containerAspect,
      },
      transfer
    );
  } catch {
    return evaluateFrameMetrics(
      luma,
      prevLuma,
      width,
      height,
      currentZoom,
      rgbaData,
      prevSubjectBox,
      containerAspect
    );
  }
}

export async function detectSubjectInRgbaOffThread(
  rgba: Uint8ClampedArray,
  width: number,
  height: number
): Promise<ReturnType<typeof detectSubjectInRgba>> {
  if (typeof Worker === "undefined") {
    return detectSubjectInRgba(rgba, width, height);
  }
  try {
    const rgbaCopy = new Uint8ClampedArray(rgba);
    return await postWithTimeout<ReturnType<typeof detectSubjectInRgba>>(
      {
        type: "detectSubject",
        rgba: rgbaCopy,
        width,
        height,
      },
      [rgbaCopy.buffer]
    );
  } catch {
    return detectSubjectInRgba(rgba, width, height);
  }
}

export async function scanBarcodeOffThread(
  rgba: Uint8ClampedArray,
  width: number,
  height: number
): Promise<string | null> {
  if (typeof Worker === "undefined") {
    try {
      const mod = await import("jsqr");
      const decoded = mod.default(rgba, width, height);
      return decoded?.data ? decoded.data.trim() : null;
    } catch {
      return null;
    }
  }
  try {
    const rgbaCopy = new Uint8ClampedArray(rgba);
    return await postWithTimeout<string | null>(
      {
        type: "scanBarcode",
        rgba: rgbaCopy,
        width,
        height,
      },
      [rgbaCopy.buffer],
      1000
    );
  } catch {
    return null;
  }
}
