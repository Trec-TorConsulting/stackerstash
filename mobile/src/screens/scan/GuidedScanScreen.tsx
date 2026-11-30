import React, { useState, useRef, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  Dimensions,
  Animated,
  SafeAreaView,
  StatusBar,
} from 'react-native';
import { CameraView, useCameraPermissions } from 'expo-camera';
import * as Haptics from 'expo-haptics';
import {
  Zap,
  ZapOff,
  RotateCcw,
  Sparkles,
  Camera as CameraIcon,
  Circle,
  Square,
  FileText,
} from 'lucide-react-native';

const { width: SCREEN_WIDTH, height: SCREEN_HEIGHT } = Dimensions.get('window');

export type ScanShapeMode = 'coin' | 'note' | 'slab' | 'card';

export interface StagedCapture {
  obverseUri: string | null;
  reverseUri: string | null;
}

export const GuidedScanScreen: React.FC<{ navigation: any }> = ({ navigation }) => {
  const [permission, requestPermission] = useCameraPermissions();
  const [torch, setTorch] = useState(false);
  const [shapeMode, setShapeMode] = useState<ScanShapeMode>('coin');
  const [step, setStep] = useState<'obverse' | 'reverse'>('obverse');
  const [stagedCaptures, setStagedCaptures] = useState<StagedCapture>({
    obverseUri: null,
    reverseUri: null,
  });
  const [isCapturing, setIsCapturing] = useState(false);
  const [autoSnapEnabled, setAutoSnapEnabled] = useState(true);
  const [stabilityProgress, setStabilityProgress] = useState(0);

  const cameraRef = useRef<CameraView>(null);
  const pulseAnim = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    Animated.loop(
      Animated.sequence([
        Animated.timing(pulseAnim, {
          toValue: 1.05,
          duration: 900,
          useNativeDriver: true,
        }),
        Animated.timing(pulseAnim, {
          toValue: 1,
          duration: 900,
          useNativeDriver: true,
        }),
      ])
    ).start();
  }, []);

  // Simulated stability tracker: when user holds steady over subject for 300ms+
  useEffect(() => {
    if (!autoSnapEnabled || isCapturing) return;

    let timer: any;
    let ticks = 0;
    const interval = setInterval(() => {
      ticks += 1;
      setStabilityProgress(Math.min(ticks / 3, 1));
      if (ticks >= 3) {
        clearInterval(interval);
        handleCapture();
      }
    }, 100);

    return () => clearInterval(interval);
  }, [step, autoSnapEnabled, isCapturing]);

  const handleCapture = async () => {
    if (isCapturing) return;
    setIsCapturing(true);

    try {
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);

      let photoUri = 'mock_photo_uri.jpg';
      if (cameraRef.current) {
        const photo = await cameraRef.current.takePictureAsync({
          quality: 0.85,
          skipProcessing: false,
        });
        if (photo?.uri) {
          photoUri = photo.uri;
        }
      }

      await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);

      if (step === 'obverse') {
        setStagedCaptures((prev) => ({ ...prev, obverseUri: photoUri }));
        setStep('reverse');
        setStabilityProgress(0);
      } else {
        const finalCaptures = { ...stagedCaptures, reverseUri: photoUri };
        setStagedCaptures(finalCaptures);
        navigation.navigate('IntakeReview', {
          captures: finalCaptures,
          shapeMode,
        });
        // Reset for next scan
        setStep('obverse');
        setStabilityProgress(0);
        setStagedCaptures({ obverseUri: null, reverseUri: null });
      }
    } catch (err) {
      console.warn('Capture error:', err);
    } finally {
      setIsCapturing(false);
    }
  };

  const handleResetFlow = () => {
    setStep('obverse');
    setStabilityProgress(0);
    setStagedCaptures({ obverseUri: null, reverseUri: null });
  };

  if (!permission) {
    return <View style={styles.darkBackground} />;
  }

  if (!permission.granted) {
    return (
      <View style={styles.permissionContainer}>
        <Text style={styles.permissionTitle}>Camera Access Required</Text>
        <Text style={styles.permissionSubtitle}>
          Stackers Stash requires the camera to detect, scan, and catalog your items.
        </Text>
        <TouchableOpacity style={styles.permissionButton} onPress={requestPermission}>
          <Text style={styles.permissionButtonText}>Grant Camera Permission</Text>
        </TouchableOpacity>
      </View>
    );
  }

  // Calculate reticle geometry based on shape mode
  const getReticleStyle = () => {
    switch (shapeMode) {
      case 'coin':
        return {
          width: SCREEN_WIDTH * 0.72,
          height: SCREEN_WIDTH * 0.72,
          borderRadius: (SCREEN_WIDTH * 0.72) / 2,
        };
      case 'note': // Elongated rectangle for Goldbacks / Banknotes
        return {
          width: SCREEN_WIDTH * 0.88,
          height: SCREEN_WIDTH * 0.42,
          borderRadius: 8,
        };
      case 'slab':
        return {
          width: SCREEN_WIDTH * 0.75,
          height: SCREEN_WIDTH * 1.05,
          borderRadius: 12,
        };
      case 'card':
        return {
          width: SCREEN_WIDTH * 0.75,
          height: SCREEN_WIDTH * 1.05,
          borderRadius: 10,
        };
    }
  };

  return (
    <View style={styles.container}>
      <StatusBar barStyle="light-content" />
      <CameraView
        ref={cameraRef}
        style={StyleSheet.absoluteFill}
        enableTorch={torch}
        facing="back"
      />

      <SafeAreaView style={styles.overlay}>
        {/* Top Controls */}
        <View style={styles.topBar}>
          <TouchableOpacity
            style={styles.iconButton}
            onPress={() => setTorch(!torch)}
          >
            {torch ? <Zap color="#F59E0B" size={22} /> : <ZapOff color="#F8FAFC" size={22} />}
          </TouchableOpacity>

          <View style={styles.stepBadge}>
            <Text style={styles.stepBadgeText}>
              {step === 'obverse' ? 'STEP 1: FRONT (OBVERSE)' : 'STEP 2: BACK (REVERSE)'}
            </Text>
          </View>

          <TouchableOpacity
            style={styles.iconButton}
            onPress={() => setAutoSnapEnabled(!autoSnapEnabled)}
          >
            <Sparkles color={autoSnapEnabled ? '#10B981' : '#64748B'} size={22} />
          </TouchableOpacity>
        </View>

        {/* Shape Mode Switcher */}
        <View style={styles.shapeSelector}>
          <TouchableOpacity
            style={[styles.shapePill, shapeMode === 'coin' && styles.shapePillActive]}
            onPress={() => setShapeMode('coin')}
          >
            <Circle color={shapeMode === 'coin' ? '#F59E0B' : '#94A3B8'} size={14} />
            <Text style={[styles.shapePillText, shapeMode === 'coin' && styles.shapePillTextActive]}>
              Coin
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.shapePill, shapeMode === 'note' && styles.shapePillActive]}
            onPress={() => setShapeMode('note')}
          >
            <FileText color={shapeMode === 'note' ? '#F59E0B' : '#94A3B8'} size={14} />
            <Text style={[styles.shapePillText, shapeMode === 'note' && styles.shapePillTextActive]}>
              Note / Goldback
            </Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.shapePill, shapeMode === 'slab' && styles.shapePillActive]}
            onPress={() => setShapeMode('slab')}
          >
            <Square color={shapeMode === 'slab' ? '#F59E0B' : '#94A3B8'} size={14} />
            <Text style={[styles.shapePillText, shapeMode === 'slab' && styles.shapePillTextActive]}>
              Slab
            </Text>
          </TouchableOpacity>
        </View>

        {/* Viewfinder Target Reticle */}
        <View style={styles.viewfinderContainer}>
          <Animated.View
            style={[
              styles.reticle,
              getReticleStyle(),
              {
                borderColor: stabilityProgress > 0.7 ? '#10B981' : '#F59E0B',
                transform: [{ scale: pulseAnim }],
              },
            ]}
          >
            <View style={styles.cornerIndicator} />
          </Animated.View>

          {/* Stability Pill */}
          <View style={styles.guidanceBox}>
            <Text style={styles.guidanceText}>
              {stabilityProgress > 0.7
                ? 'Holding Steady • Auto-snapping...'
                : 'Hold camera directly above the item'}
            </Text>
          </View>
        </View>

        {/* Bottom Shutter & Controls */}
        <View style={styles.bottomBar}>
          {step === 'reverse' ? (
            <TouchableOpacity style={styles.resetButton} onPress={handleResetFlow}>
              <RotateCcw color="#F8FAFC" size={20} />
            </TouchableOpacity>
          ) : (
            <View style={{ width: 44 }} />
          )}

          <TouchableOpacity
            style={[styles.shutterButton, isCapturing && styles.shutterCapturing]}
            onPress={handleCapture}
            disabled={isCapturing}
          >
            <View style={styles.shutterInner}>
              <CameraIcon color="#0B0F19" size={26} />
            </View>
          </TouchableOpacity>

          <View style={{ width: 44 }} />
        </View>
      </SafeAreaView>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#000',
  },
  darkBackground: {
    flex: 1,
    backgroundColor: '#0B0F19',
  },
  permissionContainer: {
    flex: 1,
    backgroundColor: '#0B0F19',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 32,
  },
  permissionTitle: {
    color: '#F8FAFC',
    fontSize: 22,
    fontWeight: '700',
    marginBottom: 8,
    textAlign: 'center',
  },
  permissionSubtitle: {
    color: '#94A3B8',
    fontSize: 14,
    textAlign: 'center',
    marginBottom: 24,
    lineHeight: 20,
  },
  permissionButton: {
    backgroundColor: '#F59E0B',
    paddingHorizontal: 24,
    paddingVertical: 14,
    borderRadius: 8,
  },
  permissionButtonText: {
    color: '#0B0F19',
    fontWeight: '700',
    fontSize: 15,
  },
  overlay: {
    flex: 1,
    justifyContent: 'space-between',
  },
  topBar: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 20,
    paddingTop: 10,
  },
  iconButton: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: '#00000080',
    justifyContent: 'center',
    alignItems: 'center',
  },
  stepBadge: {
    backgroundColor: '#000000A0',
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: '#334155',
  },
  stepBadgeText: {
    color: '#F8FAFC',
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.5,
  },
  shapeSelector: {
    flexDirection: 'row',
    justifyContent: 'center',
    paddingHorizontal: 16,
    marginTop: 8,
    gap: 8,
  },
  shapePill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: '#00000090',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#334155',
  },
  shapePillActive: {
    borderColor: '#F59E0B',
    backgroundColor: '#1E293B',
  },
  shapePillText: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '600',
  },
  shapePillTextActive: {
    color: '#F59E0B',
  },
  viewfinderContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  reticle: {
    borderWidth: 2,
    borderStyle: 'dashed',
    justifyContent: 'center',
    alignItems: 'center',
  },
  cornerIndicator: {
    width: 12,
    height: 12,
    borderRadius: 6,
    backgroundColor: '#F59E0B',
  },
  guidanceBox: {
    marginTop: 20,
    backgroundColor: '#000000B0',
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 14,
  },
  guidanceText: {
    color: '#F8FAFC',
    fontSize: 13,
    fontWeight: '600',
  },
  bottomBar: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    alignItems: 'center',
    paddingBottom: 24,
    paddingHorizontal: 20,
  },
  resetButton: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: '#00000080',
    justifyContent: 'center',
    alignItems: 'center',
  },
  shutterButton: {
    width: 76,
    height: 76,
    borderRadius: 38,
    backgroundColor: '#F59E0B',
    padding: 6,
    justifyContent: 'center',
    alignItems: 'center',
  },
  shutterCapturing: {
    opacity: 0.5,
  },
  shutterInner: {
    width: 60,
    height: 60,
    borderRadius: 30,
    backgroundColor: '#F8FAFC',
    justifyContent: 'center',
    alignItems: 'center',
  },
});
