export interface FrameQuality {
  label: string;
  tone: 'good' | 'warn';
  isGood: boolean;
}

export type DetectedShape = 'coin' | 'slab' | 'note' | 'card';
export type FramingState = 'none' | 'too_small' | 'edge_clipped' | 'off_center' | 'locked';

export interface SubjectBox {
  /** Normalized 0..1 left coordinate in the viewfinder frame */
  x: number;
  /** Normalized 0..1 top coordinate in the viewfinder frame */
  y: number;
  /** Normalized 0..1 width in the viewfinder frame */
  width: number;
  /** Normalized 0..1 height in the viewfinder frame */
  height: number;
  /** Normalized 0..1 center X */
  centerX: number;
  /** Normalized 0..1 center Y */
  centerY: number;
  /** Fraction of viewfinder area covered by the bounding box */
  areaRatio: number;
  /** Physical aspect ratio of the subject in a 4:3 viewfinder */
  physicalAspect: number;
  /** Classified collectible shape ('coin' | 'slab' | 'note') */
  shape: DetectedShape;
  /** Detection confidence (0..1) */
  confidence: number;
}

export interface FrameMetricsResult {
  meanLuma: number;
  innerLuma: number;
  meanEdge: number;
  meanFrameDiff: number;
  innerEdge: number;
  ringEdge: number;
  glareRatio: number;
  hotspotFraction: number;
  hasGlare: boolean;
  isSteady: boolean;
  hasSubject: boolean;
  framingState: FramingState;
  subjectBox: SubjectBox | null;
  detectedShape: DetectedShape;
  quality: FrameQuality;
  recommendedZoom: number;
  /** A hand or finger reaches in from the frame edge beside the item. */
  handInFrame: boolean;
}

export const GLARE_LUMA_THRESHOLD = 244;
export const GLARE_RATIO_THRESHOLD = 0.22;
export const GLARE_HOTSPOT_THRESHOLD = 0.08;
const DEFAULT_VIEWFINDER_ASPECT = 4 / 3;

/**
 * Compute specular glare fraction and largest 4-connected clipped hotspot
 * fraction within an inset ROI. Distributed metallic luster stays below the
 * hotspot threshold while a localized reflection blob over a date/label triggers it.
 */
export function computeGlareHotspot(
  luma: Float32Array,
  width: number,
  height: number,
  x0: number,
  y0: number,
  x1: number,
  y1: number,
  rgbaData?: Uint8ClampedArray | null,
): { glareRatio: number; hotspotFraction: number; hasGlare: boolean } {
  const rawW = x1 - x0 + 1;
  const rawH = y1 - y0 + 1;
  if (rawW <= 0 || rawH <= 0) {
    return { glareRatio: 0, hotspotFraction: 0, hasGlare: false };
  }
  const insetX = rawW >= 6 ? Math.floor(rawW * 0.1) : 0;
  const insetY = rawH >= 6 ? Math.floor(rawH * 0.1) : 0;
  const rx0 = Math.max(0, x0 + insetX);
  const rx1 = Math.min(width - 1, x1 - insetX);
  const ry0 = Math.max(0, y0 + insetY);
  const ry1 = Math.min(height - 1, y1 - insetY);
  const rw = rx1 - rx0 + 1;
  const rh = ry1 - ry0 + 1;
  const total = rw * rh;
  if (total <= 0) {
    return { glareRatio: 0, hotspotFraction: 0, hasGlare: false };
  }

  const hasRgba = Boolean(rgbaData && rgbaData.length >= width * height * 4);
  const mask = new Uint8Array(total);
  let glareCount = 0;
  for (let row = ry0; row <= ry1; row++) {
    const mRow = (row - ry0) * rw;
    const srcRow = row * width;
    for (let col = rx0; col <= rx1; col++) {
      const p = srcRow + col;
      if (luma[p] < GLARE_LUMA_THRESHOLD) continue;
      if (hasRgba && rgbaData) {
        const idx = p * 4;
        const r = rgbaData[idx];
        const g = rgbaData[idx + 1];
        const b = rgbaData[idx + 2];
        const spread = Math.max(r, g, b) - Math.min(r, g, b);
        if (spread > 34) continue;
      }
      mask[mRow + (col - rx0)] = 1;
      glareCount++;
    }
  }

  const glareRatio = glareCount / total;
  if (glareCount === 0) {
    return { glareRatio: 0, hotspotFraction: 0, hasGlare: false };
  }

  // Largest 4-connected highlight cluster via BFS
  const seen = new Uint8Array(total);
  const queue = new Int32Array(total);
  let maxCluster = 0;
  for (let start = 0; start < total; start++) {
    if (!mask[start] || seen[start]) continue;
    let head = 0;
    let tail = 0;
    queue[tail++] = start;
    seen[start] = 1;
    let area = 0;
    while (head < tail) {
      const idx = queue[head++];
      area++;
      const cx = idx % rw;
      const cy = (idx - cx) / rw;
      if (cx > 0 && mask[idx - 1] && !seen[idx - 1]) {
        seen[idx - 1] = 1;
        queue[tail++] = idx - 1;
      }
      if (cx < rw - 1 && mask[idx + 1] && !seen[idx + 1]) {
        seen[idx + 1] = 1;
        queue[tail++] = idx + 1;
      }
      if (cy > 0 && mask[idx - rw] && !seen[idx - rw]) {
        seen[idx - rw] = 1;
        queue[tail++] = idx - rw;
      }
      if (cy < rh - 1 && mask[idx + rw] && !seen[idx + rw]) {
        seen[idx + rw] = 1;
        queue[tail++] = idx + rw;
      }
    }
    if (area > maxCluster) maxCluster = area;
  }

  const hotspotFraction = maxCluster / total;
  const hasGlare =
    hotspotFraction >= GLARE_HOTSPOT_THRESHOLD || glareRatio >= GLARE_RATIO_THRESHOLD;
  return { glareRatio, hotspotFraction, hasGlare };
}

