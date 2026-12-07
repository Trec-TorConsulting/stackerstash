import fs from 'fs';
import path from 'path';
import { decode as decodeJpeg, encode as encodeJpeg } from 'jpeg-js';
import {
  advanceGuidedLock,
  createInitialGuidedLockState,
  type ScanShapeMode,
} from '../../assist/guidedLock';
import { analyzeJpegBase64ToGuidedSample } from '../../assist/guidedPreviewAnalysis';

const FIXTURES = path.join(__dirname, '..', 'fixtures');

function readFixtureBase64(name: string): string {
  const bytes = fs.readFileSync(path.join(FIXTURES, name));
  return bytes.toString('base64');
}

/** Place a subject JPEG onto a woven desk so the detector sees a bordered collectible. */
function deskCompositeBase64(subjectName: string, scale = 0.62): string {
  const decoded = decodeJpeg(fs.readFileSync(path.join(FIXTURES, subjectName)), { useTArray: true });
  const deskW = 320;
  const deskH = 240;
  const rgba = new Uint8ClampedArray(deskW * deskH * 4);
  for (let y = 0; y < deskH; y++) {
    for (let x = 0; x < deskW; x++) {
      const i = (y * deskW + x) * 4;
      const v = 28 + ((x >> 2) + (y >> 2)) % 2 * 14;
      rgba[i] = v;
      rgba[i + 1] = v + 1;
      rgba[i + 2] = v + 3;
      rgba[i + 3] = 255;
    }
  }
  const sw = Math.round(deskW * scale);
  const sh = Math.round(sw * (decoded.height / decoded.width));
  const ox = Math.floor((deskW - sw) / 2);
  const oy = Math.floor((deskH - sh) / 2);
  for (let y = 0; y < sh; y++) {
    const sy = Math.min(decoded.height - 1, Math.floor((y / sh) * decoded.height));
    for (let x = 0; x < sw; x++) {
      const sx = Math.min(decoded.width - 1, Math.floor((x / sw) * decoded.width));
      const si = (sy * decoded.width + sx) * 4;
      const dx = ox + x;
      const dy = oy + y;
      if (dx < 0 || dy < 0 || dx >= deskW || dy >= deskH) continue;
      const di = (dy * deskW + dx) * 4;
      rgba[di] = decoded.data[si];
      rgba[di + 1] = decoded.data[si + 1];
      rgba[di + 2] = decoded.data[si + 2];
      rgba[di + 3] = 255;
    }
  }
  const encoded = encodeJpeg({ data: rgba, width: deskW, height: deskH }, 85);
  const bytes = encoded.data as Uint8Array;
  let binary = '';
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  return globalThis.btoa(binary);
}

function feedLock(b64: string, mode: ScanShapeMode, n = 10) {
  let state = createInitialGuidedLockState();
  let prev: Float32Array | null = null;
  const samples = [];
  for (let i = 0; i < n; i++) {
    const { sample, luma, effectiveMode } = analyzeJpegBase64ToGuidedSample(
      b64,
      mode,
      prev,
      1_000_000 + i * 100
    );
    prev = luma;
    samples.push(sample);
    // Lock against auto-derived shape (same as GuidedScanScreen shapeModeRef)
    state = advanceGuidedLock(state, sample, effectiveMode);
  }
  return { state, last: samples[samples.length - 1] };
}

describe('Guided 4.3 device-photo fixtures', () => {
  it('penny reverse on desk: coin mode detects subject and advances lock', () => {
    const b64 = deskCompositeBase64('penny-misid-reverse.jpg', 0.42);
    const { state, last } = feedLock(b64, 'coin', 12);
    expect(last.box).not.toBeNull();
    expect(state.progress).toBeGreaterThan(0);
  });

  it('Pokémon card on desk: card mode detects portrait subject', () => {
    const b64 = deskCompositeBase64('pokemon-reverse.jpg', 0.5);
    const { state, last } = feedLock(b64, 'card', 12);
    expect(last.box).not.toBeNull();
    expect(last.box!.height).toBeGreaterThan(last.box!.width * 0.95);
    expect(state.gates.presence || state.progress > 0 || state.completed).toBe(true);
  });

  it('sports card on desk: card mode detects portrait subject and can lock green', () => {
    const b64 = deskCompositeBase64('score-obverse.jpg', 0.5);
    const { state, last } = feedLock(b64, 'card', 14);
    expect(last.box).not.toBeNull();
    expect(last.box!.height).toBeGreaterThan(last.box!.width * 0.95);
    // Shape-aware card sharpness floor (0.32) lets a steady device still clear green.
    expect(state.lockReady || state.completed || state.progress >= 0.85).toBe(true);
  });

  it('$100 note on desk: note mode detects landscape subject and can lock green', () => {
    // Real vault still composited onto carbon fiber (device photo path without CoreDevice).
    const b64 = readFixtureBase64('us100-obverse-desk.jpg');
    const { state, last } = feedLock(b64, 'note', 14);
    expect(last.box).not.toBeNull();
    expect(last.box!.width).toBeGreaterThan(last.box!.height);
    expect(state.lockReady || state.completed || state.progress >= 0.85).toBe(true);
  });

  it('raw empty-ish desk weave never completes', () => {
    // synthesize empty desk jpeg without subject
    const deskW = 160;
    const deskH = 120;
    const rgba = new Uint8ClampedArray(deskW * deskH * 4);
    for (let i = 0; i < deskW * deskH; i++) {
      const v = 30 + (i % 2) * 10;
      rgba[i * 4] = v;
      rgba[i * 4 + 1] = v + 1;
      rgba[i * 4 + 2] = v + 2;
      rgba[i * 4 + 3] = 255;
    }
    const encoded = encodeJpeg({ data: rgba, width: deskW, height: deskH }, 80);
    const bytes = encoded.data as Uint8Array;
    let binary = '';
    for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
    const b64 = globalThis.btoa(binary);
    const { state, last } = feedLock(b64, 'coin', 15);
    expect(last.box).toBeNull();
    expect(state.completed).toBe(false);
    expect(state.progress).toBe(0);
  });
});
