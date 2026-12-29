import StackersIosNative, { type NativeFrequencyPeak } from 'stackers-ios-native';
import { matchProfileModes } from '../utils/pcmFft';
import { hasMeasuredAcousticProfile, type PhysicalProfile } from '../utils/physicalAuth';

export interface AcousticPingOutcome {
  available: boolean;
  sampleRate: number;
  peaks: NativeFrequencyPeak[];
  peakRms: number;
  matched: boolean;
  matchedModes: number;
  deltaPct: number | null;
  summary: string;
}

export async function captureAcousticPing(
  profile: PhysicalProfile | null,
  opts: { durationMs?: number; minHz?: number; maxHz?: number } = {},
): Promise<AcousticPingOutcome> {
  if (!StackersIosNative?.captureAcousticPing) {
    return {
      available: false,
      sampleRate: 0,
      peaks: [],
      peakRms: 0,
      matched: false,
      matchedModes: 0,
      deltaPct: null,
      summary: 'Live acoustic ping capture is only available on iOS hardware.',
    };
  }

  if (!hasMeasuredAcousticProfile(profile)) {
    return {
      available: false,
      sampleRate: 0,
      peaks: [],
      peakRms: 0,
      matched: false,
      matchedModes: 0,
      deltaPct: null,
      summary: 'Acoustic ping scoring is unavailable for this item (no measured profile).',
    };
  }

  const durationMs = opts.durationMs ?? 2000;
  const minHz = opts.minHz ?? 1500;
  const maxHz = opts.maxHz ?? 16000;

  let raw: Awaited<ReturnType<NonNullable<typeof StackersIosNative>['captureAcousticPing']>>;
  try {
    raw = await StackersIosNative.captureAcousticPing(durationMs, minHz, maxHz);
  } catch (err: any) {
    const msg = String(err?.message || err || '');
    const denied = /permission|denied|microphone|authorized/i.test(msg);
    return {
      available: false,
      sampleRate: 0,
      peaks: [],
      peakRms: 0,
      matched: false,
      matchedModes: 0,
      deltaPct: null,
      summary: denied
        ? 'Microphone access denied — manual checks remain available.'
        : msg || 'Acoustic capture unavailable — manual checks remain available.',
    };
  }
  const peaks = Array.isArray(raw?.peakFrequencies) ? raw.peakFrequencies : [];

  if (!peaks.length) {
    return {
      available: true,
      sampleRate: raw?.sampleRate ?? 48000,
      peaks: [],
      peakRms: raw?.peakRms ?? 0,
      matched: false,
      matchedModes: 0,
      deltaPct: null,
      summary: 'No clear coin ring detected. Balance the coin on a fingertip and tap sharply.',
    };
  }

  const hzList = peaks.slice(0, 3).map((p) => `${Math.round(p.hz)} Hz`).join(' / ');

  if (!profile) {
    return {
      available: true,
      sampleRate: raw.sampleRate,
      peaks,
      peakRms: raw.peakRms,
      matched: false,
      matchedModes: 0,
      deltaPct: null,
      summary: `Captured peaks: ${hzList} (no target profile for this item).`,
    };
  }

  const match = matchProfileModes(peaks, profile);
  const deltaLabel = match.deltaPct != null ? ` (${match.deltaPct.toFixed(1)}% delta)` : '';
  return {
    available: true,
    sampleRate: raw.sampleRate,
    peaks,
    peakRms: raw.peakRms,
    matched: match.matched,
    matchedModes: match.matchedModes,
    deltaPct: match.deltaPct,
    summary: match.matched
      ? `MATCH (${match.matchedModes} modes${deltaLabel}) · Peaks: ${hzList}`
      : `MISMATCH (${match.matchedModes} modes${deltaLabel}) · Peaks: ${hzList}`,
  };
}

export function buildAcousticVerificationPayload(outcome: AcousticPingOutcome) {
  return {
    method: 'ACOUSTIC_PING',
    passed: outcome.matched,
    notes: outcome.summary,
    measured_frequencies_hz: outcome.peaks.slice(0, 3).map((p) => Math.round(p.hz)),
  };
}
