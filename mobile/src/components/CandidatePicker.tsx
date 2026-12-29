import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

export interface MobileCorpusCandidateOption {
  issue_id: string;
  title: string;
  category?: string;
  distinguishing_features?: string;
}

interface Props {
  candidates: MobileCorpusCandidateOption[];
  selectedIssueId?: string;
  notInCatalog?: boolean;
  onSelect: (candidate: MobileCorpusCandidateOption) => void;
}

export function CandidatePicker({
  candidates,
  selectedIssueId,
  notInCatalog,
  onSelect,
}: Props) {
  if (notInCatalog && candidates.length === 0) {
    return (
      <View testID="not-in-catalog-badge" style={styles.badgeBox}>
        <Text style={styles.badgeText}>
          Not in catalog — showing observed fields only. Edit details manually.
        </Text>
      </View>
    );
  }
  if (candidates.length === 0) return null;

  return (
    <View testID="candidate-picker" style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.heading}>Catalog candidates</Text>
        {notInCatalog ? (
          <Text testID="not-in-catalog-badge" style={styles.badgePill}>
            Not in catalog
          </Text>
        ) : null}
      </View>
      {candidates.map((cand) => {
        const active = cand.issue_id === selectedIssueId;
        return (
          <Pressable
            key={cand.issue_id}
            accessibilityRole="button"
            accessibilityState={{ selected: active }}
            onPress={() => onSelect(cand)}
            style={[styles.option, active && styles.optionActive]}
          >
            <Text style={styles.title}>{cand.title}</Text>
            {cand.distinguishing_features ? (
              <Text style={styles.meta}>{cand.distinguishing_features}</Text>
            ) : null}
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    borderWidth: 1,
    borderColor: '#334155',
    borderRadius: 10,
    padding: 10,
    gap: 6,
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  heading: {
    fontSize: 12,
    fontWeight: '600',
    color: '#cbd5e1',
  },
  badgeBox: {
    borderWidth: 1,
    borderColor: '#f59e0b',
    borderRadius: 8,
    padding: 10,
  },
  badgeText: {
    fontSize: 12,
    color: '#fde68a',
  },
  badgePill: {
    fontSize: 11,
    color: '#fde68a',
  },
  option: {
    borderWidth: 1,
    borderColor: '#475569',
    borderRadius: 8,
    padding: 8,
  },
  optionActive: {
    borderColor: '#f59e0b',
  },
  title: {
    fontSize: 13,
    fontWeight: '600',
    color: '#f8fafc',
  },
  meta: {
    fontSize: 11,
    color: '#94a3b8',
    marginTop: 2,
  },
});
