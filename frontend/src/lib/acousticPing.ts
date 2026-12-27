/** Web Audio FFT peak picking for acoustic coin ping matching. */

import { COIN_PING_PROFILES, matchResonance, type CoinPingProfile } from "../data/coinPingProfiles";

export const FFT_SIZE = 16384;

export type Peak = { hz: number; magnitude: number };

export function extractPeaksFromFrequencyData(
  frequencyData: Uint8Array | Float32Array,
  sampleRate: number,
  opts: { maxPeaks?: number; minHz?: number; maxHz?: number; floor?: number } = {}
): Peak[] {
  const maxPeaks = opts.maxPeaks ?? 5;
  const minHz = opts.minHz ?? 800;
  const maxHz = opts.maxHz ?? 9000;
  const floor = opts.floor ?? 0.15;
  const binHz = sampleRate / (frequencyData.length * 2);
  const candidates: Peak[] = [];
  for (let i = 1; i < frequencyData.length - 1; i++) {
    const hz = i * binHz;
    if (hz < minHz || hz > maxHz) continue;
    const mag =
      frequencyData instanceof Uint8Array
        ? frequencyData[i] / 255
        : Math.max(0, (frequencyData[i] + 100) / 100);
    if (mag < floor) continue;
    const prev =
      frequencyData instanceof Uint8Array
        ? frequencyData[i - 1] / 255
        : Math.max(0, (frequencyData[i - 1] + 100) / 100);
    const next =
      frequencyData instanceof Uint8Array
        ? frequencyData[i + 1] / 255
        : Math.max(0, (frequencyData[i + 1] + 100) / 100);
    if (mag >= prev && mag >= next) {
      candidates.push({ hz, magnitude: mag });
    }
  }
  candidates.sort((a, b) => b.magnitude - a.magnitude);
  return candidates.slice(0, maxPeaks);
}

/** Build a synthetic frequency magnitude buffer for unit tests (sine-sum peaks). */
export function syntheticFrequencyBuffer(
  peaksHz: number[],
  sampleRate = 44100,
  fftSize = FFT_SIZE
): Float32Array {
  const bins = fftSize / 2;
  const data = new Float32Array(bins);
  data.fill(-100);
  const binHz = sampleRate / fftSize;
  for (const hz of peaksHz) {
    const idx = Math.round(hz / binHz);
    if (idx > 0 && idx < bins) {
      data[idx] = -10;
      if (idx - 1 > 0) data[idx - 1] = -25;
      if (idx + 1 < bins) data[idx + 1] = -25;
    }
  }
  return data;
}

export function matchBestProfile(peaksHz: number[]): {
  profile: CoinPingProfile | null;
  matched: boolean;
  nearestHz: number | null;
  deltaHz: number | null;
} {
  let best: ReturnType<typeof matchResonance> & { profile: CoinPingProfile } | null = null;
  for (const profile of COIN_PING_PROFILES) {
    const result = matchResonance(peaksHz, profile);
    if (!result.matched || result.deltaHz == null) continue;
    if (!best || (best.deltaHz != null && result.deltaHz < best.deltaHz)) {
      best = { ...result, profile };
    }
  }
  if (!best) {
    return { profile: null, matched: false, nearestHz: null, deltaHz: null };
  }
  return {
    profile: best.profile,
    matched: best.matched,
    nearestHz: best.nearestHz,
    deltaHz: best.deltaHz,
  };
}

export async function calibrateAmbientNoise(
  analyser: AnalyserNode,
  durationMs = 400
): Promise<number> {
  const buf = new Uint8Array(analyser.frequencyBinCount);
  const start = performance.now();
  let sum = 0;
  let samples = 0;
  while (performance.now() - start < durationMs) {
    analyser.getByteFrequencyData(buf);
    let frame = 0;
    for (let i = 0; i < buf.length; i++) frame += buf[i];
    sum += frame / buf.length / 255;
    samples += 1;
    await new Promise((r) => setTimeout(r, 16));
  }
  return samples ? sum / samples : 0.1;
}

/** Synthesize audible reference ping tones for ear comparison using Web Audio API. */
export async function playReferencePingTones(freqsHz: number[], durationSec = 0.9): Promise<void> {
  const valid = freqsHz.filter((hz) => Number.isFinite(hz) && hz >= 100 && hz <= 16000);
  if (!valid.length || typeof AudioContext === "undefined") return;
  const ctx = new AudioContext();
  const now = ctx.currentTime;
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0.001, now);
  gain.gain.exponentialRampToValueAtTime(0.22 / valid.length, now + 0.015);
  gain.gain.exponentialRampToValueAtTime(0.0005, now + durationSec);
  gain.connect(ctx.destination);

  for (const hz of valid) {
    const osc = ctx.createOscillator();
    osc.type = "sine";
    osc.frequency.setValueAtTime(hz, now);
    osc.connect(gain);
    osc.start(now);
    osc.stop(now + durationSec);
  }
  await new Promise((resolve) => setTimeout(resolve, durationSec * 1000 + 30));
  await ctx.close();
}
