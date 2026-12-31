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
  /**
   * Physical lock box. Width and height share one unit so a circle stays
   * round. Null when the frame has no subject.
   */
  box: SubjectBox | null;
  /**
   * Same subject in preview fractions. Framing uses this box so a portrait
   * phone does not treat a well-filled card as too small.
   */
  previewBox?: SubjectBox | null;
  /** 0–1 confidence that geometry matches the active shape mode. */
  shapeConfidence: number;
  /** Laplacian/variance-style sharpness, typically 0–1 after normalization. */
  sharpness: number;
  /** Mean luma of subject (or frame), 0–1. */
  luma: number;
  /** Fraction of subject clipped by specular highlight, 0–1. */
  glareFraction?: number;
  /** Largest contiguous specular hotspot cluster fraction inside subject, 0–1. */
  hotspotFraction?: number;
  /**
   * The detector box was cut by the camera frame. Coin squaring must not
   * hide that by pulling the box inward.
   */
  edgeClipped?: boolean;
  /**
   * Fingers reach the frame edge while the item stays centered, so the full
   * photo would include the hand.
   */
  handInFrame?: boolean;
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
  lumaExitMin?: number;
  dimFramesRequired?: number;
  lumaMax: number;
  glareMax: number;
  hotspotMax: number;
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
  // ~3 good samples at 10 Hz — reachable without empty-room false greens.
  lockReadyMs: 300,
  decayPerFail: 0.05,
  softFailTolerance: 5,
  sharpnessMin: 0.32,
  lumaMin: 0.22,
  lumaExitMin: 0.28,
  dimFramesRequired: 4,
  lumaMax: 0.95,
  glareMax: 0.22,
  hotspotMax: 0.08,
  fillMin: 0.10,
  fillMax: 0.95,
  maxCenterDelta: 0.15,
  minIoU: 0.32,
  shapeConfidenceMin: 0.38,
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
  dimStreak?: number;
  smoothedBox: SubjectBox | null;
  smoothedPreviewBox: SubjectBox | null;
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
    dimStreak: 0,
    smoothedBox: null,
    smoothedPreviewBox: null,
  };
}

function subjectNearFrameEdge(sample: GuidedFrameSample): boolean {
  const box = sample.previewBox ?? sample.box;
  if (!box) return false;
  return subjectLeavesFrame(box, sample.edgeClipped === true);
}

/**
 * A coin that fills the brackets can sit closer than 8% to the screen edge.
 * Reject it when the box is actually cut off, or when its center is leaving
 * the frame. That is the "almost off screen" case.
 */
