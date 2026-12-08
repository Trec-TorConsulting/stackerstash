import { subjectLeavesFrame, type GuidedFrameSample } from './guidedLock';

/** Hardware zoom presets on the capture camera. */
export type OpticalZoom = 1 | 2 | 3;

export function nearestZoomPreset(zoom: number): OpticalZoom {
  if (zoom >= 2.5) return 3;
  if (zoom >= 1.5) return 2;
  return 1;
}

/**
 * Next zoom preset, or null to hold.
 * CoinSnap-style: the user holds still; we zoom to the subject. Steps in when
 * the item is too small (any shape) or a coin is still soft. Steps out only
 * when cut off. Does not jump to 3x for softness alone.
 */
export function recommendOpticalZoom(
  current: OpticalZoom,
  sample: GuidedFrameSample,
): OpticalZoom | null {
  const box = sample.previewBox ?? sample.box;
  if (!box) return null;

  const fill = box.width * box.height;
  const cx = box.x + box.width / 2;
  const cy = box.y + box.height / 2;
  // Allow mild off-center — the tracking guide follows the item; zoom should too.
  const inView = cx >= 0.12 && cx <= 0.88 && cy >= 0.12 && cy <= 0.88;
  const clipped = subjectLeavesFrame(box, sample.edgeClipped === true);

  // A coin this large is inside the close-focus limit. Zooming in crops it
  // out, and zooming out does not make the face sharper.
  const tooClose = fill >= 0.32;
  const boxAspect = box.width / Math.max(0.01, box.height);
  const coinLike = boxAspect >= 0.75 && boxAspect <= 1.35;
  const noteOrCardLike = boxAspect < 0.72 || boxAspect > 1.4;

  if (clipped) {
    if (current > 1) return current === 3 ? 2 : 1;
    // A soft coin can be reported as cut off while it is sitting in the brackets.
    // Try 2x once; a real cut-off subject zooms back out on the next samples.
    // Do not do this for notes/cards — 2x clips the long edge harder.
    if (coinLike && sample.sharpness < 0.45 && inView && !tooClose) return 2;
    return null;
  }
  if (!inView) return null;

  const tooSmall = fill < 0.22;
  // Softness only drives zoom for near-square coins. Size-based zoom applies
  // to notes/cards too so the user does not have to walk the phone closer.
  const soft = coinLike && sample.sharpness < 0.45;
  const wantsCloser = (tooSmall || soft) && !tooClose;
  // Notes/cards: never soft-zoom when already large enough (clips long edge).
  if (noteOrCardLike && !tooSmall) return null;
  if (!wantsCloser) return null;
  if (current === 1) return 2;
  // 3x only for tiny near-square coins. Notes/cards (and coin-card COA backs that
  // briefly look round) amplify handshake and stall green at 3x — never push them.
  if (noteOrCardLike) return null;
  if (current === 2 && coinLike && fill < 0.09) return 3;
  return null;
}