function sortedPercentile(values: number[], q: number): number {
  const sorted = [...values].sort((a, b) => a - b);
  const idx = Math.min(sorted.length - 1, Math.max(0, Math.floor(sorted.length * q)));
  return sorted[idx];
}

/** Fill enclosed background holes (e.g. the flat field of a coin). */
function fillHoles2D(mask: Uint8Array, w: number, h: number): Uint8Array {
  const reach = new Uint8Array(w * h);
  const queue = new Int32Array(w * h);
  let head = 0;
  let tail = 0;
  const push = (p: number) => {
    if (!mask[p] && !reach[p]) {
      reach[p] = 1;
      queue[tail++] = p;
    }
  };
  for (let x = 0; x < w; x++) {
    push(x);
    push((h - 1) * w + x);
  }
  for (let y = 0; y < h; y++) {
    push(y * w);
    push(y * w + w - 1);
  }
  while (head < tail) {
    const p = queue[head++];
    const x = p % w;
    const y = (p - x) / w;
    if (x > 0) push(p - 1);
    if (x < w - 1) push(p + 1);
    if (y > 0) push(p - w);
    if (y < h - 1) push(p + w);
  }
  const out = new Uint8Array(w * h);
  for (let i = 0; i < out.length; i++) out[i] = reach[i] ? 0 : 1;
  return out;
}

interface Component2D {
  area: number;
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
  sumX: number;
  sumY: number;
  touchesBorder: boolean;
}

/** A wide or tall band stuck to the frame edge is a wall, cable, or table lip. */
function isEdgeSliver(c: Component2D, width: number, height: number): boolean {
  const w = (c.maxX - c.minX + 1) / width;
  const h = (c.maxY - c.minY + 1) / height;
  const touchesTop = c.minY <= 1;
  const touchesBottom = c.maxY >= height - 2;
  const touchesLeft = c.minX <= 1;
  const touchesRight = c.maxX >= width - 2;
  if ((touchesTop || touchesBottom) && h <= 0.16 && w >= 0.4) return true;
  if ((touchesLeft || touchesRight) && w <= 0.16 && h >= 0.4) return true;
  return false;
}

/** A narrow reach in from the frame edge. A bill or card is too wide to be a finger. */
function isFingerReach(c: Component2D, width: number, height: number): boolean {
  if (!c.touchesBorder || isEdgeSliver(c, width, height)) return false;
  const w = (c.maxX - c.minX + 1) / width;
  const h = (c.maxY - c.minY + 1) / height;
  const fromTop = c.minY <= 1;
  const fromBottom = c.maxY >= height - 2;
  const fromLeft = c.minX <= 1;
  const fromRight = c.maxX >= width - 2;
  // Keep this narrow — desk clutter / cables / box corners were false-positiving
  // "Move your fingers out of the frame" and blocking green lock.
  if (fromTop && w <= 0.16 && h >= 0.14 && h <= 0.42 && c.maxY / height <= 0.40) return true;
  if (fromBottom && w <= 0.16 && h >= 0.14 && h <= 0.42 && c.minY / height >= 0.60) return true;
  if (fromLeft && h <= 0.16 && w >= 0.14 && w <= 0.32 && c.maxX / width <= 0.40) return true;
  if (fromRight && h <= 0.16 && w >= 0.14 && w <= 0.32 && c.minX / width >= 0.60) return true;
  return false;
}

function labelComponents2D(mask: Uint8Array, w: number, h: number, borderMargin: number): Component2D[] {
  const seen = new Uint8Array(w * h);
  const queue = new Int32Array(w * h);
  const comps: Component2D[] = [];
  for (let start = 0; start < mask.length; start++) {
    if (!mask[start] || seen[start]) continue;
    let head = 0;
    let tail = 0;
    queue[tail++] = start;
    seen[start] = 1;
    const c: Component2D = {
      area: 0,
      minX: w,
      minY: h,
      maxX: -1,
      maxY: -1,
      sumX: 0,
      sumY: 0,
      touchesBorder: false,
    };
    while (head < tail) {
      const p = queue[head++];
      const x = p % w;
      const y = (p - x) / w;
      c.area++;
      c.sumX += x;
      c.sumY += y;
      if (x < c.minX) c.minX = x;
      if (x > c.maxX) c.maxX = x;
      if (y < c.minY) c.minY = y;
      if (y > c.maxY) c.maxY = y;
      if (x <= borderMargin || x >= w - 1 - borderMargin || y <= borderMargin || y >= h - 1 - borderMargin) {
        c.touchesBorder = true;
      }
      const nbrs = [
        x > 0 ? p - 1 : -1,
        x < w - 1 ? p + 1 : -1,
        y > 0 ? p - w : -1,
        y < h - 1 ? p + w : -1,
      ];
      for (const n of nbrs) {
        if (n >= 0 && mask[n] && !seen[n]) {
          seen[n] = 1;
          queue[tail++] = n;
        }
      }
    }
    comps.push(c);
  }
  return comps;
}

/**
 * A coin in a square flip is a round rim inside a near-square holder.
 * Copper is often close in tone to tan cardboard, so the test is the circle,
 * not a darker blob. Keep this in step with frontend `innerCoinRim`.
 */
