/**
 * Pluggable Guided frame analyzer.
 *
 * Expo Camera (SDK 58) does not expose a general frame-processor API, so the
 * default runtime path emits empty samples at ~10 Hz (never false-fires).
 * Inject samples via `pushSample` / `setSampleProvider` for tests or a future
 * Vision / Vision-Camera native bridge.
 */

import type { GuidedFrameSample, ScanShapeMode, SubjectBox } from './guidedLock';
import { preferOuterCardBox } from './guidedLock';

export type GuidedAnalyzerListener = (sample: GuidedFrameSample) => void;

export type GuidedAnalyzer = {
  start: () => void;
  stop: () => void;
  subscribe: (listener: GuidedAnalyzerListener) => () => void;
  /** Push an external sample (native Vision bridge / tests). */
  pushSample: (sample: GuidedFrameSample) => void;
  /** Replace the periodic sample provider (default: empty frame). */
  setSampleProvider: (provider: (() => GuidedFrameSample) | null) => void;
  isRunning: () => boolean;
};

export function emptyGuidedSample(timestampMs = Date.now()): GuidedFrameSample {
  return {
    timestampMs,
    box: null,
    shapeConfidence: 0,
    sharpness: 0,
    luma: 0.5,
    glareFraction: 0,
  };
}

/** Build a lock-ready synthetic sample for tests. */
export function lockReadySample(
  mode: ScanShapeMode,
  overrides: Partial<GuidedFrameSample> = {}
): GuidedFrameSample {
  const boxByMode: Record<ScanShapeMode, SubjectBox> = {
    coin: { x: 0.28, y: 0.28, width: 0.44, height: 0.44 },
    card: { x: 0.28, y: 0.18, width: 0.44, height: 0.64 },
    slab: { x: 0.3, y: 0.16, width: 0.4, height: 0.68 },
    note: { x: 0.12, y: 0.32, width: 0.76, height: 0.36 },
  };
  return {
    timestampMs: Date.now(),
    box: boxByMode[mode],
    shapeConfidence: 0.9,
    sharpness: 0.7,
    luma: 0.45,
    glareFraction: 0.05,
    ...overrides,
  };
}

/**
 * Collapse raw detected rectangles into one subject sample for the active mode.
 * Card mode prefers the outer TCG-like rect over inner text panels.
 */
export function sampleFromDetectedBoxes(
  boxes: Array<SubjectBox & { confidence?: number }>,
  mode: ScanShapeMode,
  metrics: { sharpness: number; luma: number; glareFraction?: number },
  timestampMs = Date.now()
): GuidedFrameSample {
  if (!boxes.length) {
    return emptyGuidedSample(timestampMs);
  }
  const box =
    mode === 'card' || mode === 'slab'
      ? preferOuterCardBox(boxes)
      : boxes.slice().sort((a, b) => b.width * b.height - a.width * a.height)[0];
  if (!box) return emptyGuidedSample(timestampMs);
  const conf =
    boxes.find((b) => b.x === box.x && b.y === box.y && b.width === box.width)?.confidence ?? 0.75;
  return {
    timestampMs,
    box,
    shapeConfidence: conf,
    sharpness: metrics.sharpness,
    luma: metrics.luma,
    glareFraction: metrics.glareFraction ?? 0,
  };
}

export function createGuidedAnalyzer(options?: {
  hz?: number;
  logSamples?: boolean;
  /** When true, only `pushSample` emits (no empty-tick timer). Used by stills preview analysis. */
  passive?: boolean;
}): GuidedAnalyzer {
  const hz = options?.hz ?? 10;
  const passive = Boolean(options?.passive);
  const logSamples =
    options?.logSamples ?? (typeof __DEV__ !== 'undefined' ? Boolean(__DEV__) : false);
  let running = false;
  let timer: ReturnType<typeof setInterval> | null = null;
  let provider: (() => GuidedFrameSample) | null = null;
  const listeners = new Set<GuidedAnalyzerListener>();

  const emit = (sample: GuidedFrameSample) => {
    if (logSamples && typeof console !== 'undefined') {
      console.debug(
        '[guided-analyzer]',
        sample.box
          ? `subject box=${sample.box.width.toFixed(2)}x${sample.box.height.toFixed(2)} sharp=${sample.sharpness.toFixed(2)} luma=${sample.luma.toFixed(2)}`
          : 'empty frame'
      );
    }
    listeners.forEach((fn) => {
      try {
        fn(sample);
      } catch {
        // ignore listener errors
      }
    });
  };

  const tick = () => {
    if (!running) return;
    const sample = provider ? provider() : emptyGuidedSample();
    emit(sample);
  };

  return {
    start() {
      if (running) return;
      running = true;
      if (passive) return;
      timer = setInterval(tick, Math.max(50, Math.round(1000 / hz)));
      tick();
    },
    stop() {
      running = false;
      if (timer) {
        clearInterval(timer);
        timer = null;
      }
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    pushSample(sample) {
      emit(sample);
    },
    setSampleProvider(next) {
      provider = next;
    },
    isRunning() {
      return running;
    },
  };
}
