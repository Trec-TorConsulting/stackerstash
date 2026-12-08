import { computeSharpnessScore, evaluateFrameMetrics } from './cameraMetrics';
import { emptyGuidedSample } from './guidedAnalyzer';
import {
  preferOuterCardBox,
  type GuidedFrameSample,
  type ScanShapeMode,
  type SubjectBox,
} from './guidedLock';

export type AnalyzedLiveFrame = {
  sample: GuidedFrameSample;
  luma: Float32Array;
  shape: ScanShapeMode;
  overlay: SubjectBox | null;
};

/**
 * Guided lock treats width/height as the same physical unit. A 4:3 analysis
 * frame makes a circle taller than it is wide in normalized coordinates, so
 * rescale pixel size by the longer frame edge before the lock sees the box.
 */
function boxCutByFrame(box: SubjectBox): boolean {
  const margin = 0.04;
  return (
    box.x <= margin ||
    box.y <= margin ||
    box.x + box.width >= 1 - margin ||
    box.y + box.height >= 1 - margin
  );
}

function toLockBox(box: SubjectBox, width: number, height: number): SubjectBox {
  const side = Math.max(width, height);
  const lockW = (box.width * width) / side;
  const lockH = (box.height * height) / side;
  const cx = ((box.x + box.width / 2) * width) / side;
  const cy = ((box.y + box.height / 2) * height) / side;
  return {
    x: Math.max(0, cx - lockW / 2),
    y: Math.max(0, cy - lockH / 2),
    width: lockW,
    height: lockH,
  };
}

function frameSharpness(
  luma: Float32Array,
  width: number,
  height: number,
  region: SubjectBox | null,
): number {
  const sharpRaw = computeSharpnessScore(luma, width, height, region);
  return Math.max(0, Math.min(1, sharpRaw / 55));
}

/** Stay inside the subject so a sharp mat does not count as a sharp coin. */
function insetSubject(box: SubjectBox): SubjectBox {
  const dx = box.width * 0.28;
  const dy = box.height * 0.28;
  return {
    x: box.x + dx,
    y: box.y + dy,
    width: Math.max(0.02, box.width - dx * 2),
    height: Math.max(0.02, box.height - dy * 2),
  };
}

function shapeConfidence(detected: ScanShapeMode, box: SubjectBox): number {
  const ratio = Math.min(box.width, box.height) / Math.max(box.width, box.height);
  if (detected === 'coin' && ratio >= 0.82) return 0.9;
  if (detected === 'card' && ratio >= 0.50 && ratio <= 0.82) return 0.9;
  if (detected === 'slab' && ratio >= 0.42 && ratio <= 0.9) return 0.86;
  if (detected === 'note' && ratio >= 0.35 && ratio <= 0.75) return 0.86;
  return 0.55;
}

/**
 * Turn a downscaled luma grid (0–255) into a Guided lock sample.
 * The geometric detector classifies coin, note, slab, and card. No learned model.
 */
export function analyzeDownsampledLuma(
  values: ArrayLike<number>,
  width: number,
  height: number,
  prevLuma: Float32Array | null,
  timestampMs = Date.now(),
): AnalyzedLiveFrame {
  const luma = values instanceof Float32Array ? values : Float32Array.from(values);
  const frameAspect = width / Math.max(1, height);
  const metrics = evaluateFrameMetrics(luma, prevLuma, width, height, 1, null, null, frameAspect);
  const meanLuma01 = Math.max(0, Math.min(1, metrics.meanLuma / 255));
  const shape: ScanShapeMode = metrics.hasSubject ? metrics.detectedShape : 'coin';

  if (!metrics.hasSubject || !metrics.subjectBox) {
    const sharpness = frameSharpness(luma, width, height, null);
    return {
      sample: {
        ...emptyGuidedSample(timestampMs),
        luma: meanLuma01,
        sharpness,
        glareFraction: metrics.glareRatio,
      },
      luma,
      shape: 'coin',
      overlay: null,
    };
  }

  const sb = metrics.subjectBox;
  let imageBox: SubjectBox = { x: sb.x, y: sb.y, width: sb.width, height: sb.height };
  if (shape === 'card' || shape === 'slab') {
    imageBox = preferOuterCardBox([{ ...imageBox, confidence: sb.confidence }]) ?? imageBox;
  }
  // Measure the clip before coin squaring. Squaring pulls a cut-off coin
  // inward, and that inset box used to pass the lock while the coin was
  // still leaving the screen.
  const rawCut = boxCutByFrame(imageBox);
  const rawCx = imageBox.x + imageBox.width / 2;
  const rawCy = imageBox.y + imageBox.height / 2;
  // A large coin inside the brackets can graze the analysis edge. Only a
  // subject whose center is also leaving the frame counts as clipped.
  const edgeClipped =
    rawCut && (rawCx < 0.28 || rawCx > 0.72 || rawCy < 0.28 || rawCy > 0.72);
  // Fingers on a centered coin stretch the box to the frame edge. A round
  // coin that merely fills the brackets does not. Require a clearly elongated
  // stretch so desk clutter does not false-trigger the hand gate.
  const centerInFrame = rawCx >= 0.28 && rawCx <= 0.72 && rawCy >= 0.28 && rawCy <= 0.72;
  const boxAspect = imageBox.width / Math.max(0.01, imageBox.height);
  const stretchedToEdge =
    shape === 'coin' && rawCut && centerInFrame && (boxAspect < 0.62 || boxAspect > 1.55);
  const handInFrame = metrics.handInFrame || stretchedToEdge;
  let lockBox = toLockBox(imageBox, width, height);
  if (shape === 'coin' && !edgeClipped) {
    const side = Math.min(lockBox.width, lockBox.height);
    const cx = lockBox.x + lockBox.width / 2;
    const cy = lockBox.y + lockBox.height / 2;
    lockBox = {
      x: Math.max(0, cx - side / 2),
      y: Math.max(0, cy - side / 2),
      width: side,
      height: side,
    };
    const aspect = width / Math.max(1, height);
    const sideW = Math.min(imageBox.width, imageBox.height / aspect);
    const sideH = Math.min(imageBox.width * aspect, imageBox.height);
    const icx = imageBox.x + imageBox.width / 2;
    const icy = imageBox.y + imageBox.height / 2;
    imageBox = {
      x: Math.max(0, icx - sideW / 2),
      y: Math.max(0, icy - sideH / 2),
      width: sideW,
      height: sideH,
    };
  }

  return {
    sample: {
      timestampMs,
      box: lockBox,
      previewBox: imageBox,
      edgeClipped,
      handInFrame,
      shapeConfidence: shapeConfidence(shape, lockBox),
      sharpness: frameSharpness(luma, width, height, insetSubject(imageBox)),
      luma: meanLuma01,
      glareFraction: metrics.glareRatio,
    },
    luma,
    shape,
    overlay: imageBox,
  };
}