function innerCoinRim(
  luma: Float32Array,
  width: number,
  height: number,
  minCol: number,
  maxCol: number,
  minRow: number,
  maxRow: number,
): { minCol: number; maxCol: number; minRow: number; maxRow: number } | null {
  const boxW = maxCol - minCol + 1;
  const boxH = maxRow - minRow + 1;
  if (boxW < 16 || boxH < 16) return null;

  const cx = (minCol + maxCol) / 2;
  const cy = (minRow + maxRow) / 2;
  const half = Math.min(boxW, boxH) / 2;
  // Stay inside the cardboard edge so the holder border cannot win the vote.
  const minR = Math.max(4, Math.floor(half * 0.22));
  const maxR = Math.floor(half * 0.82);
  if (maxR <= minR + 2) return null;

  const angles = 24;
  const votes = new Int16Array(maxR + 1);
  for (let i = 0; i < angles; i++) {
    const theta = (i / angles) * Math.PI * 2;
    const cos = Math.cos(theta);
    const sin = Math.sin(theta);
    let bestR = -1;
    let bestMag = 0;
    const mags: number[] = [];
    const x0 = Math.min(width - 1, Math.max(0, Math.round(cx + cos * (minR - 1))));
    const y0 = Math.min(height - 1, Math.max(0, Math.round(cy + sin * (minR - 1))));
    let prev = luma[y0 * width + x0];
    for (let r = minR; r <= maxR; r++) {
      const x = Math.min(width - 1, Math.max(0, Math.round(cx + cos * r)));
      const y = Math.min(height - 1, Math.max(0, Math.round(cy + sin * r)));
      const lum = luma[y * width + x];
      const mag = Math.abs(lum - prev);
      mags.push(mag);
      if (mag > bestMag) {
        bestMag = mag;
        bestR = r;
      }
      prev = lum;
    }
    mags.sort((a, b) => a - b);
    const mid = mags[Math.floor(mags.length / 2)] ?? 0;
    // A real rim is one step, not checkerboard texture. A cent a few luma
    // under tan cardboard still clears a quiet ray. A hotspot is louder, but
    // only on the rays that cross it, so it loses the radius vote.
    if (bestR >= 0 && bestMag >= 8 && bestMag >= mid + 8) votes[bestR]++;
  }

  let peakR = -1;
  let peakVotes = 0;
  for (let r = minR; r <= maxR; r++) {
    const tally = votes[r] + (r > minR ? votes[r - 1] : 0) + (r < maxR ? votes[r + 1] : 0);
    if (tally > peakVotes) {
      peakVotes = tally;
      peakR = r;
    }
  }
  if (peakR < 0 || peakVotes < Math.ceil(angles * 0.55)) return null;

  const minC = Math.max(minCol, Math.round(cx - peakR));
  const maxC = Math.min(maxCol, Math.round(cx + peakR));
  const minRrow = Math.max(minRow, Math.round(cy - peakR));
  const maxRrow = Math.min(maxRow, Math.round(cy + peakR));
  if (maxC - minC < 6 || maxRrow - minRrow < 6) return null;
  return { minCol: minC, maxCol: maxC, minRow: minRrow, maxRow: maxRrow };
}

/**
 * When the first mask swallows a lit tabletop, keep the brighter compact core.
 * A trading card on a dark mat is much brighter than the glare around it.
 */
function brightCoreBounds(
  luma: Float32Array,
  width: number,
  height: number,
  bgLuma: number,
): { minCol: number; maxCol: number; minRow: number; maxRow: number; areaRatio: number; mask: Uint8Array } | null {
  const values: number[] = [];
  for (let i = 0; i < luma.length; i++) values.push(luma[i]);
  const brightP90 = sortedPercentile(values, 0.9);
  const cut = bgLuma + 0.55 * (brightP90 - bgLuma);
  if (!(cut > bgLuma + 24)) return null;

  const mask = new Uint8Array(width * height);
  let count = 0;
  for (let row = 1; row < height - 1; row++) {
    for (let col = 1; col < width - 1; col++) {
      const p = row * width + col;
      if (luma[p] < cut) continue;
      let neighbors = 0;
      for (let dr = -1; dr <= 1; dr++) {
        for (let dc = -1; dc <= 1; dc++) {
          if (dr === 0 && dc === 0) continue;
          if (luma[(row + dr) * width + (col + dc)] >= cut) neighbors++;
        }
      }
      if (neighbors >= 2) {
        mask[p] = 1;
        count++;
      }
    }
  }
  const interior = Math.max(1, (width - 2) * (height - 2));
  if (count < interior * 0.03) return null;

  const filled = fillHoles2D(mask, width, height);
  const borderMargin = Math.max(1, Math.floor(Math.min(width, height) * 0.03));
  const comps = labelComponents2D(filled, width, height, borderMargin).filter(
    (c) =>
      c.area >= interior * 0.03 &&
      c.area <= interior * 0.55 &&
      c.maxX > c.minX &&
      c.maxY > c.minY,
  );
  if (!comps.length) return null;
  comps.sort((a, b) => b.area - a.area);
  const best = comps[0];
  const normW = (best.maxX - best.minX + 1) / width;
  const normH = (best.maxY - best.minY + 1) / height;
  return {
    minCol: best.minX,
    maxCol: best.maxX,
    minRow: best.minY,
    maxRow: best.maxY,
    areaRatio: normW * normH,
    mask: filled,
  };
}

/**
 * Detect the primary foreground subject bounding box and classify its geometry
 * ('coin' | 'card' | 'slab' | 'note') using border-background color/luma modeling,
 * morphological hole-filling, 2D connected-component grouping, and center weighting.
 */
