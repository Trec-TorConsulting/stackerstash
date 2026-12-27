import React from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { AlertTriangle, Sparkles } from 'lucide-react-native';
import {
  CAC_STICKER_OPTIONS,
  EYE_APPEAL_OPTIONS,
  SURFACE_PROBLEM_OPTIONS,
  getEligibleDesignations,
} from '../utils/gradingModifiers';

export interface GradingModifiersValue {
  strike_designation?: string;
  color_designation?: string;
  cac_sticker?: string;
  eye_appeal_tier?: string;
  slab_generation?: string;
  is_details_grade?: boolean;
  details_reason?: string;
  surface_problems?: string[];
}

interface GradingModifiersSectionProps {
  series?: string;
  title?: string;
  grade?: string;
  value: GradingModifiersValue;
  onChange: (patch: Partial<GradingModifiersValue>) => void;
  disabled?: boolean;
}

export const GradingModifiersSection: React.FC<GradingModifiersSectionProps> = ({
  series,
  title,
  grade,
  value,
  onChange,
  disabled = false,
}) => {
  const { strike: strikeOptions, color: colorOptions } = getEligibleDesignations(
    series,
    title,
    grade,
  );
  const problems = value.surface_problems || [];
  const isDetails = Boolean(value.is_details_grade || problems.length > 0);

  const toggleProblem = (code: string) => {
    if (disabled) return;
    const exists = problems.includes(code);
    const next = exists ? problems.filter((p) => p !== code) : [...problems, code];
    onChange({
      surface_problems: next,
      is_details_grade: next.length > 0 ? true : Boolean(value.is_details_grade),
      details_reason: next.length > 0 ? next[0] : 'NONE',
    });
  };

  return (
    <View style={styles.container}>
      <View style={styles.headerRow}>
        <View style={styles.titleRow}>
          <Sparkles size={13} color="#fbbf24" />
          <Text style={styles.heading}>Strike, Color &amp; Surface Modifiers</Text>
        </View>
        {isDetails && (
          <View style={styles.detailsBadge}>
            <AlertTriangle size={11} color="#fda4af" />
            <Text style={styles.detailsBadgeText}>Details</Text>
          </View>
        )}
      </View>

      <Text style={styles.label}>Strike Designation</Text>
      <View style={styles.wrap}>
        {strikeOptions.map((opt) => {
          const active = (value.strike_designation || 'NONE') === opt.code;
          return (
            <TouchableOpacity
              key={opt.code}
              disabled={disabled}
              accessibilityRole="button"
              accessibilityState={{ selected: active }}
              onPress={() => onChange({ strike_designation: opt.code })}
              style={[styles.chip, active && styles.chipActive]}
            >
              <Text style={[styles.chipText, active && styles.chipTextActive]}>
                {opt.code === 'NONE' ? 'None' : opt.code}
              </Text>
            </TouchableOpacity>
          );
        })}
      </View>

      {colorOptions.length > 1 && (
        <>
          <Text style={styles.label}>Copper Color</Text>
          <View style={styles.wrap}>
            {colorOptions.map((opt) => {
              const active = (value.color_designation || 'NONE') === opt.code;
              return (
                <TouchableOpacity
                  key={opt.code}
                  disabled={disabled}
                  accessibilityRole="button"
                  accessibilityState={{ selected: active }}
                  onPress={() => onChange({ color_designation: opt.code })}
                  style={[styles.chip, active && styles.colorChipActive]}
                >
                  <Text style={[styles.chipText, active && styles.chipTextActive]}>
                    {opt.code === 'NONE' ? 'None' : opt.code}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </View>
        </>
      )}

      <Text style={styles.label}>CAC Sticker</Text>
      <View style={styles.wrap}>
        {CAC_STICKER_OPTIONS.map((opt) => {
          const active = (value.cac_sticker || 'NONE') === opt.code;
          return (
            <TouchableOpacity
              key={opt.code}
              disabled={disabled}
              onPress={() => onChange({ cac_sticker: opt.code })}
              style={[styles.chip, active && styles.chipActive]}
            >
              <Text style={[styles.chipText, active && styles.chipTextActive]}>{opt.label}</Text>
            </TouchableOpacity>
          );
        })}
      </View>

      <Text style={styles.label}>Eye Appeal</Text>
      <View style={styles.wrap}>
        {EYE_APPEAL_OPTIONS.map((opt) => {
          const active = (value.eye_appeal_tier || 'UNRATED') === opt.code;
          return (
            <TouchableOpacity
              key={opt.code}
              disabled={disabled}
              onPress={() => onChange({ eye_appeal_tier: opt.code })}
              style={[styles.chip, active && styles.chipActive]}
            >
              <Text style={[styles.chipText, active && styles.chipTextActive]}>{opt.label}</Text>
            </TouchableOpacity>
          );
        })}
      </View>

      <Text style={styles.label}>Surface Problems / Details</Text>
      <View style={styles.wrap}>
        {SURFACE_PROBLEM_OPTIONS.map((opt) => {
          const active = problems.includes(opt.code);
          return (
            <TouchableOpacity
              key={opt.code}
              disabled={disabled}
              accessibilityRole="button"
              accessibilityState={{ selected: active }}
              onPress={() => toggleProblem(opt.code)}
              style={[styles.problemChip, active && styles.problemChipActive]}
            >
              <Text style={[styles.problemText, active && styles.problemTextActive]}>
                {opt.label}
              </Text>
            </TouchableOpacity>
          );
        })}
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    backgroundColor: '#020617',
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#1e293b',
    padding: 12,
    gap: 6,
  },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  heading: { color: '#e2e8f0', fontSize: 12, fontWeight: '700' },
  detailsBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 999,
    backgroundColor: 'rgba(244,63,94,0.18)',
    borderWidth: 1,
    borderColor: 'rgba(244,63,94,0.4)',
  },
  detailsBadgeText: { color: '#fda4af', fontSize: 10, fontWeight: '700' },
  label: { color: '#94a3b8', fontSize: 11, marginTop: 4 },
  wrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  chip: {
    paddingHorizontal: 9,
    paddingVertical: 5,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#334155',
    backgroundColor: '#0f172a',
  },
  chipActive: { backgroundColor: '#f59e0b', borderColor: '#fbbf24' },
  colorChipActive: { backgroundColor: '#f97316', borderColor: '#fb923c' },
  chipText: { color: '#cbd5e1', fontSize: 11, fontWeight: '600' },
  chipTextActive: { color: '#020617' },
  problemChip: {
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: '#334155',
    backgroundColor: '#0f172a',
  },
  problemChipActive: {
    backgroundColor: 'rgba(244,63,94,0.22)',
    borderColor: 'rgba(244,63,94,0.6)',
  },
  problemText: { color: '#94a3b8', fontSize: 10, fontWeight: '600' },
  problemTextActive: { color: '#fecdd3' },
});
