import React, { useMemo, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  FlatList,
  TouchableOpacity,
  Modal,
  TextInput,
  ScrollView,
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
  RefreshControl,
} from 'react-native';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import {
  FolderTree,
  Plus,
  Pencil,
  Trash2,
  PackagePlus,
  ChevronRight,
  ChevronDown,
  X,
  Check,
  Lock,
} from 'lucide-react-native';
import { api, CollectionItem, ContainerNode, ContainerPayload } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { useWorkspacePermissions } from '../../hooks/useWorkspacePermissions';
import { fmtMoney } from '../../utils/itemSpecs';

export const CONTAINER_TYPES = ['SAFE', 'BOX', 'TUBE', 'BINDER', 'OTHER'] as const;
const TYPE_LABELS: Record<string, string> = {
  SAFE: 'Safe / Vault',
  BOX: 'Box',
  TUBE: 'Tube',
  BINDER: 'Binder / Album',
  OTHER: 'Other',
};

export function flattenTree(
  nodes: ContainerNode[],
  collapsed: Set<string>,
  depth = 0
): Array<{ node: ContainerNode; depth: number }> {
  return nodes.flatMap((n) => [
    { node: n, depth },
    ...(collapsed.has(n.id) ? [] : flattenTree(n.children || [], collapsed, depth + 1)),
  ]);
}

export function collectDescendantIds(node: ContainerNode): string[] {
  return (node.children || []).flatMap((c) => [c.id, ...collectDescendantIds(c)]);
}

function findNode(nodes: ContainerNode[], id: string): ContainerNode | null {
  for (const n of nodes) {
    if (n.id === id) return n;
    const found = findNode(n.children || [], id);
    if (found) return found;
  }
  return null;
}

type FormState = {
  mode: 'create' | 'edit';
  id?: string;
  name: string;
  container_type: string;
  parent_id: string | null;
  location_notes: string;
};