export function detectSubjectBox(
  luma: Float32Array,
  width: number,
  height: number,
  rgbaData?: Uint8ClampedArray | null,
  viewfinderAspect = DEFAULT_VIEWFINDER_ASPECT,
  hand?: { inFrame: boolean },
): SubjectBox | null {
  if (width < 12 || height < 12 || luma.length < width * height) {
    return null;
  }

  const hasRgba = Boolean(rgbaData && rgbaData.length >= width * height * 4);
  const borderX = Math.max(2, Math.floor(width * 0.08));
  const borderY = Math.max(2, Math.floor(height * 0.08));

  const borderLumas: number[] = [];
  const borderRs: number[] = [];
  const borderGs: number[] = [];
  const borderBs: number[] = [];
  let borderEdgeSum = 0;
  let borderEdgeCount = 0;

  for (let row = 0; row < height; row++) {
    for (let col = 0; col < width; col++) {
      const isBorder =
        col < borderX || col >= width - borderX || row < borderY || row >= height - borderY;
      if (!isBorder) continue;
      const p = row * width + col;
      borderLumas.push(luma[p]);
      if (hasRgba && rgbaData) {
        const idx = p * 4;
        borderRs.push(rgbaData[idx]);
        borderGs.push(rgbaData[idx + 1]);
        borderBs.push(rgbaData[idx + 2]);
      }
      if (row >= 1 && row < height - 1 && col >= 1 && col < width - 1) {
        const gx = Math.max(Math.abs(luma[p + 1] - luma[p - 1]), Math.abs(luma[p + 1] - luma[p]));
        const gy = Math.max(
          Math.abs(luma[p + width] - luma[p - width]),
          Math.abs(luma[p + width] - luma[p]),
        );
        borderEdgeSum += gx + gy;
        borderEdgeCount++;
      }
    }
  }

  const bgLuma = sortedPercentile(borderLumas, 0.5);
  const lumaDevs = borderLumas.map((v) => Math.abs(v - bgLuma));
  const bgLumaSpread = sortedPercentile(lumaDevs, 0.5);
  const lumaThreshold = Math.min(48, Math.max(12, bgLumaSpread * 2.2 + 8));

  let bgR = bgLuma;
  let bgG = bgLuma;
  let bgB = bgLuma;
  let colorThreshold = 42;
  if (hasRgba) {
    bgR = sortedPercentile(borderRs, 0.5);
    bgG = sortedPercentile(borderGs, 0.5);
    bgB = sortedPercentile(borderBs, 0.5);
    const colorDevs = borderRs.map(
      (r, i) => Math.abs(r - bgR) + Math.abs(borderGs[i] - bgG) + Math.abs(borderBs[i] - bgB),
    );
    const bgColorSpread = sortedPercentile(colorDevs, 0.5);
    colorThreshold = Math.min(110, Math.max(34, bgColorSpread * 2.2 + 16));
  }

  const bgEdgeMean = borderEdgeCount > 0 ? borderEdgeSum / borderEdgeCount : 0;
  const edgeThreshold = Math.min(40, Math.max(16, bgEdgeMean * 2.4 + 10));

  const rawSalient = new Uint8Array(width * height);
  for (let row = 1; row < height - 1; row++) {
    for (let col = 1; col < width - 1; col++) {
      const p = row * width + col;
      const lumaDiff = Math.abs(luma[p] - bgLuma);
      const gx = Math.max(Math.abs(luma[p + 1] - luma[p - 1]), Math.abs(luma[p + 1] - luma[p]));
      const gy = Math.max(
        Math.abs(luma[p + width] - luma[p - width]),
        Math.abs(luma[p + width] - luma[p]),
      );
      const edgeMag = gx + gy;

      let colorDiff = 0;
      if (hasRgba && rgbaData) {
        const idx = p * 4;
        colorDiff =
          Math.abs(rgbaData[idx] - bgR) +
          Math.abs(rgbaData[idx + 1] - bgG) +
          Math.abs(rgbaData[idx + 2] - bgB);
      }

      if (lumaDiff >= lumaThreshold || edgeMag >= edgeThreshold || colorDiff >= colorThreshold) {
        rawSalient[p] = 1;
      }
    }
  }

  // 3x3 neighborhood filter to reject isolated single-pixel surface specks
  const filtered = new Uint8Array(width * height);
  let fgCount = 0;

  for (let row = 1; row < height - 1; row++) {
    for (let col = 1; col < width - 1; col++) {
      const p = row * width + col;
      if (!rawSalient[p]) continue;
      let neighbors = 0;
      for (let dr = -1; dr <= 1; dr++) {
        const rBase = (row + dr) * width;
        for (let dc = -1; dc <= 1; dc++) {
          if (dr === 0 && dc === 0) continue;
          if (rawSalient[rBase + col + dc]) neighbors++;
        }
      }
      if (neighbors >= 2) {
        filtered[p] = 1;
        fgCount++;
      }
    }
  }

  const interiorPixels = (width - 2) * (height - 2);
  if (fgCount < interiorPixels * 0.015 || fgCount > interiorPixels * 0.92) {
    return null;
  }

  // Morphological hole filling so hollow rims of coins become solid circular discs
  const filled = fillHoles2D(filtered, width, height);

  // 2D connected-component analysis with border margin rejection
  const borderMargin = Math.max(1, Math.floor(Math.min(width, height) * 0.03));
  const comps = labelComponents2D(filled, width, height, borderMargin);

  // Desk cables / wall texture are tiny; collectibles cover more of the frame.
  const minArea = Math.max(10, Math.floor(interiorPixels * 0.02));
  const maxArea = Math.floor(interiorPixels * 0.92);
  const validComps = comps.filter(
    (c) => c.area >= minArea && c.area <= maxArea && c.maxX > c.minX && c.maxY > c.minY,
  );
  if (!validComps.length) {
    return null;
  }

  // A thin band on the frame edge is not the collectible. Drop it even when it
  // is the only bright region, so the lock does not chase a wall or cable.
  const bodyComps = validComps.filter((c) => !isEdgeSliver(c, width, height));
  if (!bodyComps.length) return null;
  const interiorComps = bodyComps.filter((c) => !c.touchesBorder);
  const candidates = interiorComps.length > 0 ? interiorComps : bodyComps;

  let bestComp: Component2D | null = null;
  let bestScore = -1;

  for (const c of candidates) {
    const cx = c.sumX / (c.area * width);
    const cy = c.sumY / (c.area * height);
    const centerDist = Math.hypot(cx - 0.5, cy - 0.5);
    const centerWeight = Math.max(0.15, 1 - 0.65 * centerDist);
    const borderPenalty = c.touchesBorder ? 0.35 : 1.0;
    const score = c.area * centerWeight * borderPenalty;
    if (score > bestScore) {
      bestScore = score;
      bestComp = c;
    }
  }

  if (hand) {
    // Slightly above the old 2% floor so wall outlets / cables are less likely
    // to steal the lock with a false hand block, without missing real fingers.
    const fingerArea = Math.floor(interiorPixels * 0.025);
    hand.inFrame = bodyComps.some(
      (c) => c !== bestComp && c.area >= fingerArea && isFingerReach(c, width, height),
    );
  }

  if (!bestComp || bestComp.maxX <= bestComp.minX || bestComp.maxY <= bestComp.minY) {
    return null;
  }

  let minCol = bestComp.minX;
  let maxCol = bestComp.maxX;
  let minRow = bestComp.minY;
  let maxRow = bestComp.maxY;
  let totalArea = bestComp.area;

  // Merge nearby secondary components that belong to the same collectible
  const padX = Math.max(2, Math.floor(width * 0.05));
  const padY = Math.max(2, Math.floor(height * 0.05));
  for (const c of candidates) {
    if (c === bestComp) continue;
    if (c.minX >= minCol && c.maxX <= maxCol && c.minY >= minRow && c.maxY <= maxRow) {
      totalArea += c.area;
      continue;
    }
    const overlaps =
      c.maxX >= minCol - padX &&
      c.minX <= maxCol + padX &&
      c.maxY >= minRow - padY &&
      c.minY <= maxRow + padY;
    if (overlaps && c.area >= bestComp.area * 0.08) {
      minCol = Math.min(minCol, c.minX);
      maxCol = Math.max(maxCol, c.maxX);
      minRow = Math.min(minRow, c.minY);
      maxRow = Math.max(maxRow, c.maxY);
      totalArea += c.area;
    }
  }

  let minBoundCol = minCol;
  let maxBoundCol = maxCol;
  let minBoundRow = minRow;
  let maxBoundRow = maxRow;
  let salience = filled;
  const looseW = maxCol - minCol + 1;
  const looseH = maxRow - minRow + 1;
  const looseArea = (looseW / width) * (looseH / height);
  // Use pixel aspect (not viewfinder-corrected) so a square holder at 4:3 vf
  // (physicalAspect ≈ 1.33) is not mistaken for a landscape trading card.
  const loosePixelAspect = looseW / Math.max(0.01, looseH);
  const looseLooksLikeCard =
    (loosePixelAspect >= 0.45 && loosePixelAspect <= 0.75) ||
    (loosePixelAspect >= 1.35 && loosePixelAspect <= 2.2);
  // A card that fills under half the frame still grows a dim halo. That halo
  // is tall enough to leave the card aspect band and get labeled a slab.
  // A large lit mat (over half the frame) may hide a much smaller core.
  // A smaller subject only tightens when the core is most of the loose box,
  // so a slab's inner label is left alone.
  let insetCoinOnCard = false;
  if (looseArea >= 0.18) {
    const tightened = brightCoreBounds(luma, width, height, bgLuma);
    const coreIsMostOfBox =
      tightened != null && tightened.areaRatio >= looseArea * 0.58;
    const looseTouchesFrame =
      minCol <= 1 || minRow <= 1 || maxCol >= width - 2 || maxRow >= height - 2;
    const coreCentered =
      tightened != null &&
      (tightened.minCol + tightened.maxCol) / 2 / width >= 0.3 &&
      (tightened.minCol + tightened.maxCol) / 2 / width <= 0.7 &&
      (tightened.minRow + tightened.maxRow) / 2 / height >= 0.3 &&
      (tightened.minRow + tightened.maxRow) / 2 / height <= 0.7;
    const coreW = tightened ? tightened.maxCol - tightened.minCol + 1 : 0;
    const coreH = tightened ? tightened.maxRow - tightened.minRow + 1 : 0;
    const corePhysAspect =
      tightened != null
        ? (coreW * viewfinderAspect) / Math.max(0.01, coreH)
        : 0;
    const coreNearSquare = corePhysAspect >= 0.85 && corePhysAspect <= 1.18;
    // Novelty cards / Halo slabs often print a bright round coin. Do not collapse
    // a card-aspect outer box onto that inset disk — keep the outer collectible.
    insetCoinOnCard =
      looseLooksLikeCard &&
      tightened != null &&
      coreNearSquare &&
      tightened.areaRatio < looseArea * 0.72;
    // A blurry coin's box can run to the frame edge. Keep the bright centered
    // core so the lock follows the coin instead of that edge.
    if (
      tightened &&
      !insetCoinOnCard &&
      tightened.areaRatio < looseArea * 0.85 &&
      tightened.areaRatio >= 0.04 &&
      (looseArea > 0.5 || coreIsMostOfBox || (looseTouchesFrame && coreCentered))
    ) {
      minBoundCol = tightened.minCol;
      maxBoundCol = tightened.maxCol;
      minBoundRow = tightened.minRow;
      maxBoundRow = tightened.maxRow;
      salience = tightened.mask;
    }
  }

  const boxW = maxBoundCol - minBoundCol + 1;
  const boxH = maxBoundRow - minBoundRow + 1;
  const x = minBoundCol / width;
  const y = minBoundRow / height;
  const normW = boxW / width;
  const normH = boxH / height;
  const centerX = x + normW / 2;
  const centerY = y + normH / 2;
  const areaRatio = normW * normH;
  const physicalAspect = (normW * viewfinderAspect) / Math.max(0.01, normH);

  // Evaluate corner fill vs inscribed ellipse to distinguish round coins from square cards/slabs
  const halfW = Math.max(1, boxW / 2);
  const halfH = Math.max(1, boxH / 2);
  const midC = (minBoundCol + maxBoundCol) / 2;
  const midR = (minBoundRow + maxBoundRow) / 2;
  let cornerPixels = 0;
  let cornerFg = 0;
  let boxFg = 0;

  for (let r = minBoundRow; r <= maxBoundRow; r++) {
    for (let c = minBoundCol; c <= maxBoundCol; c++) {
      const isFg = salience[r * width + c] === 1;
      if (isFg) boxFg++;
      const nx = (c - midC) / halfW;
      const ny = (r - midR) / halfH;
      if (nx * nx + ny * ny > 1.05) {
        cornerPixels++;
        if (isFg) cornerFg++;
      }
    }
  }

  const cornerFillRatio = cornerPixels > 0 ? cornerFg / cornerPixels : 0;
  const boxFillRatio = boxFg / Math.max(1, boxW * boxH);
  // Sparse boxes are cables, furniture edges, or wall clutter — not a collectible.
  if (boxFillRatio < 0.42 || areaRatio < 0.035) {
    return null;
  }

  let shape: DetectedShape;
  if (physicalAspect >= 1.58 || physicalAspect <= 0.48) {
    shape = 'note';
  } else if (
    (physicalAspect >= 0.6 && physicalAspect <= 0.84) ||
    (physicalAspect >= 1.19 && physicalAspect <= 1.56)
  ) {
    shape = 'card';
  } else if (physicalAspect < 0.8 || physicalAspect > 1.25) {
    shape = 'slab';
  } else if (boxW >= 18 && boxH >= 18 && cornerFillRatio > 0.68) {
    shape = 'slab';
  } else {
    shape = 'coin';
  }

  const confidence = Math.min(1, Math.max(0.25, boxFillRatio * 1.15));

  let shapeOut = shape;
  let boundMinCol = minBoundCol;
  let boundMaxCol = maxBoundCol;
  let boundMinRow = minBoundRow;
  let boundMaxRow = maxBoundRow;
  // Outer card aspect + bright inset disk → keep the card (Halo / novelty coin-cards).
  // Do not force every loose card-aspect halo onto "card" — a coin with a desk
  // shadow can look loosely rectangular without being a trading card.
  if (insetCoinOnCard && (shape === 'coin' || shape === 'slab')) {
    shapeOut = 'card';
  }
  // Collapse a near-square slab onto a centered coin rim. Card-aspect outers
  // stay cards (inset-coin novelty / trading cards).
  if (
    shapeOut === 'slab' &&
    physicalAspect >= 0.88 &&
    physicalAspect <= 1.14 &&
    !looseLooksLikeCard
  ) {
    const disk = innerCoinRim(
      luma,
      width,
      height,
      minBoundCol,
      maxBoundCol,
      minBoundRow,
      maxBoundRow,
    );
    if (disk) {
      boundMinCol = disk.minCol;
      boundMaxCol = disk.maxCol;
      boundMinRow = disk.minRow;
      boundMaxRow = disk.maxRow;
      shapeOut = 'coin';
    }
  }

  const outW = boundMaxCol - boundMinCol + 1;
  const outH = boundMaxRow - boundMinRow + 1;
  const outX = boundMinCol / width;
  const outY = boundMinRow / height;
  const outNormW = outW / width;
  const outNormH = outH / height;

  return {
    x: outX,
    y: outY,
    width: outNormW,
    height: outNormH,
    centerX: outX + outNormW / 2,
    centerY: outY + outNormH / 2,
    areaRatio: outNormW * outNormH,
    physicalAspect: (outNormW * viewfinderAspect) / Math.max(0.01, outNormH),
    shape: shapeOut,
    confidence,
  };
}

