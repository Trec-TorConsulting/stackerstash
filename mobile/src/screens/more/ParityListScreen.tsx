import React, { useCallback, useRef, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  FlatList,
  RefreshControl,
  ActivityIndicator,
  TouchableOpacity,
  Alert,
  ScrollView,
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
  renderHeader?: () => React.ReactNode;
  renderCreateForm?: (opts: {
    onCreated: (created?: any) => Promise<void>;
    onCancel: () => void;
  }) => React.ReactNode;
  renderDetailActions?: (opts: {
    row: any;
    canEdit: boolean;
    reload: () => Promise<void>;
    close: () => void;
  }) => React.ReactNode;
};

function formatFieldValue(val: unknown): string {
  if (val == null) return '—';
  if (typeof val === 'object') return JSON.stringify(val);
  return String(val);
}

export function ParityListScreen({ config }: { config: ParityListConfig }) {
  const insets = useSafeAreaInsets();
  const { canEdit } = useWorkspacePermissions();
  const [rows, setRows] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [selectedRow, setSelectedRow] = useState<any | null>(null);

  const configRef = useRef(config);
  configRef.current = config;

  const load = useCallback(async () => {
    setError(null);
    try {
      const data = await configRef.current.load();
      setRows(Array.isArray(data) ? data : []);
    } catch (err: any) {
      const msg =
        err instanceof ApiError
          ? err.message
          : err?.message || `Unable to load ${configRef.current.title}`;
      setError(msg);
      if (err instanceof ApiError && err.status === 402) {
        Alert.alert('Plan Required', msg);
      }
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(
    useCallback(() => {
      setLoading(true);
      void load();
    }, [load])
  );

  const onCreatePress = async () => {
    if (!canEdit) return;
    if (config.renderCreateForm) {
      setShowForm((v) => !v);
      return;
    }
    if (!config.onCreate) return;
    try {
      await config.onCreate();
      await load();
    } catch (err: any) {
      Alert.alert('Create Failed', err?.message || 'Unable to create.');
    }
  };

  if (selectedRow) {
    const entries = Object.entries(selectedRow).filter(([, v]) => v !== undefined);
    return (
      <View
        style={[styles.container, { paddingBottom: insets.bottom }]}
        testID={`${config.testID}-detail`}
      >
        <View style={styles.detailHeader}>
          <TouchableOpacity
            onPress={() => setSelectedRow(null)}
            style={styles.backBtn}
            testID={`${config.testID}-detail-back`}
          >
            <Text style={styles.backText}>← Back</Text>
          </TouchableOpacity>
          <Text style={styles.detailTitle} numberOfLines={1}>
            {config.labelOf(selectedRow)}
          </Text>
        </View>
        <ScrollView contentContainerStyle={styles.detailBody}>
          {entries.map(([k, v]) => (
            <View key={k} style={styles.fieldRow}>
              <Text style={styles.fieldKey}>{k}</Text>
              <Text style={styles.fieldVal}>{formatFieldValue(v)}</Text>
            </View>
          ))}
          {config.renderDetailActions
            ? config.renderDetailActions({
                row: selectedRow,
                canEdit,
                reload: async () => {
                  await load();
                },
                close: () => setSelectedRow(null),
              })
            : null}
        </ScrollView>
      </View>
    );
  }

  return (
    <View style={[styles.container, { paddingBottom: insets.bottom }]} testID={config.testID}>
      {config.renderHeader ? config.renderHeader() : null}
      {canEdit && (config.renderCreateForm || config.onCreate) ? (
        <TouchableOpacity
          style={styles.createBtn}
          onPress={onCreatePress}
          accessibilityRole="button"
          accessibilityLabel={config.createLabel || `Create ${config.title}`}
          testID={`${config.testID}-create`}
        >
          <Text style={styles.createText}>
            {showForm ? 'Cancel' : config.createLabel || 'Add'}
          </Text>
        </TouchableOpacity>
      ) : null}

      {canEdit && showForm && config.renderCreateForm
        ? config.renderCreateForm({
            onCreated: async (created?: any) => {
              setShowForm(false);
              await load();
              if (created && typeof created === 'object') {
                setSelectedRow(created);
              }
            },
            onCancel: () => setShowForm(false),
          })
        : null}

      {loading ? (
        <ActivityIndicator
          color="#F59E0B"
          style={{ marginTop: 40 }}
          testID={`${config.testID}-loading`}
        />
      ) : error ? (
        <TouchableOpacity
          onPress={() => {
            setLoading(true);
            void load();
          }}
          style={styles.errorBox}
        >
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
          renderItem={({ item, index }) => (
            <TouchableOpacity
              style={styles.row}
              onPress={() => setSelectedRow(item)}
              accessibilityRole="button"
              testID={`${config.testID}-row-${index}`}
            >
              <Text style={styles.rowTitle}>{config.labelOf(item)}</Text>
              {config.detailOf ? (
                <Text style={styles.rowDetail}>{config.detailOf(item)}</Text>
              ) : null}
            </TouchableOpacity>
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
    paddingVertical: 12,
    borderRadius: 10,
    alignItems: 'center',
  },
  createText: { color: '#0B0F19', fontWeight: '700', fontSize: 15 },
  row: {
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: '#1E293B',
  },
  rowTitle: { color: '#F8FAFC', fontSize: 15, fontWeight: '600' },
  rowDetail: { color: '#94A3B8', fontSize: 13, marginTop: 2 },
  empty: { color: '#64748B', textAlign: 'center', marginTop: 48, paddingHorizontal: 24 },
  emptyPad: { flexGrow: 1 },
  errorBox: { margin: 20, padding: 16, borderRadius: 10, backgroundColor: '#1E293B' },
  errorText: { color: '#F87171', fontSize: 14 },
  retry: { color: '#F59E0B', marginTop: 8, fontWeight: '600' },
  detailHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: 14,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: '#1E293B',
    gap: 12,
  },
  backBtn: { paddingVertical: 4, paddingHorizontal: 8 },
  backText: { color: '#F59E0B', fontWeight: '600', fontSize: 14 },
  detailTitle: { color: '#F8FAFC', fontWeight: '700', fontSize: 16, flex: 1 },
  detailBody: { padding: 16, gap: 10 },
  fieldRow: {
    backgroundColor: '#111827',
    borderRadius: 8,
    padding: 12,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: '#1E293B',
  },
  fieldKey: { color: '#94A3B8', fontSize: 11, textTransform: 'uppercase', marginBottom: 4 },
  fieldVal: { color: '#F8FAFC', fontSize: 14 },
});
