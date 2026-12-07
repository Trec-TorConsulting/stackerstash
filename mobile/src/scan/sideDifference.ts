import { decode as decodeJpeg } from 'jpeg-js';
import { manipulateAsync, SaveFormat } from 'expo-image-manipulator';

const GRID = 48;
const SHIFT = 2;
const FACE = 16;
/** Correlation of the face detail, not the round outline. */
export const SAME_SIDE_CORRELATION = 0.72;

export function sidesLookTheSame(
  front: ArrayLike<number>,
  back: ArrayLike<number>,
  size = GRID,
): boolean {
  if (front.length !== size * size || back.length !== size * size) return false;
  const frontFace = faceDetail(front, size);
  const backFace = faceDetail(back, size);
  if (!frontFace || !backFace) return false;
  let best = 0;
  let rotated: ArrayLike<number> = backFace;
  for (let turn = 0; turn < 4; turn += 1) {
    if (turn > 0) rotated = rotateQuarter(rotated, FACE);
    for (let dy = -SHIFT; dy <= SHIFT; dy += 1) {
      for (let dx = -SHIFT; dx <= SHIFT; dx += 1) {
        const score = correlation(frontFace, rotated, FACE, dx, dy);
        if (score > best) best = score;
      }
    }
  }
  return best >= SAME_SIDE_CORRELATION;
}

/**
 * High-pass of the inside of the subject. The shared round rim and the mat
 * are left out, so the front and back of one coin do not match.
 */
function faceDetail(values: ArrayLike<number>, size: number): Float32Array | null {
  const bg = borderMedian(values, size);
  let minX = size;
  let minY = size;
  let maxX = -1;
  let maxY = -1;
  let count = 0;
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      if (Math.abs((values[y * size + x] ?? 0) - bg) <= 18) continue;
      count += 1;
      if (x < minX) minX = x;
      if (y < minY) minY = y;
      if (x > maxX) maxX = x;
      if (y > maxY) maxY = y;
    }
  }
  if (count < size * size * 0.04 || maxX < minX) {
    minX = Math.floor(size * 0.3);
    minY = Math.floor(size * 0.3);
    maxX = Math.ceil(size * 0.7) - 1;
    maxY = Math.ceil(size * 0.7) - 1;
  }
  const insetX = Math.max(1, Math.floor((maxX - minX + 1) * 0.28));
  const insetY = Math.max(1, Math.floor((maxY - minY + 1) * 0.28));
  const x0 = minX + insetX;
  const y0 = minY + insetY;
  const x1 = maxX - insetX;
  const y1 = maxY - insetY;
  if (x1 - x0 < 3 || y1 - y0 < 3) return null;
  const raw = new Float32Array(FACE * FACE);
  for (let y = 0; y < FACE; y += 1) {
    const sy = y0 + Math.floor(((y + 0.5) / FACE) * (y1 - y0 + 1));
    for (let x = 0; x < FACE; x += 1) {
      const sx = x0 + Math.floor(((x + 0.5) / FACE) * (x1 - x0 + 1));
      raw[y * FACE + x] = values[Math.min(size - 1, sy) * size + Math.min(size - 1, sx)] ?? 0;
    }
  }
  const detail = highPass(raw, FACE);
  let energy = 0;
  for (let i = 0; i < detail.length; i += 1) energy += detail[i] * detail[i];
  if (energy / detail.length < 4) return null;
  return detail;
}

function borderMedian(values: ArrayLike<number>, size: number): number {
  const samples: number[] = [];
  for (let i = 0; i < size; i += 1) {
    samples.push(values[i] ?? 0, values[(size - 1) * size + i] ?? 0);
    samples.push(values[i * size] ?? 0, values[i * size + size - 1] ?? 0);
  }
  samples.sort((a, b) => a - b);
  return samples[samples.length >> 1] ?? 0;
}

function highPass(values: Float32Array, size: number): Float32Array {
  const out = new Float32Array(size * size);
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      let sum = 0;
      let n = 0;
      for (let dy = -1; dy <= 1; dy += 1) {
        const yy = y + dy;
        if (yy < 0 || yy >= size) continue;
        for (let dx = -1; dx <= 1; dx += 1) {
          const xx = x + dx;
          if (xx < 0 || xx >= size) continue;
          sum += values[yy * size + xx];
          n += 1;
        }
      }
      out[y * size + x] = values[y * size + x] - sum / Math.max(1, n);
    }
  }
  return out;
}

/**
 * True when the back photo is another view of the front. A failed read does
 * not block capture.
 */
export async function capturesAreSameSide(frontUri: string, backUri: string): Promise<boolean> {
  try {
    const [front, back] = await Promise.all([readLumaGrid(frontUri), readLumaGrid(backUri)]);
    if (!front || !back) return false;
    return sidesLookTheSame(front, back, GRID);
  } catch {
    return false;
  }
}

async function readLumaGrid(uri: string): Promise<Float32Array | null> {
  const out = await manipulateAsync(uri, [{ resize: { width: GRID, height: GRID } }], {
    compress: 0.7,
    format: SaveFormat.JPEG,
    base64: true,
  });
  if (!out.base64) return null;
  const decoded = decodeJpeg(base64ToBytes(out.base64), { useTArray: true });
  if (!decoded.width || !decoded.height || decoded.data.length < 4) return null;
  const luma = new Float32Array(GRID * GRID);
  for (let y = 0; y < GRID; y += 1) {
    const sy = Math.min(decoded.height - 1, Math.floor((y / GRID) * decoded.height));
    for (let x = 0; x < GRID; x += 1) {
      const sx = Math.min(decoded.width - 1, Math.floor((x / GRID) * decoded.width));
      const i = (sy * decoded.width + sx) * 4;
      luma[y * GRID + x] =
        decoded.data[i] * 0.299 + decoded.data[i + 1] * 0.587 + decoded.data[i + 2] * 0.114;
    }
  }
  return luma;
}

function base64ToBytes(base64: string): Uint8Array {
  const clean = base64.replace(/^data:image\/\w+;base64,/, '');
  const binary = globalThis.atob(clean);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) out[i] = binary.charCodeAt(i);
  return out;
}

function rotateQuarter(values: ArrayLike<number>, size: number): Float32Array {
  const out = new Float32Array(size * size);
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      out[x * size + (size - 1 - y)] = values[y * size + x] ?? 0;
    }
  }
  return out;
}

function correlation(
  front: ArrayLike<number>,
  back: ArrayLike<number>,
  size: number,
  dx: number,
  dy: number,
): number {
  let sumA = 0;
  let sumB = 0;
  let sumAA = 0;
  let sumBB = 0;
  let sumAB = 0;
  let n = 0;
  for (let y = 0; y < size; y += 1) {
    const yb = y + dy;
    if (yb < 0 || yb >= size) continue;
    for (let x = 0; x < size; x += 1) {
      const xb = x + dx;
      if (xb < 0 || xb >= size) continue;
      const va = front[y * size + x] ?? 0;
      const vb = back[yb * size + xb] ?? 0;
      sumA += va;
      sumB += vb;
      sumAA += va * va;
      sumBB += vb * vb;
      sumAB += va * vb;
      n += 1;
    }
  }
  if (n < (size * size) / 2) return 0;
  const meanA = sumA / n;
  const meanB = sumB / n;
  const varA = sumAA / n - meanA * meanA;
  const varB = sumBB / n - meanB * meanB;
  if (varA < 4 || varB < 4) return 0;
  return (sumAB / n - meanA * meanB) / Math.sqrt(varA * varB);
}
