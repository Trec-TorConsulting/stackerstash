import React, { useCallback, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  FlatList,
  RefreshControl,
  ActivityIndicator,
  TouchableOpacity,
  Alert,
} from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { ApiError } from '../../services/api';
import { useWorkspacePermissions } from '../../hooks/useWorkspacePermissions';

export type ParityListConfig = {
  title: string;
  testID: string;
  load: () => Promise<unknown[]>;
  labelOf: (row: any) => string;
  detailOf?: (row: any) => string;
  onCreate?: () => Promise<void> | void;
  createLabel?: string;
  emptyMessage?: string;
};

export function ParityListScreen({ config }: { config: ParityListConfig }) {
  const insets = useSafeAreaInsets();
  const { canEdit } = useWorkspacePermissions();
  const [rows, setRows] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      const data = await config.load();
      setRows(Array.isArray(data) ? data : []);
    } catch (err: any) {
      const msg =
        err instanceof ApiError
          ? err.message
          : err?.message || `Unable to load ${config.title}`;
      setError(msg);
      if (err instanceof ApiError && err.status === 402) {
        Alert.alert('Plan Required', msg);
      }
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [config]);

  useFocusEffect(
    useCallback(() => {
      setLoading(true);
      void load();
    }, [load])
  );

  const onCreate = async () => {
    if (!canEdit || !config.onCreate) return;
    try {
      await config.onCreate();
      await load();
    } catch (err: any) {
      Alert.alert('Create Failed', err?.message || 'Unable to create.');
    }
  };

  return (
    <View style={[styles.container, { paddingBottom: insets.bottom }]} testID={config.testID}>
      {canEdit && config.onCreate ? (
        <TouchableOpacity
          style={styles.createBtn}
          onPress={onCreate}
          accessibilityRole="button"
          accessibilityLabel={config.createLabel || `Create ${config.title}`}
          testID={`${config.testID}-create`}
        >
          <Text style={styles.createText}>{config.createLabel || 'Add'}</Text>
        </TouchableOpacity>
      ) : null}

      {loading ? (
        <ActivityIndicator color="#F59E0B" style={{ marginTop: 40 }} testID={`${config.testID}-loading`} />
      ) : error ? (
        <TouchableOpacity onPress={() => { setLoading(true); void load(); }} style={styles.errorBox}>
          <Text style={styles.errorText}>{error}</Text>
          <Text style={styles.retry}>Tap to retry</Text>
        </TouchableOpacity>
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(item, idx) => String(item?.id || item?.uuid || idx)}
          refreshControl={
            <RefreshControl
              refreshing={refreshing}
              onRefresh={() => {
                setRefreshing(true);
                void load();
              }}
              tintColor="#F59E0B"
            />
          }
          ListEmptyComponent={
            <Text style={styles.empty}>{config.emptyMessage || 'Nothing here yet.'}</Text>
          }
          renderItem={({ item }) => (
            <View style={styles.row} accessibilityRole="text">
              <Text style={styles.rowTitle}>{config.labelOf(item)}</Text>
              {config.detailOf ? (
                <Text style={styles.rowDetail}>{config.detailOf(item)}</Text>
              ) : null}
            </View>
          )}
          contentContainerStyle={rows.length === 0 ? styles.emptyPad : undefined}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#0B0F19' },
  createBtn: {
    margin: 12,
    backgroundColor: '#F59E0B',
    borderRadius: 12,
    paddingVertical: 12,
    alignItems: 'center',
    minHeight: 44,
  },
  createText: { color: '#0B0F19', fontWeight: '800', fontSize: 14 },
  row: {
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: '#1E293B',
  },
  rowTitle: { color: '#F8FAFC', fontSize: 15, fontWeight: '600' },
  rowDetail: { color: '#94A3B8', fontSize: 12, marginTop: 4 },
  empty: { color: '#94A3B8', textAlign: 'center', marginTop: 48, paddingHorizontal: 24 },
  emptyPad: { flexGrow: 1 },
  errorBox: { padding: 24, alignItems: 'center' },
  errorText: { color: '#FCA5A5', textAlign: 'center' },
  retry: { color: '#F59E0B', marginTop: 8, fontWeight: '700' },
});
