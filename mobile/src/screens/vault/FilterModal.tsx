import React, { useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  Modal,
  ScrollView,
  TextInput,
  KeyboardAvoidingView,
  Platform,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Filter, X, RotateCcw, Check } from 'lucide-react-native';

export interface FilterCriteria {
  category?: string;
  metalType?: string;
  gradedStatus?: 'all' | 'graded' | 'raw';
  gradingService?: string;
  minYear?: string;
  maxYear?: string;
  fsNumber?: string;
  vamNumber?: string;
  overtonNumber?: string;
  sheldonNumber?: string;
  conecaNumber?: string;
  errorClassification?: string;
  attributionStatus?: string;
  hasAttribution?: boolean;
  strikeDesignation?: string;
  colorDesignation?: string;
  isDetailsGrade?: boolean;
  cacSticker?: string;
  keyDateTier?: string;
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
  { label: 'SEGS', value: 'SEGS' },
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
  { label: 'Highest Grade', value: '-numeric_grade' },
  { label: 'Lowest Grade', value: 'numeric_grade' },
  { label: 'Lowest Mintage', value: 'mintage' },
  { label: 'Lowest MS-65 Survival', value: 'survival_estimate_ms65' },
  { label: 'FS #', value: 'fs_number' },
  { label: 'VAM #', value: 'vam_number' },
  { label: 'Overton #', value: 'overton_number' },
  { label: 'Sheldon #', value: 'sheldon_number' },
  { label: 'Attribution Status', value: 'attribution_status' },
];

const ERROR_CLASS_OPTIONS = [
  { label: 'All', value: '' },
  { label: 'Die Variety', value: 'DIE_VARIETY' },
  { label: 'Planchet Error', value: 'PLANCHET_ERROR' },
  { label: 'Striking Error', value: 'STRIKING_ERROR' },
  { label: 'Die Error', value: 'DIE_ERROR' },
  { label: 'PMD', value: 'PMD' },
];

const ATTR_STATUS_OPTIONS = [
  { label: 'All', value: '' },
  { label: 'Confirmed', value: 'CONFIRMED' },
  { label: 'Ruled Out (PMD)', value: 'PMD_RULED_OUT' },
  { label: 'Needs Review', value: 'NEEDS_REVIEW' },
  { label: 'Unchecked', value: 'UNCHECKED' },
];

