import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

export interface MobileOfflinePackInfo {
  pack_id: string;
  title: string;
  category: string;
  version: string;
  bytes: number;
  installed: boolean;
}

interface Props {
  version: string | null;
  lastSyncedAt: string | null;
  errorMessage?: string | null;
  packs: MobileOfflinePackInfo[];
  onRetry: () => void;
  onTogglePack: (packId: string, install: boolean) => void;
}

export function OfflineCorpusStatusCard({
  version,
  lastSyncedAt,
  errorMessage,
  packs,
  onRetry,
  onTogglePack,
}: Props) {
  return (
    <View testID="offline-corpus-status-card" style={styles.card}>
      <View style={styles.header}>
        <View>
          <Text style={styles.title}>Offline Reference Corpus</Text>
          <Text style={styles.meta}>
            Version: {version ?? 'Not synced'}
            {lastSyncedAt ? ` • Last sync: ${lastSyncedAt}` : ''}
          </Text>
        </View>
        <Pressable accessibilityRole="button" onPress={onRetry} style={styles.btn}>
          <Text style={styles.btnText}>Sync now</Text>
        </Pressable>
      </View>
      {errorMessage ? (
        <Text testID="corpus-sync-error" style={styles.error}>
          {errorMessage}
        </Text>
      ) : null}
      {packs.map((pack) => (
        <View key={pack.pack_id} style={styles.packRow}>
          <View>
            <Text style={styles.packTitle}>{pack.title}</Text>
            <Text style={styles.meta}>
              {pack.category} • v{pack.version} • {Math.max(1, Math.round(pack.bytes / 1024))} KB
            </Text>
          </View>
          <Pressable
            accessibilityRole="button"
            onPress={() => onTogglePack(pack.pack_id, !pack.installed)}
            style={styles.btn}
          >
            <Text style={styles.btnText}>{pack.installed ? 'Remove' : 'Install'}</Text>
          </Pressable>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: '#334155', borderRadius: 10, padding: 12, gap: 8 },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  title: { fontSize: 14, fontWeight: '600', color: '#f8fafc' },
  meta: { fontSize: 11, color: '#94a3b8' },
  error: { fontSize: 12, color: '#fca5a5' },
  packRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', borderTopWidth: 1, borderTopColor: '#1e293b', paddingTop: 8 },
  packTitle: { fontSize: 13, fontWeight: '500', color: '#e2e8f0' },
  btn: { borderWidth: 1, borderColor: '#475569', borderRadius: 6, paddingHorizontal: 10, paddingVertical: 5 },
  btnText: { fontSize: 12, color: '#f8fafc' },
});
