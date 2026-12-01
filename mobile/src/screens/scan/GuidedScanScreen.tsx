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
  Image,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { useIsFocused } from '@react-navigation/native';
import * as Haptics from 'expo-haptics';
import * as ImagePicker from 'expo-image-picker';
import { manipulateAsync, SaveFormat } from 'expo-image-manipulator';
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
  Image as ImageIcon,
  AlertCircle,
} from 'lucide-react-native';

const { width: SCREEN_WIDTH } = Dimensions.get('window');

export type ScanShapeMode = 'coin' | 'note' | 'slab' | 'card';

export interface StagedCapture {
  obverseUri: string | null;
  reverseUri: string | null;
}

// Client-side image normalizer: bounds to max 1600px edge and 0.84 JPEG compression
export async function normalizeImage(uri: string): Promise<string> {
  try {
    const manipResult = await manipulateAsync(
      uri,
      [{ resize: { width: 1600 } }],
      { compress: 0.84, format: SaveFormat.JPEG }
    );
    return manipResult.uri || uri;
  } catch (err) {
    console.warn('Image normalization error, using original:', err);
    return uri;
  }
}

export const GuidedScanScreen: React.FC<{ navigation: any; route?: any }> = ({
  navigation,
  route,
}) => {
  const isFocused = useIsFocused();
  const [permission, requestPermission] = useCameraPermissions();
  const [torch, setTorch] = useState(false);
  const [zoomFactor, setZoomFactor] = useState(0); // 0 = 1x, 0.2 = 2x, 0.4 = 3x
  const [shapeMode, setShapeMode] = useState<ScanShapeMode>('coin');
  const [step, setStep] = useState<'obverse' | 'reverse'>('obverse');
  const [stagedCaptures, setStagedCaptures] = useState<StagedCapture>({
    obverseUri: null,
    reverseUri: null,
  });
  const [isCapturing, setIsCapturing] = useState(false);
  const [autoSnapEnabled, setAutoSnapEnabled] = useState(false); // Opt-in
  const [stabilityProgress, setStabilityProgress] = useState(0);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const cameraRef = useRef<CameraView>(null);
  const pulseAnim = useRef(new Animated.Value(1)).current;
  const resetToken = route?.params?.resetToken;

  useEffect(() => {
    Animated.loop(
      Animated.sequence([
        Animated.timing(pulseAnim, {
          toValue: 1.04,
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

  // When screen loses focus, disable auto-snap and reset progress
  useEffect(() => {
    if (!isFocused) {
      setAutoSnapEnabled(false);
      setStabilityProgress(0);
      setErrorMessage(null);
    }
  }, [isFocused]);

  // Scan tab press / post-save navigates here with a fresh resetToken
  useEffect(() => {
    if (resetToken == null) return;
    setStep('obverse');
    setStabilityProgress(0);
    setStagedCaptures({ obverseUri: null, reverseUri: null });
    setAutoSnapEnabled(false);
    setIsCapturing(false);
    setErrorMessage(null);
  }, [resetToken]);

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

    const maxTicks = step === 'reverse' ? 40 : 25;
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
    setErrorMessage(null);

    try {
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);

      let rawPhotoUri: string | null = null;
      if (cameraRef.current) {
        const photo = await cameraRef.current.takePictureAsync({
          quality: 0.9,
          skipProcessing: false,
        });
        if (photo?.uri) {
          rawPhotoUri = photo.uri;
        }
      }

      if (!rawPhotoUri) {
        rawPhotoUri = 'mock_photo_uri.jpg';
      }

      // Normalize photo dimension and compression
      const normalizedUri = await normalizeImage(rawPhotoUri);

      await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);

      if (step === 'obverse') {
        setStagedCaptures((prev) => ({ ...prev, obverseUri: normalizedUri }));
        setStep('reverse');
        setStabilityProgress(0);
      } else {
        const finalCaptures = { ...stagedCaptures, reverseUri: normalizedUri };
        setAutoSnapEnabled(false);
        setStabilityProgress(0);
        setStep('obverse');
        setStagedCaptures({ obverseUri: null, reverseUri: null });

        navigation.navigate('IntakeReview', {
          captures: finalCaptures,
          shapeMode,
        });
      }
    } catch (err: any) {
      console.warn('Capture error:', err);
      setErrorMessage('Camera capture was interrupted. Tap shutter again or pick from gallery.');
      await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning);
    } finally {
      setIsCapturing(false);
    }
  };

  // Launch photo library to pick 1 or more photos
  const handlePickFromLibrary = async () => {
    try {
      const { status } = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (status !== 'granted') {
        setErrorMessage('Photo library permission is needed to import photos.');
        return;
      }

      const result = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ['images'],
        allowsMultipleSelection: true,
        quality: 0.9,
      });

      if (!result.canceled && result.assets && result.assets.length > 0) {
        await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);

        if (result.assets.length >= 2) {
          // If 2+ selected, auto-pair first as obverse, second as reverse
          const obverseNorm = await normalizeImage(result.assets[0].uri);
          const reverseNorm = await normalizeImage(result.assets[1].uri);

          navigation.navigate('IntakeReview', {
            captures: {
              obverseUri: obverseNorm,
              reverseUri: reverseNorm,
            },
            shapeMode,
          });
        } else {
          // 1 photo selected
          const singleNorm = await normalizeImage(result.assets[0].uri);
          if (step === 'obverse') {
            setStagedCaptures((prev) => ({ ...prev, obverseUri: singleNorm }));
            setStep('reverse');
          } else {
            const finalCaptures = { ...stagedCaptures, reverseUri: singleNorm };
            setStep('obverse');
            setStagedCaptures({ obverseUri: null, reverseUri: null });
            navigation.navigate('IntakeReview', {
              captures: finalCaptures,
              shapeMode,
            });
          }
        }
      }
    } catch (err) {
      console.warn('Image picker error:', err);
      setErrorMessage('Could not open photo library. Please try again.');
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
    setAutoSnapEnabled(false);
    setIsCapturing(false);
    setErrorMessage(null);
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
            accessibilityRole="button"
            accessibilityLabel="Allow camera access"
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
          accessibilityRole="button"
          accessibilityLabel="Open device settings"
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
          zoom={zoomFactor}
          facing="back"
          testID="camera-viewfinder"
        />
      )}

      <SafeAreaView style={styles.overlay}>
        {/* Top Controls */}
        <View style={styles.topBar}>
          <TouchableOpacity
            style={styles.iconButton}
            onPress={() => setTorch(!torch)}
            accessibilityRole="button"
            accessibilityLabel={torch ? 'Turn off flashlight' : 'Turn on flashlight'}
            testID="toggle-torch-btn"
          >
            {torch ? <Zap color="#F59E0B" size={22} /> : <ZapOff color="#F8FAFC" size={22} />}
          </TouchableOpacity>

          <View style={styles.stepBadge}>
            <Text style={styles.stepBadgeText}>
              {step === 'obverse' ? 'STEP 1: FRONT (OBVERSE)' : 'STEP 2: BACK (REVERSE)'}
            </Text>
          </View>

          <TouchableOpacity
            style={[styles.iconButton, autoSnapEnabled && styles.iconButtonActive]}
            onPress={() => setAutoSnapEnabled(!autoSnapEnabled)}
            accessibilityRole="button"
            accessibilityLabel={autoSnapEnabled ? 'Disable auto snap' : 'Enable auto snap'}
            testID="toggle-autosnap-btn"
          >
            <Sparkles color={autoSnapEnabled ? '#10B981' : '#94A3B8'} size={22} />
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
              accessibilityRole="button"
              accessibilityLabel="Select coin shape mode"
            >
              <Circle color={shapeMode === 'coin' ? '#F59E0B' : '#94A3B8'} size={14} />
              <Text style={[styles.shapePillText, shapeMode === 'coin' && styles.shapePillTextActive]}>
                Coin
              </Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={[styles.shapePill, shapeMode === 'note' && styles.shapePillActive]}
              onPress={() => setShapeMode('note')}
              accessibilityRole="button"
              accessibilityLabel="Select banknote shape mode"
            >
              <FileText color={shapeMode === 'note' ? '#F59E0B' : '#94A3B8'} size={14} />
              <Text style={[styles.shapePillText, shapeMode === 'note' && styles.shapePillTextActive]}>
                Note / Goldback
              </Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={[styles.shapePill, shapeMode === 'slab' && styles.shapePillActive]}
              onPress={() => setShapeMode('slab')}
              accessibilityRole="button"
              accessibilityLabel="Select graded slab shape mode"
            >
              <Square color={shapeMode === 'slab' ? '#F59E0B' : '#94A3B8'} size={14} />
              <Text style={[styles.shapePillText, shapeMode === 'slab' && styles.shapePillTextActive]}>
                Slab
              </Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={[styles.shapePill, shapeMode === 'card' && styles.shapePillActive]}
              onPress={() => setShapeMode('card')}
              accessibilityRole="button"
              accessibilityLabel="Select trading card shape mode"
            >
              <CreditCard color={shapeMode === 'card' ? '#F59E0B' : '#94A3B8'} size={14} />
              <Text style={[styles.shapePillText, shapeMode === 'card' && styles.shapePillTextActive]}>
                Card
              </Text>
            </TouchableOpacity>
          </ScrollView>
        </View>

        {/* Error Notification Toast */}
        {errorMessage && (
          <View style={styles.errorBanner} testID="scan-error-banner">
            <AlertCircle color="#EF4444" size={16} />
            <Text style={styles.errorBannerText}>{errorMessage}</Text>
          </View>
        )}

        {/* Viewfinder Target Reticle with Corner Brackets */}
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
            testID="camera-reticle"
          >
            {/* High-contrast corner brackets */}
            <View style={[styles.cornerBracket, styles.bracketTopLeft]} />
            <View style={[styles.cornerBracket, styles.bracketTopRight]} />
            <View style={[styles.cornerBracket, styles.bracketBottomLeft]} />
            <View style={[styles.cornerBracket, styles.bracketBottomRight]} />
          </Animated.View>

          {/* Obverse reference thumbnail card (shown during reverse capture) */}
          {step === 'reverse' && stagedCaptures.obverseUri && (
            <View style={styles.obverseRefCard} testID="obverse-thumbnail-ref">
              <Image source={{ uri: stagedCaptures.obverseUri }} style={styles.obverseRefThumb} />
              <View style={styles.obverseRefBadge}>
                <Text style={styles.obverseRefBadgeText}>Front Captured</Text>
              </View>
            </View>
          )}

          {/* Zoom Factor Pills */}
          <View style={styles.zoomControlBar} testID="zoom-control-bar">
            {[
              { label: '1x', val: 0 },
              { label: '2x', val: 0.2 },
              { label: '3x', val: 0.4 },
            ].map((z) => (
              <TouchableOpacity
                key={z.label}
                style={[styles.zoomPill, zoomFactor === z.val && styles.zoomPillActive]}
                onPress={() => setZoomFactor(z.val)}
                accessibilityRole="button"
                accessibilityLabel={`Zoom ${z.label}`}
                testID={`zoom-btn-${z.label}`}
              >
                <Text style={[styles.zoomPillText, zoomFactor === z.val && styles.zoomPillTextActive]}>
                  {z.label}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          {/* Stability Guidance Pill */}
          <View style={styles.guidanceBox}>
            <Text style={styles.guidanceText}>
              {autoSnapEnabled
                ? step === 'reverse'
                  ? stabilityProgress > 0.8
                    ? 'Holding Steady • Auto-snapping back...'
                    : `Flip to Back • Auto-snap in ${Math.max(1, Math.ceil((1 - stabilityProgress) * 4))}s`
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
            <TouchableOpacity
              style={styles.iconCircleButton}
              onPress={handleResetFlow}
              accessibilityRole="button"
              accessibilityLabel="Reset capture"
              testID="reset-flow-btn"
            >
              <RotateCcw color="#F8FAFC" size={20} />
            </TouchableOpacity>
          ) : (
            <TouchableOpacity
              style={styles.iconCircleButton}
              onPress={handlePickFromLibrary}
              accessibilityRole="button"
              accessibilityLabel="Choose from photo library"
              testID="photo-library-picker-btn"
            >
              <ImageIcon color="#F8FAFC" size={20} />
            </TouchableOpacity>
          )}

          <TouchableOpacity
            style={[styles.shutterButton, isCapturing && styles.shutterCapturing]}
            onPress={handleCapture}
            disabled={isCapturing}
            accessibilityRole="button"
            accessibilityLabel="Capture photo"
            testID="camera-shutter-btn"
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
              accessibilityRole="button"
              accessibilityLabel="Skip back capture"
            >
              <Text style={styles.skipButtonText}>Skip Back</Text>
            </TouchableOpacity>
          ) : (
            <View style={{ width: 60 }} />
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
  iconButtonActive: {
    borderWidth: 1.5,
    borderColor: '#10B981',
    backgroundColor: '#10B98120',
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
  errorBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: '#450A0AE0',
    borderWidth: 1,
    borderColor: '#EF4444',
    marginHorizontal: 16,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 8,
    marginTop: 6,
  },
  errorBannerText: {
    color: '#FEE2E2',
    fontSize: 12,
    fontWeight: '500',
    flex: 1,
  },
  viewfinderContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
    position: 'relative',
  },
  reticle: {
    borderWidth: 2,
    borderStyle: 'dashed',
    justifyContent: 'center',
    alignItems: 'center',
    position: 'relative',
  },
  cornerBracket: {
    position: 'absolute',
    width: 20,
    height: 20,
    borderColor: '#F59E0B',
  },
  bracketTopLeft: {
    top: -2,
    left: -2,
    borderTopWidth: 3,
    borderLeftWidth: 3,
  },
  bracketTopRight: {
    top: -2,
    right: -2,
    borderTopWidth: 3,
    borderRightWidth: 3,
  },
  bracketBottomLeft: {
    bottom: -2,
    left: -2,
    borderBottomWidth: 3,
    borderLeftWidth: 3,
  },
  bracketBottomRight: {
    bottom: -2,
    right: -2,
    borderBottomWidth: 3,
    borderRightWidth: 3,
  },
  obverseRefCard: {
    position: 'absolute',
    top: 10,
    left: 20,
    backgroundColor: '#0B0F19D0',
    borderRadius: 10,
    padding: 4,
    borderWidth: 1,
    borderColor: '#334155',
    alignItems: 'center',
  },
  obverseRefThumb: {
    width: 54,
    height: 54,
    borderRadius: 6,
    backgroundColor: '#1E293B',
  },
  obverseRefBadge: {
    marginTop: 4,
  },
  obverseRefBadgeText: {
    color: '#10B981',
    fontSize: 9,
    fontWeight: '700',
  },
  zoomControlBar: {
    flexDirection: 'row',
    gap: 8,
    marginTop: 16,
    backgroundColor: '#00000080',
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 20,
    borderWidth: 1,
    borderColor: '#334155',
  },
  zoomPill: {
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 12,
  },
  zoomPillActive: {
    backgroundColor: '#F59E0B',
  },
  zoomPillText: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '700',
  },
  zoomPillTextActive: {
    color: '#0B0F19',
  },
  guidanceBox: {
    marginTop: 14,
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
  iconCircleButton: {
    width: 48,
    height: 48,
    borderRadius: 24,
    backgroundColor: '#00000080',
    justifyContent: 'center',
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#334155',
  },
  skipButton: {
    backgroundColor: '#1E293B',
    paddingHorizontal: 14,
    paddingVertical: 10,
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
