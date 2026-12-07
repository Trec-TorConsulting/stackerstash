/** Matches the 320×240 luma frame requested from the camera. */
export const ANALYSIS_FRAME_ASPECT = 4 / 3;

export type ViewRect = { x: number; y: number; width: number; height: number };

/**
 * Map a box in the analysis frame (0–1) onto the on-screen preview.
 * The preview is aspect-filled, so a portrait phone crops the sides of a 4:3 frame.
 */
export function mapFrameBoxToView(
  box: { x: number; y: number; width: number; height: number },
  viewWidth: number,
  viewHeight: number,
  frameAspect = ANALYSIS_FRAME_ASPECT,
): ViewRect {
  const scale = Math.max(viewWidth / frameAspect, viewHeight);
  const dispW = frameAspect * scale;
  const dispH = scale;
  const offsetX = (viewWidth - dispW) / 2;
  const offsetY = (viewHeight - dispH) / 2;
  return {
    x: offsetX + box.x * dispW,
    y: offsetY + box.y * dispH,
    width: box.width * dispW,
    height: box.height * dispH,
  };
}