/**
 * Exponential Moving Average (EMA) smoother for live bounding-box coordinates
 * to prevent reticle jitter between viewfinder evaluation ticks.
 */
export function smoothSubjectBox(
  prev: SubjectBox | null,
  next: SubjectBox | null,
  alpha = 0.25,
  viewfinderAspect = DEFAULT_VIEWFINDER_ASPECT,
): SubjectBox | null {
  if (!next) return null;
  if (!prev) return next;
  const clampedAlpha = Math.min(1, Math.max(0.05, alpha));
  const keep = 1 - clampedAlpha;

  const x = prev.x * keep + next.x * clampedAlpha;
  const y = prev.y * keep + next.y * clampedAlpha;
  const width = prev.width * keep + next.width * clampedAlpha;
  const height = prev.height * keep + next.height * clampedAlpha;
  const centerX = x + width / 2;
  const centerY = y + height / 2;
  const areaRatio = width * height;
  const physicalAspect = (width * viewfinderAspect) / Math.max(0.01, height);

  return {
    x,
    y,
    width,
    height,
    centerX,
    centerY,
    areaRatio,
    physicalAspect,
    shape: next.shape,
    confidence: prev.confidence * keep + next.confidence * clampedAlpha,
  };
}

/**
 * Evaluate framing state for the detected subject bounding box.
 */
