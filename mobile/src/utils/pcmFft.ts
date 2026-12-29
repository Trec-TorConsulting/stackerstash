/** Pure TypeScript Radix-2 Cooley-Tukey FFT peak extractor for mobile PCM acoustic ping capture. */

import { hasMeasuredAcousticProfile, type PhysicalProfile } from './physicalAuth';

export interface FrequencyPeak {
  hz: number;
  magnitude: number;
}

export function nextPow2(n: number): number {
  let p = 1;
  while (p < n) p <<= 1;
  return p;
}

/** Apply a Hann window and compute magnitude spectrum for real PCM samples. */
export function computeMagnitudeSpectrum(samples: Float32Array | number[]): Float64Array {
  const n = nextPow2(samples.length);
  const re = new Float64Array(n);
  const im = new Float64Array(n);
  const len = samples.length;
  for (let i = 0; i < len; i++) {
    const window = 0.5 * (1 - Math.cos((2 * Math.PI * i) / Math.max(1, len - 1)));
    re[i] = samples[i] * window;
  }

  // Bit-reversal permutation
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      const tr = re[i];
      re[i] = re[j];
      re[j] = tr;
    }
  }

  // Iterative Cooley-Tukey butterfly stages
  for (let size = 2; size <= n; size <<= 1) {
    const half = size >> 1;
    const step = (-2 * Math.PI) / size;
    const wRe = Math.cos(step);
    const wIm = Math.sin(step);
    for (let start = 0; start < n; start += size) {
      let curRe = 1;
      let curIm = 0;
      for (let k = 0; k < half; k++) {
        const i0 = start + k;
        const i1 = i0 + half;
        const tRe = curRe * re[i1] - curIm * im[i1];
        const tIm = curRe * im[i1] + curIm * re[i1];
        re[i1] = re[i0] - tRe;
        im[i1] = im[i0] - tIm;
        re[i0] += tRe;
        im[i0] += tIm;
        const nextRe = curRe * wRe - curIm * wIm;
        curIm = curRe * wIm + curIm * wRe;
        curRe = nextRe;
      }
    }
  }

  const mags = new Float64Array(n >> 1);
  for (let i = 0; i < mags.length; i++) {
    mags[i] = Math.hypot(re[i], im[i]) / (n / 2);
  }
  return mags;
}

/** Extract dominant flexural resonance peaks (f1, f2, f3) from 16-bit PCM or normalized samples. */
export function extractPcmPeaks(
  samples: Int16Array | Float32Array | number[],
  sampleRate: number,
  opts: { minHz?: number; maxHz?: number; maxPeaks?: number; minRelativeMagnitude?: number } = {}
): FrequencyPeak[] {
  const minHz = opts.minHz ?? 1500;
  const maxHz = opts.maxHz ?? 16000;
  const maxPeaks = opts.maxPeaks ?? 3;
  const minRel = opts.minRelativeMagnitude ?? 0.15;

  const norm =
    samples instanceof Int16Array
      ? Float32Array.from(samples, (v) => v / 32768)
      : Float32Array.from(samples);
  const mags = computeMagnitudeSpectrum(norm);
  const fftSize = mags.length * 2;
  const binHz = sampleRate / fftSize;

  let maxMag = 0;
  for (let i = 1; i < mags.length - 1; i++) {
    const hz = i * binHz;
    if (hz >= minHz && hz <= maxHz && mags[i] > maxMag) {
      maxMag = mags[i];
    }
  }
  if (maxMag === 0) return [];

  const peaks: FrequencyPeak[] = [];
  for (let i = 1; i < mags.length - 1; i++) {
    const hz = i * binHz;
    if (hz < minHz || hz > maxHz) continue;
    if (mags[i] < maxMag * minRel) continue;
    if (mags[i] >= mags[i - 1] && mags[i] >= mags[i + 1]) {
      peaks.push({ hz, magnitude: mags[i] });
    }
  }
  peaks.sort((a, b) => b.magnitude - a.magnitude);
  return peaks.slice(0, maxPeaks).sort((a, b) => a.hz - b.hz);
}

/** Match extracted PCM peaks against a canonical profile's measured (f1_hz, f2_hz, f3_hz) modes. */
export function matchProfileModes(
  peaks: FrequencyPeak[],
  profile: PhysicalProfile
): { matched: boolean; matchedModes: number; deltaPct: number | null } {
  if (!hasMeasuredAcousticProfile(profile) || profile.tolerance_pct == null) {
    return { matched: false, matchedModes: 0, deltaPct: null };
  }
  const targets = [profile.f1_hz, profile.f2_hz, profile.f3_hz].filter(
    (v): v is number => v != null && v > 0
  );
  if (!peaks.length || !targets.length) {
    return { matched: false, matchedModes: 0, deltaPct: null };
  }
  let matchedModes = 0;
  let bestDeltaPct: number | null = null;
  for (const target of targets) {
    let minPct = Infinity;
    for (const p of peaks) {
      const pct = (Math.abs(p.hz - target) / target) * 100;
      if (pct < minPct) minPct = pct;
    }
    if (bestDeltaPct === null || minPct < bestDeltaPct) bestDeltaPct = minPct;
    if (minPct <= profile.tolerance_pct) matchedModes += 1;
  }
  return {
    matched: matchedModes >= 1,
    matchedModes,
    deltaPct: bestDeltaPct,
  };
}