export const ContainersScreen: React.FC<{ navigation?: any }> = () => {
  const { currentWorkspace } = useAuth();
  const { canEdit } = useWorkspacePermissions();
  const queryClient = useQueryClient();
  const insets = useSafeAreaInsets();

  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [form, setForm] = useState<FormState | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [assignTarget, setAssignTarget] = useState<ContainerNode | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const {
    data: tree = [],
    isLoading,
    isError,
    error,
    refetch,
    isRefetching,
  } = useQuery<ContainerNode[]>({
    queryKey: ['containers', currentWorkspace?.id],
    queryFn: () => api.getContainers(),
  });

  const rows = useMemo(() => flattenTree(tree, collapsed), [tree, collapsed]);

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['containers'] });
    queryClient.invalidateQueries({ queryKey: ['items'] });
    queryClient.invalidateQueries({ queryKey: ['item'] });
  };

  const saveMutation = useMutation({
    mutationFn: async (f: FormState) => {
      const payload: ContainerPayload = {
        name: f.name.trim(),
        container_type: f.container_type,
        parent_id: f.parent_id,
        location_notes: f.location_notes.trim(),
      };
      return f.mode === 'edit' && f.id
        ? api.updateContainer(f.id, payload)
        : api.createContainer(payload);
    },
    onSuccess: () => {
      setForm(null);
      setFormError(null);
      invalidate();
    },
    onError: (err: any) => setFormError(err?.message || 'Failed to save container.'),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteContainer(id),
    onSuccess: invalidate,
    onError: (err: any) => setActionError(err?.message || 'Failed to delete container.'),
  });

  const openCreate = (parentId: string | null) => {
    if (!canEdit) return;
    setFormError(null);
    setForm({
      mode: 'create',
      name: '',
      container_type: parentId ? 'BOX' : 'SAFE',
      parent_id: parentId,
      location_notes: '',
    });
  };

  const openEdit = (node: ContainerNode) => {
    if (!canEdit) return;
    setFormError(null);
    setForm({
      mode: 'edit',
      id: node.id,
      name: node.name,
      container_type: node.container_type,
      parent_id: node.parent_id,
      location_notes: node.location_notes || '',
    });
  };

  const confirmDelete = (node: ContainerNode) => {
    if (!canEdit) return;
    Alert.alert(
      'Delete Container',
      `Delete "${node.name}"${node.children?.length ? ' and its sub-containers' : ''}? Items inside will become unassigned.`,
      [
        { text: 'Cancel', style: 'cancel' },
        { text: 'Delete', style: 'destructive', onPress: () => deleteMutation.mutate(node.id) },
      ]
    );
  };

  const submitForm = () => {
    if (!form) return;
    if (!form.name.trim()) {
      setFormError('Please enter a container name.');
      return;
    }
    setFormError(null);
    saveMutation.mutate(form);
  };

  const toggleCollapse = (id: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const parentOptions = useMemo(() => {
    if (!form) return [];
    const excluded = new Set<string>();
    if (form.mode === 'edit' && form.id) {
      excluded.add(form.id);
      const self = findNode(tree, form.id);
      if (self) collectDescendantIds(self).forEach((i) => excluded.add(i));
    }
    return flattenTree(tree, new Set()).filter(({ node }) => !excluded.has(node.id));
  }, [form, tree]);

  const renderRow = ({ item: { node, depth } }: { item: { node: ContainerNode; depth: number } }) => {
    const hasChildren = (node.children || []).length > 0;
    const isCollapsed = collapsed.has(node.id);
    return (
      <View style={[styles.rowCard, { marginLeft: depth * 16 }]} testID={`container-row-${node.id}`}>
        <View style={styles.rowTop}>
          {hasChildren ? (
            <TouchableOpacity
              style={styles.chevronBtn}
              onPress={() => toggleCollapse(node.id)}
              accessibilityRole="button"
              accessibilityLabel={`${isCollapsed ? 'Expand' : 'Collapse'} ${node.name}`}
              accessibilityState={{ expanded: !isCollapsed }}
            >
              {isCollapsed ? <ChevronRight color="#94A3B8" size={18} /> : <ChevronDown color="#94A3B8" size={18} />}
            </TouchableOpacity>
          ) : (
            <View style={styles.chevronBtn} />
          )}
          <View style={{ flex: 1 }}>
            <Text style={styles.rowName}>{node.name}</Text>
            <Text style={styles.rowMeta}>
              {TYPE_LABELS[node.container_type] || node.container_type} • {node.direct_item_count} items
              {node.total_item_count !== node.direct_item_count ? ` (${node.total_item_count} total)` : ''}
              {fmtMoney(node.total_market_value) ? ` • ${fmtMoney(node.total_market_value)}` : ''}
            </Text>
            {node.location_notes ? <Text style={styles.rowNotes}>{node.location_notes}</Text> : null}
          </View>
        </View>
        {canEdit ? (
          <View style={styles.rowActions}>
            <TouchableOpacity
              style={styles.actionBtn}
              onPress={() => setAssignTarget(node)}
              accessibilityRole="button"
              accessibilityLabel={`Assign items to ${node.name}`}
              testID={`assign-items-${node.id}`}
            >
              <PackagePlus color="#F59E0B" size={18} />
              <Text style={styles.actionText}>Items</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.actionBtn}
              onPress={() => openCreate(node.id)}
              accessibilityRole="button"
              accessibilityLabel={`Add sub-container inside ${node.name}`}
              testID={`add-child-${node.id}`}
            >
              <Plus color="#94A3B8" size={18} />
              <Text style={styles.actionText}>Add Inside</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.actionBtn}
              onPress={() => openEdit(node)}
              accessibilityRole="button"
              accessibilityLabel={`Edit ${node.name}`}
              testID={`edit-container-${node.id}`}
            >
              <Pencil color="#94A3B8" size={18} />
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.actionBtn}
              onPress={() => confirmDelete(node)}
              accessibilityRole="button"
              accessibilityLabel={`Delete ${node.name}`}
              testID={`delete-container-${node.id}`}
            >
              <Trash2 color="#EF4444" size={18} />
            </TouchableOpacity>
          </View>
        ) : null}
      </View>
    );
  };

  return (
    <View style={styles.container}>
      {!canEdit ? (
        <View style={styles.viewOnly} accessibilityRole="alert" testID="containers-view-only">
          <Lock color="#94A3B8" size={14} />
          <Text style={styles.viewOnlyText}>View-only access. Containers can't be changed.</Text>
        </View>
      ) : (
        <TouchableOpacity
          style={styles.newBtn}
          onPress={() => openCreate(null)}
          accessibilityRole="button"
          accessibilityLabel="Add top-level container"
          testID="add-root-container"
        >
          <Plus color="#0B0F19" size={18} />
          <Text style={styles.newBtnText}>New Container</Text>
        </TouchableOpacity>
      )}

      {actionError ? (
        <Text style={styles.error} accessibilityLiveRegion="polite" accessibilityRole="alert">
          {actionError}
        </Text>
      ) : null}

      {isLoading ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color="#F59E0B" />
        </View>
      ) : isError ? (
        <View style={styles.center}>
          <Text style={styles.emptyTitle}>Failed to load containers</Text>
          <Text style={styles.emptySub}>{error instanceof Error ? error.message : 'Please try again.'}</Text>
          <TouchableOpacity
            style={styles.newBtn}
            onPress={() => refetch()}
            accessibilityRole="button"
            accessibilityLabel="Retry loading containers"
            testID="containers-retry"
          >
            <Text style={styles.newBtnText}>Retry</Text>
          </TouchableOpacity>
        </View>
      ) : (
        <FlatList
          data={rows}
          keyExtractor={(r) => r.node.id}
          renderItem={renderRow}
          contentContainerStyle={{ padding: 16, paddingBottom: insets.bottom + 24 }}
          refreshControl={<RefreshControl refreshing={isRefetching} onRefresh={() => { void refetch(); }} tintColor="#F59E0B" />}
          ListEmptyComponent={
            <View style={styles.center}>
              <FolderTree color="#94A3B8" size={40} />
              <Text style={styles.emptyTitle}>No containers yet</Text>
              <Text style={styles.emptySub}>
                Organize your stash as Safe → Box → Tube to find every piece fast.
              </Text>
            </View>
          }
        />
      )}

      {/* Create / Edit container modal */}
      <Modal
        visible={Boolean(form)}
        transparent
        animationType="slide"
        onRequestClose={() => setForm(null)}
      >
        <KeyboardAvoidingView
          style={styles.overlay}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        >
          <View style={[styles.sheet, { paddingBottom: insets.bottom + 16 }]}>
            <View style={styles.sheetHeader}>
              <Text style={styles.sheetTitle} accessibilityRole="header">
                {form?.mode === 'edit' ? 'Edit Container' : 'New Container'}
              </Text>
              <TouchableOpacity
                onPress={() => setForm(null)}
                style={styles.iconBtn}
                accessibilityRole="button"
                accessibilityLabel="Close container form"
              >
                <X color="#94A3B8" size={22} />
              </TouchableOpacity>
            </View>
            <ScrollView keyboardShouldPersistTaps="handled" style={{ maxHeight: 460 }}>
              <Text style={styles.label}>Name</Text>
              <TextInput
                style={styles.input}
                value={form?.name || ''}
                onChangeText={(v) => setForm((f) => (f ? { ...f, name: v } : f))}
                placeholder="e.g. Main Safe"
                placeholderTextColor="#94A3B8"
                accessibilityLabel="Container name"
                testID="container-name-input"
              />
              <Text style={styles.label}>Type</Text>
              <View style={styles.pillRow}>
                {CONTAINER_TYPES.map((t) => {
                  const selected = form?.container_type === t;
                  return (
                    <TouchableOpacity
                      key={t}
                      style={[styles.pill, selected && styles.pillActive]}
                      onPress={() => setForm((f) => (f ? { ...f, container_type: t } : f))}
                      accessibilityRole="button"
                      accessibilityLabel={`Type ${TYPE_LABELS[t]}`}
                      accessibilityState={{ selected }}
                      testID={`container-type-${t}`}
                    >
                      <Text style={[styles.pillText, selected && styles.pillTextActive]}>{TYPE_LABELS[t]}</Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
              <Text style={styles.label}>Inside</Text>
              <View style={styles.pillRow}>
                <TouchableOpacity
                  style={[styles.pill, form?.parent_id === null && styles.pillActive]}
                  onPress={() => setForm((f) => (f ? { ...f, parent_id: null } : f))}
                  accessibilityRole="button"
                  accessibilityLabel="Top level, no parent container"
                  accessibilityState={{ selected: form?.parent_id === null }}
                  testID="container-parent-none"
                >
                  <Text style={[styles.pillText, form?.parent_id === null && styles.pillTextActive]}>Top level</Text>
                </TouchableOpacity>
                {parentOptions.map(({ node, depth }) => {
                  const selected = form?.parent_id === node.id;
                  return (
                    <TouchableOpacity
                      key={node.id}
                      style={[styles.pill, selected && styles.pillActive]}
                      onPress={() => setForm((f) => (f ? { ...f, parent_id: node.id } : f))}
                      accessibilityRole="button"
                      accessibilityLabel={`Place inside ${node.name}`}
                      accessibilityState={{ selected }}
                      testID={`container-parent-${node.id}`}
                    >
                      <Text style={[styles.pillText, selected && styles.pillTextActive]}>
                        {'› '.repeat(depth)}
                        {node.name}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
              <Text style={styles.label}>Location notes</Text>
              <TextInput
                style={[styles.input, { minHeight: 72, textAlignVertical: 'top' }]}
                value={form?.location_notes || ''}
                onChangeText={(v) => setForm((f) => (f ? { ...f, location_notes: v } : f))}
                placeholder="Optional (e.g. basement closet)"
                placeholderTextColor="#94A3B8"
                multiline
                accessibilityLabel="Location notes"
              />
            </ScrollView>
            {formError ? (
              <Text style={styles.error} accessibilityLiveRegion="polite" accessibilityRole="alert" testID="container-form-error">
                {formError}
              </Text>
            ) : null}
            <TouchableOpacity
              style={[styles.newBtn, saveMutation.isPending && { opacity: 0.6 }]}
              onPress={submitForm}
              disabled={saveMutation.isPending}
              accessibilityRole="button"
              accessibilityLabel="Save container"
              accessibilityState={{ disabled: saveMutation.isPending, busy: saveMutation.isPending }}
              testID="container-save-btn"
            >
              {saveMutation.isPending ? (
                <ActivityIndicator color="#0B0F19" />
              ) : (
                <>
                  <Check color="#0B0F19" size={18} />
                  <Text style={styles.newBtnText}>Save</Text>
                </>
              )}
            </TouchableOpacity>
          </View>
        </KeyboardAvoidingView>
      </Modal>

      <AssignItemsModal
        container={assignTarget}
        onClose={() => setAssignTarget(null)}
        onSaved={() => {
          setAssignTarget(null);
          invalidate();
        }}
      />
    </View>
  );
};

const AssignItemsModal: React.FC<{
  container: ContainerNode | null;
  onClose: () => void;
  onSaved: () => void;
}> = ({ container, onClose, onSaved }) => {
  const insets = useSafeAreaInsets();
  const { currentWorkspace } = useAuth();
  const { canEdit } = useWorkspacePermissions();
  const [search, setSearch] = useState('');
  const [selection, setSelection] = useState<Record<string, boolean>>({});
  const [initialized, setInitialized] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const { data: items = [], isLoading } = useQuery<CollectionItem[]>({
    queryKey: ['items', currentWorkspace?.id, 'all-for-assignment'],
    queryFn: () => api.getItems({}),
    enabled: Boolean(container),
  });

  React.useEffect(() => {
    if (container && items.length >= 0 && initialized !== container.id && !isLoading) {
      const next: Record<string, boolean> = {};
      items.forEach((i) => {
        if (i.container_id === container.id) next[i.id] = true;
      });
      setSelection(next);
      setInitialized(container.id);
      setSearch('');
      setError(null);
    }
    if (!container && initialized) setInitialized(null);
  }, [container, items, isLoading, initialized]);

  const original = useMemo(() => {
    const set = new Set<string>();
    if (container) items.forEach((i) => i.container_id === container.id && set.add(i.id));
    return set;
  }, [items, container]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return items;
    return items.filter((i) => (i.title || i.name || '').toLowerCase().includes(q));
  }, [items, search]);

  const save = async () => {
    if (!container || !canEdit) return;
    const toAssign = items.filter((i) => selection[i.id] && !original.has(i.id)).map((i) => i.id);
    const toClear = items.filter((i) => !selection[i.id] && original.has(i.id)).map((i) => i.id);
    setSaving(true);
    setError(null);
    try {
      if (toAssign.length) await api.bulkUpdateItems({ item_ids: toAssign, container_id: container.id });
      if (toClear.length) await api.bulkUpdateItems({ item_ids: toClear, clear_container: true });
      onSaved();
    } catch (err: any) {
      setError(err?.message || 'Failed to update item assignments.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal visible={Boolean(container)} animationType="slide" onRequestClose={onClose} testID="assign-items-modal">
      <KeyboardAvoidingView
        style={[styles.container, { paddingTop: insets.top + 8, paddingBottom: insets.bottom + 8 }]}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <View style={styles.sheetHeader}>
          <Text style={styles.sheetTitle} accessibilityRole="header">
            Items in {container?.name}
          </Text>
          <TouchableOpacity
            onPress={onClose}
            style={styles.iconBtn}
            accessibilityRole="button"
            accessibilityLabel="Close item assignment"
          >
            <X color="#94A3B8" size={22} />
          </TouchableOpacity>
        </View>
        <TextInput
          style={[styles.input, { marginHorizontal: 16 }]}
          value={search}
          onChangeText={setSearch}
          placeholder="Search items…"
          placeholderTextColor="#94A3B8"
          accessibilityLabel="Search items"
        />
        {isLoading ? (
          <View style={styles.center}>
            <ActivityIndicator color="#F59E0B" />
          </View>
        ) : (
          <FlatList
            data={filtered}
            keyExtractor={(i) => i.id}
            keyboardShouldPersistTaps="handled"
            contentContainerStyle={{ padding: 16 }}
            ListEmptyComponent={<Text style={styles.emptySub}>No items found.</Text>}
            renderItem={({ item }) => {
              const checked = Boolean(selection[item.id]);
              const elsewhere = item.container_id && item.container_id !== container?.id && !checked;
              return (
                <TouchableOpacity
                  style={[styles.assignRow, checked && styles.assignRowChecked]}
                  onPress={() => setSelection((s) => ({ ...s, [item.id]: !s[item.id] }))}
                  accessibilityRole="checkbox"
                  accessibilityLabel={`${item.title || item.name}${elsewhere ? `, currently in ${item.container_name}` : ''}`}
                  accessibilityState={{ checked }}
                  testID={`assign-row-${item.id}`}
                >
                  <View style={[styles.checkbox, checked && styles.checkboxChecked]}>
                    {checked ? <Check color="#0B0F19" size={14} /> : null}
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.rowName}>{item.title || item.name}</Text>
                    {elsewhere ? <Text style={styles.rowMeta}>Currently in {item.container_name}</Text> : null}
                  </View>
                </TouchableOpacity>
              );
            }}
          />
        )}
        {error ? (
          <Text style={[styles.error, { marginHorizontal: 16 }]} accessibilityLiveRegion="polite" accessibilityRole="alert">
            {error}
          </Text>
        ) : null}
        <TouchableOpacity
          style={[styles.newBtn, { marginHorizontal: 16 }, saving && { opacity: 0.6 }]}
          onPress={save}
          disabled={saving || !canEdit}
          accessibilityRole="button"
          accessibilityLabel="Save item assignments"
          accessibilityState={{ disabled: saving || !canEdit, busy: saving }}
          testID="assign-save-btn"
        >
          {saving ? <ActivityIndicator color="#0B0F19" /> : <Text style={styles.newBtnText}>Save Assignments</Text>}
        </TouchableOpacity>
      </KeyboardAvoidingView>
    </Modal>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#0B0F19' },
  center: { alignItems: 'center', justifyContent: 'center', padding: 32, gap: 8 },
  newBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    minHeight: 48,
    marginHorizontal: 16,
    marginTop: 12,
    borderRadius: 12,
    backgroundColor: '#F59E0B',
  },
  newBtnText: { color: '#0B0F19', fontWeight: '800', fontSize: 15 },
  viewOnly: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    minHeight: 40,
    paddingHorizontal: 16,
    backgroundColor: '#1E293B',
  },
  viewOnlyText: { color: '#CBD5E1', fontSize: 12, fontWeight: '700' },
  error: { color: '#FCA5A5', fontSize: 13, marginHorizontal: 16, marginTop: 8 },
  rowCard: {
    backgroundColor: '#131B2E',
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#1E293B',
    padding: 12,
    marginBottom: 10,
  },
  rowTop: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  chevronBtn: { width: 44, minHeight: 44, alignItems: 'center', justifyContent: 'center' },
  rowName: { color: '#F8FAFC', fontSize: 15, fontWeight: '700' },
  rowMeta: { color: '#94A3B8', fontSize: 12, marginTop: 2 },
  rowNotes: { color: '#CBD5E1', fontSize: 12, marginTop: 4 },
  rowActions: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 8 },
  actionBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    minHeight: 44,
    minWidth: 44,
    paddingHorizontal: 10,
    borderRadius: 10,
    backgroundColor: '#0B0F19',
    borderWidth: 1,
    borderColor: '#334155',
  },
  actionText: { color: '#E2E8F0', fontSize: 12, fontWeight: '700' },
  emptyTitle: { color: '#F8FAFC', fontSize: 18, fontWeight: '700', marginTop: 8 },
  emptySub: { color: '#94A3B8', fontSize: 13, textAlign: 'center', lineHeight: 18 },
  overlay: { flex: 1, backgroundColor: 'rgba(0,0,0,0.7)', justifyContent: 'flex-end' },
  sheet: {
    backgroundColor: '#0B0F19',
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    borderTopWidth: 1,
    borderColor: '#1E293B',
    paddingTop: 8,
  },
  sheetHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    minHeight: 52,
  },
  sheetTitle: { color: '#F8FAFC', fontSize: 17, fontWeight: '700', flex: 1 },
  iconBtn: { minWidth: 44, minHeight: 44, alignItems: 'center', justifyContent: 'center' },
  label: { color: '#94A3B8', fontSize: 12, fontWeight: '700', marginTop: 12, marginBottom: 6, marginHorizontal: 16 },
  input: {
    backgroundColor: '#131B2E',
    borderColor: '#334155',
    borderWidth: 1,
    borderRadius: 8,
    color: '#F8FAFC',
    paddingHorizontal: 12,
    paddingVertical: 10,
    minHeight: 44,
    fontSize: 14,
    marginHorizontal: 16,
  },
  pillRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginHorizontal: 16 },
  pill: {
    minHeight: 44,
    paddingHorizontal: 12,
    borderRadius: 8,
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#334155',
    justifyContent: 'center',
  },
  pillActive: { borderColor: '#F59E0B', backgroundColor: '#F59E0B20' },
  pillText: { color: '#94A3B8', fontSize: 12, fontWeight: '700' },
  pillTextActive: { color: '#F59E0B' },
  assignRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
    minHeight: 52,
    padding: 10,
    borderRadius: 10,
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#1E293B',
    marginBottom: 8,
  },
  assignRowChecked: { borderColor: '#F59E0B' },
  checkbox: {
    width: 24,
    height: 24,
    borderRadius: 6,
    borderWidth: 2,
    borderColor: '#94A3B8',
    alignItems: 'center',
    justifyContent: 'center',
  },
  checkboxChecked: { backgroundColor: '#F59E0B', borderColor: '#F59E0B' },
});