export function evaluateFramingState(subjectBox: SubjectBox | null): FramingState {
  if (!subjectBox) return 'none';
  const touchesEdge =
    subjectBox.x <= 0.015 ||
    subjectBox.y <= 0.015 ||
    subjectBox.x + subjectBox.width >= 0.985 ||
    subjectBox.y + subjectBox.height >= 0.985;
  if (touchesEdge) return 'edge_clipped';
  if (subjectBox.areaRatio < 0.04 || (subjectBox.width < 0.16 && subjectBox.height < 0.16)) {
    return 'too_small';
  }
  const centerOffset = Math.hypot(subjectBox.centerX - 0.5, subjectBox.centerY - 0.5);
  // Slightly looser so handheld coins still reach "locked" for soft-assist green.
  if (centerOffset > 0.38) {
    return 'off_center';
  }
  return 'locked';
}

/**
 * Compute mean gradient sharpness score for a grayscale luma buffer.
 * Used to rank burst frames and select the sharpest capture.
 */
export function computeSharpnessScore(
  luma: Float32Array,
  width: number,
  height: number,
  region?: { x: number; y: number; width: number; height: number } | null,
): number {
  if (width < 3 || height < 3) return 0;
  let x0 = 1;
  let y0 = 1;
  let x1 = width - 1;
  let y1 = height - 1;
  if (region && region.width > 0.04 && region.height > 0.04) {
    x0 = Math.max(1, Math.floor(region.x * width));
    y0 = Math.max(1, Math.floor(region.y * height));
    x1 = Math.min(width - 1, Math.ceil((region.x + region.width) * width));
    y1 = Math.min(height - 1, Math.ceil((region.y + region.height) * height));
    if (x1 - x0 < 3 || y1 - y0 < 3) {
      x0 = 1;
      y0 = 1;
      x1 = width - 1;
      y1 = height - 1;
    }
  }
  let edgeSum = 0;
  let edgeCount = 0;
  for (let row = y0; row < y1; row++) {
    for (let col = x0; col < x1; col++) {
      const p = row * width + col;
      const gx = Math.max(Math.abs(luma[p + 1] - luma[p - 1]), Math.abs(luma[p + 1] - luma[p]));
      const gy = Math.max(
        Math.abs(luma[p + width] - luma[p - width]),
        Math.abs(luma[p + width] - luma[p]),
      );
      edgeSum += gx + gy;
      edgeCount++;
    }
  }
  return edgeCount > 0 ? edgeSum / edgeCount : 0;
}

