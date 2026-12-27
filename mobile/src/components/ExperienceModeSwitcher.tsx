import React from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { EXPERIENCE_MODE_META, type ExperienceMode } from '../utils/experienceMode';

interface ExperienceModeSwitcherProps {
  value: ExperienceMode;
  onChange: (mode: ExperienceMode) => void;
  disabled?: boolean;
}

const MODES: ExperienceMode[] = ['BEGINNER', 'ADVANCED', 'DEALER'];

export const ExperienceModeSwitcher: React.FC<ExperienceModeSwitcherProps> = ({
  value,
  onChange,
  disabled = false,
}) => {
  return (
    <View style={styles.container} accessibilityLabel="Collector experience mode">
      {MODES.map((mode) => {
        const active = value === mode;
        return (
          <TouchableOpacity
            key={mode}
            disabled={disabled}
            accessibilityRole="button"
            accessibilityState={{ selected: active }}
            onPress={() => onChange(mode)}
            style={[styles.btn, active && styles.btnActive]}
          >
            <Text style={[styles.text, active && styles.textActive]}>
              {EXPERIENCE_MODE_META[mode].shortLabel}
            </Text>
          </TouchableOpacity>
        );
      })}
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    backgroundColor: '#020617',
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#1E293B',
    padding: 2,
  },
  btn: { flex: 1, paddingVertical: 6, paddingHorizontal: 10, borderRadius: 8, alignItems: 'center' },
  btnActive: { backgroundColor: '#F59E0B' },
  text: { color: '#94A3B8', fontSize: 12, fontWeight: '600' },
  textActive: { color: '#020617', fontWeight: '700' },
});