export const FilterModal: React.FC<FilterModalProps> = ({
  visible,
  filters,
  onApply,
  onClose,
  onReset,
}) => {
  const insets = useSafeAreaInsets();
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
      fsNumber: '',
      vamNumber: '',
      overtonNumber: '',
      sheldonNumber: '',
      conecaNumber: '',
      errorClassification: '',
      attributionStatus: '',
      hasAttribution: undefined,
      strikeDesignation: '',
      colorDesignation: '',
      isDetailsGrade: undefined,
      cacSticker: '',
      keyDateTier: '',
      sortBy: '-created_at',
    };
    setDraft(emptyFilters);
    onReset();
    onClose();
  };

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <KeyboardAvoidingView
        style={styles.modalOverlay}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <View style={styles.modalContainer}>
          {/* Header */}
          <View style={styles.header}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
              <Filter color="#F59E0B" size={20} />
              <Text style={styles.title} accessibilityRole="header">Filter & Sort Vault</Text>
            </View>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 12 }}>
              <TouchableOpacity
                onPress={handleReset}
                style={styles.resetBtn}
                accessibilityRole="button"
                accessibilityLabel="Reset filters"
              >
                <RotateCcw color="#94A3B8" size={16} />
                <Text style={styles.resetText}>Reset</Text>
              </TouchableOpacity>
              <TouchableOpacity
                onPress={onClose}
                style={styles.closeBtn}
                accessibilityRole="button"
                accessibilityLabel="Close filters"
              >
                <X color="#94A3B8" size={20} />
              </TouchableOpacity>
            </View>
          </View>

          <ScrollView
            style={styles.body}
            contentContainerStyle={{ paddingBottom: 24 }}
            keyboardShouldPersistTaps="handled"
          >
            {/* Category */}
            <Text style={styles.sectionTitle}>COLLECTIBLE CATEGORY</Text>
            <View style={styles.pillRow}>
              {CATEGORIES.map((cat) => {
                const isSelected = (draft.category || '') === cat.value;
                return (
                  <TouchableOpacity
                    key={cat.label}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    accessibilityRole="button"
                    accessibilityState={{ selected: isSelected }}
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
                    accessibilityRole="button"
                    accessibilityState={{ selected: isSelected }}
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
                    accessibilityRole="button"
                    accessibilityState={{ selected: isSelected }}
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
                    accessibilityRole="button"
                    accessibilityState={{ selected: isSelected }}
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
                  placeholderTextColor="#94A3B8"
                  keyboardType="numeric"
                  value={draft.minYear || ''}
                  onChangeText={(v) => updateDraft((p) => ({ ...p, minYear: v }))}
                  accessibilityLabel="Minimum year"
                />
              </View>
              <View style={{ width: 16 }} />
              <View style={{ flex: 1 }}>
                <Text style={styles.inputLabel}>Max Year</Text>
                <TextInput
                  style={styles.yearInput}
                  placeholder="e.g. 2026"
                  placeholderTextColor="#94A3B8"
                  keyboardType="numeric"
                  value={draft.maxYear || ''}
                  onChangeText={(v) => updateDraft((p) => ({ ...p, maxYear: v }))}
                  accessibilityLabel="Maximum year"
                />
              </View>
            </View>

            {/* Attribution & PMD Filters */}
            <Text style={styles.sectionTitle}>VARIETY & ATTRIBUTION</Text>
            <View style={styles.inputRow}>
              <View style={{ flex: 1, marginRight: 8 }}>
                <Text style={styles.inputLabel}>FS #</Text>
                <TextInput
                  style={styles.yearInput}
                  value={draft.fsNumber || ''}
                  onChangeText={(t) => updateDraft((p) => ({ ...p, fsNumber: t }))}
                  placeholder="FS-101"
                  placeholderTextColor="#94A3B8"
                  autoCapitalize="characters"
                  accessibilityLabel="Filter by FS number"
                />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.inputLabel}>VAM #</Text>
                <TextInput
                  style={styles.yearInput}
                  value={draft.vamNumber || ''}
                  onChangeText={(t) => updateDraft((p) => ({ ...p, vamNumber: t }))}
                  placeholder="VAM-14"
                  placeholderTextColor="#94A3B8"
                  autoCapitalize="characters"
                  accessibilityLabel="Filter by VAM number"
                />
              </View>
            </View>
            <View style={styles.inputRow}>
              <View style={{ flex: 1, marginRight: 8 }}>
                <Text style={styles.inputLabel}>Overton #</Text>
                <TextInput
                  style={styles.yearInput}
                  value={draft.overtonNumber || ''}
                  onChangeText={(t) => updateDraft((p) => ({ ...p, overtonNumber: t }))}
                  placeholder="O-101"
                  placeholderTextColor="#94A3B8"
                  autoCapitalize="characters"
                  accessibilityLabel="Filter by Overton number"
                />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.inputLabel}>Sheldon #</Text>
                <TextInput
                  style={styles.yearInput}
                  value={draft.sheldonNumber || ''}
                  onChangeText={(t) => updateDraft((p) => ({ ...p, sheldonNumber: t }))}
                  placeholder="S-1"
                  placeholderTextColor="#94A3B8"
                  autoCapitalize="characters"
                  accessibilityLabel="Filter by Sheldon number"
                />
              </View>
            </View>
            <Text style={styles.inputLabel}>CONECA #</Text>
            <TextInput
              style={[styles.yearInput, { marginBottom: 8 }]}
              value={draft.conecaNumber || ''}
              onChangeText={(t) => updateDraft((p) => ({ ...p, conecaNumber: t }))}
              placeholder="DDO-001"
              placeholderTextColor="#94A3B8"
              autoCapitalize="characters"
              accessibilityLabel="Filter by CONECA number"
            />
            <Text style={styles.inputLabel}>Error Classification</Text>
            <View style={styles.pillRow}>
              {ERROR_CLASS_OPTIONS.map((opt) => {
                const isSelected = (draft.errorClassification || '') === opt.value;
                return (
                  <TouchableOpacity
                    key={opt.label}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    accessibilityRole="button"
                    accessibilityState={{ selected: isSelected }}
                    onPress={() => updateDraft((p) => ({ ...p, errorClassification: opt.value }))}
                  >
                    <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                      {opt.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>
            <Text style={styles.inputLabel}>Attribution Status</Text>
            <View style={styles.pillRow}>
              {ATTR_STATUS_OPTIONS.map((opt) => {
                const isSelected = (draft.attributionStatus || '') === opt.value;
                return (
                  <TouchableOpacity
                    key={opt.label}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    accessibilityRole="button"
                    accessibilityState={{ selected: isSelected }}
                    onPress={() => updateDraft((p) => ({ ...p, attributionStatus: opt.value }))}
                  >
                    <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                      {opt.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>

            {/* Sort Order */}
            <Text style={styles.sectionTitle}>GRADING MODIFIERS</Text>
            <Text style={styles.inputLabel}>Strike Designation</Text>
            <View style={styles.pillRow}>
              {['', 'FS', 'FB', 'FSB', 'FBL', 'FH', 'DMPL', 'DPL', 'PL', 'CAM', 'DCAM', 'UCAM'].map((code) => {
                const isSelected = (draft.strikeDesignation || '') === code;
                return (
                  <TouchableOpacity
                    key={code || 'ALL'}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() => updateDraft((p) => ({ ...p, strikeDesignation: code }))}
                  >
                    <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                      {code || 'All'}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>
            <Text style={styles.inputLabel}>Copper Color</Text>
            <View style={styles.pillRow}>
              {['', 'RD', 'RB', 'BN'].map((code) => {
                const isSelected = (draft.colorDesignation || '') === code;
                return (
                  <TouchableOpacity
                    key={code || 'ALL'}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() => updateDraft((p) => ({ ...p, colorDesignation: code }))}
                  >
                    <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                      {code || 'All'}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>
            <Text style={styles.inputLabel}>Details / Problem Flag</Text>
            <View style={styles.pillRow}>
              {[
                { label: 'All', value: undefined },
                { label: 'Details Only', value: true },
                { label: 'Straight Grade', value: false },
              ].map((opt) => {
                const isSelected = draft.isDetailsGrade === opt.value;
                return (
                  <TouchableOpacity
                    key={opt.label}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() => updateDraft((p) => ({ ...p, isDetailsGrade: opt.value }))}
                  >
                    <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                      {opt.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>
            <Text style={styles.inputLabel}>CAC Sticker</Text>
            <View style={styles.pillRow}>
              {['', 'GREEN', 'GOLD'].map((code) => {
                const isSelected = (draft.cacSticker || '') === code;
                return (
                  <TouchableOpacity
                    key={code || 'ALL'}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() => updateDraft((p) => ({ ...p, cacSticker: code }))}
                  >
                    <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                      {code || 'All'}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>

            <Text style={styles.inputLabel}>Rarity Tier</Text>
            <View style={styles.pillRow}>
              {[
                { label: 'All', value: '' },
                { label: 'Key Date', value: 'KEY_DATE' },
                { label: 'Semi-Key', value: 'SEMI_KEY' },
                { label: 'Conditional Rarity', value: 'CONDITIONAL_RARITY' },
                { label: 'Common', value: 'COMMON' },
              ].map((opt) => {
                const isSelected = (draft.keyDateTier || '') === opt.value;
                return (
                  <TouchableOpacity
                    key={opt.label}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    onPress={() => updateDraft((p) => ({ ...p, keyDateTier: opt.value }))}
                  >
                    <Text style={[styles.pillText, isSelected && styles.pillTextActive]}>
                      {opt.label}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </View>

            <Text style={styles.sectionTitle}>SORT ORDER</Text>
            <View style={styles.pillRow}>
              {SORT_OPTIONS.map((so) => {
                const isSelected = (draft.sortBy || '-created_at') === so.value;
                return (
                  <TouchableOpacity
                    key={so.value}
                    style={[styles.pill, isSelected && styles.pillActive]}
                    accessibilityRole="button"
                    accessibilityState={{ selected: isSelected }}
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
          <View style={[styles.footer, { paddingBottom: Math.max(insets.bottom, 16) }]}>
            <TouchableOpacity
              style={styles.applyBtn}
              onPress={handleApply}
              accessibilityRole="button"
              accessibilityLabel="Apply filters"
            >
              <Text style={styles.applyBtnText}>Apply Filters</Text>
            </TouchableOpacity>
          </View>
        </View>
      </KeyboardAvoidingView>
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
    minHeight: 44,
  },
  resetText: {
    color: '#94A3B8',
    fontSize: 13,
  },
  closeBtn: {
    minWidth: 44,
    minHeight: 44,
    alignItems: 'center',
    justifyContent: 'center',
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
    minHeight: 44,
    justifyContent: 'center',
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
    color: '#94A3B8',
    fontSize: 12,
    marginBottom: 4,
  },
  yearInput: {
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#1E293B',
    borderRadius: 8,
    paddingHorizontal: 12,
    minHeight: 44,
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
    minHeight: 48,
    justifyContent: 'center',
    borderRadius: 8,
    alignItems: 'center',
  },
  applyBtnText: {
    color: '#0B0F19',
    fontSize: 15,
    fontWeight: '700',
  },
});