/**
 * Evaluate exposure, subject-scoped sharpness, specular glare, frame-to-frame
 * stability, live subject bounding box, and shape classification.
 */
export function evaluateFrameMetrics(
  luma: Float32Array,
  prevLuma: Float32Array | null,
  width: number,
  height: number,
  currentZoom: number,
  rgbaData?: Uint8ClampedArray | null,
  prevSubjectBox?: SubjectBox | null,
  viewfinderAspect = DEFAULT_VIEWFINDER_ASPECT,
): FrameMetricsResult {
  const totalPixels = width * height;
  let sumLuma = 0;
  let sumDiff = 0;

  for (let i = 0; i < totalPixels; i++) {
    sumLuma += luma[i];
    if (prevLuma && prevLuma.length === totalPixels) {
      sumDiff += Math.abs(luma[i] - prevLuma[i]);
    }
  }

  const meanLuma = totalPixels > 0 ? sumLuma / totalPixels : 0;
  const meanFrameDiff =
    prevLuma && prevLuma.length === totalPixels && totalPixels > 0
      ? sumDiff / totalPixels
      : Number.POSITIVE_INFINITY;

  const hand = { inFrame: false };
  const rawSubjectBox = detectSubjectBox(luma, width, height, rgbaData, viewfinderAspect, hand);
  const subjectBox = smoothSubjectBox(prevSubjectBox ?? null, rawSubjectBox);
  const hasSubject = subjectBox !== null;
  const framingState = evaluateFramingState(subjectBox);
  const detectedShape: DetectedShape = subjectBox?.shape ?? 'coin';

  // Scope inner sharpness & glare evaluation to the detected subject box when present
  const innerX0 = subjectBox
    ? Math.max(1, Math.floor(subjectBox.x * width))
    : Math.floor(width * 0.325);
  const innerX1 = subjectBox
    ? Math.min(width - 2, Math.ceil((subjectBox.x + subjectBox.width) * width))
    : Math.ceil(width * 0.675);
  const innerY0 = subjectBox
    ? Math.max(1, Math.floor(subjectBox.y * height))
    : Math.floor(height * 0.325);
  const innerY1 = subjectBox
    ? Math.min(height - 2, Math.ceil((subjectBox.y + subjectBox.height) * height))
    : Math.ceil(height * 0.675);

  const innerW = Math.max(1, innerX1 - innerX0);
  const innerH = Math.max(1, innerY1 - innerY0);
  const coreX0 = innerX0 + Math.floor(innerW * 0.28);
  const coreX1 = innerX1 - Math.floor(innerW * 0.28);
  const coreY0 = innerY0 + Math.floor(innerH * 0.28);
  const coreY1 = innerY1 - Math.floor(innerH * 0.28);

  const outerX0 = Math.floor(width * 0.1);
  const outerX1 = Math.ceil(width * 0.9);
  const outerY0 = Math.floor(height * 0.1);
  const outerY1 = Math.ceil(height * 0.9);

  let edgeSum = 0;
  let edgeCount = 0;
  let innerEdgeSum = 0;
  let innerCount = 0;
  let coreEdgeSum = 0;
  let coreCount = 0;
  let innerLumaSum = 0;
  let ringEdgeSum = 0;
  let ringCount = 0;

  for (let row = 1; row < height - 1; row++) {
    for (let col = 1; col < width - 1; col++) {
      const p = row * width + col;
      const gx = Math.max(Math.abs(luma[p + 1] - luma[p - 1]), Math.abs(luma[p + 1] - luma[p]));
      const gy = Math.max(
        Math.abs(luma[p + width] - luma[p - width]),
        Math.abs(luma[p + width] - luma[p]),
      );
      const g = gx + gy;
      edgeSum += g;
      edgeCount++;

      const inInner = col >= innerX0 && col <= innerX1 && row >= innerY0 && row <= innerY1;
      if (inInner) {
        innerEdgeSum += g;
        innerLumaSum += luma[p];
        innerCount++;
        if (col >= coreX0 && col <= coreX1 && row >= coreY0 && row <= coreY1) {
          coreEdgeSum += g;
          coreCount++;
        }
      } else if (col >= outerX0 && col <= outerX1 && row >= outerY0 && row <= outerY1) {
        ringEdgeSum += g;
        ringCount++;
      }
    }
  }

  const meanEdge = edgeCount > 0 ? edgeSum / edgeCount : 0;
  const innerEdge = innerCount > 0 ? innerEdgeSum / innerCount : 0;
  const coreEdge = coreCount > 0 ? coreEdgeSum / coreCount : innerEdge;
  const innerLuma = innerCount > 0 ? innerLumaSum / innerCount : meanLuma;
  const { glareRatio, hotspotFraction, hasGlare } = computeGlareHotspot(
    luma,
    width,
    height,
    innerX0,
    innerY0,
    innerX1,
    innerY1,
    rgbaData,
  );
  const ringEdge = ringCount > 0 ? ringEdgeSum / ringCount : 0;

  const boxMoved =
    prevSubjectBox && subjectBox
      ? Math.hypot(
          subjectBox.centerX - prevSubjectBox.centerX,
          subjectBox.centerY - prevSubjectBox.centerY,
        ) > 0.08
      : false;
  const isSteady = prevLuma !== null && meanFrameDiff < 22 && !boxMoved;

  // Never let textured background desks (meanEdge) or outer capsule rims hide
  // a blurry coin interior: use the inset core when a subject box is present.
  const effectiveEdge =
    subjectBox && coreCount >= 16
      ? Math.min(innerEdge, coreEdge * 1.35)
      : subjectBox && innerCount > 0
        ? innerEdge
        : Math.max(meanEdge, innerEdge * 0.75);

  let quality: FrameQuality;
  if (hasGlare) {
    quality = { label: 'Tilt slightly to reduce glare', tone: 'warn', isGood: false };
  } else if (innerLuma < 45 && meanLuma < 45) {
    quality = { label: 'Too dark — add more light', tone: 'warn', isGood: false };
  } else if (innerLuma > 238 || meanLuma > 238) {
    quality = { label: 'Too bright — reduce glare', tone: 'warn', isGood: false };
  } else if (framingState === 'none') {
    quality = { label: 'Place coin, note, bar, or slab in frame', tone: 'warn', isGood: false };
  } else if (framingState === 'edge_clipped') {
    quality = {
      label: 'Move back slightly — keep item edges inside frame',
      tone: 'warn',
      isGood: false,
    };
  } else if (framingState === 'too_small') {
    quality = { label: 'Move closer or tap 2x zoom', tone: 'warn', isGood: false };
  } else if (framingState === 'off_center') {
    quality = { label: 'Center item inside viewfinder', tone: 'warn', isGood: false };
  } else if (effectiveEdge < 4.5) {
    quality = { label: 'Focus slightly farther back for sharper detail', tone: 'warn', isGood: false };
  } else {
    quality = {
      label: isSteady ? 'Locked & sharp — ready' : 'Ready to capture',
      tone: 'good',
      isGood: true,
    };
  }

  let recommendedZoom = currentZoom;
  if (currentZoom < 2.0 && framingState === 'too_small') {
    recommendedZoom = Math.min(2.0, Number((currentZoom + 0.5).toFixed(2)));
  } else if (currentZoom < 2.0 && innerEdge > 12 && innerEdge / (ringEdge + 1) > 1.8) {
    recommendedZoom = Math.min(2.0, Number((currentZoom + 0.25).toFixed(2)));
  }

  return {
    meanLuma,
    innerLuma,
    meanEdge,
    meanFrameDiff,
    innerEdge,
    ringEdge,
    glareRatio,
    hotspotFraction,
    hasGlare,
    isSteady,
    hasSubject,
    framingState,
    subjectBox,
    detectedShape,
    quality,
    recommendedZoom,
    handInFrame: hand.inFrame,
  };
}

