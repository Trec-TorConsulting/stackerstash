import React, { useState } from 'react';
import { StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { ArrowLeft, CheckCircle2, RotateCcw, ShieldQuestion } from 'lucide-react-native';
import triageTree from '../data/pmdTriageTree.json';
import {
  routeCatalogCodeToField,
  type AttributionPatch,
  type TriageOutcome,
} from '../utils/attribution';

interface TreeOption {
  label: string;
  next_node_id?: string;
  outcome?: TriageOutcome;
}

interface TreeNode {
  id: string;
  question: string;
  clues: string[];
  options: TreeOption[];
}

interface PmdTriageWizardProps {
  seriesHint?: string;
  itemTitle?: string;
  knownVarietyTitle?: string | null;
  onApplyOutcome: (patch: AttributionPatch) => void;
  onClose?: () => void;
}

const NODES = triageTree.nodes as TreeNode[];
const NODE_BY_ID = Object.fromEntries(NODES.map((n) => [n.id, n]));

/**
 * Offline PMD vs. Mint Error triage decision tree for Native Mobile.
 */
export const PmdTriageWizard: React.FC<PmdTriageWizardProps> = ({
  seriesHint = '',
  itemTitle = '',
  knownVarietyTitle = null,
  onApplyOutcome,
  onClose,
}) => {
  const [history, setHistory] = useState<string[]>([]);
  const [currentId, setCurrentId] = useState<string>(triageTree.start_node_id);
  const [outcome, setOutcome] = useState<TriageOutcome | null>(null);
  const [catalogCode, setCatalogCode] = useState('');

  const node = NODE_BY_ID[currentId];

  const selectOption = (opt: TreeOption) => {
    if (opt.outcome) {
      setOutcome(opt.outcome);
      return;
    }
    if (opt.next_node_id && NODE_BY_ID[opt.next_node_id]) {
      setHistory((h) => [...h, currentId]);
      setCurrentId(opt.next_node_id);
    }
  };

  const goBack = () => {
    if (outcome) {
      setOutcome(null);
      return;
    }
    const prev = history[history.length - 1];
    if (prev) {
      setHistory((h) => h.slice(0, -1));
      setCurrentId(prev);
    }
  };

  const reset = () => {
    setHistory([]);
    setCurrentId(triageTree.start_node_id);
    setOutcome(null);
    setCatalogCode('');
  };

  const applyOutcome = () => {
    if (!outcome) return;
    const routed =
      outcome.error_classification === 'DIE_VARIETY'
        ? routeCatalogCodeToField(catalogCode, seriesHint)
        : {};
    onApplyOutcome({
      attribution_status: outcome.attribution_status,
      error_classification: outcome.error_classification,
      pmd_type: outcome.pmd_type,
      ...routed,
    });
  };

  return (
    <View style={styles.card} testID="pmd-triage-wizard">
      <View style={styles.header}>
        <View style={styles.headerLeft}>
          <ShieldQuestion color="#F59E0B" size={16} />
          <Text style={styles.headerTitle}>PMD VS. MINT ERROR TRIAGE</Text>
        </View>
        <View style={styles.headerActions}>
          {history.length > 0 || outcome ? (
            <TouchableOpacity onPress={goBack} style={styles.actionBtn} accessibilityRole="button">
              <ArrowLeft color="#94A3B8" size={13} />
              <Text style={styles.actionText}>Back</Text>
            </TouchableOpacity>
          ) : null}
          <TouchableOpacity onPress={reset} style={styles.actionBtn} accessibilityRole="button">
            <RotateCcw color="#94A3B8" size={13} />
            <Text style={styles.actionText}>Reset</Text>
          </TouchableOpacity>
          {onClose ? (
            <TouchableOpacity onPress={onClose} style={styles.actionBtn} accessibilityRole="button">
              <Text style={styles.actionText}>Close</Text>
            </TouchableOpacity>
          ) : null}
        </View>
      </View>

      {itemTitle || seriesHint ? (
        <View style={styles.contextBanner} testID="pmd-triage-item-context">
          <Text style={styles.contextTitle}>Triaging: {itemTitle || seriesHint}</Text>
          <Text style={styles.contextSub}>
            {knownVarietyTitle
              ? `Known variety: ${knownVarietyTitle}`
              : 'No cataloged die varieties for this date — use to distinguish mint errors from post-mint damage.'}
          </Text>
        </View>
      ) : null}

      {outcome ? (
        <View style={styles.body}>
          <View
            style={[
              styles.outcomeBox,
              outcome.attribution_status === 'PMD_RULED_OUT'
                ? styles.outcomePmd
                : outcome.attribution_status === 'CONFIRMED'
                  ? styles.outcomeConfirmed
                  : styles.outcomeReview,
            ]}
          >
            <View style={styles.outcomeTitleRow}>
              <CheckCircle2 color="#F8FAFC" size={16} />
              <Text style={styles.outcomeTitle}>{outcome.title}</Text>
            </View>
            <Text style={styles.outcomeText}>{outcome.beginner_summary}</Text>
            <Text style={styles.outcomeNext}>Next step: {outcome.next_action}</Text>
          </View>

          {outcome.error_classification === 'DIE_VARIETY' ? (
            <View style={styles.inputGroup}>
              <Text style={styles.inputLabel}>
                Optional catalog code (FS-101, VAM-14, O-101, S-1, DDO-001)
              </Text>
              <TextInput
                value={catalogCode}
                onChangeText={setCatalogCode}
                placeholder="FS-101"
                placeholderTextColor="#64748B"
                autoCapitalize="characters"
                style={styles.input}
              />
            </View>
          ) : null}

          <TouchableOpacity style={styles.applyBtn} onPress={applyOutcome} accessibilityRole="button">
            <Text style={styles.applyBtnText}>Apply Triage Result</Text>
          </TouchableOpacity>
        </View>
      ) : (
        <View style={styles.body}>
          <Text style={styles.question}>{node.question}</Text>
          {node.clues.map((clue, idx) => (
            <Text key={idx} style={styles.clue}>
              • {clue}
            </Text>
          ))}
          {node.options.map((opt, idx) => (
            <TouchableOpacity
              key={idx}
              style={styles.optionBtn}
              onPress={() => selectOption(opt)}
              accessibilityRole="button"
            >
              <Text style={styles.optionText}>{opt.label}</Text>
            </TouchableOpacity>
          ))}
        </View>
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  card: {
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#334155',
    backgroundColor: '#0B0F19',
    padding: 12,
    gap: 10,
  },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 6 },
  headerLeft: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  headerTitle: { color: '#F8FAFC', fontSize: 11, fontWeight: '700', letterSpacing: 0.6 },
  headerActions: { flexDirection: 'row', gap: 10 },
  actionBtn: { flexDirection: 'row', alignItems: 'center', gap: 3 },
  actionText: { color: '#94A3B8', fontSize: 11, fontWeight: '600' },
  body: { gap: 8 },
  question: { color: '#F8FAFC', fontSize: 14, fontWeight: '600' },
  clue: { color: '#94A3B8', fontSize: 11 },
  optionBtn: {
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#334155',
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
  },
  optionText: { color: '#E2E8F0', fontSize: 12, fontWeight: '500' },
  outcomeBox: { borderRadius: 8, borderWidth: 1, padding: 10, gap: 4 },
  outcomePmd: { borderColor: 'rgba(244,63,94,0.4)', backgroundColor: 'rgba(244,63,94,0.12)' },
  outcomeConfirmed: { borderColor: 'rgba(16,185,129,0.4)', backgroundColor: 'rgba(16,185,129,0.12)' },
  outcomeReview: { borderColor: 'rgba(245,158,11,0.4)', backgroundColor: 'rgba(245,158,11,0.12)' },
  outcomeTitleRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  outcomeTitle: { color: '#F8FAFC', fontSize: 13, fontWeight: '700' },
  outcomeText: { color: '#E2E8F0', fontSize: 12 },
  outcomeNext: { color: '#CBD5E1', fontSize: 11, marginTop: 2 },
  inputGroup: { gap: 4 },
  inputLabel: { color: '#94A3B8', fontSize: 11 },
  input: {
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#334155',
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 8,
    color: '#F8FAFC',
    fontSize: 13,
  },
  applyBtn: {
    backgroundColor: '#F59E0B',
    borderRadius: 8,
    paddingVertical: 10,
    alignItems: 'center',
  },
  applyBtnText: { color: '#0B0F19', fontSize: 13, fontWeight: '700' },
  contextBanner: {
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#1E293B',
    backgroundColor: '#131B2E',
    paddingHorizontal: 10,
    paddingVertical: 7,
    gap: 2,
  },
  contextTitle: { color: '#E2E8F0', fontSize: 11, fontWeight: '600' },
  contextSub: { color: '#94A3B8', fontSize: 11 },
});
