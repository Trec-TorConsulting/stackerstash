import React, { useMemo, useState } from 'react';
import { StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { ShieldAlert, ShieldCheck, Volume2 } from 'lucide-react-native';
import { isDeviceOffline } from '../hooks/useNetworkStatus';
import { apiFetch } from '../services/api';
import {
  enqueueOfflineVerification,
  evaluatePhysicalChecks,
  getCounterfeitDiagnosticForItem,
  resolveMobilePhysicalProfile,
  type MagneticResponse,
  type SgMethod,
} from '../utils/physicalAuth';

interface VerificationLabCardProps {
  item: {
    id: string;
    title?: string | null;
    series?: string | null;
    year?: string | number | null;
    mint_mark?: string | null;
    physical_auth_status?: string | null;
  };
  onSaved?: () => void;
}

export const VerificationLabCard: React.FC<VerificationLabCardProps> = ({ item, onSaved }) => {
  const profile = useMemo(() => resolveMobilePhysicalProfile(item), [item]);
  const counterfeit = useMemo(() => getCounterfeitDiagnosticForItem(item), [item]);
  const [sgMethod, setSgMethod] = useState<SgMethod>('TARED_WATER_CUP');
  const [weightG, setWeightG] = useState('');
  const [diameterMm, setDiameterMm] = useState('');
  const [thicknessMm, setThicknessMm] = useState('');
  const [dryG, setDryG] = useState('');
  const [wetG, setWetG] = useState('');
  const [reedCount, setReedCount] = useState('');
  const [magnetic, setMagnetic] = useState<MagneticResponse>('UNKNOWN');
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const evalRes = evaluatePhysicalChecks(profile, {
    weightG: weightG ? Number(weightG) : null,
    diameterMm: diameterMm ? Number(diameterMm) : null,
    thicknessMm: thicknessMm ? Number(thicknessMm) : null,
    dryG: dryG ? Number(dryG) : null,
    wetG: wetG ? Number(wetG) : null,
    sgMethod,
    magneticResponse: magnetic,
    reedCount: reedCount ? Number(reedCount) : null,
  });

  const handleSave = async () => {
    setBusy(true);
    setStatusMsg(null);
    const body = {
      method: 'SPECIFIC_GRAVITY',
      passed: evalRes.overallStatus === 'PASSED',
      measured_weight_g: weightG || null,
      measured_diameter_mm: diameterMm || null,
      measured_thickness_mm: thicknessMm || null,
      measured_sg: evalRes.measuredSg != null ? evalRes.measuredSg.toFixed(4) : null,
      dry_weight_g: dryG || null,
      wet_weight_g: wetG || null,
      sg_method: sgMethod,
      magnetic_response: magnetic,
      reed_count_measured: reedCount ? Number(reedCount) : null,
      notes: evalRes.message,
    };
    try {
      if (await isDeviceOffline()) {
        await enqueueOfflineVerification(item.id, body);
        setStatusMsg(`Queued offline (${evalRes.overallStatus}): ${evalRes.message}`);
      } else {
        await apiFetch(`/catalog/items/${item.id}/verifications`, {
          method: 'POST',
          body: JSON.stringify(body),
        });
        setStatusMsg(`Verified (${evalRes.overallStatus}): ${evalRes.message}`);
        onSaved?.();
      }
    } catch {
      await enqueueOfflineVerification(item.id, body);
      setStatusMsg(`Saved to offline queue (${evalRes.overallStatus}).`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={styles.card} testID="mobile-verification-lab">
      <View style={styles.header}>
        <ShieldCheck color="#F59E0B" size={16} />
        <Text style={styles.headerTitle}>PHYSICAL VERIFICATION LAB</Text>
      </View>

      {counterfeit ? (
        <View style={styles.alertBox} testID="mobile-counterfeit-card">
          <View style={styles.alertHeader}>
            <ShieldAlert color="#FDA4AF" size={14} />
            <Text style={styles.alertTitle}>
              {counterfeit.target} ({counterfeit.risk_level})
            </Text>
          </View>
          <Text style={styles.alertSub}>Common fakes: {counterfeit.common_fakes.join(' · ')}</Text>
          {counterfeit.diagnostics.map((d, i) => (
            <Text key={i} style={styles.alertBullet}>
              • {d}
            </Text>
          ))}
        </View>
      ) : null}

      {profile ? (
        <View style={styles.targetBox}>
          <Volume2 color="#FCD34D" size={14} />
          <Text style={styles.targetText}>
            Target: {profile.weight_g}g ±{profile.weight_tolerance_g}g · SG {profile.sg_target} ±
            {profile.sg_tolerance} · Ping f1 {profile.f1_hz} / f2 {profile.f2_hz} / f3 {profile.f3_hz} Hz
          </Text>
        </View>
      ) : null}

      <View style={styles.toggleRow}>
        {(['TARED_WATER_CUP', 'SUSPENDED_WEIGHT'] as const).map((m) => (
          <TouchableOpacity
            key={m}
            style={[styles.pill, sgMethod === m && styles.pillActive]}
            onPress={() => setSgMethod(m)}
            accessibilityRole="button"
          >
            <Text style={[styles.pillText, sgMethod === m && styles.pillTextActive]}>
              {m === 'TARED_WATER_CUP' ? 'Tared Cup' : 'Suspended'}
            </Text>
          </TouchableOpacity>
        ))}
      </View>
      <Text style={styles.hint}>
        {sgMethod === 'TARED_WATER_CUP'
          ? 'Tare water cup to 0.00g, suspend coin underwater, enter displaced water grams.'
          : 'Enter dry air weight and submerged under-balance weight: SG = dry / (dry - wet).'}
      </Text>

      <View style={styles.row}>
        <TextInput
          style={styles.input}
          value={weightG}
          onChangeText={setWeightG}
          placeholder="Weight g"
          placeholderTextColor="#64748B"
          keyboardType="decimal-pad"
        />
        <TextInput
          style={styles.input}
          value={diameterMm}
          onChangeText={setDiameterMm}
          placeholder="Dia mm"
          placeholderTextColor="#64748B"
          keyboardType="decimal-pad"
        />
        <TextInput
          style={styles.input}
          value={thicknessMm}
          onChangeText={setThicknessMm}
          placeholder="Thk mm"
          placeholderTextColor="#64748B"
          keyboardType="decimal-pad"
        />
      </View>
      <View style={styles.row}>
        <TextInput
          style={styles.input}
          value={dryG}
          onChangeText={setDryG}
          placeholder="Dry g"
          placeholderTextColor="#64748B"
          keyboardType="decimal-pad"
        />
        <TextInput
          style={styles.input}
          value={wetG}
          onChangeText={setWetG}
          placeholder={sgMethod === 'TARED_WATER_CUP' ? 'Displaced g' : 'Submerged g'}
          placeholderTextColor="#64748B"
          keyboardType="decimal-pad"
        />
        <TextInput
          style={styles.input}
          value={reedCount}
          onChangeText={setReedCount}
          placeholder="Reeds"
          placeholderTextColor="#64748B"
          keyboardType="numeric"
        />
      </View>

      <View style={styles.toggleRow}>
        {(
          [
            ['NON_MAGNETIC', 'Non-Mag'],
            ['DIAMAGNETIC_SLIDE', 'Slide'],
            ['WEAKLY_MAGNETIC', 'Weak'],
            ['STRONGLY_MAGNETIC', 'Strong'],
          ] as const
        ).map(([val, label]) => (
          <TouchableOpacity
            key={val}
            style={[styles.pill, magnetic === val && styles.pillActive]}
            onPress={() => setMagnetic(val)}
            accessibilityRole="button"
          >
            <Text style={[styles.pillText, magnetic === val && styles.pillTextActive]}>{label}</Text>
          </TouchableOpacity>
        ))}
      </View>

      <Text
        style={[
          styles.result,
          evalRes.overallStatus === 'FAILED'
            ? styles.resultFail
            : evalRes.overallStatus === 'WARNING'
              ? styles.resultWarn
              : styles.resultPass,
        ]}
      >
        {evalRes.overallStatus}
        {evalRes.measuredSg != null ? ` · SG ${evalRes.measuredSg.toFixed(4)}` : ''} — {evalRes.message}
      </Text>

      <TouchableOpacity style={styles.saveBtn} onPress={handleSave} disabled={busy} accessibilityRole="button">
        <Text style={styles.saveText}>{busy ? 'Saving…' : 'Log Verification Check'}</Text>
      </TouchableOpacity>
      {statusMsg ? <Text style={styles.hint}>{statusMsg}</Text> : null}
    </View>
  );
};

const styles = StyleSheet.create({
  card: {
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#334155',
    backgroundColor: '#0B0F19',
    padding: 12,
    gap: 8,
  },
  header: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  headerTitle: { color: '#F8FAFC', fontSize: 11, fontWeight: '700', letterSpacing: 0.6 },
  alertBox: {
    borderRadius: 8,
    borderWidth: 1,
    borderColor: 'rgba(244,63,94,0.4)',
    backgroundColor: 'rgba(244,63,94,0.12)',
    padding: 8,
    gap: 2,
  },
  alertHeader: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  alertTitle: { color: '#FECDD3', fontSize: 12, fontWeight: '700' },
  alertSub: { color: '#FDA4AF', fontSize: 10 },
  alertBullet: { color: '#FFE4E6', fontSize: 11 },
  targetBox: { flexDirection: 'row', alignItems: 'center', gap: 6, backgroundColor: '#131B2E', padding: 8, borderRadius: 8 },
  targetText: { color: '#FDE68A', fontSize: 11, flex: 1 },
  toggleRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  pill: { paddingHorizontal: 10, paddingVertical: 6, borderRadius: 6, borderWidth: 1, borderColor: '#334155', backgroundColor: '#131B2E' },
  pillActive: { backgroundColor: 'rgba(245,158,11,0.2)', borderColor: '#F59E0B' },
  pillText: { color: '#94A3B8', fontSize: 11, fontWeight: '600' },
  pillTextActive: { color: '#FDE68A' },
  hint: { color: '#94A3B8', fontSize: 10 },
  row: { flexDirection: 'row', gap: 6 },
  input: {
    flex: 1,
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#334155',
    borderRadius: 8,
    paddingHorizontal: 8,
    paddingVertical: 8,
    color: '#F8FAFC',
    fontSize: 12,
  },
  result: { fontSize: 11, fontWeight: '700' },
  resultPass: { color: '#6EE7B7' },
  resultWarn: { color: '#FCD34D' },
  resultFail: { color: '#FDA4AF' },
  saveBtn: { backgroundColor: '#F59E0B', borderRadius: 8, paddingVertical: 10, alignItems: 'center' },
  saveText: { color: '#0B0F19', fontSize: 12, fontWeight: '700' },
});
