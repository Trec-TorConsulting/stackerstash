/**
 * Pure Guided auto-snap lock state machine.
 * Progress advances only while quality gates pass; decays/resets otherwise.
 * Completion requires a short continuous lock-ready window (~300–500ms of samples),
 * not a blind multi-second timer.
 */

export type ScanShapeMode = 'coin' | 'note' | 'slab' | 'card';

/** Normalized subject box in preview coordinates (0–1). */
export type SubjectBox = {
  x: number;
  y: number;
  width: number;
  height: number;
};

export type GuidedFrameSample = {
  /** Wall-clock ms; used for steadiness deltas. */
  timestampMs: number;
  /** null / missing = empty frame (no subject). */
  box: SubjectBox | null;
  /** 0–1 confidence that geometry matches the active shape mode. */
  shapeConfidence: number;
  /** Laplacian/variance-style sharpness, typically 0–1 after normalization. */
  sharpness: number;
  /** Mean luma of subject (or frame), 0–1. */
  luma: number;
  /** Fraction of subject clipped by specular highlight, 0–1. */
  glareFraction?: number;
};

export type GuidedGateFlags = {
  presence: boolean;
  shapeFit: boolean;
  framing: boolean;
  sharpness: boolean;
  steadiness: boolean;
  exposure: boolean;
};

export type GuidedLockConfig = {
  /** Samples at this rate advance progress when lock-ready (default 10 Hz). */
  sampleHz: number;
  /** Continuous lock-ready duration required to complete (ms). */
  lockReadyMs: number;
  /** Progress decay per failed soft sample (0–1). */
  decayPerFail: number;
  /** Allow this many soft-fail samples before decaying (flicker tolerance). */
  softFailTolerance: number;
  sharpnessMin: number;
  lumaMin: number;
  lumaMax: number;
  glareMax: number;
  /** Subject fill of reticle (area ratio) bounds. */
  fillMin: number;
  fillMax: number;
  /** Max center drift (normalized) between samples for steadiness. */
  maxCenterDelta: number;
  /** Min IoU vs previous box for steadiness. */
  minIoU: number;
  shapeConfidenceMin: number;
};

export const DEFAULT_GUIDED_LOCK_CONFIG: GuidedLockConfig = {
  sampleHz: 10,
  lockReadyMs: 400,
  decayPerFail: 0.12,
  softFailTolerance: 2,
  sharpnessMin: 0.28,
  lumaMin: 0.12,
  lumaMax: 0.92,
  glareMax: 0.45,
  fillMin: 0.18,
  fillMax: 0.92,
  maxCenterDelta: 0.045,
  minIoU: 0.72,
  shapeConfidenceMin: 0.55,
};

export type GuidedLockState = {
  progress: number;
  lockReady: boolean;
  completed: boolean;
  gates: GuidedGateFlags;
  softFailStreak: number;
  previousBox: SubjectBox | null;
  guidance: string;
  suggestTorch: boolean;
  smoothedBox: SubjectBox | null;
};

export function createInitialGuidedLockState(): GuidedLockState {
  return {
    progress: 0,
    lockReady: false,
    completed: false,
    gates: {
      presence: false,
      shapeFit: false,
      framing: false,
      sharpness: false,
      steadiness: false,
      exposure: false,
    },
    softFailStreak: 0,
    previousBox: null,
    guidance: 'Center the item in the frame',
    suggestTorch: false,
    smoothedBox: null,
  };
}

function boxCenter(box: SubjectBox): { cx: number; cy: number } {
  return { cx: box.x + box.width / 2, cy: box.y + box.height / 2 };
}

function boxIoU(a: SubjectBox, b: SubjectBox): number {
  const ax2 = a.x + a.width;
  const ay2 = a.y + a.height;
  const bx2 = b.x + b.width;
  const by2 = b.y + b.height;
  const ix1 = Math.max(a.x, b.x);
  const iy1 = Math.max(a.y, b.y);
  const ix2 = Math.min(ax2, bx2);
  const iy2 = Math.min(ay2, by2);
  const iw = Math.max(0, ix2 - ix1);
  const ih = Math.max(0, iy2 - iy1);
  const inter = iw * ih;
  const union = a.width * a.height + b.width * b.height - inter;
  return union <= 0 ? 0 : inter / union;
}

function emaBox(prev: SubjectBox | null, next: SubjectBox, alpha = 0.35): SubjectBox {
  if (!prev) return next;
  return {
    x: prev.x + alpha * (next.x - prev.x),
    y: prev.y + alpha * (next.y - prev.y),
    width: prev.width + alpha * (next.width - prev.width),
    height: prev.height + alpha * (next.height - prev.height),
  };
}

function shapeAspectOk(mode: ScanShapeMode, box: SubjectBox): boolean {
  const ratio = Math.min(box.width, box.height) / Math.max(box.width, box.height);
  const portrait = box.height >= box.width * 0.98;
  switch (mode) {
    case 'coin':
      return ratio >= 0.82;
    case 'card':
      return portrait && ratio >= 0.58 && ratio <= 0.82;
    case 'slab':
      return portrait && ratio >= 0.42 && ratio <= 0.9;
    case 'note':
      return !portrait && ratio >= 0.35 && ratio <= 0.75;
    default:
      return true;
  }
}

