/**
 * Soft-assist readiness gate shared by PWA (and mirrored in mobile).
 * Subject + center + sharp + lit → ready. Does not gate the manual shutter.
 */

export type SoftAssistReason =
  | "no_subject"
  | "off_center"
  | "too_small"
  | "edge_clipped"
  | "blurry"
  | "too_dark"
  | "too_bright"
  | "glare";

export type SoftAssistFraming = "none" | "too_small" | "edge_clipped" | "off_center" | "locked";

export interface SoftAssistMetrics {
  hasSubject: boolean;
  framingState: SoftAssistFraming;
  hasGlare: boolean;
  /** Largest contiguous specular hotspot fraction (0–1), optional for callers */
  hotspotFraction?: number;
  /** Overall / inner luma 0–255 */
  meanLuma: number;
  innerLuma?: number;
  /** True when edge/sharpness score clears the capture threshold */
  isSharp: boolean;
  /** Previous torch suggestion state for hysteresis (optional) */
  prevSuggestTorch?: boolean;
}

export interface SoftAssistReadiness {
  ready: boolean;
  reasons: SoftAssistReason[];
  suggestTorch?: boolean;
}

const DARK_LUMA = 56;
const DARK_EXIT_LUMA = 71;
const BRIGHT_LUMA = 238;

export function evaluateSoftAssistReadiness(m: SoftAssistMetrics): SoftAssistReadiness {
  const reasons: SoftAssistReason[] = [];
  const luma = m.innerLuma ?? m.meanLuma;

  const subjectOk = m.hasSubject && m.framingState !== "none";
  if (!subjectOk) reasons.push("no_subject");

  if (m.framingState === "off_center") reasons.push("off_center");
  if (m.framingState === "too_small") reasons.push("too_small");
  if (m.framingState === "edge_clipped") reasons.push("edge_clipped");

  const centered = m.framingState === "locked";

  const hasHotspotGlare = m.hasGlare || (m.hotspotFraction ?? 0) >= 0.08;
  const tooDark = m.prevSuggestTorch
    ? luma < DARK_EXIT_LUMA && m.meanLuma < DARK_EXIT_LUMA
    : luma < DARK_LUMA && m.meanLuma < DARK_LUMA;
  if (hasHotspotGlare) reasons.push("glare");
  if (tooDark) reasons.push("too_dark");
  if (luma > BRIGHT_LUMA || m.meanLuma > BRIGHT_LUMA) reasons.push("too_bright");

  const lit =
    !hasHotspotGlare &&
    !tooDark &&
    !(luma > BRIGHT_LUMA || m.meanLuma > BRIGHT_LUMA);

  if (!m.isSharp) reasons.push("blurry");

  const ready = subjectOk && centered && m.isSharp && lit;
  const suggestTorch = subjectOk && tooDark;
  return { ready, reasons: ready ? [] : reasons, suggestTorch };
}

/** Rising edge of ready — fire green haptic once when entering ready. */
export function softAssistRisingEdge(prevReady: boolean, nextReady: boolean): boolean {
  return !prevReady && nextReady;
}
