import React from 'react';
import { render, fireEvent, waitFor } from '@testing-library/react-native';
import { DeviceMotion, Magnetometer } from 'expo-sensors';
import * as NativeMod from 'stackers-ios-native';
import {
  buildAcousticVerificationPayload,
  captureAcousticPing,
} from '../services/nativeAcousticPing';
import { computeTiltFromGravity, useCameraLevel } from '../hooks/useCameraLevel';
import { classifyMagneticDelta, useMagnetometerCheck } from '../hooks/useMagnetometerCheck';
import { VerificationLabCard } from '../components/VerificationLabCard';
import { apiFetch } from '../services/api';
import { Text, TouchableOpacity, View } from 'react-native';

jest.mock('../services/api', () => ({
  apiFetch: jest.fn(async () => ({ id: 'v-1' })),
}));

jest.mock('../hooks/useNetworkStatus', () => ({
  isDeviceOffline: jest.fn(async () => false),
}));

const MORGAN_PROFILE = {
  code: 'MORGAN_DOLLAR',
  key: 'morgan-dollar',
  title: 'Morgan Dollar',
  alloy: '90% Silver',
  weight_g: 26.73,
  weight_tolerance_g: 0.2,
  diameter_mm: 38.1,
  thickness_mm: 2.4,
  edge_type: 'REEDED',
  reed_count: 189,
  reed_source: 'Test Lab',
  sg_target: 10.31,
  sg_tolerance: 0.2,
  magnetic_response: 'NON_MAGNETIC' as const,
  f1_hz: 2450,
  f2_hz: 5600,
  f3_hz: 9100,
  tolerance_pct: 5,
  measurement_source: 'Test Lab',
  measured_at: '2026-12-29',
  match_keywords: ['morgan', 'dollar'],
};

function LevelHarness({ active }: { active: boolean }) {
  const level = useCameraLevel(active);
  return <Text testID="level-text">{`${level.available}:${level.isLevel}:${level.hint}`}</Text>;
}

function MagHarness() {
  const mag = useMagnetometerCheck();
  return (
    <View>
      <TouchableOpacity testID="run-mag" onPress={() => void mag.runCheck(50)}>
        <Text>Run</Text>
      </TouchableOpacity>
      <Text testID="mag-result">{mag.result?.classification || 'IDLE'}</Text>
    </View>
  );
}