export function evaluateGuidedGates(
  sample: GuidedFrameSample,
  mode: ScanShapeMode,
  previousBox: SubjectBox | null,
  config: GuidedLockConfig = DEFAULT_GUIDED_LOCK_CONFIG
): GuidedGateFlags {
  const presence = Boolean(sample.box && sample.box.width > 0.02 && sample.box.height > 0.02);
  if (!presence || !sample.box) {
    return {
      presence: false,
      shapeFit: false,
      framing: false,
      sharpness: false,
      steadiness: false,
      exposure: false,
    };
  }

  const box = sample.box;
  const shapeFit =
    sample.shapeConfidence >= config.shapeConfidenceMin && shapeAspectOk(mode, box);

  const fill = box.width * box.height;
  const { cx, cy } = boxCenter(box);
  const framing =
    fill >= config.fillMin &&
    fill <= config.fillMax &&
    cx >= 0.2 &&
    cx <= 0.8 &&
    cy >= 0.2 &&
    cy <= 0.8 &&
    box.x >= 0.02 &&
    box.y >= 0.02 &&
    box.x + box.width <= 0.98 &&
    box.y + box.height <= 0.98;

  const sharpness = sample.sharpness >= config.sharpnessMin;
  const glare = sample.glareFraction ?? 0;
  const exposure =
    sample.luma >= config.lumaMin && sample.luma <= config.lumaMax && glare <= config.glareMax;

  let steadiness = true;
  if (previousBox) {
    const prev = boxCenter(previousBox);
    const delta = Math.hypot(cx - prev.cx, cy - prev.cy);
    const iou = boxIoU(previousBox, box);
    steadiness = delta <= config.maxCenterDelta && iou >= config.minIoU;
  }

  return { presence, shapeFit, framing, sharpness, steadiness, exposure };
}

function allGatesPass(gates: GuidedGateFlags): boolean {
  return (
    gates.presence &&
    gates.shapeFit &&
    gates.framing &&
    gates.sharpness &&
    gates.steadiness &&
    gates.exposure
  );
}

function guidanceFor(
  gates: GuidedGateFlags,
  sample: GuidedFrameSample,
  lockReady: boolean,
  progress: number,
  suggestTorch: boolean
): string {
  if (!gates.presence) return 'Center the item in the frame';
  if (suggestTorch) return 'Too dark — enable torch';
  if (!gates.shapeFit) return 'Align item to the guide shape';
  if (!gates.framing) return 'Move closer or center the item';
  if (!gates.sharpness) return 'Hold steady — image is soft';
  if (!gates.exposure) return 'Reduce glare or adjust lighting';
  if (!gates.steadiness) return 'Hold steady';
  if (lockReady) {
    const remain = Math.max(1, Math.ceil((1 - progress) * 0.5 * 10) / 10);
    return remain <= 0.15 ? 'Locked • Capturing…' : 'Hold steady • Capturing…';
  }
  return 'Looking good — hold steady';
}

/**
 * Advance lock state with one analyzer sample.
 * Hard-resets on missing subject or large motion; soft-fails allow brief flicker.
 */
export function advanceGuidedLock(
  state: GuidedLockState,
  sample: GuidedFrameSample,
  mode: ScanShapeMode,
  config: GuidedLockConfig = DEFAULT_GUIDED_LOCK_CONFIG
): GuidedLockState {
  if (state.completed) {
    return state;
  }

  const gates = evaluateGuidedGates(sample, mode, state.previousBox, config);
  const suggestTorch = Boolean(sample.box) && sample.luma < config.lumaMin;
  const smoothedBox = sample.box ? emaBox(state.smoothedBox, sample.box) : null;

  // Hard reset: empty frame or large motion (steadiness fail with prior presence)
  if (!gates.presence) {
    return {
      ...createInitialGuidedLockState(),
      guidance: 'Center the item in the frame',
      suggestTorch: false,
      smoothedBox: null,
    };
  }

  const ready = allGatesPass(gates);
  const advancePerSample = 1 / Math.max(1, (config.lockReadyMs / 1000) * config.sampleHz);

  let progress = state.progress;
  let softFailStreak = state.softFailStreak;
  let completed = false;

  if (ready) {
    softFailStreak = 0;
    progress = Math.min(1, progress + advancePerSample);
    if (progress >= 1) {
      completed = true;
      progress = 1;
    }
  } else {
    // Large motion while we had progress → hard reset
    if (state.previousBox && !gates.steadiness && state.progress > 0.15) {
      return {
        ...createInitialGuidedLockState(),
        gates,
        previousBox: sample.box,
        smoothedBox,
        suggestTorch,
        guidance: guidanceFor(gates, sample, false, 0, suggestTorch),
      };
    }
    softFailStreak += 1;
    if (softFailStreak > config.softFailTolerance) {
      progress = Math.max(0, progress - config.decayPerFail);
    }
  }

  const lockReady = ready && progress >= 0.85;
  return {
    progress,
    lockReady,
    completed,
    gates,
    softFailStreak: ready ? 0 : softFailStreak,
    previousBox: sample.box,
    smoothedBox,
    suggestTorch,
    guidance: guidanceFor(gates, sample, lockReady, progress, suggestTorch),
  };
}

/**
 * Prefer the largest high-confidence portrait card rect (outer card) over inner panels.
 */
export function preferOuterCardBox(
  boxes: Array<SubjectBox & { confidence?: number }>
): SubjectBox | null {
  if (!boxes.length) return null;
  const scored = boxes.map((b) => {
    const area = b.width * b.height;
    const ratio = Math.min(b.width, b.height) / Math.max(b.width, b.height);
    const portrait = b.height >= b.width * 0.98;
    const tcg = portrait && ratio >= 0.58 && ratio <= 0.82;
    const conf = b.confidence ?? 0.7;
    let score = area * conf;
    if (tcg) score *= 1.5;
    if (!portrait && area < 0.35) score *= 0.25; // demote small landscape insets
    return { box: b, score };
  });
  scored.sort((a, b) => b.score - a.score);
  const best = scored[0].box;
  return { x: best.x, y: best.y, width: best.width, height: best.height };
}
