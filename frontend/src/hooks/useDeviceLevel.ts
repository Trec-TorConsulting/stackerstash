import { useEffect, useState } from 'react';

export interface DeviceLevelState {
  available: boolean;
  tiltDeg: number;
  isLevel: boolean;
  hint: string;
}

const LEVEL_THRESHOLD_DEG = 6;

export function computeTiltFromBetaGamma(
  beta: number,
  gamma: number,
): { tiltDeg: number; isLevel: boolean; hint: string } {
  // Flat overhead on a table has beta ≈ 0, gamma ≈ 0.
  const tiltDeg = Math.min(90, Math.round(Math.hypot(beta, gamma)));
  const isLevel = tiltDeg <= LEVEL_THRESHOLD_DEG;
  if (isLevel) return { tiltDeg, isLevel: true, hint: 'Level' };
  const cue =
    Math.abs(gamma) >= Math.abs(beta)
      ? gamma > 0
        ? 'Tilt left'
        : 'Tilt right'
      : beta > 0
        ? 'Tilt up'
        : 'Tilt down';
  return { tiltDeg, isLevel: false, hint: `${tiltDeg}° · ${cue}` };
}

/**
 * Progressive-enhancement overhead camera level bubble via DeviceOrientationEvent.
 * Gracefully stays unavailable on desktop browsers or denied sensor permissions.
 */
export function useDeviceLevel(active: boolean): DeviceLevelState {
  const [state, setState] = useState<DeviceLevelState>({
    available: false,
    tiltDeg: 0,
    isLevel: true,
    hint: 'Level',
  });

  useEffect(() => {
    if (!active || typeof window === 'undefined' || !('DeviceOrientationEvent' in window)) {
      return;
    }
    // Skip desktop environments where DeviceOrientationEvent exists but never emits real tilt
    const coarsePointer =
      typeof window.matchMedia === 'function' && window.matchMedia('(pointer: coarse)').matches;
    if (!coarsePointer) return;

    const handler = (event: DeviceOrientationEvent) => {
      if (typeof event.beta !== 'number' || typeof event.gamma !== 'number') return;
      const next = computeTiltFromBetaGamma(event.beta, event.gamma);
      setState({ available: true, ...next });
    };

    // Note: iOS Safari requires user-gesture requestPermission(); we only passively listen
    // when permission isn't gated so we never throw or block capture.
    const doe = DeviceOrientationEvent as unknown as {
      requestPermission?: () => Promise<'granted' | 'denied'>;
    };
    if (typeof doe.requestPermission === 'function') {
      return;
    }

    window.addEventListener('deviceorientation', handler, { passive: true });
    return () => {
      window.removeEventListener('deviceorientation', handler);
    };
  }, [active]);

  return state;
}
