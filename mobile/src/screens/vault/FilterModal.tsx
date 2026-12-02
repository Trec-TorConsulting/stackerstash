import React, { useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  Modal,
  ScrollView,
  TextInput,
} from 'react-native';
import { Filter, X, RotateCcw, Check } from 'lucide-react-native';

export interface FilterCriteria {
  category?: string;
  metalType?: string;
  gradedStatus?: 'all' | 'graded' | 'raw';
  gradingService?: string;
  minYear?: string;
  maxYear?: string;
  sortBy?: string;
}

interface FilterModalProps {
  visible: boolean;
  filters: FilterCriteria;
  onApply: (filters: FilterCriteria) => void;
  onClose: () => void;
  onReset: () => void;
}

const CATEGORIES = [
  { label: 'All', value: '' },
  { label: 'Coins', value: 'COIN' },
  { label: 'Paper / Notes', value: 'PAPER' },
  { label: 'Bars', value: 'BAR' },
  { label: 'Rounds', value: 'ROUND' },
  { label: 'Cards', value: 'CARD' },
  { label: 'Slabs', value: 'SLAB' },
  { label: 'Flippers', value: 'FLIPPER' },
  { label: 'Other', value: 'OTHER' },
];

const METALS = [
  { label: 'All', value: '' },
  { label: 'Gold', value: 'GOLD' },
  { label: 'Silver', value: 'SILVER' },
  { label: 'Platinum', value: 'PLATINUM' },
  { label: 'Palladium', value: 'PALLADIUM' },
  { label: 'Copper', value: 'COPPER' },
];

const GRADING_SERVICES = [
  { label: 'All', value: '' },
  { label: 'PCGS', value: 'PCGS' },
  { label: 'NGC', value: 'NGC' },
  { label: 'ANACS', value: 'ANACS' },
  { label: 'CACG', value: 'CACG' },
  { label: 'ICG', value: 'ICG' },
  { label: 'PMG', value: 'PMG' },
  { label: 'PCGS Banknote', value: 'PCGS_BANKNOTE' },
  { label: 'PSA', value: 'PSA' },
  { label: 'BGS', value: 'BGS' },
  { label: 'CGC', value: 'CGC' },
  { label: 'SGC', value: 'SGC' },
  { label: 'TAG', value: 'TAG' },
  { label: 'Other', value: 'OTHER' },
];

const SORT_OPTIONS = [
  { label: 'Newest First', value: '-created_at' },
  { label: 'Highest Value', value: '-market_value_total' },
  { label: 'Lowest Value', value: 'market_value_total' },
  { label: 'Title A–Z', value: 'title' },
];

