import React, { useMemo, useState } from 'react';
import { Image, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import Svg, { Circle, Path, Polygon, Rect, Text as SvgText } from 'react-native-svg';
import { Compass, ZoomIn } from 'lucide-react-native';
import {
  findDieMarkerOverlay,
  type DieMarkerOverlayDef,
  type DieMarkerZone,
} from '../utils/attribution';

interface DieMarkerOverlayProps {
  series?: string | null;
  title?: string | null;
  year?: string | number | null;
  mintMark?: string | null;
  catalogCode?: string | null;
  obverseImageUrl?: string | null;
  reverseImageUrl?: string | null;
  overlay?: DieMarkerOverlayDef;
}

function arcPath(cx: number, cy: number, r: number, startDeg: number, endDeg: number): string {
  const rad = (d: number) => (d * Math.PI) / 180;
  const x1 = cx + r * Math.cos(rad(startDeg));
  const y1 = cy + r * Math.sin(rad(startDeg));
  const x2 = cx + r * Math.cos(rad(endDeg));
  const y2 = cy + r * Math.sin(rad(endDeg));
  const largeArc = endDeg - startDeg > 180 ? 1 : 0;
  return `M ${x1.toFixed(2)} ${y1.toFixed(2)} A ${r} ${r} 0 ${largeArc} 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
}

function renderShape(zone: DieMarkerZone, idx: number) {
  if (zone.shape === 'circle') {
    return (
      <Circle
        key={idx}
        cx={zone.cx ?? 50}
        cy={zone.cy ?? 50}
        r={zone.r ?? 10}
        fill="rgba(245, 158, 11, 0.2)"
        stroke="#F59E0B"
        strokeWidth="2"
        strokeDasharray="3,2"
      />
    );
  }
  if (zone.shape === 'rect') {
    return (
      <Rect
        key={idx}
        x={zone.x ?? 30}
        y={zone.y ?? 30}
        width={zone.w ?? 20}
        height={zone.h ?? 15}
        rx="2"
        fill="rgba(245, 158, 11, 0.2)"
        stroke="#F59E0B"
        strokeWidth="2"
        strokeDasharray="3,2"
      />
    );
  }
  if (zone.shape === 'arc') {
    return (
      <Path
        key={idx}
        d={arcPath(zone.cx ?? 50, zone.cy ?? 50, zone.r ?? 36, zone.start_deg ?? 200, zone.end_deg ?? 340)}
        fill="none"
        stroke="#F59E0B"
        strokeWidth="5"
        strokeLinecap="round"
        strokeOpacity="0.85"
      />
    );
  }
  return (
    <Polygon
      key={idx}
      points={zone.points || '40,40 60,40 50,60'}
      fill="rgba(245, 158, 11, 0.2)"
      stroke="#F59E0B"
      strokeWidth="2"
    />
  );
}

/**
 * Clean-room SVG schematic die-marker overlay with clock-face cues and loupe zoom
 * over the user's own captured obverse/reverse photo.
 */
export const DieMarkerOverlay: React.FC<DieMarkerOverlayProps> = ({
  series,
  title,
  year,
  mintMark,
  catalogCode,
  obverseImageUrl,
  reverseImageUrl,
  overlay: explicitOverlay,
}) => {
  const overlay = useMemo(
    () => explicitOverlay || findDieMarkerOverlay({ series, title, year, mintMark, catalogCode }),
    [explicitOverlay, series, title, year, mintMark, catalogCode]
  );

  const zones = overlay ? overlay.zones : [];
  const hasObverse = zones.some((z) => z.side === 'OBVERSE');
  const hasReverse = zones.some((z) => z.side === 'REVERSE');
  const [side, setSide] = useState<'OBVERSE' | 'REVERSE'>(hasObverse ? 'OBVERSE' : 'REVERSE');
  const [zoom, setZoom] = useState<number>(2);

  if (!overlay) return null;

  const activeZones = zones.filter((z) => z.side === side);
  const photoUrl = side === 'OBVERSE' ? obverseImageUrl : reverseImageUrl;

  return (
    <View style={styles.container} testID="die-marker-overlay">
      <View style={styles.headerRow}>
        <View style={styles.titleRow}>
          <Compass color="#F59E0B" size={16} />
          <Text style={styles.title}>{overlay.title}</Text>
          {overlay.catalog_code ? (
            <View style={styles.codeBadge}>
              <Text style={styles.codeText}>{overlay.catalog_code}</Text>
            </View>
          ) : null}
        </View>
        {hasObverse && hasReverse ? (
          <View style={styles.sideToggle}>
            {(['OBVERSE', 'REVERSE'] as const).map((s) => (
              <TouchableOpacity
                key={s}
                onPress={() => setSide(s)}
                style={[styles.sideBtn, side === s && styles.sideBtnActive]}
                accessibilityRole="button"
              >
                <Text style={[styles.sideBtnText, side === s && styles.sideBtnTextActive]}>
                  {s === 'OBVERSE' ? 'Obverse' : 'Reverse'}
                </Text>
              </TouchableOpacity>
            ))}
          </View>
        ) : null}
      </View>

      <View style={styles.visualRow}>
        <View style={styles.svgCard}>
          <Svg viewBox="0 0 100 100" width={110} height={110}>
            <Circle cx="50" cy="50" r="46" fill="#0F172A" stroke="#475569" strokeWidth="2" />
            <Circle cx="50" cy="50" r="42" fill="none" stroke="#334155" strokeWidth="0.75" strokeDasharray="1.5,1.5" />
            <SvgText x="50" y="12" textAnchor="middle" fill="#64748B" fontSize="6">
              12
            </SvgText>
            <SvgText x="90" y="52" textAnchor="middle" fill="#64748B" fontSize="6">
              3
            </SvgText>
            <SvgText x="50" y="93" textAnchor="middle" fill="#64748B" fontSize="6">
              6
            </SvgText>
            <SvgText x="10" y="52" textAnchor="middle" fill="#64748B" fontSize="6">
              9
            </SvgText>
            {activeZones.map((z, idx) => renderShape(z, idx))}
          </Svg>
          <Text style={styles.caption}>SCHEMATIC · {side}</Text>
        </View>

        {photoUrl ? (
          <View style={styles.loupeCard}>
            <View style={styles.loupeHeader}>
              <ZoomIn color="#F59E0B" size={14} />
              <Text style={styles.loupeLabel}>Loupe {zoom}x</Text>
              <View style={styles.zoomBtns}>
                {[1, 2, 3].map((z) => (
                  <TouchableOpacity
                    key={z}
                    onPress={() => setZoom(z)}
                    style={[styles.zoomBtn, zoom === z && styles.zoomBtnActive]}
                    accessibilityRole="button"
                  >
                    <Text style={[styles.zoomBtnText, zoom === z && styles.zoomBtnTextActive]}>
                      {z}x
                    </Text>
                  </TouchableOpacity>
                ))}
              </View>
            </View>
            <View style={styles.loupeFrame}>
              <Image
                source={{ uri: photoUrl }}
                style={[styles.loupeImage, { transform: [{ scale: zoom }] }]}
                resizeMode="contain"
              />
            </View>
          </View>
        ) : null}
      </View>

      <View style={styles.zoneList}>
        {activeZones.map((zone, idx) => (
          <View key={idx} style={styles.zoneItem}>
            <View style={styles.zoneHeader}>
              <Text style={styles.zoneLabel}>{zone.label}</Text>
              <Text style={styles.zoneClock}>{zone.clock_face}</Text>
            </View>
            <Text style={styles.zoneCue}>{zone.cue}</Text>
          </View>
        ))}
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    borderRadius: 12,
    borderWidth: 1,
    borderColor: 'rgba(245, 158, 11, 0.35)',
    backgroundColor: '#0B0F19',
    padding: 12,
    gap: 10,
  },
  headerRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 },
  titleRow: { flexDirection: 'row', alignItems: 'center', gap: 6, flexWrap: 'wrap' },
  title: { color: '#FDE68A', fontSize: 13, fontWeight: '700' },
  codeBadge: { backgroundColor: '#1E293B', borderRadius: 4, paddingHorizontal: 6, paddingVertical: 2 },
  codeText: { color: '#E2E8F0', fontSize: 10, fontWeight: '700' },
  sideToggle: { flexDirection: 'row', backgroundColor: '#131B2E', borderRadius: 6, padding: 2, borderWidth: 1, borderColor: '#1E293B' },
  sideBtn: { paddingHorizontal: 8, paddingVertical: 4, borderRadius: 4 },
  sideBtnActive: { backgroundColor: '#F59E0B' },
  sideBtnText: { color: '#94A3B8', fontSize: 11, fontWeight: '600' },
  sideBtnTextActive: { color: '#0B0F19' },
  visualRow: { flexDirection: 'row', gap: 10 },
  svgCard: { alignItems: 'center', justifyContent: 'center', backgroundColor: '#131B2E', borderRadius: 8, borderWidth: 1, borderColor: '#1E293B', padding: 8 },
  caption: { color: '#94A3B8', fontSize: 9, marginTop: 4, fontWeight: '700' },
  loupeCard: { flex: 1, backgroundColor: '#131B2E', borderRadius: 8, borderWidth: 1, borderColor: '#1E293B', padding: 8, gap: 6 },
  loupeHeader: { flexDirection: 'row', alignItems: 'center', gap: 4 },
  loupeLabel: { color: '#CBD5E1', fontSize: 11, fontWeight: '600', flex: 1 },
  zoomBtns: { flexDirection: 'row', gap: 4 },
  zoomBtn: { paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4, backgroundColor: '#0F172A', borderWidth: 1, borderColor: '#334155' },
  zoomBtnActive: { backgroundColor: '#F59E0B', borderColor: '#F59E0B' },
  zoomBtnText: { color: '#94A3B8', fontSize: 10, fontWeight: '700' },
  zoomBtnTextActive: { color: '#0B0F19' },
  loupeFrame: { height: 96, overflow: 'hidden', borderRadius: 6, backgroundColor: '#020617', justifyContent: 'center', alignItems: 'center' },
  loupeImage: { width: '100%', height: '100%' },
  zoneList: { gap: 6 },
  zoneItem: { backgroundColor: '#131B2E', borderRadius: 8, borderWidth: 1, borderColor: '#1E293B', padding: 8 },
  zoneHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  zoneLabel: { color: '#F8FAFC', fontSize: 12, fontWeight: '700' },
  zoneClock: { color: '#FCD34D', fontSize: 10, fontWeight: '700' },
  zoneCue: { color: '#CBD5E1', fontSize: 11, marginTop: 2 },
});