export function subjectLeavesFrame(box: SubjectBox, edgeClipped = false): boolean {
  const { cx, cy } = boxCenter(box);
  const centerInFrame = cx >= 0.34 && cx <= 0.66 && cy >= 0.34 && cy <= 0.66;
  const cutOff =
    box.x <= 0.03 ||
    box.y <= 0.03 ||
    box.x + box.width >= 0.97 ||
    box.y + box.height >= 0.97;
  // edgeClipped means the detector saw the subject leaving the frame
  // before any squaring pulled the box inward.
  if (edgeClipped || cutOff) return true;
  if (centerInFrame) return false;
  const edgeInset = 0.08;
  return (
    box.x < edgeInset ||
    box.y < edgeInset ||
    box.x + box.width > 1 - edgeInset ||
    box.y + box.height > 1 - edgeInset
  );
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
      // TCG ~0.71; taller Frack-style packs ~0.53 still count as cards.
      return portrait && ratio >= 0.50 && ratio <= 0.82;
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
  // Coin-card faces often look round while we lock as card — accept coin aspect
  // under card/slab mode so the reverse of a novelty coin-card can still green.
  const shapeFit =
    sample.shapeConfidence >= config.shapeConfidenceMin &&
    (shapeAspectOk(mode, box) ||
      ((mode === 'card' || mode === 'slab') && shapeAspectOk('coin', box)));

  const frameBox = sample.previewBox ?? box;
  const fill = frameBox.width * frameBox.height;
  const { cx, cy } = boxCenter(frameBox);
  const nearEdge = subjectLeavesFrame(frameBox, sample.edgeClipped === true);
  // Keep subjects reasonably centered so corner captures on textured mats
  // cannot auto-snap before the user centers them.
  const framing =
    !sample.handInFrame &&
    !nearEdge &&
    fill >= config.fillMin &&
    fill <= config.fillMax &&
    cx >= 0.24 &&
    cx <= 0.76 &&
    cy >= 0.24 &&
    cy <= 0.76 &&
    Math.hypot(cx - 0.5, cy - 0.5) <= 0.28;

  // Downsampled luma sharpness under-scores smooth paper and glossy cards
  // relative to coin rims. Soft-only optical zoom is coin-shaped only, so
  // notes/cards/slabs must clear green at 1x without that boost.
  const sharpnessFloor =
    mode === 'note'
      ? Math.min(config.sharpnessMin, 0.22)
      : mode === 'card' || mode === 'slab'
        ? Math.min(config.sharpnessMin, 0.24)
        : config.sharpnessMin;
  const sharpness = sample.sharpness >= sharpnessFloor;
  const glare = sample.glareFraction ?? 0;
  const hotspot = sample.hotspotFraction ?? 0;
  const glareBlocked = glare > config.glareMax || hotspot >= config.hotspotMax;
  const exposure =
    sample.luma >= config.lumaMin && sample.luma <= config.lumaMax && !glareBlocked;

  let steadiness = true;
  if (previousBox) {
    const prev = boxCenter(previousBox);
    const current = boxCenter(box);
    const delta = Math.hypot(current.cx - prev.cx, current.cy - prev.cy);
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
  suggestTorch: boolean,
  config: GuidedLockConfig = DEFAULT_GUIDED_LOCK_CONFIG
): string {
  if (!gates.presence) return 'Center the item in the frame';
  if (sample.handInFrame) return 'Move your fingers out of the frame';
  if (suggestTorch) return 'Low light — turn on torch';
  if (sample.edgeClipped || subjectNearFrameEdge(sample)) {
    return 'Keep the whole item inside the frame';
  }
  if (!gates.shapeFit) return 'Hold steady — finding the item';
  if (!gates.framing) {
    const box = sample.previewBox ?? sample.box;
    if (box) {
      const { cx, cy } = boxCenter(box);
      if (Math.hypot(cx - 0.5, cy - 0.5) > 0.28) {
        return 'Center the item in the frame';
      }
      const fill = box.width * box.height;
      if (fill > 0 && fill < 0.22) return 'Hold steady — zooming in';
    }
    return 'Hold steady — tracking the item';
  }
  if (!gates.sharpness) {
    const box = sample.previewBox ?? sample.box;
    const fill = box ? box.width * box.height : 0;
    if (fill >= 0.32) return 'Hold a little farther back';
    return 'Hold steady — sharpening';
  }
  if (!gates.exposure) {
    const glareBlocked =
      (sample.glareFraction ?? 0) > config.glareMax ||
      (sample.hotspotFraction ?? 0) >= config.hotspotMax;
    return glareBlocked ? 'Tilt slightly to reduce glare' : 'Reduce glare or adjust lighting';
  }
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
  const exitMin = config.lumaExitMin ?? 0.28;
  const dimNeeded = config.dimFramesRequired ?? 4;
  let dimStreak = state.dimStreak ?? 0;
  let suggestTorch = state.suggestTorch;
  if (!sample.box) {
    dimStreak = 0;
    suggestTorch = false;
  } else if (suggestTorch) {
    if (sample.luma >= exitMin) {
      dimStreak = 0;
      suggestTorch = false;
    }
  } else if (sample.luma < config.lumaMin) {
    dimStreak += 1;
    // Immediate torch prompt in very dark scenes (< 0.12), hysteresis after dimNeeded frames for dim rooms.
    if (sample.luma < 0.12 || dimStreak >= dimNeeded) {
      suggestTorch = true;
    }
  } else {
    dimStreak = 0;
  }
  const smoothedBox = sample.box ? emaBox(state.smoothedBox, sample.box) : null;
  const previewSource = sample.previewBox ?? sample.box;
  const smoothedPreviewBox = previewSource
    ? emaBox(state.smoothedPreviewBox, previewSource, 0.28)
    : null;

  // Hard reset: empty frame or large motion (steadiness fail with prior presence)
  if (!gates.presence) {
    return {
      ...createInitialGuidedLockState(),
      guidance: 'Center the item in the frame',
      suggestTorch: false,
      smoothedBox: null,
      smoothedPreviewBox: null,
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
    // Only hard-reset on large motion once we were nearly locked — early wobble
    // should decay, not wipe progress (desk hand tremor / reverse flip settle).
    if (state.previousBox && !gates.steadiness && state.progress > 0.55) {
      return {
        ...createInitialGuidedLockState(),
        gates,
        previousBox: sample.box,
        smoothedBox,
        smoothedPreviewBox,
        suggestTorch,
        dimStreak,
        guidance: guidanceFor(gates, sample, false, 0, suggestTorch, config),
      };
    }
    softFailStreak += 1;
    if (softFailStreak > config.softFailTolerance) {
      progress = Math.max(0, progress - config.decayPerFail);
    }
  }

  const lockReady = ready && progress >= 0.55;
  return {
    progress,
    lockReady,
    completed,
    gates,
    softFailStreak: ready ? 0 : softFailStreak,
    previousBox: sample.box,
    smoothedBox,
    smoothedPreviewBox,
    suggestTorch,
    dimStreak,
    guidance: guidanceFor(gates, sample, lockReady, progress, suggestTorch, config),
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
