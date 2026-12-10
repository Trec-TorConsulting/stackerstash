import { decode as decodeJpeg } from 'jpeg-js';
import { manipulateAsync, SaveFormat } from 'expo-image-manipulator';
import { computeGlareHotspot } from './cameraMetrics';

const SAMPLE_DIM = 96;

export interface ReviewGlareResult {
  hasGlare: boolean;
  glareRatio: number;
  hotspotFraction: number;
}

function base64ToBytes(base64: string): Uint8Array {
  const clean = base64.replace(/^data:image\/\w+;base64,/, '');
  const binary = globalThis.atob(clean);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) out[i] = binary.charCodeAt(i);
  return out;
}

/**
 * Evaluate a captured/staged image URI for localized specular glare.
 * Never throws; returns `{ hasGlare: false, glareRatio: 0, hotspotFraction: 0 }` on decode failure.
 */
export async function evaluateImageUriGlare(uri: string): Promise<ReviewGlareResult> {
  try {
    const out = await manipulateAsync(uri, [{ resize: { width: SAMPLE_DIM } }], {
      compress: 0.75,
      format: SaveFormat.JPEG,
      base64: true,
    });
    if (!out?.base64) {
      return { hasGlare: false, glareRatio: 0, hotspotFraction: 0 };
    }
    const decoded = decodeJpeg(base64ToBytes(out.base64), { useTArray: true });
    const w = decoded.width;
    const h = decoded.height;
    if (!w || !h || decoded.data.length < w * h * 4) {
      return { hasGlare: false, glareRatio: 0, hotspotFraction: 0 };
    }
    const rgba = new Uint8ClampedArray(decoded.data.buffer, decoded.data.byteOffset, w * h * 4);
    const luma = new Float32Array(w * h);
    for (let i = 0; i < w * h; i += 1) {
      const p = i * 4;
      luma[i] = 0.299 * rgba[p] + 0.587 * rgba[p + 1] + 0.114 * rgba[p + 2];
    }
    const x0 = Math.floor(w * 0.15);
    const x1 = Math.min(w - 1, Math.ceil(w * 0.85));
    const y0 = Math.floor(h * 0.15);
    const y1 = Math.min(h - 1, Math.ceil(h * 0.85));
    return computeGlareHotspot(luma, w, h, x0, y0, x1, y1, rgba);
  } catch {
    return { hasGlare: false, glareRatio: 0, hotspotFraction: 0 };
  }
}
