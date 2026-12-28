import { subjectLeavesFrame, type GuidedFrameSample } from './guidedLock';

/** Hardware zoom presets on the capture camera. */
export type OpticalZoom = 1 | 2 | 3;

export function nearestZoomPreset(zoom: number): OpticalZoom {
  if (zoom >= 2.5) return 3;
  if (zoom >= 1.5) return 2;
  return 1;
}

/**
 * Next zoom preset, or null to hold. Matches Mobile iOS golden standard:
 * steps in when the item is too small (any shape) or a coin is soft;
 * steps out only when clipped.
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
  const inView = cx >= 0.12 && cx <= 0.88 && cy >= 0.12 && cy <= 0.88;
  const clipped = subjectLeavesFrame(box, sample.edgeClipped === true);

  const tooClose = fill >= 0.32;
  const boxAspect = box.width / Math.max(0.01, box.height);
  const coinLike = boxAspect >= 0.75 && boxAspect <= 1.35;
  const noteOrCardLike = boxAspect < 0.72 || boxAspect > 1.4;

  if (clipped) {
    if (current > 1) return current === 3 ? 2 : 1;
    if (coinLike && sample.sharpness < 0.45 && inView && !tooClose) return 2;
    return null;
  }
  if (!inView) return null;

  const tooSmall = fill < 0.22;
  const soft = coinLike && sample.sharpness < 0.45;
  const wantsCloser = (tooSmall || soft) && !tooClose;
  if (noteOrCardLike && !tooSmall) return null;
  if (!wantsCloser) return null;
  if (current === 1) return 2;
  if (noteOrCardLike) return null;
  if (current === 2 && coinLike && fill < 0.09) return 3;
  return null;
}
