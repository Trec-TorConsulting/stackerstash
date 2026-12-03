import React, { useState, useRef, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  useWindowDimensions,
  Animated,
  StatusBar,
  Linking,
  ActivityIndicator,
  Image,
} from 'react-native';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { useIsFocused } from '@react-navigation/native';
import * as Haptics from 'expo-haptics';
import * as ImagePicker from 'expo-image-picker';
import { manipulateAsync, SaveFormat } from 'expo-image-manipulator';
import {
  Zap,
  ZapOff,
  RotateCcw,
  Camera as CameraIcon,
  Image as ImageIcon,
  AlertCircle,
} from 'lucide-react-native';
import { registerTempFile } from '../../services/storage';
import { useWorkspacePermissions } from '../../hooks/useWorkspacePermissions';
import { ViewOnlyNotice } from '../../components/ViewOnlyNotice';

export type ScanShapeMode = 'coin' | 'note' | 'slab' | 'card';

export interface StagedCapture {
  obverseUri: string | null;
  reverseUri: string | null;
}

function probeImageSize(uri: string): Promise<{ width: number; height: number } | null> {
  return new Promise((resolve) => {
    Image.getSize(
      uri,
      (width, height) => resolve({ width, height }),
      () => resolve(null)
    );
  });
}

// Client-side image normalizer: bounds longest edge to max 1600px without upscaling,
// strips EXIF via JPEG re-encode, and fails closed on error.
// Single manipulateAsync pass — probing size first avoids a double re-encode on large stills.
export async function normalizeImage(uri: string): Promise<string> {
  const size = await probeImageSize(uri);
  const actions =
    size && Math.max(size.width, size.height) > 1600
      ? [size.width >= size.height ? { resize: { width: 1600 } } : { resize: { height: 1600 } }]
      : [];
  const out = await manipulateAsync(uri, actions, {
    compress: 0.84,
    format: SaveFormat.JPEG,
  });
  if (!out?.uri) {
    throw new Error('Failed to normalize image for EXIF removal');
  }
  registerTempFile(out.uri);
  return out.uri;
}

type GuidedScanScreenProps = {
  navigation: any;
  route?: any;
  /** @deprecated Kept for test API compat; live still-sampling / autosnap removed. */
  analyzer?: unknown;
};

/** Fail-closed RBAC gate: only OWNER / EDITOR may capture items. */
export const GuidedScanScreen: React.FC<GuidedScanScreenProps> = (props) => {
  const { canEdit } = useWorkspacePermissions();
  if (!canEdit) return <ViewOnlyNotice />;
  return <GuidedScanCapture {...props} />;
};

/**
 * Basics camera: live preview + fixed coin reticle + manual shutter only.
 * No soft-assist / Guided still loops (those compete with shutter on Expo CameraView).
 */
