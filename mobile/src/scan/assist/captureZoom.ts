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
 * Steps in when a centered item is too small or still soft, because a 2x
 * crop puts more of the sensor on the item. Steps out only when the item is
 * cut off. A subject that already fills the frame holds zoom. Does not jump
 * to 3x for softness alone.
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
  const centered = cx >= 0.22 && cx <= 0.78 && cy >= 0.22 && cy <= 0.78;
  const clipped = subjectLeavesFrame(box, sample.edgeClipped === true);

  // A coin this large is inside the close-focus limit. Zooming in crops it
  // out, and zooming out does not make the face sharper.
  const tooClose = fill >= 0.32;
  const boxAspect = box.width / Math.max(0.01, box.height);
  const coinLike = boxAspect >= 0.75 && boxAspect <= 1.35;

  if (clipped) {
    if (current > 1) return current === 3 ? 2 : 1;
    // A soft coin can be reported as cut off while it is sitting in the brackets.
    // Try 2x once; a real cut-off subject zooms back out on the next samples.
    // Do not do this for notes/cards — 2x clips the long edge harder.
    if (coinLike && sample.sharpness < 0.45 && centered && !tooClose) return 2;
    return null;
  }
  if (!centered) return null;

  const tooSmall = fill < 0.2;
  // Softness only drives zoom for near-square coins. A soft note or card at
  // 2x usually clips the long edge and fights the zoom-out path.
  const soft = coinLike && sample.sharpness < 0.45;
  const wantsCloser = (tooSmall || soft) && !tooClose;
  if (!wantsCloser) return null;
  if (current === 1) return 2;
  if (current === 2 && tooSmall && fill < 0.12) return 3;
  return null;
}
