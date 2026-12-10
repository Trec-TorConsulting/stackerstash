import type { DetectedShape, SubjectBox } from './cameraMetrics';

export interface SubjectSegmentationMask {
  mask: Uint8Array;
  width: number;
  height: number;
  confidence: number;
  latencyMs: number;
}

export interface SegmenterInput {
  luma: Float32Array;
  width: number;
  height: number;
  rgbaData?: Uint8ClampedArray | null;
}

export interface SubjectSegmenter {
  readonly name: string;
  isAvailable(): boolean;
  segment(input: SegmenterInput): SubjectSegmentationMask | null;
}

export const EDGE_SEGMENTER_MAX_LATENCY_MS = 50;
export const EDGE_SEGMENTER_MAX_SLOW_STREAK = 3;
const MIN_CONFIDENCE = 0.45;

/**
 * Disable heavy WASM/WebGL segmentation on memory-constrained iOS Safari tabs
 * to preserve the 16.7MP canvas safety budget.
 */
export function isMemoryConstrainedWebBrowser(userAgent?: string): boolean {
  const ua =
    userAgent ?? (typeof navigator !== 'undefined' ? navigator.userAgent : '');
  return /iP(hone|ad|od)/i.test(ua) && /WebKit/i.test(ua) && !/CriOS|FxiOS/i.test(ua);
}

function classifyMaskShape(physicalAspect: number): DetectedShape {
  const minRatio = Math.min(physicalAspect, 1 / Math.max(0.01, physicalAspect));
  if (minRatio >= 0.82) return 'coin';
  if (physicalAspect > 1.25) return 'note';
  if (physicalAspect >= 0.64 && physicalAspect <= 0.78) return 'card';
  return 'slab';
}

export function maskToSubjectBox(
  result: SubjectSegmentationMask,
  frameAspect = 4 / 3,
): SubjectBox | null {
  const { mask, width, height, confidence } = result;
  if (confidence < MIN_CONFIDENCE || width < 8 || height < 8 || mask.length < width * height) {
    return null;
  }

  let minX = width;
  let minY = height;
  let maxX = -1;
  let maxY = -1;
  let fgCount = 0;

  for (let y = 0; y < height; y += 1) {
    const row = y * width;
    for (let x = 0; x < width; x += 1) {
      if (mask[row + x] > 0) {
        fgCount += 1;
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }

  const total = width * height;
  const fillFraction = fgCount / total;
  if (maxX < minX || fillFraction < 0.02 || fillFraction > 0.94) {
    return null;
  }

  const x = minX / width;
  const y = minY / height;
  const boxW = (maxX - minX + 1) / width;
  const boxH = (maxY - minY + 1) / height;
  const physicalAspect = (boxW * frameAspect) / Math.max(0.01, boxH);

  return {
    x,
    y,
    width: boxW,
    height: boxH,
    centerX: x + boxW / 2,
    centerY: y + boxH / 2,
    areaRatio: boxW * boxH,
    physicalAspect,
    shape: classifyMaskShape(physicalAspect),
    confidence,
  };
}

export class EdgeSegmenterOrchestrator {
  private slowStreak = 0;
  private tripped = false;

  constructor(
    private readonly provider: SubjectSegmenter | null,
    private readonly maxLatencyMs = EDGE_SEGMENTER_MAX_LATENCY_MS,
    private readonly maxSlowStreak = EDGE_SEGMENTER_MAX_SLOW_STREAK,
  ) {}

  isFallbackTripped(): boolean {
    return (
      this.tripped ||
      !this.provider ||
      !this.provider.isAvailable() ||
      isMemoryConstrainedWebBrowser()
    );
  }

  reset(): void {
    this.slowStreak = 0;
    this.tripped = false;
  }

  detect(input: SegmenterInput, frameAspect = 4 / 3): SubjectBox | null {
    if (this.isFallbackTripped() || !this.provider) return null;
    try {
      const res = this.provider.segment(input);
      if (!res) return null;
      if (res.latencyMs > this.maxLatencyMs) {
        this.slowStreak += 1;
        if (this.slowStreak >= this.maxSlowStreak) {
          this.tripped = true;
        }
        return null;
      }
      this.slowStreak = 0;
      return maskToSubjectBox(res, frameAspect);
    } catch {
      this.tripped = true;
      return null;
    }
  }
}

let activeOrchestrator: EdgeSegmenterOrchestrator | null = null;

export function registerEdgeSegmenter(provider: SubjectSegmenter | null): void {
  activeOrchestrator = provider ? new EdgeSegmenterOrchestrator(provider) : null;
}

export function getActiveEdgeSegmenter(): EdgeSegmenterOrchestrator | null {
  return activeOrchestrator;
}