describe('iOS Native Acoustic Ping & Core Motion Sensors', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (NativeMod as any).default = null;
  });

  it('returns unavailable cleanly when native acoustic engine is absent', async () => {
    const out = await captureAcousticPing(MORGAN_PROFILE);
    expect(out.available).toBe(false);
    expect(out.matched).toBe(false);
    expect(out.summary).toMatch(/iOS hardware/i);
  });

  it('captures peaks via native module and matches canonical modes', async () => {
    (NativeMod as any).default = {
      captureAcousticPing: jest.fn(async () => ({
        sampleRate: 48000,
        peakFrequencies: [
          { hz: 2452, magnitude: 0.9 },
          { hz: 5605, magnitude: 0.7 },
          { hz: 9095, magnitude: 0.5 },
        ],
        peakRms: 0.42,
        durationMs: 2000,
      })),
    };
    const out = await captureAcousticPing(MORGAN_PROFILE);
    expect(out.available).toBe(true);
    expect(out.matched).toBe(true);
    expect(out.matchedModes).toBeGreaterThanOrEqual(2);
    const payload = buildAcousticVerificationPayload(out);
    expect(payload.method).toBe('ACOUSTIC_PING');
    expect(payload.passed).toBe(true);
    expect(payload.measured_frequencies_hz).toEqual([2452, 5605, 9095]);
  });

  it('handles empty peaks and missing profile gracefully', async () => {
    (NativeMod as any).default = {
      captureAcousticPing: jest.fn(async () => ({
        sampleRate: 48000,
        peakFrequencies: [],
        peakRms: 0.01,
        durationMs: 2000,
      })),
    };
    const empty = await captureAcousticPing(MORGAN_PROFILE);
    expect(empty.matched).toBe(false);
    expect(empty.summary).toMatch(/No clear coin ring/i);

    (NativeMod as any).default.captureAcousticPing = jest.fn(async () => ({
      sampleRate: 48000,
      peakFrequencies: [{ hz: 3200, magnitude: 0.8 }],
      peakRms: 0.3,
      durationMs: 2000,
    }));
    const noProfile = await captureAcousticPing(null);
    expect(noProfile.summary).toMatch(/unavailable|no measured profile/i);
  });

  it('computes tilt angle and directional leveling cues accurately', () => {
    expect(computeTiltFromGravity(0, 0, -9.81)).toEqual({
      tiltDeg: 0,
      isLevel: true,
      hint: 'Level',
    });
    const tilted = computeTiltFromGravity(5, 0, -8.4);
    expect(tilted.isLevel).toBe(false);
    expect(tilted.hint).toMatch(/Tilt left/);
    expect(computeTiltFromGravity(-5, 0, -8.4).hint).toMatch(/Tilt right/);
    expect(computeTiltFromGravity(0, 5, -8.4).hint).toMatch(/Tilt up/);
    expect(computeTiltFromGravity(0, -5, -8.4).hint).toMatch(/Tilt down/);
  });

  it('subscribes to DeviceMotion when available', async () => {
    const cbs: Array<(d: any) => void> = [];
    (DeviceMotion.isAvailableAsync as jest.Mock).mockResolvedValueOnce(true);
    (DeviceMotion.addListener as jest.Mock).mockImplementationOnce((fn) => {
      cbs.push(fn);
      return { remove: jest.fn() };
    });
    const { getByTestId } = await render(<LevelHarness active />);
    await waitFor(() => expect(DeviceMotion.addListener).toHaveBeenCalled());
    cbs.forEach((fn) => fn({ accelerationIncludingGravity: { x: 0, y: 0, z: -9.81 } }));
    await waitFor(() => expect(getByTestId('level-text').props.children).toBe('true:true:Level'));
  });

  it('classifies magnetometer deltas and runs pre-screen check', async () => {
    expect(classifyMagneticDelta(5)).toBe('NON_MAGNETIC');
    expect(classifyMagneticDelta(40)).toBe('WEAKLY_MAGNETIC');
    expect(classifyMagneticDelta(120)).toBe('STRONGLY_MAGNETIC');

    const listeners: Array<(r: any) => void> = [];
    (Magnetometer.isAvailableAsync as jest.Mock).mockResolvedValueOnce(true);
    (Magnetometer.addListener as jest.Mock).mockImplementationOnce((fn) => {
      listeners.push(fn);
      return { remove: jest.fn() };
    });
    const { getByTestId } = await render(<MagHarness />);
    fireEvent.press(getByTestId('run-mag'));
    await waitFor(() => expect(Magnetometer.addListener).toHaveBeenCalled());
    listeners.forEach((fn) => {
      fn({ x: 40, y: 0, z: 0 });
      fn({ x: 150, y: 0, z: 0 });
    });
    await waitFor(() =>
      expect(getByTestId('mag-result').props.children).toBe('STRONGLY_MAGNETIC'),
    );
  });

  it('hides unavailable acoustic ping and triggers magnetometer and BLE scale from VerificationLabCard', async () => {
    (NativeMod as any).default = {
      captureAcousticPing: jest.fn(async () => ({
        sampleRate: 48000,
        peakFrequencies: [
          { hz: 2450, magnitude: 1 },
          { hz: 5600, magnitude: 0.8 },
        ],
        peakRms: 0.5,
        durationMs: 2000,
      })),
      scanBleDevices: jest.fn(async () => [{ id: 'ble-1', name: 'Pocket Scale', rssi: -55 }]),
      readBleScaleWeight: jest.fn(async () => ({
        rawBytes: Array.from('26.73g\r\n').map((c) => c.charCodeAt(0)),
        peripheralId: 'ble-1',
      })),
    };
    const onSaved = jest.fn();
    const { getByTestId, queryByTestId, findByText } = await render(
      <VerificationLabCard item={{ id: 'item-1', title: '1921 Morgan Dollar' }} onSaved={onSaved} />,
    );

    expect(queryByTestId('acoustic-ping-btn')).toBeNull();
    expect(getByTestId('mobile-acoustic-unavailable')).toBeTruthy();

    fireEvent.press(getByTestId('ble-scale-btn'));
    expect(await findByText(/26\.73g from Pocket Scale/)).toBeTruthy();

    fireEvent.press(getByTestId('mag-prescreen-btn'));
    expect(await findByText(/Magnetometer unavailable|Advisory pre-screen/i)).toBeTruthy();
  });

  it('handles microphone permission denial gracefully', async () => {
    (NativeMod as any).default = {
      captureAcousticPing: jest.fn(async () => {
        throw new Error('Microphone permission denied');
      }),
    };
    const out = await captureAcousticPing(MORGAN_PROFILE);
    expect(out.available).toBe(false);
    expect(out.summary).toMatch(/Microphone access denied/i);
  });
});
