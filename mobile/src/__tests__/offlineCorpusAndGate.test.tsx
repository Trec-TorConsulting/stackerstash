import AsyncStorage from '@react-native-async-storage/async-storage';
import {
  applyDeltaPatch,
  evaluateLocalConfidenceGate,
  getOfflineChunk,
  saveOfflineChunk,
} from '../services/offlineCorpus';

describe('Mobile Offline Corpus Delta Sync & Confidence Gate', () => {
  beforeEach(async () => {
    await AsyncStorage.clear();
  });

  it('applies incremental delta upserts and deletes cleanly', async () => {
    await saveOfflineChunk('coins', [
      { id: '1', name: '1921 Morgan' },
      { id: '2', name: '1922 Peace' },
    ]);
    const current = await getOfflineChunk('coins');
    const updated = await applyDeltaPatch(
      current,
      [
        { id: '1', name: '1921-D Morgan' },
        { id: '3', name: '1923 Peace' },
      ],
      ['2'],
    );
    expect(updated).toEqual([
      { id: '1', name: '1921-D Morgan' },
      { id: '3', name: '1923 Peace' },
    ]);
  });

  it('enforces 0.88 threshold, missing fields, force override, and BYOK deferral', async () => {
    const pass = await evaluateLocalConfidenceGate({
      localConfidence: 0.91,
      missingFields: [],
    });
    expect(pass.gate_decision).toBe('LOCAL_PASS');

    const defer = await evaluateLocalConfidenceGate({
      localConfidence: 0.65,
      missingFields: ['MISSING_YEAR'],
      allowAiEscalation: false,
    });
    expect(defer.gate_decision).toBe('DEFERRED_OFFLINE');
    expect(defer.escalation_reasons).toEqual(['LOW_CONFIDENCE', 'MISSING_YEAR']);

    const forced = await evaluateLocalConfidenceGate({
      localConfidence: 0.98,
      missingFields: [],
      forceVisionAi: true,
    });
    expect(forced.gate_decision).toBe('ESCALATED_VISION');
    expect(forced.escalation_reasons).toEqual(['USER_FORCED_AI']);
  });
});
