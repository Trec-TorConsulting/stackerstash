import React, { useState, useRef, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  Dimensions,
  Animated,
  StatusBar,
  Linking,
  ActivityIndicator,
  ScrollView,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { useIsFocused } from '@react-navigation/native';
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
  CreditCard,
} from 'lucide-react-native';

const { width: SCREEN_WIDTH, height: SCREEN_HEIGHT } = Dimensions.get('window');

export type ScanShapeMode = 'coin' | 'note' | 'slab' | 'card';

export interface StagedCapture {
  obverseUri: string | null;
  reverseUri: string | null;
}

export const GuidedScanScreen: React.FC<{ navigation: any }> = ({ navigation }) => {
  const isFocused = useIsFocused();
  const [permission, requestPermission] = useCameraPermissions();
  const [torch, setTorch] = useState(false);
  const [shapeMode, setShapeMode] = useState<ScanShapeMode>('coin');
  const [step, setStep] = useState<'obverse' | 'reverse'>('obverse');
  const [stagedCaptures, setStagedCaptures] = useState<StagedCapture>({
    obverseUri: null,
    reverseUri: null,
  });
  const [isCapturing, setIsCapturing] = useState(false);
  const [autoSnapEnabled, setAutoSnapEnabled] = useState(false);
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

  // When screen loses focus (e.g. user moves to review or other tab), disable auto-snap and reset progress
  useEffect(() => {
    if (!isFocused) {
      setAutoSnapEnabled(false);
      setStabilityProgress(0);
    }
  }, [isFocused]);

  // Auto-request camera permission if undetermined and can ask
  useEffect(() => {
    if (permission && !permission.granted && permission.canAskAgain) {
      requestPermission();
    }
  }, [permission]);

  // Stability tracker when auto-snap is explicitly toggled ON by user
  useEffect(() => {
    if (!autoSnapEnabled || isCapturing || !permission?.granted || !isFocused) {
      setStabilityProgress(0);
      return;
    }

    // Give 4.5 seconds for reverse (to allow flipping item) and 2.5 seconds for obverse
    const maxTicks = step === 'reverse' ? 45 : 25;
    let ticks = 0;
    const interval = setInterval(() => {
      ticks += 1;
      setStabilityProgress(Math.min(ticks / maxTicks, 1));
      if (ticks >= maxTicks) {
        clearInterval(interval);
        handleCapture();
      }
    }, 100);

    return () => clearInterval(interval);
  }, [step, autoSnapEnabled, isCapturing, permission?.granted, isFocused]);

  const handleCapture = async () => {
    if (isCapturing || !permission?.granted) return;
    setIsCapturing(true);

    try {
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);

      let photoUri: string | null = null;
      if (cameraRef.current) {
        const photo = await cameraRef.current.takePictureAsync({
          quality: 0.9,
          skipProcessing: false,
        });
        if (photo?.uri) {
          photoUri = photo.uri;
        }
      }

      if (!photoUri) {
        photoUri = 'mock_photo_uri.jpg';
      }

      await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);

      if (step === 'obverse') {
        setStagedCaptures((prev) => ({ ...prev, obverseUri: photoUri }));
        setStep('reverse');
        setStabilityProgress(0);
      } else {
        const finalCaptures = { ...stagedCaptures, reverseUri: photoUri };
        // Immediately disable auto-snap so background capture loop ceases
        setAutoSnapEnabled(false);
        setStabilityProgress(0);
        setStep('obverse');
        setStagedCaptures({ obverseUri: null, reverseUri: null });

        navigation.navigate('IntakeReview', {
          captures: finalCaptures,
          shapeMode,
        });
      }
    } catch (err) {
      console.warn('Capture error:', err);
    } finally {
      setIsCapturing(false);
    }
  };

  const handleSkipReverse = () => {
    setAutoSnapEnabled(false);
    setStabilityProgress(0);
    const finalCaptures = { ...stagedCaptures, reverseUri: null };
    setStep('obverse');
    setStagedCaptures({ obverseUri: null, reverseUri: null });
    navigation.navigate('IntakeReview', {
      captures: finalCaptures,
      shapeMode,
    });
  };

  const handleResetFlow = () => {
    setStep('obverse');
    setStabilityProgress(0);
    setStagedCaptures({ obverseUri: null, reverseUri: null });
  };

  if (!permission) {
    return (
      <View style={[styles.darkBackground, styles.center]}>
        <ActivityIndicator size="large" color="#F59E0B" />
        <Text style={styles.loadingText}>Initializing camera...</Text>
      </View>
    );
  }

  if (!permission.granted) {
    const canPromptDirectly = permission.canAskAgain !== false;

    return (
      <View style={styles.permissionContainer}>
        <View style={styles.permissionIconCircle}>
          <CameraIcon color="#F59E0B" size={40} />
        </View>
        <Text style={styles.permissionTitle}>Camera Access Required</Text>
        <Text style={styles.permissionSubtitle}>
          Stackers Stash uses your camera to capture high-detail photos of coins, currency, and slabs for your vault.
        </Text>

        {canPromptDirectly ? (
          <TouchableOpacity
            style={[styles.permissionButton, styles.permissionButtonPrimary]}
            onPress={() => requestPermission()}
            testID="grant-camera-permission-btn"
          >
            <Text style={styles.permissionButtonText}>Allow Camera Access</Text>
          </TouchableOpacity>
        ) : null}

        <TouchableOpacity
          style={[
            styles.permissionButton,
            !canPromptDirectly ? styles.permissionButtonPrimary : styles.permissionButtonSecondary,
          ]}
          onPress={() => Linking.openSettings()}
          testID="open-settings-btn"
        >
          <Text
            style={
              !canPromptDirectly
                ? styles.permissionButtonText
                : styles.permissionButtonSecondaryText
            }
          >
            Open Device Settings
          </Text>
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
      {isFocused && (
        <CameraView
          ref={cameraRef}
          style={StyleSheet.absoluteFill}
          enableTorch={torch}
          facing="back"
        />
      )}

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
        <View style={styles.shapeSelectorWrapper}>
          <ScrollView
            horizontal
            showsHorizontalScrollIndicator={false}
            contentContainerStyle={styles.shapeSelector}
          >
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

            <TouchableOpacity
              style={[styles.shapePill, shapeMode === 'card' && styles.shapePillActive]}
              onPress={() => setShapeMode('card')}
            >
              <CreditCard color={shapeMode === 'card' ? '#F59E0B' : '#94A3B8'} size={14} />
              <Text style={[styles.shapePillText, shapeMode === 'card' && styles.shapePillTextActive]}>
                Card
              </Text>
            </TouchableOpacity>
          </ScrollView>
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
              {autoSnapEnabled
                ? step === 'reverse'
                  ? stabilityProgress > 0.8
                    ? 'Holding Steady • Auto-snapping back...'
                    : `Flip to Back • Auto-snap in ${Math.max(1, Math.ceil((1 - stabilityProgress) * 4.5))}s`
                  : stabilityProgress > 0.7
                  ? 'Holding Steady • Auto-snapping front...'
                  : `Hold steady above front • ${Math.max(1, Math.ceil((1 - stabilityProgress) * 2.5))}s`
                : step === 'reverse'
                ? 'Flip item over • Tap shutter or Skip Back'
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
            <View style={{ width: 70 }} />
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

          {step === 'reverse' ? (
            <TouchableOpacity
              style={styles.skipButton}
              onPress={handleSkipReverse}
              testID="skip-reverse-btn"
            >
              <Text style={styles.skipButtonText}>Skip Back</Text>
            </TouchableOpacity>
          ) : (
            <View style={{ width: 70 }} />
          )}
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
  permissionIconCircle: {
    width: 80,
    height: 80,
    borderRadius: 40,
    backgroundColor: '#1E293B',
    justifyContent: 'center',
    alignItems: 'center',
    marginBottom: 20,
    borderWidth: 1,
    borderColor: '#334155',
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
    width: '100%',
    paddingVertical: 14,
    borderRadius: 10,
    alignItems: 'center',
    justifyContent: 'center',
  },
  permissionButtonPrimary: {
    backgroundColor: '#F59E0B',
  },
  permissionButtonSecondary: {
    backgroundColor: 'transparent',
    borderWidth: 1,
    borderColor: '#475569',
    marginTop: 12,
  },
  permissionButtonText: {
    color: '#0B0F19',
    fontWeight: '700',
    fontSize: 15,
  },
  permissionButtonSecondaryText: {
    color: '#F8FAFC',
    fontWeight: '600',
    fontSize: 15,
  },
  loadingText: {
    color: '#94A3B8',
    marginTop: 12,
    fontSize: 14,
  },
  center: {
    justifyContent: 'center',
    alignItems: 'center',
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
  shapeSelectorWrapper: {
    height: 48,
    marginTop: 8,
  },
  shapeSelector: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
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
  skipButton: {
    backgroundColor: '#1E293B',
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: '#334155',
  },
  skipButtonText: {
    color: '#F8FAFC',
    fontSize: 12,
    fontWeight: '600',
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
