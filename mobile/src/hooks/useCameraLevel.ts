import { useEffect, useState } from 'react';
import { Platform } from 'react-native';
import { DeviceMotion } from 'expo-sensors';

export interface CameraLevelState {
  available: boolean;
  tiltDeg: number;
  isLevel: boolean;
  hint: string;
}

const LEVEL_THRESHOLD_DEG = 6;

export function computeTiltFromGravity(
  gx: number,
  gy: number,
  gz: number,
): { tiltDeg: number; isLevel: boolean; hint: string } {
  const norm = Math.hypot(gx, gy, gz) || 1;
  // Flat top-down means gravity vector aligns with -Z (or +Z) axis.
  const zRatio = Math.min(1, Math.abs(gz) / norm);
  const tiltDeg = Math.round((Math.acos(zRatio) * 180) / Math.PI);
  const isLevel = tiltDeg <= LEVEL_THRESHOLD_DEG;
  if (isLevel) {
    return { tiltDeg, isLevel: true, hint: 'Level' };
  }
  const absX = Math.abs(gx);
  const absY = Math.abs(gy);
  const cue =
    absX >= absY
      ? gx > 0
        ? 'Tilt left'
        : 'Tilt right'
      : gy > 0
        ? 'Tilt up'
        : 'Tilt down';
  return { tiltDeg, isLevel: false, hint: `${tiltDeg}° · ${cue}` };
}

export function useCameraLevel(active: boolean): CameraLevelState {
  const [state, setState] = useState<CameraLevelState>({
    available: false,
    tiltDeg: 0,
    isLevel: true,
    hint: 'Level',
  });

  useEffect(() => {
    if (!active || Platform.OS === 'web') return;
    let mounted = true;
    let sub: { remove: () => void } | null = null;

    const start = async () => {
      try {
        const available = await DeviceMotion.isAvailableAsync();
        if (!mounted || !available) return;
        DeviceMotion.setUpdateInterval(150);
        sub = DeviceMotion.addListener((data) => {
          const g = data?.accelerationIncludingGravity;
          if (!g || !mounted) return;
          const next = computeTiltFromGravity(g.x ?? 0, g.y ?? 0, g.z ?? -9.81);
          setState({ available: true, ...next });
        });
      } catch {
        // Sensor unavailable on simulator or restricted hardware
      }
    };
    void start();

    return () => {
      mounted = false;
      sub?.remove();
    };
  }, [active]);

  return state;
}
