import React from 'react';
import { ScrollView, Text, StyleSheet, TouchableOpacity, View } from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { useNavigation } from '@react-navigation/native';
import { api } from '../../services/api';

export function ReportsScreen() {
  const navigation = useNavigation<any>();
  const { data, isLoading, isError } = useQuery({
    queryKey: ['vault-reports'],
    queryFn: () => api.getVaultReports(),
  });

  if (isLoading) return <Text style={styles.body}>Loading reports...</Text>;
  if (isError || !data) return <Text style={styles.body}>Reports could not be loaded.</Text>;

  return (
    <ScrollView contentContainerStyle={styles.content} testID="reports-screen">
      <Text style={styles.title} accessibilityRole="header">
        Reports
      </Text>
      <Text testID="comparison-label" style={styles.label}>
        {data.comparison_label}
      </Text>
      <Text style={styles.section}>Sell comparison</Text>
      {data.sell_comparison.map((row) => (
        <Text key={row.id} style={styles.body}>
          {row.title}
        </Text>
      ))}
      {data.vault_review ? (
        <View style={styles.card} testID="vault-review-health">
          <Text style={styles.section}>Vault Review &amp; Health</Text>
          <Text style={styles.body}>
            Last reviewed: {data.vault_review.last_reviewed_at || 'Not yet run'}
          </Text>
          <Text style={styles.body}>
            Last KB sync: {data.vault_review.last_kb_synced_at || 'Not yet synced'}
          </Text>
          {data.vault_review.latest_run ? (
            <Text style={styles.body}>
              {data.vault_review.latest_run.items_updated} items updated ·{' '}
              {data.vault_review.latest_run.photos_cleaned} photos cleaned ·{' '}
              {data.vault_review.latest_run.photos_flagged} flagged
            </Text>
          ) : null}
          {data.vault_review.actionable_flags.map((flag, idx) => (
            <TouchableOpacity
              key={`${flag.item_id}-${flag.flag_type}-${idx}`}
              accessibilityRole="button"
              onPress={() => navigation.navigate('ItemDetail', { id: flag.item_id })}
            >
              <Text style={styles.link}>
                {flag.title || flag.item_id}: {flag.detail}
              </Text>
            </TouchableOpacity>
          ))}
        </View>
      ) : null}
      <TouchableOpacity accessibilityRole="button" onPress={() => navigation.navigate('TaxCenter')}>
        <Text style={styles.link}>Tax export</Text>
      </TouchableOpacity>
      <TouchableOpacity accessibilityRole="button" onPress={() => navigation.navigate('Insurance')}>
        <Text style={styles.link}>Insurance packet</Text>
      </TouchableOpacity>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { padding: 16, gap: 8 },
  title: { color: '#F8FAFC', fontSize: 22, fontWeight: '700' },
  label: { color: '#FDE68A', fontSize: 14 },
  section: { color: '#94A3B8', fontSize: 12, fontWeight: '700', marginTop: 12 },
  body: { color: '#E2E8F0', fontSize: 14 },
  card: { marginTop: 12, padding: 12, borderRadius: 12, backgroundColor: '#0F172A', gap: 4 },
  link: { color: '#38BDF8', fontSize: 14, marginTop: 8 },
});
