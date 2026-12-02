/**
 * Shared 2D binary morphology, O(N) 256-bin histogram median, and zero-allocation
 * 4-connected component extraction used by both cameraMetrics and autoCrop.
 */

export interface Component2D {
  area: number;
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
  sumX: number;
  sumY: number;
  touchesBorder: boolean;
}

/**
 * Computes the median of 0..255 byte values in O(N) time using a fixed 256-bin histogram,
 * avoiding O(N log N) array copies and sorts on every video frame.
 */
export function medianByteHistogram(values: ArrayLike<number>): number {
  const len = values.length;
  if (len === 0) return 0;

  const hist = new Uint32Array(256);
  for (let i = 0; i < len; i++) {
    let v = values[i] | 0;
    if (v < 0) v = 0;
    else if (v > 255) v = 255;
    hist[v]++;
  }

  const target = len >> 1;
  let count = 0;
  // The cumulative count reaches `len > target` by the last bin, so 255 is the fallback.
  for (let bin = 0; bin < 255; bin++) {
    count += hist[bin];
    if (count > target) {
      return bin;
    }
  }
  return 255;
}

export function dilateMask(
  mask: Uint8Array,
  w: number,
  h: number,
  radius = 1
): Uint8Array {
  const out = new Uint8Array(w * h);
  for (let y = 0; y < h; y++) {
    const y0 = Math.max(0, y - radius);
    const y1 = Math.min(h - 1, y + radius);
    for (let x = 0; x < w; x++) {
      const x0 = Math.max(0, x - radius);
      const x1 = Math.min(w - 1, x + radius);
      let on = 0;
      for (let yy = y0; yy <= y1 && !on; yy++) {
        const row = yy * w;
        for (let xx = x0; xx <= x1; xx++) {
          if (mask[row + xx]) {
            on = 1;
            break;
          }
        }
      }
      out[y * w + x] = on;
    }
  }
  return out;
}

export function erodeMask(
  mask: Uint8Array,
  w: number,
  h: number,
  radius = 1
): Uint8Array {
  const out = new Uint8Array(w * h);
  for (let y = 0; y < h; y++) {
    const y0 = Math.max(0, y - radius);
    const y1 = Math.min(h - 1, y + radius);
    for (let x = 0; x < w; x++) {
      const x0 = Math.max(0, x - radius);
      const x1 = Math.min(w - 1, x + radius);
      let allOn = 1;
      for (let yy = y0; yy <= y1 && allOn; yy++) {
        const row = yy * w;
        for (let xx = x0; xx <= x1; xx++) {
          if (!mask[row + xx]) {
            allOn = 0;
            break;
          }
        }
      }
      out[y * w + x] = allOn;
    }
  }
  return out;
}

/**
 * Flood-fills from border zeros using inlined 4-neighbor checks (zero per-pixel GC).
 */
export function fillMaskHoles(mask: Uint8Array, w: number, h: number): Uint8Array {
  const n = w * h;
  const outside = new Uint8Array(n);
  const queue = new Int32Array(n);
  let head = 0;
  let tail = 0;

  for (let x = 0; x < w; x++) {
    if (!mask[x]) {
      outside[x] = 1;
      queue[tail++] = x;
    }
    const bot = (h - 1) * w + x;
    if (!mask[bot] && !outside[bot]) {
      outside[bot] = 1;
      queue[tail++] = bot;
    }
  }
  for (let y = 1; y < h - 1; y++) {
    const left = y * w;
    if (!mask[left] && !outside[left]) {
      outside[left] = 1;
      queue[tail++] = left;
    }
    const right = y * w + (w - 1);
    if (!mask[right] && !outside[right]) {
      outside[right] = 1;
      queue[tail++] = right;
    }
  }

  while (head < tail) {
    const p = queue[head++];
    const x = p % w;
    const y = (p - x) / w;
    if (x > 0) {
      const nIdx = p - 1;
      if (!mask[nIdx] && !outside[nIdx]) {
        outside[nIdx] = 1;
        queue[tail++] = nIdx;
      }
    }
    if (x < w - 1) {
      const nIdx = p + 1;
      if (!mask[nIdx] && !outside[nIdx]) {
        outside[nIdx] = 1;
        queue[tail++] = nIdx;
      }
    }
    if (y > 0) {
      const nIdx = p - w;
      if (!mask[nIdx] && !outside[nIdx]) {
        outside[nIdx] = 1;
        queue[tail++] = nIdx;
      }
    }
    if (y < h - 1) {
      const nIdx = p + w;
      if (!mask[nIdx] && !outside[nIdx]) {
        outside[nIdx] = 1;
        queue[tail++] = nIdx;
      }
    }
  }

  const out = new Uint8Array(n);
  for (let i = 0; i < n; i++) {
    out[i] = outside[i] ? 0 : 1;
  }
  return out;
}

/**
 * Extracts 4-connected foreground components using inlined neighbor checks.
 */
export function extractComponents2D(
  mask: Uint8Array,
  w: number,
  h: number,
  borderMargin = 1
): Component2D[] {
  const n = w * h;
  const seen = new Uint8Array(n);
  const queue = new Int32Array(n);
  const comps: Component2D[] = [];

  for (let start = 0; start < n; start++) {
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
      if (
        x <= borderMargin ||
        x >= w - 1 - borderMargin ||
        y <= borderMargin ||
        y >= h - 1 - borderMargin
      ) {
        c.touchesBorder = true;
      }
      if (x > 0) {
        const nIdx = p - 1;
        if (mask[nIdx] && !seen[nIdx]) {
          seen[nIdx] = 1;
          queue[tail++] = nIdx;
        }
      }
      if (x < w - 1) {
        const nIdx = p + 1;
        if (mask[nIdx] && !seen[nIdx]) {
          seen[nIdx] = 1;
          queue[tail++] = nIdx;
        }
      }
      if (y > 0) {
        const nIdx = p - w;
        if (mask[nIdx] && !seen[nIdx]) {
          seen[nIdx] = 1;
          queue[tail++] = nIdx;
        }
      }
      if (y < h - 1) {
        const nIdx = p + w;
        if (mask[nIdx] && !seen[nIdx]) {
          seen[nIdx] = 1;
          queue[tail++] = nIdx;
        }
      }
    }
    comps.push(c);
  }
  return comps;
}
