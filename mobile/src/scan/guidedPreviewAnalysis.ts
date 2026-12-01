/**
 * Interim Guided preview analysis (OpenSpec design §2 JS prototype).
 * Decodes a low-res JPEG still and runs the shared cameraMetrics detector.
 */

import { decode as decodeJpeg } from 'jpeg-js';
import {
  computeSharpnessScore,
  evaluateFrameMetrics,
  type DetectedShape,
} from './cameraMetrics';
import { preferOuterCardBox, type GuidedFrameSample, type ScanShapeMode, type SubjectBox } from './guidedLock';
import { emptyGuidedSample } from './guidedAnalyzer';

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

function shapeConfidenceForMode(detected: DetectedShape, mode: ScanShapeMode): number {
  if (detected === mode) return 0.92;
  // Card/slab are both tall rects — soft match
  if ((mode === 'card' || mode === 'slab') && (detected === 'card' || detected === 'slab')) {
    return 0.72;
  }
  return 0.35;
}

/**
 * Convert a JPEG base64 still into a Guided lock sample for the active mode.
 */
export function analyzeJpegBase64ToGuidedSample(
  base64: string,
  mode: ScanShapeMode,
  prevLuma: Float32Array | null = null,
  timestampMs = Date.now()
): { sample: GuidedFrameSample; luma: Float32Array } {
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
  const sharpness = Math.max(0, Math.min(1, sharpRaw / 90));
  const meanLuma01 = Math.max(0, Math.min(1, metrics.meanLuma / 255));

  if (!metrics.hasSubject || !metrics.subjectBox) {
    return {
      sample: {
        ...emptyGuidedSample(timestampMs),
        luma: meanLuma01,
        sharpness,
        glareFraction: metrics.glareRatio,
      },
      luma,
    };
  }

  const sb = metrics.subjectBox;
  let box: SubjectBox = {
    x: sb.x,
    y: sb.y,
    width: sb.width,
    height: sb.height,
  };

  if (mode === 'card' || mode === 'slab') {
    const preferred = preferOuterCardBox([{ ...box, confidence: sb.confidence }]);
    if (preferred) box = preferred;
  }

  return {
    sample: {
      timestampMs,
      box,
      shapeConfidence: shapeConfidenceForMode(metrics.detectedShape, mode),
      sharpness: metrics.quality.isGood ? Math.max(sharpness, 0.35) : sharpness,
      luma: meanLuma01,
      glareFraction: metrics.glareRatio,
    },
    luma,
  };
}