export const FilterModal: React.FC<FilterModalProps> = ({
  visible,
  filters,
  onApply,
  onClose,
  onReset,
}) => {
  const [draft, setDraft] = useState<FilterCriteria>(filters);
  const draftRef = React.useRef<FilterCriteria>(draft);
  draftRef.current = draft;

  const updateDraft = (updater: (prev: FilterCriteria) => FilterCriteria) => {
    const next = updater(draftRef.current);
    draftRef.current = next;
    setDraft(next);
  };

  // Sync draft only when modal opens
  React.useEffect(() => {
    if (visible) {
      setDraft(filters);
      draftRef.current = filters;
    }
  }, [visible]);

  const handleApply = () => {
    onApply(draftRef.current);
    onClose();
  };

  const handleReset = () => {
    const emptyFilters: FilterCriteria = {
      category: '',
      metalType: '',
      gradedStatus: 'all',
      gradingService: '',
      minYear: '',
      maxYear: '',
      sortBy: '-created_at',
    };
    setDraft(emptyFilters);
    onReset();
    onClose();
  };

  return (
    <Modal visible={visible} animationType="slide" transparent>
      <View style={styles.modalOverlay}>
        <View style={styles.modalContainer}>
          {/* Header */}
          <View style={styles.header}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
              <Filter color="#F59E0B" size={20} />
              <Text style={styles.title}>Filter & Sort Vault</Text>
            </View>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
              <TouchableOpacity onPress={handleReset} style={styles.resetBtn}>
                <RotateCcw color="#94A3B8" size={16} />
                <Text style={styles.resetText}>Reset</Text>
              </TouchableOpacity>
              <TouchableOpacity onPress={onClose} style={styles.closeBtn}>
                <X color="#94A3B8" size={20} />
              </TouchableOpacity>
            </View>
          </View>

          <ScrollView style={styles.body} contentContainerStyle={{ paddingBottom: 24 }}>
            {/* Category */}
            <Text style={styles.sectionTitle}>COLLECTIBLE CATEGORY</Text>
            <View style={styles.pillRow}>
              {CATEGORIES.map((cat) => {
                const isSelected = (draft.category || '') === cat.value;
                return (
                  <TouchableOpacity
                    key={cat.label}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() => updateDraft((p) => ({ ...p, category: cat.value }))}
                  >
                    <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                      {cat.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>

            {/* Graded Status */}
            <Text style={styles.sectionTitle}>GRADING STATUS</Text>
            <View style={styles.pillRow}>
              {[
                { label: 'All', value: 'all' },
                { label: 'Graded Only', value: 'graded' },
                { label: 'Raw / Ungraded', value: 'raw' },
              ].map((st) => {
                const isSelected = (draft.gradedStatus || 'all') === st.value;
                return (
                  <TouchableOpacity
                    key={st.value}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() =>
                      updateDraft((p) => ({ ...p, gradedStatus: st.value as any }))
                    }
                  >
                    <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                      {st.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>

            {/* Grading Service */}
            <Text style={styles.sectionTitle}>GRADING SERVICE</Text>
            <View style={styles.pillRow}>
              {GRADING_SERVICES.map((srv) => {
                const isSelected = (draft.gradingService || '') === srv.value;
                return (
                  <TouchableOpacity
                    key={srv.label}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() => updateDraft((p) => ({ ...p, gradingService: srv.value }))}
                  >
                    <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                      {srv.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>

            {/* Metal Type */}
            <Text style={styles.sectionTitle}>PRECIOUS METAL TYPE</Text>
            <View style={styles.pillRow}>
              {METALS.map((met) => {
                const isSelected = (draft.metalType || '') === met.value;
                return (
                  <TouchableOpacity
                    key={met.label}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() => updateDraft((p) => ({ ...p, metalType: met.value }))}
                  >
                    <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                      {met.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>

            {/* Year Range */}
            <Text style={styles.sectionTitle}>YEAR RANGE</Text>
            <View style={styles.inputRow}>
              <View style={{ flex: 1 }}>
                <Text style={styles.inputLabel}>Min Year</Text>
                <TextInput
                  style={styles.yearInput}
                  placeholder="e.g. 1800"
                  placeholderTextColor="#64748B"
                  keyboardType="numeric"
                  value={draft.minYear || ''}
                  onChangeText={(v) => updateDraft((p) => ({ ...p, minYear: v }))}
                />
              </View>
              <View style={{ width: 16 }} />
              <View style={{ flex: 1 }}>
                <Text style={styles.inputLabel}>Max Year</Text>
                <TextInput
                  style={styles.yearInput}
                  placeholder="e.g. 2026"
                  placeholderTextColor="#64748B"
                  keyboardType="numeric"
                  value={draft.maxYear || ''}
                  onChangeText={(v) => updateDraft((p) => ({ ...p, maxYear: v }))}
                />
              </View>
            </View>

            {/* Sort Order */}
            <Text style={styles.sectionTitle}>SORT ORDER</Text>
            <View style={styles.pillRow}>
              {SORT_OPTIONS.map((so) => {
                const isSelected = (draft.sortBy || '-created_at') === so.value;
                return (
                  <TouchableOpacity
                    key={so.value}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() => updateDraft((p) => ({ ...p, sortBy: so.value }))}
                  >
                    <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                      {so.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>
          </ScrollView>

          {/* Footer */}
          <View style={styles.footer}>
            <TouchableOpacity style={styles.applyBtn} onPress={handleApply}>
              <Text style={styles.applyBtnText}>Apply Filters</Text>
            </TouchableOpacity>
          </View>
        </View>
      </View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.7)',
    justifyContent: 'flex-end',
  },
  modalContainer: {
    backgroundColor: '#0B0F19',
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    maxHeight: '85%',
    borderTopWidth: 1,
    borderColor: '#1E293B',
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 16,
    borderBottomWidth: 1,
    borderColor: '#1E293B',
  },
  title: {
    color: '#F8FAFC',
    fontSize: 16,
    fontWeight: '700',
  },
  resetBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  resetText: {
    color: '#94A3B8',
    fontSize: 13,
  },
  closeBtn: {
    padding: 4,
  },
  body: {
    padding: 16,
  },
  sectionTitle: {
    color: '#94A3B8',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1,
    marginTop: 12,
    marginBottom: 8,
  },
  pillRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    marginBottom: 8,
  },
  pill: {
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#1E293B',
    paddingHorizontal: 14,
    paddingVertical: 8,
    borderRadius: 8,
  },
  pillActive: {
    backgroundColor: '#F59E0B20',
    borderColor: '#F59E0B',
  },
  pillText: {
    color: '#94A3B8',
    fontSize: 13,
    fontWeight: '600',
  },
  pillTextActive: {
    color: '#F59E0B',
  },
  inputRow: {
    flexDirection: 'row',
    marginBottom: 8,
  },
  inputLabel: {
    color: '#64748B',
    fontSize: 12,
    marginBottom: 4,
  },
  yearInput: {
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#1E293B',
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 8,
    color: '#F8FAFC',
    fontSize: 14,
  },
  footer: {
    padding: 16,
    borderTopWidth: 1,
    borderColor: '#1E293B',
  },
  applyBtn: {
    backgroundColor: '#F59E0B',
    paddingVertical: 14,
    borderRadius: 8,
    alignItems: 'center',
  },
  applyBtnText: {
    color: '#0B0F19',
    fontSize: 15,
    fontWeight: '700',
  },
});
