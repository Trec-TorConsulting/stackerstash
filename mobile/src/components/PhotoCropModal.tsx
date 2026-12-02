import React, { useEffect, useMemo, useState } from 'react';
import {
  View,
  Text,
  Image,
  Modal,
  TouchableOpacity,
  StyleSheet,
  ActivityIndicator,
  useWindowDimensions,
  ScrollView,
} from 'react-native';
import { manipulateAsync, SaveFormat, FlipType } from 'expo-image-manipulator';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import {
  RotateCcw,
  RotateCw,
  FlipHorizontal,
  ZoomIn,
  ZoomOut,
  ChevronUp,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  X,
  Check,
} from 'lucide-react-native';
import {
  CROP_ASPECTS,
  computeCropRect,
  rotatedSize,
  type CropAspect,
} from '../utils/cropMath';

interface PhotoCropModalProps {
  visible: boolean;
  uri: string | null;
  title?: string;
  onCancel: () => void;
  /** Receives the processed (rotated / flipped / cropped) JPEG uri. */
  onApply: (uri: string) => void | Promise<void>;
}

const ZOOM_STEP = 0.15;
const MAX_ZOOM = 3;
const NUDGE_STEP = 0.25;

export const PhotoCropModal: React.FC<PhotoCropModalProps> = ({
  visible,
  uri,
  title = 'Crop & Rotate',
  onCancel,
  onApply,
}) => {
  const insets = useSafeAreaInsets();
  const { width: winW, height: winH } = useWindowDimensions();
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);
  const [rotation, setRotation] = useState<0 | 90 | 180 | 270>(0);
  const [flipH, setFlipH] = useState(false);
  const [aspect, setAspect] = useState<CropAspect>('free');
  const [zoom, setZoom] = useState(1);
  const [offsetX, setOffsetX] = useState(0);
  const [offsetY, setOffsetY] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!visible || !uri) return;
    setRotation(0);
    setFlipH(false);
    setAspect('free');
    setZoom(1);
    setOffsetX(0);
    setOffsetY(0);
    setError(null);
    setSize(null);
    Image.getSize(
      uri,
      (width, height) => setSize({ width, height }),
      () => setSize({ width: 1000, height: 1000 })
    );
  }, [visible, uri]);

  const cropRect = useMemo(
    () =>
      size
        ? computeCropRect({
            width: size.width,
            height: size.height,
            rotation,
            aspect,
            zoom,
            offsetX,
            offsetY,
          })
        : null,
    [size, rotation, aspect, zoom, offsetX, offsetY]
  );

  const boxW = winW - 32;
  const boxH = Math.max(180, winH * 0.42);
  const rot = size ? rotatedSize(size.width, size.height, rotation) : null;
  const ds = rot ? Math.min(boxW / rot.width, boxH / rot.height) : 1;
  const cw = rot ? rot.width * ds : boxW;
  const ch = rot ? rot.height * ds : boxH;

  const rotateBy = (delta: 90 | -90) =>
    setRotation((r) => (((r + delta + 360) % 360) as 0 | 90 | 180 | 270));

  const nudge = (dx: number, dy: number) => {
    setOffsetX((v) => Math.max(-1, Math.min(1, v + dx)));
    setOffsetY((v) => Math.max(-1, Math.min(1, v + dy)));
  };

  const handleApply = async () => {
    if (!uri || !cropRect) return;
    setBusy(true);
    setError(null);
    try {
      const actions: any[] = [];
      if (flipH) actions.push({ flip: FlipType.Horizontal });
      if (rotation !== 0) actions.push({ rotate: rotation });
      actions.push({ crop: cropRect });
      const result = await manipulateAsync(uri, actions, {
        compress: 0.9,
        format: SaveFormat.JPEG,
      });
      await onApply(result.uri);
    } catch (err: any) {
      setError(err?.message || 'Could not process this photo.');
    } finally {
      setBusy(false);
    }
  };

  const ctl = (label: string, onPress: () => void, icon: React.ReactNode, testID: string) => (
    <TouchableOpacity
      style={styles.ctlBtn}
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={label}
      testID={testID}
    >
      {icon}
    </TouchableOpacity>
  );

  return (
    <Modal
      visible={visible}
      animationType="slide"
      onRequestClose={onCancel}
      testID="photo-crop-modal"
    >
      <View style={[styles.container, { paddingTop: insets.top + 8, paddingBottom: insets.bottom + 8 }]}>
        <View style={styles.header}>
          <Text style={styles.title} accessibilityRole="header">
            {title}
          </Text>
          <TouchableOpacity
            onPress={onCancel}
            style={styles.ctlBtn}
            accessibilityRole="button"
            accessibilityLabel="Cancel crop"
            testID="crop-cancel-btn"
          >
            <X color="#F8FAFC" size={22} />
          </TouchableOpacity>
        </View>

        <View style={styles.stage}>
          {!size || !uri ? (
            <ActivityIndicator color="#F59E0B" />
          ) : (
            <View style={{ width: cw, height: ch, overflow: 'hidden' }}>
              <Image
                source={{ uri }}
                resizeMode="stretch"
                accessibilityLabel="Photo preview"
                style={{
                  position: 'absolute',
                  width: size.width * ds,
                  height: size.height * ds,
                  left: (cw - size.width * ds) / 2,
                  top: (ch - size.height * ds) / 2,
                  transform: [{ rotate: `${rotation}deg` }, { scaleX: flipH ? -1 : 1 }],
                }}
              />
              {cropRect && rot ? (
                <View
                  pointerEvents="none"
                  testID="crop-overlay"
                  style={[
                    styles.cropBox,
                    {
                      left: cropRect.originX * ds,
                      top: cropRect.originY * ds,
                      width: cropRect.width * ds,
                      height: cropRect.height * ds,
                    },
                  ]}
                />
              ) : null}
            </View>
          )}
        </View>

        <ScrollView style={styles.controls} contentContainerStyle={{ gap: 12 }}>
          <View style={styles.row}>
            {ctl('Rotate left', () => rotateBy(-90), <RotateCcw color="#F8FAFC" size={20} />, 'crop-rotate-left')}
            {ctl('Rotate right', () => rotateBy(90), <RotateCw color="#F8FAFC" size={20} />, 'crop-rotate-right')}
            {ctl('Flip horizontally', () => setFlipH((f) => !f), <FlipHorizontal color={flipH ? '#F59E0B' : '#F8FAFC'} size={20} />, 'crop-flip')}
            {ctl('Zoom out', () => setZoom((z) => Math.max(1, +(z - ZOOM_STEP).toFixed(2))), <ZoomOut color="#F8FAFC" size={20} />, 'crop-zoom-out')}
            {ctl('Zoom in', () => setZoom((z) => Math.min(MAX_ZOOM, +(z + ZOOM_STEP).toFixed(2))), <ZoomIn color="#F8FAFC" size={20} />, 'crop-zoom-in')}
          </View>

          <View style={styles.row}>
            {ctl('Move crop up', () => nudge(0, -NUDGE_STEP), <ChevronUp color="#F8FAFC" size={20} />, 'crop-up')}
            {ctl('Move crop down', () => nudge(0, NUDGE_STEP), <ChevronDown color="#F8FAFC" size={20} />, 'crop-down')}
            {ctl('Move crop left', () => nudge(-NUDGE_STEP, 0), <ChevronLeft color="#F8FAFC" size={20} />, 'crop-left')}
            {ctl('Move crop right', () => nudge(NUDGE_STEP, 0), <ChevronRight color="#F8FAFC" size={20} />, 'crop-right')}
          </View>

          <View style={styles.pillRow}>
            {CROP_ASPECTS.map((a) => (
              <TouchableOpacity
                key={a}
                style={[styles.pill, aspect === a && styles.pillActive]}
                onPress={() => {
                  setAspect(a);
                  setOffsetX(0);
                  setOffsetY(0);
                }}
                accessibilityRole="button"
                accessibilityLabel={`Aspect ratio ${a === 'free' ? 'original' : a}`}
                accessibilityState={{ selected: aspect === a }}
                testID={`crop-aspect-${a}`}
              >
                <Text style={[styles.pillText, aspect === a && styles.pillTextActive]}>
                  {a === 'free' ? 'Original' : a}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          {error ? (
            <Text style={styles.error} accessibilityLiveRegion="polite" testID="crop-error">
              {error}
            </Text>
          ) : null}
        </ScrollView>

        <TouchableOpacity
          style={[styles.applyBtn, (busy || !size) && styles.disabled]}
          onPress={handleApply}
          disabled={busy || !size}
          accessibilityRole="button"
          accessibilityLabel="Apply crop and rotation"
          accessibilityState={{ disabled: busy || !size, busy }}
          testID="crop-apply-btn"
        >
          {busy ? (
            <ActivityIndicator color="#0B0F19" />
          ) : (
            <>
              <Check color="#0B0F19" size={18} />
              <Text style={styles.applyText}>Apply</Text>
            </>
          )}
        </TouchableOpacity>
      </View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#0B0F19', paddingHorizontal: 16 },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', minHeight: 48 },
  title: { color: '#F8FAFC', fontSize: 18, fontWeight: '700' },
  stage: { alignItems: 'center', justifyContent: 'center', minHeight: 200, marginVertical: 8 },
  cropBox: {
    position: 'absolute',
    borderWidth: 2,
    borderColor: '#F59E0B',
    backgroundColor: 'transparent',
  },
  controls: { flexGrow: 0, maxHeight: 230 },
  row: { flexDirection: 'row', justifyContent: 'space-between', gap: 8 },
  ctlBtn: {
    minWidth: 48,
    minHeight: 48,
    borderRadius: 12,
    backgroundColor: '#1E293B',
    alignItems: 'center',
    justifyContent: 'center',
    flex: 1,
  },
  pillRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  pill: {
    minHeight: 44,
    paddingHorizontal: 14,
    borderRadius: 10,
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#334155',
    alignItems: 'center',
    justifyContent: 'center',
  },
  pillActive: { borderColor: '#F59E0B', backgroundColor: '#F59E0B20' },
  pillText: { color: '#94A3B8', fontSize: 13, fontWeight: '600' },
  pillTextActive: { color: '#F59E0B' },
  error: { color: '#FCA5A5', fontSize: 13 },
  applyBtn: {
    minHeight: 52,
    borderRadius: 12,
    backgroundColor: '#F59E0B',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    marginTop: 8,
  },
  disabled: { opacity: 0.6 },
  applyText: { color: '#0B0F19', fontWeight: '800', fontSize: 16 },
});