/**
 * Evaluate localized specular glare over the central 70% of an RGBA buffer.
 * Returns `{ hasGlare, glareRatio }`.
 */
export function evaluateRgbaGlare(
  rgba: Uint8ClampedArray,
  w: number,
  h: number,
  threshold = 0.12,
): { hasGlare: boolean; glareRatio: number } {
  if (w < 8 || h < 8 || rgba.length < w * h * 4) {
    return { hasGlare: false, glareRatio: 0 };
  }
  const x0 = Math.floor(w * 0.15);
  const x1 = Math.ceil(w * 0.85);
  const y0 = Math.floor(h * 0.15);
  const y1 = Math.ceil(h * 0.85);
  let glareCount = 0;
  let total = 0;
  for (let y = y0; y < y1; y++) {
    for (let x = x0; x < x1; x++) {
      const i = (y * w + x) * 4;
      const r = rgba[i];
      const g = rgba[i + 1];
      const b = rgba[i + 2];
      const luma = 0.299 * r + 0.587 * g + 0.114 * b;
      const spread = Math.max(r, g, b) - Math.min(r, g, b);
      if (luma >= 242 && spread <= 30) {
        glareCount++;
      }
      total++;
    }
  }
  const glareRatio = total > 0 ? glareCount / total : 0;
  return { hasGlare: glareRatio > threshold, glareRatio };
}
