import { useCallback, useEffect, useRef, useState } from 'react';
import { Platform } from 'react-native';
import { Magnetometer } from 'expo-sensors';
import type { MagneticResponse } from '../utils/physicalAuth';

export interface MagnetometerCheckResult {
  baselineUt: number;
  peakDeltaUt: number;
  classification: MagneticResponse;
  message: string;
}

export function classifyMagneticDelta(deltaUt: number): MagneticResponse {
  if (deltaUt >= 80) return 'STRONGLY_MAGNETIC';
  if (deltaUt >= 25) return 'WEAKLY_MAGNETIC';
  return 'NON_MAGNETIC';
}

export function useMagnetometerCheck() {
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<MagnetometerCheckResult | null>(null);
  const subRef = useRef<{ remove: () => void } | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const stop = useCallback(() => {
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    subRef.current?.remove();
    subRef.current = null;
    setRunning(false);
  }, []);

  useEffect(() => stop, [stop]);

  const runCheck = useCallback(
    async (durationMs = 2000): Promise<MagnetometerCheckResult | null> => {
      if (Platform.OS === 'web') {
        const msg = 'Magnetometer pre-screen is unavailable on web.';
        const fallback: MagnetometerCheckResult = {
          baselineUt: 0,
          peakDeltaUt: 0,
          classification: 'UNKNOWN',
          message: msg,
        };
        setResult(fallback);
        return fallback;
      }

      stop();
      let available = false;
      try {
        available = await Magnetometer.isAvailableAsync();
      } catch {
        available = false;
      }
      if (!available) {
        const fallback: MagnetometerCheckResult = {
          baselineUt: 0,
          peakDeltaUt: 0,
          classification: 'UNKNOWN',
          message: 'Magnetometer unavailable on this device. Use a physical neodymium magnet.',
        };
        setResult(fallback);
        return fallback;
      }

      setRunning(true);
      return new Promise((resolve) => {
        let baseline: number | null = null;
        let peakDelta = 0;

        Magnetometer.setUpdateInterval(100);
        subRef.current = Magnetometer.addListener((reading) => {
          const mag = Math.hypot(reading.x ?? 0, reading.y ?? 0, reading.z ?? 0);
          if (baseline === null) {
            baseline = mag;
            return;
          }
          const delta = Math.abs(mag - baseline);
          if (delta > peakDelta) peakDelta = delta;
        });

        timerRef.current = setTimeout(() => {
          stop();
          const b = baseline ?? 0;
          const classification = classifyMagneticDelta(peakDelta);
          const next: MagnetometerCheckResult = {
            baselineUt: Math.round(b),
            peakDeltaUt: Math.round(peakDelta),
            classification,
            message: `Advisory pre-screen: Δ${Math.round(peakDelta)} µT (baseline ${Math.round(b)} µT) → ${classification}. Confirm with a real neodymium magnet.`,
          };
          setResult(next);
          resolve(next);
        }, durationMs);
      });
    },
    [stop],
  );

  return { running, result, runCheck, stop };
}