const GuidedScanCapture: React.FC<GuidedScanScreenProps> = ({ navigation, route }) => {
  const { width: SCREEN_WIDTH } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const isFocused = useIsFocused();
  const [permission, requestPermission] = useCameraPermissions();
  const [torch, setTorch] = useState(false);
  const [zoomFactor, setZoomFactor] = useState(0);
  const [step, setStep] = useState<'obverse' | 'reverse'>('obverse');
  const [stagedCaptures, setStagedCaptures] = useState<StagedCapture>({
    obverseUri: null,
    reverseUri: null,
  });
  const [isCapturing, setIsCapturing] = useState(false);
  const [guidanceText, setGuidanceText] = useState('Hold camera directly above the item');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const cameraRef = useRef<CameraView>(null);
  const pulseAnim = useRef(new Animated.Value(1)).current;
  const capturingSessionRef = useRef(false);
  const stepRef = useRef(step);
  stepRef.current = step;
  const stagedCapturesRef = useRef(stagedCaptures);
  stagedCapturesRef.current = stagedCaptures;
  const normalizedObverseRef = useRef<string | null>(null);
  const resetToken = route?.params?.resetToken;
  const hasAutoRequestedRef = useRef(false);

  useEffect(() => {
    const loop = Animated.loop(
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
    );
    loop.start();
    return () => {
      loop.stop();
    };
  }, [pulseAnim]);

  useEffect(() => {
    if (!isFocused) {
      setGuidanceText('Hold camera directly above the item');
      setErrorMessage(null);
    }
  }, [isFocused]);

  // Scan tab press / post-save navigates here with a fresh resetToken
  useEffect(() => {
    if (resetToken == null) return;
    setStep('obverse');
    setGuidanceText('Hold camera directly above the item');
    normalizedObverseRef.current = null;
    setStagedCaptures({ obverseUri: null, reverseUri: null });
    setIsCapturing(false);
    capturingSessionRef.current = false;
    setErrorMessage(null);
    setTorch(false);
  }, [resetToken]);

  useEffect(() => {
    if (
      !hasAutoRequestedRef.current &&
      permission &&
      !permission.granted &&
      permission.canAskAgain
    ) {
      hasAutoRequestedRef.current = true;
      requestPermission();
    }
  }, [permission, requestPermission]);

  useEffect(() => {
    setGuidanceText(
      step === 'reverse'
        ? 'Flip item over • Tap shutter or Skip Back'
        : 'Hold camera directly above the item'
    );
  }, [step]);

  const handleCapture = useCallback(async () => {
    if (capturingSessionRef.current || !permission?.granted) return;
    capturingSessionRef.current = true;
    setIsCapturing(true);
    setErrorMessage(null);

    try {
      void Promise.resolve(
        Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium)
      ).catch(() => undefined);

      let rawPhotoUri: string | null = null;
      if (cameraRef.current) {
        const photo = await cameraRef.current.takePictureAsync({
          quality: 0.7,
          skipProcessing: true,
          shutterSound: true,
        });
        if (photo?.uri) {
          rawPhotoUri = photo.uri;
          registerTempFile(photo.uri);
        }
      }

      if (!rawPhotoUri) {
        setErrorMessage('Camera capture failed. Please try again or pick from library.');
        return;
      }

      void Promise.resolve(
        Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success)
      ).catch(() => undefined);

      const currentStep = stepRef.current;

      if (currentStep === 'obverse') {
        normalizedObverseRef.current = null;
        setStagedCaptures((prev) => ({ ...prev, obverseUri: rawPhotoUri }));
        setStep('reverse');

        const capturedUri = rawPhotoUri;
        void normalizeImage(capturedUri)
          .then((normalizedUri) => {
            normalizedObverseRef.current = normalizedUri;
            setStagedCaptures((prev) =>
              prev.obverseUri === capturedUri ? { ...prev, obverseUri: normalizedUri } : prev
            );
          })
          .catch((err) => {
            console.warn('Obverse normalize deferred failed:', err);
            normalizedObverseRef.current = capturedUri;
          });
      } else {
        const reverseUri = await normalizeImage(rawPhotoUri);
        let obverseUri =
          normalizedObverseRef.current || stagedCapturesRef.current.obverseUri;
        if (obverseUri && obverseUri !== normalizedObverseRef.current) {
          try {
            obverseUri = await normalizeImage(obverseUri);
            normalizedObverseRef.current = obverseUri;
          } catch {
            // Keep staged URI if re-normalize fails
          }
        }

        const finalCaptures = {
          obverseUri: obverseUri ?? null,
          reverseUri,
        };
        setStep('obverse');
        setStagedCaptures({ obverseUri: null, reverseUri: null });
        normalizedObverseRef.current = null;

        navigation.navigate('IntakeReview', {
          captures: finalCaptures,
          shapeMode: 'coin' as ScanShapeMode,
        });
      }
    } catch (err: any) {
      console.warn('Capture error:', err);
      setErrorMessage('Camera capture was interrupted. Tap shutter again or pick from gallery.');
      await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning);
    } finally {
      setIsCapturing(false);
      capturingSessionRef.current = false;
    }
  }, [permission?.granted, navigation]);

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
          const obverseNorm = await normalizeImage(result.assets[0].uri);
          const reverseNorm = await normalizeImage(result.assets[1].uri);

          navigation.navigate('IntakeReview', {
            captures: {
              obverseUri: obverseNorm,
              reverseUri: reverseNorm,
            },
            shapeMode: 'coin' as ScanShapeMode,
          });
        } else {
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
              shapeMode: 'coin' as ScanShapeMode,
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
    const finalCaptures = { ...stagedCaptures, reverseUri: null };
    setStep('obverse');
    setStagedCaptures({ obverseUri: null, reverseUri: null });
    navigation.navigate('IntakeReview', {
      captures: finalCaptures,
      shapeMode: 'coin' as ScanShapeMode,
    });
  };

  const handleResetFlow = () => {
    setStep('obverse');
    setStagedCaptures({ obverseUri: null, reverseUri: null });
    normalizedObverseRef.current = null;
    setIsCapturing(false);
    capturingSessionRef.current = false;
    setErrorMessage(null);
  };

  if (!permission) {
    return (
      <View style={[styles.darkBackground, styles.center]}>
        <ActivityIndicator size="large" color="#F59E0B" />
        <Text style={styles.loadingText} accessibilityLiveRegion="polite">
          Initializing camera...
        </Text>
      </View>
    );
  }

  if (!permission.granted) {
    const canPromptDirectly = permission.canAskAgain !== false;

    return (
      <View
        style={[
          styles.permissionContainer,
          { paddingTop: insets.top + 32, paddingBottom: insets.bottom + 32 },
        ]}
      >
        <View style={styles.permissionIconCircle}>
          <CameraIcon color="#F59E0B" size={40} />
        </View>
        <Text style={styles.permissionTitle} accessibilityRole="header">
          Camera Access Required
        </Text>
        <Text style={styles.permissionSubtitle}>
          Stackers Stash uses your camera to capture high-detail photos of coins, currency, and slabs
          for your vault.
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

  // Fixed coin reticle — no live shape morphing (Expo stills cannot drive that without blocking shutter).
  const reticleSize = SCREEN_WIDTH * 0.72;
  const reticleStyle = {
    width: reticleSize,
    height: reticleSize,
    borderRadius: reticleSize / 2,
  };
  const guideColor = '#F59E0B';

  return (
    <View style={styles.container}>
      <StatusBar barStyle="light-content" />
      {isFocused ? (
        <CameraView
          ref={cameraRef}
          style={StyleSheet.absoluteFill}
          enableTorch={torch}
          zoom={zoomFactor}
          facing="back"
          autofocus="on"
          animateShutter={false}
          testID="camera-viewfinder"
        />
      ) : null}

      <SafeAreaView style={styles.overlay}>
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

          {/* Spacer mirrors torch button so the step badge stays centered */}
          <View style={styles.iconButtonSpacer} />
        </View>

        {errorMessage && (
          <View
            style={styles.errorBanner}
            testID="scan-error-banner"
            accessibilityRole="alert"
            accessibilityLiveRegion="assertive"
          >
            <AlertCircle color="#EF4444" size={16} />
            <Text style={styles.errorBannerText}>{errorMessage}</Text>
          </View>
        )}

        <View style={styles.viewfinderContainer}>
          <Animated.View
            style={[
              styles.reticle,
              reticleStyle,
              {
                borderColor: guideColor,
                transform: [{ scale: pulseAnim }],
              },
            ]}
            testID="camera-reticle"
          >
            <View style={[styles.cornerBracket, styles.bracketTopLeft, { borderColor: guideColor }]} />
            <View
              style={[styles.cornerBracket, styles.bracketTopRight, { borderColor: guideColor }]}
            />
            <View
              style={[styles.cornerBracket, styles.bracketBottomLeft, { borderColor: guideColor }]}
            />
            <View
              style={[styles.cornerBracket, styles.bracketBottomRight, { borderColor: guideColor }]}
            />
          </Animated.View>

          {step === 'reverse' && stagedCaptures.obverseUri && (
            <View style={styles.obverseRefCard} testID="obverse-thumbnail-ref">
              <Image source={{ uri: stagedCaptures.obverseUri }} style={styles.obverseRefThumb} />
              <View style={styles.obverseRefBadge}>
                <Text style={styles.obverseRefBadgeText}>Front Captured</Text>
              </View>
            </View>
          )}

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
                accessibilityState={{ selected: zoomFactor === z.val }}
                testID={`zoom-btn-${z.label}`}
              >
                <Text style={[styles.zoomPillText, zoomFactor === z.val && styles.zoomPillTextActive]}>
                  {z.label}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          <View style={styles.guidanceBox} testID="guided-guidance-pill">
            <Text style={styles.guidanceText} accessibilityLiveRegion="polite">
              {guidanceText}
            </Text>
          </View>
        </View>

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
            accessibilityState={{ disabled: isCapturing, busy: isCapturing }}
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
    minHeight: 48,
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
  iconButtonSpacer: {
    width: 44,
    height: 44,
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
    minHeight: 44,
    minWidth: 44,
    justifyContent: 'center',
    alignItems: 'center',
    borderRadius: 22,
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
    minHeight: 44,
    minWidth: 60,
    justifyContent: 'center',
    alignItems: 'center',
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
