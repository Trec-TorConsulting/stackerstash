import React, { useState } from 'react';
import { StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Award, Layers } from 'lucide-react-native';
import type { CollectionItem } from '../services/api';
import { GradingModifiersSection } from './GradingModifiersSection';
import { PhotogradeCompareModal } from './PhotogradeCompareModal';

interface EstimatedGradeCardProps {
  item: CollectionItem;
  onUpdateItem?: (patch: Record<string, unknown>) => Promise<void>;
  isSaving?: boolean;
}

const GRADEABLE = new Set(['COIN', 'SLAB', 'FLIPPER', 'ROUND']);

export const EstimatedGradeCard: React.FC<EstimatedGradeCardProps> = ({
  item,
  onUpdateItem,
  isSaving = false,
}) => {
  const [compareOpen, setCompareOpen] = useState(false);

  if (!GRADEABLE.has((item.category || '').toUpperCase())) {
    return null;
  }

  const isSlabbed = Boolean(item.grading_service && item.grading_service !== 'NONE');
  const obverseUrl =
    item.photos?.find((p) => /obverse|front/i.test(p.label || ''))?.url ||
    item.primary_photo_url ||
    null;
  const reverseUrl =
    item.photos?.find((p) => /reverse|back/i.test(p.label || ''))?.url || null;

  return (
    <View style={styles.card}>
      <View style={styles.headerRow}>
        <View style={styles.titleRow}>
          <Award size={15} color="#818cf8" />
          <Text style={styles.title}>
            {isSlabbed ? 'Grade & Surface Modifiers' : 'Photograde & Modifiers'}
          </Text>
        </View>
        {!isSlabbed && (
          <TouchableOpacity
            onPress={() => setCompareOpen(true)}
            style={styles.compareBtn}
          >
            <Layers size={12} color="#fcd34d" />
            <Text style={styles.compareBtnText}>Compare Photograde</Text>
          </TouchableOpacity>
        )}
      </View>

      <View style={styles.statsRow}>
        <View style={styles.statBox}>
          <Text style={styles.statLabel}>{isSlabbed ? 'Certified' : 'Estimated'}</Text>
          <Text style={styles.statValue}>
            {(isSlabbed ? item.grade : item.estimated_grade) || '—'}
          </Text>
        </View>
        {Boolean(item.photograde_user_grade) && (
          <View style={styles.statBox}>
            <Text style={styles.statLabel}>Photograde</Text>
            <Text style={styles.statValue}>{item.photograde_user_grade}</Text>
          </View>
        )}
        {item.numeric_grade !== undefined && item.numeric_grade !== null && (
          <View style={styles.statBox}>
            <Text style={styles.statLabel}>Numeric</Text>
            <Text style={styles.statValue}>{String(item.numeric_grade)}</Text>
          </View>
        )}
      </View>

      <GradingModifiersSection
        series={item.series || undefined}
        title={item.title || item.name || 'Coin'}
        grade={(item.grade || item.photograde_user_grade || item.estimated_grade || undefined) as string | undefined}
        disabled={!onUpdateItem || isSaving}
        value={{
          strike_designation: item.strike_designation || 'NONE',
          color_designation: item.color_designation || 'NONE',
          cac_sticker: item.cac_sticker || 'NONE',
          eye_appeal_tier: item.eye_appeal_tier || 'UNRATED',
          slab_generation: item.slab_generation || '',
          is_details_grade: Boolean(item.is_details_grade),
          details_reason: item.details_reason || 'NONE',
          surface_problems: Array.isArray(item.surface_problems) ? item.surface_problems : [],
        }}
        onChange={(patch) => {
          if (onUpdateItem) void onUpdateItem(patch);
        }}
      />

      <PhotogradeCompareModal
        visible={compareOpen}
        onClose={() => setCompareOpen(false)}
        title={item.title || item.name || 'Coin'}
        series={item.series || undefined}
        obversePhotoUrl={obverseUrl}
        reversePhotoUrl={reverseUrl}
        initialGrade={(item.photograde_user_grade || item.estimated_grade || item.grade || undefined) as string | undefined}
        isSaving={isSaving}
        onSavePhotograde={
          onUpdateItem
            ? async (gradeCode) => {
                await onUpdateItem({ photograde_user_grade: gradeCode });
              }
            : undefined
        }
      />
    </View>
  );
};

const styles = StyleSheet.create({
  card: {
    backgroundColor: '#0f172a',
    borderRadius: 16,
    borderWidth: 1,
    borderColor: '#1e293b',
    padding: 14,
    gap: 10,
    marginVertical: 8,
  },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { color: '#f1f5f9', fontSize: 13, fontWeight: '700', textTransform: 'uppercase' },
  compareBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: 'rgba(245,158,11,0.4)',
    backgroundColor: 'rgba(245,158,11,0.14)',
  },
  compareBtnText: { color: '#fcd34d', fontSize: 11, fontWeight: '700' },
  statsRow: { flexDirection: 'row', gap: 8 },
  statBox: {
    backgroundColor: '#020617',
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#1e293b',
    paddingHorizontal: 10,
    paddingVertical: 6,
  },
  statLabel: { color: '#64748b', fontSize: 10, textTransform: 'uppercase' },
  statValue: { color: '#fcd34d', fontSize: 15, fontWeight: '700' },
});
