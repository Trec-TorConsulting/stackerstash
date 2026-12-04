/**
 * Interim Guided preview analysis (OpenSpec design §2 JS prototype).
 * Decodes a low-res JPEG still and runs the shared cameraMetrics detector.
 */

import { decode as decodeJpeg } from 'jpeg-js';
import {
  computeSharpnessScore,
  evaluateFrameMetrics,
  type DetectedShape,
  type FrameMetricsResult,
} from './cameraMetrics';
import { preferOuterCardBox, type GuidedFrameSample, type ScanShapeMode, type SubjectBox } from './guidedLock';
import { emptyGuidedSample } from './guidedAnalyzer';
import {
  evaluateSoftAssistReadiness,
  type SoftAssistReadiness,
} from './softAssistReadiness';

function base64ToUint8Array(base64: string): Uint8Array {
  const clean = base64.replace(/^data:image\/\w+;base64,/, '');
  const atobFn = globalThis.atob.bind(globalThis);
  const binary = atobFn(clean);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) out[i] = binary.charCodeAt(i);
  return out;
}

function downsampleRgba(
  src: Uint8Array,
  srcW: number,
  srcH: number,
  dstW: number,
  dstH: number
): { rgba: Uint8ClampedArray; luma: Float32Array } {
  const rgba = new Uint8ClampedArray(dstW * dstH * 4);
  const luma = new Float32Array(dstW * dstH);
  for (let y = 0; y < dstH; y++) {
    const sy = Math.min(srcH - 1, Math.floor((y / dstH) * srcH));
    for (let x = 0; x < dstW; x++) {
      const sx = Math.min(srcW - 1, Math.floor((x / dstW) * srcW));
      const si = (sy * srcW + sx) * 4;
      const di = (y * dstW + x) * 4;
      const r = src[si];
      const g = src[si + 1];
      const b = src[si + 2];
      rgba[di] = r;
      rgba[di + 1] = g;
      rgba[di + 2] = b;
      rgba[di + 3] = 255;
      luma[y * dstW + x] = 0.299 * r + 0.587 * g + 0.114 * b;
    }
  }
  return { rgba, luma };
}

function shapeConfidenceForMode(
  detected: DetectedShape,
  mode: ScanShapeMode,
  box: SubjectBox | null
): number {
  if (detected === mode) return 0.92;
  // Card/slab are both tall rects — soft match
  if ((mode === 'card' || mode === 'slab') && (detected === 'card' || detected === 'slab')) {
    return 0.72;
  }
  // Trust user-selected coin mode when the box itself is near-square
  if (mode === 'coin' && box) {
    const ratio = Math.min(box.width, box.height) / Math.max(box.width, box.height);
    if (ratio >= 0.82) return 0.85;
  }
  // Portrait box in card mode even if classifier said coin
  if ((mode === 'card' || mode === 'slab') && box && box.height >= box.width * 1.05) {
    return 0.78;
  }
  return 0.35;
}

/**
 * Convert a JPEG base64 still into a Guided lock sample.
 * When a subject is detected, shaping follows on-device `detectedShape`;
 * otherwise falls back to `mode` (typically coin) for empty-frame geometry.
 */
export function analyzeJpegBase64ToGuidedSample(
  base64: string,
  mode: ScanShapeMode,
  prevLuma: Float32Array | null = null,
  timestampMs = Date.now()
): {
  sample: GuidedFrameSample;
  luma: Float32Array;
  detectedShape: DetectedShape;
  effectiveMode: ScanShapeMode;
} {
  const decoded = decodeJpeg(base64ToUint8Array(base64), { useTArray: true });
  const sampleW = 160;
  const sampleH = 120;
  const { rgba, luma } = downsampleRgba(
    decoded.data as Uint8Array,
    decoded.width,
    decoded.height,
    sampleW,
    sampleH
  );

  const metrics = evaluateFrameMetrics(luma, prevLuma, sampleW, sampleH, 1, rgba);
  const sharpRaw = computeSharpnessScore(luma, sampleW, sampleH);
  // Downscaled stills compress edge energy — normalize generously for lock gates
  const sharpness = Math.max(0, Math.min(1, sharpRaw / 55));
  const meanLuma01 = Math.max(0, Math.min(1, metrics.meanLuma / 255));

  const detectedShape: DetectedShape = metrics.detectedShape ?? 'coin';
  // Prefer on-device detection for shaping; fall back to caller hint, then coin.
  const effectiveMode: ScanShapeMode = metrics.hasSubject ? detectedShape : mode;

  if (!metrics.hasSubject || !metrics.subjectBox) {
    return {
      sample: {
        ...emptyGuidedSample(timestampMs),
        luma: meanLuma01,
        sharpness,
        glareFraction: metrics.glareRatio,
      },
      luma,
      detectedShape: 'coin',
      effectiveMode: 'coin',
    };
  }

  const sb = metrics.subjectBox;
  let box: SubjectBox = {
    x: sb.x,
    y: sb.y,
    width: sb.width,
    height: sb.height,
  };

  if (effectiveMode === 'card' || effectiveMode === 'slab') {
    const preferred = preferOuterCardBox([{ ...box, confidence: sb.confidence }]);
    if (preferred) box = preferred;
  }

  // Coin geometry: force a square subject box from the detected center (coins are circular)
  if (effectiveMode === 'coin') {
    const side = Math.min(box.width, box.height);
    const cx = box.x + box.width / 2;
    const cy = box.y + box.height / 2;
    box = {
      x: Math.max(0, cx - side / 2),
      y: Math.max(0, cy - side / 2),
      width: side,
      height: side,
    };
  }

  return {
    sample: {
      timestampMs,
      box,
      shapeConfidence: shapeConfidenceForMode(detectedShape, effectiveMode, box),
      sharpness: metrics.quality.isGood ? Math.max(sharpness, 0.4) : Math.max(sharpness, 0.3),
      luma: meanLuma01,
      glareFraction: metrics.glareRatio,
    },
    luma,
    detectedShape,
    effectiveMode,
  };
}

/**
 * Soft-assist readiness from a downscaled still (always-on; independent of Guided autosnap).
 */
export function analyzeJpegBase64ToSoftAssist(
  base64: string,
  prevLuma: Float32Array | null = null
): { readiness: SoftAssistReadiness; metrics: FrameMetricsResult; luma: Float32Array } {
  const decoded = decodeJpeg(base64ToUint8Array(base64), { useTArray: true });
  const sampleW = 160;
  const sampleH = 120;
  const { rgba, luma } = downsampleRgba(
    decoded.data as Uint8Array,
    decoded.width,
    decoded.height,
    sampleW,
    sampleH
  );
  const metrics = evaluateFrameMetrics(luma, prevLuma, sampleW, sampleH, 1, rgba);
  const readiness = evaluateSoftAssistReadiness({
    hasSubject: metrics.hasSubject,
    framingState: metrics.framingState,
    hasGlare: metrics.hasGlare,
    meanLuma: metrics.meanLuma,
    // 3.0 clears typical phone stills once AF is on; 4.5 almost never green-lit copper.
    isSharp: Math.max(metrics.meanEdge, metrics.innerEdge * 0.75) >= 3.0,
  });
  return { readiness, metrics, luma };
}
