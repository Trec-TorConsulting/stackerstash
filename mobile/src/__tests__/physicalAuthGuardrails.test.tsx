import React from 'react';
import { fireEvent, render } from '@testing-library/react-native';
import { VerificationLabCard } from '../components/VerificationLabCard';
import { extractPcmPeaks, matchProfileModes } from '../utils/pcmFft';
import {
  computeSpecificGravity,
  evaluatePhysicalChecks,
  getCounterfeitDiagnosticForItem,
  resolveMobilePhysicalProfile,
  syncPhysicalProfilesFromApi,
  CANONICAL_PROFILES,
} from '../utils/physicalAuth';

describe('mobile physical auth & pcm fft', () => {
  it('computes dual-mode SG and 2016+ Panda weight', () => {
    expect(computeSpecificGravity(31.1, 2.96, 'TARED_WATER_CUP')).toBeCloseTo(10.5068, 3);
    expect(computeSpecificGravity(31.1, 28.14, 'SUSPENDED_WEIGHT')).toBeCloseTo(10.5068, 3);
    expect(resolveMobilePhysicalProfile({ title: '2020 Chinese Silver Panda', year: 2020 })?.weight_g).toBe(30.0);
    expect(resolveMobilePhysicalProfile({ title: '2015 Chinese Silver Panda', year: 2015 })?.weight_g).toBe(31.103);
  });

  it('extracts synthetic multi-mode PCM sine peaks and gates scoring on measured profiles', () => {
    const sampleRate = 32000;
    const len = 4096;
    const samples = new Int16Array(len);
    for (let i = 0; i < len; i++) {
      const t = i / sampleRate;
      const sig =
        0.5 * Math.sin(2 * Math.PI * 4680 * t) +
        0.3 * Math.sin(2 * Math.PI * 6650 * t) +
        0.2 * Math.sin(2 * Math.PI * 9120 * t);
      samples[i] = Math.round(sig * 30000);
    }
    const peaks = extractPcmPeaks(samples, sampleRate);
    const ase = resolveMobilePhysicalProfile({ title: '2024 American Silver Eagle' })!;
    expect(matchProfileModes(peaks, ase).matched).toBe(false);

    const measuredAse = {
      ...ase,
      f1_hz: 4680,
      f2_hz: 6650,
      f3_hz: 9120,
      tolerance_pct: 2.5,
      measurement_source: 'Test Lab',
      measured_at: '2026-12-29',
    };
    const match = matchProfileModes(peaks, measuredAse);
    expect(match.matched).toBe(true);
    expect(match.matchedModes).toBeGreaterThanOrEqual(2);
  });

  it('evaluates magnetic counterfeit and renders VerificationLabCard', async () => {
    const morgan = resolveMobilePhysicalProfile({ title: '1893-S Morgan Silver Dollar' });
    expect(evaluatePhysicalChecks(morgan, { magneticResponse: 'STRONGLY_MAGNETIC' }).overallStatus).toBe(
      'FAILED'
    );
    expect(getCounterfeitDiagnosticForItem({ title: '1909-S VDB Lincoln Cent' })?.risk_level).toBe(
      'CRITICAL'
    );

    const { getByTestId, getByText } = await render(
      <VerificationLabCard
        item={{
          id: 'm1',
          title: '1893-S Morgan Silver Dollar',
          series: 'Morgan Dollar',
          year: '1893',
          mint_mark: 'S',
        }}
      />
    );
    expect(getByTestId('mobile-counterfeit-card')).toBeTruthy();
    await fireEvent.press(getByText('Suspended'));
    await fireEvent.press(getByText('Strong'));
    expect(getByText(/FAILED/)).toBeTruthy();
  });

  it('syncs canonical verification profiles from the backend API with AsyncStorage caching', async () => {
    const AsyncStorage = require('@react-native-async-storage/async-storage');
    const customProfile = {
      ...CANONICAL_PROFILES[0],
      key: 'API_SYNCED_TEST_PROFILE',
      title: 'API Synced Silver Eagle',
    };
    const original = [...CANONICAL_PROFILES];
    try {
      const updated = await syncPhysicalProfilesFromApi(async () => ({
        profiles: [customProfile],
      }));
      expect(updated.some((p) => p.key === 'API_SYNCED_TEST_PROFILE')).toBe(true);
      expect(AsyncStorage.setItem).toHaveBeenCalledWith(
        'stackerstash_canonical_verification_profiles_v1',
        JSON.stringify([customProfile]),
      );
    } finally {
      const { setCanonicalProfiles } = require('../utils/physicalAuth');
      setCanonicalProfiles(original);
    }
  });
});
