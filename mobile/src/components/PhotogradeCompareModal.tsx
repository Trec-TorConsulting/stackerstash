import React, { useMemo, useState } from 'react';
import {
  Image,
  Modal,
  ScrollView,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from 'react-native';
import Svg, { Circle, Ellipse, G, Line, Path, Text as SvgText } from 'react-native-svg';
import { Check, Eye, EyeOff, Layers, X } from 'lucide-react-native';
import {
  PHOTOGRADE_LICENSE,
  PHOTOGRADE_MILESTONES,
  PHOTOGRADE_SERIES,
  findPhotogradeSeries,
  type PhotogradeSeriesPlate,
} from '../utils/gradingModifiers';

interface PhotogradeCompareModalProps {
  visible: boolean;
  onClose: () => void;
  title: string;
  series?: string;
  obversePhotoUrl?: string | null;
  reversePhotoUrl?: string | null;
  initialGrade?: string;
  onSavePhotograde?: (gradeCode: string) => Promise<void>;
  isSaving?: boolean;
}

function WearSvgPlate({
  plate,
  side,
  wearLevel,
  showOverlays,
  milestoneCode,
}: {
  plate: PhotogradeSeriesPlate;
  side: 'obverse' | 'reverse';
  wearLevel: number;
  showOverlays: boolean;
  milestoneCode: string;
}) {
  const highPoints =
    side === 'obverse' ? plate.obverse_high_points : plate.reverse_high_points;
  const detailOpacity = Math.max(0.12, 1 - wearLevel * 0.9);
  const rimWidth = 3.5 - wearLevel * 1.4;
  const wearTintOpacity = Math.min(0.55, wearLevel * 0.58);

  return (
    <Svg width={150} height={150} viewBox="0 0 100 100">
      <Circle
        cx={50}
        cy={50}
        r={46}
        fill={plate.metal_tone}
        fillOpacity={0.88}
        stroke="#e2e8f0"
        strokeWidth={rimWidth}
      />
      <Circle
        cx={50}
        cy={50}
        r={40}
        fill="none"
        stroke="#1e293b"
        strokeWidth={0.8}
        strokeDasharray="2 2"
        opacity={detailOpacity}
      />
      <G opacity={detailOpacity}>
        {side === 'obverse' ? (
          <>
            <Ellipse
              cx={50}
              cy={44}
              rx={16}
              ry={20}
              fill="#cbd5e1"
              fillOpacity={0.28}
              stroke="#0f172a"
              strokeWidth={1.2}
            />
            <Path d="M36 68 C40 58, 60 58, 64 68" stroke="#0f172a" strokeWidth={1.3} fill="none" />
            <Path d="M40 34 Q50 25 60 36" stroke="#0f172a" strokeWidth={1.1} fill="none" />
          </>
        ) : (
          <>
            <Path
              d="M26 52 L50 28 L74 52 L50 72 Z"
              fill="#cbd5e1"
              fillOpacity={0.24}
              stroke="#0f172a"
              strokeWidth={1.2}
            />
            <Line x1={34} y1={50} x2={66} y2={50} stroke="#0f172a" strokeWidth={1.1} />
            <Line x1={38} y1={56} x2={62} y2={56} stroke="#0f172a" strokeWidth={1.0} />
          </>
        )}
      </G>
      {showOverlays &&
        highPoints.map((hp, idx) => (
          <G key={hp.id}>
            <Circle
              cx={hp.cx}
              cy={hp.cy}
              r={hp.r}
              fill="#f59e0b"
              fillOpacity={Math.max(0.14, wearTintOpacity)}
              stroke="#fbbf24"
              strokeWidth={1}
              strokeDasharray="2.5 1.5"
            />
            <Circle cx={hp.cx} cy={hp.cy} r={4.2} fill="#0f172a" stroke="#fbbf24" strokeWidth={0.8} />
            <SvgText
              x={hp.cx}
              y={hp.cy + 1.6}
              textAnchor="middle"
              fontSize={4.6}
              fontWeight="700"
              fill="#fbbf24"
            >
              {String(idx + 1)}
            </SvgText>
          </G>
        ))}
      <SvgText x={50} y={92} textAnchor="middle" fontSize={6} fontWeight="700" fill="#0f172a">
        {milestoneCode}
      </SvgText>
    </Svg>
  );
}

export const PhotogradeCompareModal: React.FC<PhotogradeCompareModalProps> = ({
  visible,
  onClose,
  title,
  series,
  obversePhotoUrl,
  reversePhotoUrl,
  initialGrade,
  onSavePhotograde,
  isSaving = false,
}) => {
  const matched = useMemo(() => findPhotogradeSeries(series, title), [series, title]);
  const [selectedSeriesId, setSelectedSeriesId] = useState(
    matched?.series_id || PHOTOGRADE_SERIES[0].series_id,
  );
  const [side, setSide] = useState<'obverse' | 'reverse'>('obverse');
  const [showOverlays, setShowOverlays] = useState(true);
  const [milestoneCode, setMilestoneCode] = useState(() => {
    const norm = (initialGrade || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
    return (
      PHOTOGRADE_MILESTONES.find((m) => m.code.replace('-', '') === norm)?.code || 'VF-20'
    );
  });

  const activePlate =
    PHOTOGRADE_SERIES.find((s) => s.series_id === selectedSeriesId) ||
    matched ||
    PHOTOGRADE_SERIES[0];
  const milestoneMeta =
    PHOTOGRADE_MILESTONES.find((m) => m.code === milestoneCode) || PHOTOGRADE_MILESTONES[4];
  const detail = activePlate.milestones[milestoneMeta.code];
  const highPoints =
    side === 'obverse' ? activePlate.obverse_high_points : activePlate.reverse_high_points;
  const userPhoto = side === 'obverse' ? obversePhotoUrl : reversePhotoUrl || obversePhotoUrl;

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <View style={styles.sheet}>
          <View style={styles.header}>
            <View style={styles.headerTitleRow}>
              <Layers size={16} color="#fbbf24" />
              <Text style={styles.title}>Photograde — {activePlate.name}</Text>
            </View>
            <TouchableOpacity onPress={onClose} accessibilityLabel="Close Photograde comparison">
              <X size={20} color="#94a3b8" />
            </TouchableOpacity>
          </View>

          <ScrollView contentContainerStyle={styles.content}>
            {/* Series Chips */}
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.chipRow}>
              {PHOTOGRADE_SERIES.map((s) => (
                <TouchableOpacity
                  key={s.series_id}
                  onPress={() => setSelectedSeriesId(s.series_id)}
                  style={[
                    styles.chip,
                    activePlate.series_id === s.series_id && styles.chipActive,
                  ]}
                >
                  <Text
                    style={[
                      styles.chipText,
                      activePlate.series_id === s.series_id && styles.chipTextActive,
                    ]}
                  >
                    {s.name}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>

            {/* Side & Overlay Controls */}
            <View style={styles.controlsRow}>
              <View style={styles.segmented}>
                {(['obverse', 'reverse'] as const).map((s) => (
                  <TouchableOpacity
                    key={s}
                    onPress={() => setSide(s)}
                    style={[styles.segBtn, side === s && styles.segBtnActive]}
                  >
                    <Text style={[styles.segText, side === s && styles.segTextActive]}>
                      {s === 'obverse' ? 'Obverse' : 'Reverse'}
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>
              <TouchableOpacity
                onPress={() => setShowOverlays((v) => !v)}
                style={styles.overlayToggle}
              >
                {showOverlays ? (
                  <EyeOff size={14} color="#e2e8f0" />
                ) : (
                  <Eye size={14} color="#e2e8f0" />
                )}
                <Text style={styles.overlayToggleText}>
                  {showOverlays ? 'Hide Zones' : 'Show Zones'}
                </Text>
              </TouchableOpacity>
            </View>

            {/* Milestones */}
            <View style={styles.milestoneWrap}>
              {PHOTOGRADE_MILESTONES.map((m) => (
                <TouchableOpacity
                  key={m.code}
                  accessibilityRole="button"
                  accessibilityState={{ selected: milestoneMeta.code === m.code }}
                  onPress={() => setMilestoneCode(m.code)}
                  style={[
                    styles.milestoneBtn,
                    milestoneMeta.code === m.code && styles.milestoneBtnActive,
                  ]}
                >
                  <Text
                    style={[
                      styles.milestoneText,
                      milestoneMeta.code === m.code && styles.milestoneTextActive,
                    ]}
                  >
                    {m.code}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>

            {/* Side-by-side */}
            <View style={styles.compareRow}>
              <View style={styles.comparePane}>
                <Text style={styles.paneLabel}>Your {side}</Text>
                {userPhoto ? (
                  <Image
                    source={{ uri: userPhoto }}
                    style={styles.userImg}
                    resizeMode="contain"
                  />
                ) : (
                  <Text style={styles.emptyHint}>No {side} photo</Text>
                )}
              </View>
              <View style={styles.comparePane}>
                <Text style={styles.paneLabel}>{milestoneMeta.code}</Text>
                {detail?.cc0_photo_url ? (
                  <>
                    <Image
                      source={{ uri: detail.cc0_photo_url }}
                      style={styles.userImg}
                      resizeMode="contain"
                    />
                    <Text style={styles.creditText}>
                      {detail.attribution || 'Public Domain / CC0'}
                    </Text>
                  </>
                ) : (
                  <WearSvgPlate
                    plate={activePlate}
                    side={side}
                    wearLevel={milestoneMeta.wear_level}
                    showOverlays={showOverlays}
                    milestoneCode={milestoneMeta.code}
                  />
                )}
              </View>
            </View>

            {/* Wear Checklist */}
            <View style={styles.checklistBox}>
              <Text style={styles.checklistTitle}>
                {milestoneMeta.code} ({milestoneMeta.label}) — {side === 'obverse' ? 'Obverse' : 'Reverse'}
              </Text>
              <Text style={styles.checklistNote}>
                {side === 'obverse' ? detail?.obverse_note : detail?.reverse_note}
              </Text>
              <View style={styles.hpWrap}>
                {highPoints.map((hp, idx) => (
                  <View key={hp.id} style={styles.hpPill}>
                    <Text style={styles.hpText}>
                      {idx + 1}. {hp.label}
                    </Text>
                  </View>
                ))}
              </View>
              <Text style={styles.licenseText}>{PHOTOGRADE_LICENSE}</Text>
            </View>
          </ScrollView>

          <View style={styles.footer}>
            <TouchableOpacity onPress={onClose} style={styles.cancelBtn}>
              <Text style={styles.cancelText}>Close</Text>
            </TouchableOpacity>
            {onSavePhotograde && (
              <TouchableOpacity
                disabled={isSaving}
                onPress={async () => {
                  await onSavePhotograde(milestoneMeta.code);
                  onClose();
                }}
                style={[styles.saveBtn, isSaving && { opacity: 0.6 }]}
              >
                <Check size={14} color="#020617" />
                <Text style={styles.saveText}>
                  {isSaving ? 'Saving...' : `Save ${milestoneMeta.code}`}
                </Text>
              </TouchableOpacity>
            )}
          </View>
        </View>
      </View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: 'rgba(2,6,23,0.82)', justifyContent: 'flex-end' },
  sheet: {
    backgroundColor: '#0f172a',
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    borderWidth: 1,
    borderColor: '#1e293b',
    maxHeight: '92%',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderBottomColor: '#1e293b',
  },
  headerTitleRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  title: { color: '#f8fafc', fontSize: 15, fontWeight: '700' },
  content: { padding: 14, gap: 12 },
  chipRow: { flexDirection: 'row' },
  chip: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: '#334155',
    backgroundColor: '#020617',
    marginRight: 6,
  },
  chipActive: { backgroundColor: '#f59e0b', borderColor: '#fbbf24' },
  chipText: { color: '#cbd5e1', fontSize: 11, fontWeight: '600' },
  chipTextActive: { color: '#020617' },
  controlsRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  segmented: {
    flexDirection: 'row',
    backgroundColor: '#020617',
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#1e293b',
    padding: 2,
  },
  segBtn: { paddingHorizontal: 12, paddingVertical: 5, borderRadius: 8 },
  segBtnActive: { backgroundColor: '#f59e0b' },
  segText: { color: '#94a3b8', fontSize: 12, fontWeight: '600' },
  segTextActive: { color: '#020617' },
  overlayToggle: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#334155',
    backgroundColor: '#020617',
  },
  overlayToggleText: { color: '#e2e8f0', fontSize: 11, fontWeight: '600' },
  milestoneWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  milestoneBtn: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#334155',
    backgroundColor: '#020617',
  },
  milestoneBtnActive: { backgroundColor: '#f59e0b', borderColor: '#fbbf24' },
  milestoneText: { color: '#e2e8f0', fontSize: 12, fontWeight: '700' },
  milestoneTextActive: { color: '#020617' },
  compareRow: { flexDirection: 'row', gap: 10 },
  comparePane: {
    flex: 1,
    backgroundColor: '#020617',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#1e293b',
    padding: 10,
    alignItems: 'center',
    justifyContent: 'center',
    minHeight: 185,
  },
  paneLabel: { color: '#64748b', fontSize: 10, textTransform: 'uppercase', marginBottom: 6 },
  userImg: { width: 140, height: 140, borderRadius: 8 },
  emptyHint: { color: '#64748b', fontSize: 11, textAlign: 'center' },
  creditText: { color: '#94a3b8', fontSize: 9, marginTop: 4, textAlign: 'center' },
  checklistBox: {
    backgroundColor: '#020617',
    borderRadius: 12,
    borderWidth: 1,
    borderColor: '#1e293b',
    padding: 12,
    gap: 6,
  },
  checklistTitle: { color: '#fcd34d', fontSize: 12, fontWeight: '700' },
  checklistNote: { color: '#cbd5e1', fontSize: 12, lineHeight: 17 },
  hpWrap: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 4 },
  hpPill: {
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: 'rgba(245,158,11,0.4)',
    backgroundColor: 'rgba(245,158,11,0.1)',
  },
  hpText: { color: '#fde68a', fontSize: 10, fontWeight: '600' },
  licenseText: { color: '#64748b', fontSize: 9, marginTop: 4 },
  footer: {
    flexDirection: 'row',
    justifyContent: 'flex-end',
    gap: 10,
    padding: 14,
    borderTopWidth: 1,
    borderTopColor: '#1e293b',
  },
  cancelBtn: {
    paddingHorizontal: 14,
    paddingVertical: 9,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#334155',
  },
  cancelText: { color: '#cbd5e1', fontSize: 13, fontWeight: '600' },
  saveBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 16,
    paddingVertical: 9,
    borderRadius: 10,
    backgroundColor: '#f59e0b',
  },
  saveText: { color: '#020617', fontSize: 13, fontWeight: '700' },
});
