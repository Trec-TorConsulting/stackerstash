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
  Sparkles,
  Camera as CameraIcon,
  Image as ImageIcon,
  AlertCircle,
} from 'lucide-react-native';
import {
  advanceGuidedLock,
  createInitialGuidedLockState,
  type GuidedLockState,
  type SubjectBox,
} from '../../scan/guidedLock';
import { createGuidedAnalyzer, type GuidedAnalyzer } from '../../scan/guidedAnalyzer';
import {
  analyzeJpegBase64ToGuidedSample,
  analyzeJpegBase64ToSoftAssist,
} from '../../scan/guidedPreviewAnalysis';
import { softAssistRisingEdge } from '../../scan/softAssistReadiness';
import { api, type VisionIdentifyCandidate } from '../../services/api';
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

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** Wait until the preview still loop releases the camera (or timeout). */
async function waitForCameraIdle(isBusy: () => boolean, timeoutMs = 700): Promise<void> {
  const start = Date.now();
  while (isBusy() && Date.now() - start < timeoutMs) {
    await sleep(40);
  }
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
  /** Optional analyzer override for tests / native Vision bridge. */
  analyzer?: GuidedAnalyzer;
};

/** Fail-closed RBAC gate: only OWNER / EDITOR may capture items. */
export const GuidedScanScreen: React.FC<GuidedScanScreenProps> = (props) => {
  const { canEdit } = useWorkspacePermissions();
  if (!canEdit) return <ViewOnlyNotice />;
  return <GuidedScanCapture {...props} />;
};

const GuidedScanCapture: React.FC<GuidedScanScreenProps> = ({
  navigation,
  route,
  analyzer: analyzerOverride,
}) => {
  const { width: SCREEN_WIDTH, height: SCREEN_HEIGHT } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const isFocused = useIsFocused();
  const [permission, requestPermission] = useCameraPermissions();
  const [torch, setTorch] = useState(false);
  const [zoomFactor, setZoomFactor] = useState(0); // 0 = 1x, 0.2 = 2x, 0.4 = 3x
  /** Display-only reticle geometry; capture/lock read shapeModeRef to avoid remount churn. */
  const [shapeMode, setShapeMode] = useState<ScanShapeMode>('coin');
  const [step, setStep] = useState<'obverse' | 'reverse'>('obverse');
  const [stagedCaptures, setStagedCaptures] = useState<StagedCapture>({
    obverseUri: null,
    reverseUri: null,
  });
  const [isCapturing, setIsCapturing] = useState(false);
  const [autoSnapEnabled, setAutoSnapEnabled] = useState(false); // Opt-in
  const [stabilityProgress, setStabilityProgress] = useState(0);
  const [guidanceText, setGuidanceText] = useState('Hold camera directly above the item');
  const [suggestTorch, setSuggestTorch] = useState(false);
  const [overlayBox, setOverlayBox] = useState<SubjectBox | null>(null);
  const [lockReady, setLockReady] = useState(false);
  const [softAssistReady, setSoftAssistReady] = useState(false);
  const [liveIdentifyChip, setLiveIdentifyChip] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const cameraRef = useRef<CameraView>(null);
  const pulseAnim = useRef(new Animated.Value(1)).current;
  const lockStateRef = useRef<GuidedLockState>(createInitialGuidedLockState());
  /** Pauses preview stills; may be set by Guided lock before handleCapture runs. */
  const captureInFlightRef = useRef(false);
  /** True for the full shutter/auto-snap session (prevents re-entry). */
  const capturingSessionRef = useRef(false);
  /** True while soft-assist / Guided preview owns takePictureAsync. */
  const cameraBusyRef = useRef(false);
  const handleCaptureRef = useRef<() => Promise<void>>(async () => undefined);
  const shapeModeRef = useRef<ScanShapeMode>('coin');
  const stepRef = useRef(step);
  stepRef.current = step;
  const stagedCapturesRef = useRef(stagedCaptures);
  stagedCapturesRef.current = stagedCaptures;
  /** Normalized obverse URI ready for IntakeReview (may lag the staged preview URI). */
  const normalizedObverseRef = useRef<string | null>(null);
  const analyzerRef = useRef<GuidedAnalyzer | null>(null);
  const softAssistReadyRef = useRef(false);
  const onGreenSteadyRef = useRef(0);
  const onGreenBusyRef = useRef(false);
  const identifySessionRef = useRef<{
    obverse?: VisionIdentifyCandidate;
    reverse?: VisionIdentifyCandidate;
  }>({});
  const resetToken = route?.params?.resetToken;
  const hasAutoRequestedRef = useRef(false);

  const syncAutoShape = useCallback((next: ScanShapeMode) => {
    if (shapeModeRef.current === next) return;
    shapeModeRef.current = next;
    setShapeMode(next);
  }, []);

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

  // When screen loses focus, disable auto-snap and reset progress
  useEffect(() => {
    if (!isFocused) {
      setAutoSnapEnabled(false);
      setStabilityProgress(0);
      setGuidanceText('Hold camera directly above the item');
      setSuggestTorch(false);
      setOverlayBox(null);
      setLockReady(false);
      lockStateRef.current = createInitialGuidedLockState();
      setErrorMessage(null);
    }
  }, [isFocused]);

  // Scan tab press / post-save navigates here with a fresh resetToken
  useEffect(() => {
    if (resetToken == null) return;
    setStep('obverse');
    setStabilityProgress(0);
    setGuidanceText('Hold camera directly above the item');
    setSuggestTorch(false);
    setOverlayBox(null);
    setLockReady(false);
    lockStateRef.current = createInitialGuidedLockState();
    shapeModeRef.current = 'coin';
    setShapeMode('coin');
    normalizedObverseRef.current = null;
    setStagedCaptures({ obverseUri: null, reverseUri: null });
    setAutoSnapEnabled(false);
    setIsCapturing(false);
    captureInFlightRef.current = false;
    capturingSessionRef.current = false;
    setErrorMessage(null);
  }, [resetToken]);

  // Auto-request camera permission once if undetermined and can ask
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

  // Soft-assist (always-on): green reticle + rising-edge haptic without requiring Guided autosnap.
  // Cadence is intentionally slower than Guided preview so the shutter is rarely blocked.
  useEffect(() => {
    if (!permission?.granted || !isFocused || isCapturing || analyzerOverride) {
      if (!isFocused) {
        setSoftAssistReady(false);
        softAssistReadyRef.current = false;
      }
      return;
    }

    let cancelled = false;
    let prevLuma: Float32Array | null = null;
    const timer = setInterval(() => {
      if (
        cancelled ||
        cameraBusyRef.current ||
        captureInFlightRef.current ||
        !cameraRef.current
      ) {
        return;
      }
      // When Guided autosnap owns the still loop, soft-assist rides those samples via lockReady.
      if (autoSnapEnabled) return;
      cameraBusyRef.current = true;
      void (async () => {
        try {
          const photo = await cameraRef.current?.takePictureAsync({
            quality: 0.15,
            base64: true,
            shutterSound: false,
            skipProcessing: true,
          });
          if (cancelled || captureInFlightRef.current || !photo?.base64) return;
          const { readiness, metrics, luma } = analyzeJpegBase64ToSoftAssist(
            photo.base64,
            prevLuma
          );
          prevLuma = luma;
          syncAutoShape(metrics.hasSubject ? metrics.detectedShape : 'coin');
          setSoftAssistReady(readiness.ready);
          if (softAssistRisingEdge(softAssistReadyRef.current, readiness.ready)) {
            try {
              await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
            } catch {
              // Haptics optional on simulators / restricted devices
            }
          }
          softAssistReadyRef.current = readiness.ready;

          // On-green identify: steady ready window → downscaled still identify.
          // Never blocks shutter; optional candidate chip only.
          if (readiness.ready) {
            onGreenSteadyRef.current += 1;
          } else {
            onGreenSteadyRef.current = 0;
          }
          if (
            onGreenSteadyRef.current >= 2 &&
            !onGreenBusyRef.current &&
            photo.uri &&
            !captureInFlightRef.current
          ) {
            onGreenBusyRef.current = true;
            onGreenSteadyRef.current = 0;
            void (async () => {
              try {
                const res = await api.identifyImages([photo.uri!], 'camera');
                if (captureInFlightRef.current) return;
                const candidate =
                  res.candidate ||
                  (res.candidates && res.candidates[0]) ||
                  undefined;
                if (candidate) {
                  const face = stepRef.current === 'reverse' ? 'reverse' : 'obverse';
                  identifySessionRef.current = {
                    ...identifySessionRef.current,
                    [face]: candidate,
                  };
                  const label =
                    candidate.title ||
                    candidate.name ||
                    candidate.taxonomy_path ||
                    res.taxonomy_path ||
                    'Match found';
                  setLiveIdentifyChip(String(label));
                }
              } catch {
                // Soft-fail: identify is assistive only
              } finally {
                onGreenBusyRef.current = false;
              }
            })();
          }
        } catch {
          // Soft-assist still failed — decay to not-ready
          if (!cancelled) {
            setSoftAssistReady(false);
            softAssistReadyRef.current = false;
            onGreenSteadyRef.current = 0;
          }
        } finally {
          cameraBusyRef.current = false;
        }
      })();
    }, 900);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [
    permission?.granted,
    isFocused,
    isCapturing,
    autoSnapEnabled,
    analyzerOverride,
    syncAutoShape,
  ]);

  // Subject-aware Guided lock: analyzer samples drive progress (never blind timers)
  useEffect(() => {
    if (!autoSnapEnabled || isCapturing || !permission?.granted || !isFocused) {
      setStabilityProgress(0);
      setOverlayBox(null);
      setLockReady(false);
      lockStateRef.current = createInitialGuidedLockState();
      if (!autoSnapEnabled) {
        setGuidanceText(
          step === 'reverse'
            ? 'Flip item over • Tap shutter or Skip Back'
            : 'Hold camera directly above the item'
        );
        setSuggestTorch(false);
      }
      analyzerRef.current?.stop();
      return;
    }

    // Default path: passive analyzer fed by silent low-res stills (JS prototype).
    // Tests / Vision bridge pass analyzerOverride and drive samples themselves.
    const analyzer =
      analyzerOverride ?? createGuidedAnalyzer({ passive: true, logSamples: true });
    analyzerRef.current = analyzer;
    lockStateRef.current = createInitialGuidedLockState();

    const unsubscribe = analyzer.subscribe((sample) => {
      if (captureInFlightRef.current) return;
      const next = advanceGuidedLock(lockStateRef.current, sample, shapeModeRef.current);
      lockStateRef.current = next;
      setStabilityProgress(next.progress);
      setGuidanceText(next.guidance);
      setSuggestTorch(next.suggestTorch);
      setOverlayBox(next.smoothedBox);
      setLockReady(next.lockReady);
      if (next.completed) {
        captureInFlightRef.current = true;
        void handleCaptureRef.current();
      }
    });

    analyzer.start();

    let cancelled = false;
    let previewBusy = false;
    let prevLuma: Float32Array | null = null;
    let previewTimer: ReturnType<typeof setInterval> | null = null;

    if (!analyzerOverride) {
      previewTimer = setInterval(() => {
        if (
          cancelled ||
          previewBusy ||
          cameraBusyRef.current ||
          captureInFlightRef.current ||
          !cameraRef.current
        ) {
          return;
        }
        previewBusy = true;
        cameraBusyRef.current = true;
        void (async () => {
          try {
            const photo = await cameraRef.current?.takePictureAsync({
              quality: 0.15,
              base64: true,
              shutterSound: false,
              skipProcessing: true,
            });
            if (cancelled || captureInFlightRef.current || !photo?.base64) return;
            const { sample, luma, effectiveMode } = analyzeJpegBase64ToGuidedSample(
              photo.base64,
              shapeModeRef.current,
              prevLuma
            );
            prevLuma = luma;
            syncAutoShape(effectiveMode);
            analyzer.pushSample(sample);
          } catch {
            // Preview still failed — push empty so lock decays instead of stalling
            if (!cancelled) {
              analyzer.pushSample({
                timestampMs: Date.now(),
                box: null,
                shapeConfidence: 0,
                sharpness: 0,
                luma: 0.5,
                glareFraction: 0,
              });
            }
          } finally {
            previewBusy = false;
            cameraBusyRef.current = false;
          }
        })();
      }, 650);
    }

    return () => {
      cancelled = true;
      if (previewTimer) clearInterval(previewTimer);
      unsubscribe();
      analyzer.stop();
      if (analyzerRef.current === analyzer) {
        analyzerRef.current = null;
      }
    };
  }, [
    step,
    autoSnapEnabled,
    isCapturing,
    permission?.granted,
    isFocused,
    analyzerOverride,
    syncAutoShape,
  ]);

  const handleCapture = useCallback(async () => {
    // Session ref only — captureInFlightRef may already be true from Guided auto-snap.
    if (capturingSessionRef.current || !permission?.granted) return;
    capturingSessionRef.current = true;
    captureInFlightRef.current = true;
    setIsCapturing(true);
    setErrorMessage(null);

    try {
      // Fire-and-forget — don't block the shutter on haptics (mocks may return void).
      void Promise.resolve(
        Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium)
      ).catch(() => undefined);

      // Let an in-flight soft-assist / Guided still finish so shutter isn't queued behind it.
      await waitForCameraIdle(() => cameraBusyRef.current, 700);

      let rawPhotoUri: string | null = null;
      if (cameraRef.current) {
        // skipProcessing: true — native post-processing is the main shutter lag;
        // backend ImageOps.exif_transpose + normalizeImage handle orientation/size.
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
        // Advance Front→Back immediately with the raw still; normalize in the background.
        normalizedObverseRef.current = null;
        setStagedCaptures((prev) => ({ ...prev, obverseUri: rawPhotoUri }));
        setStep('reverse');
        setStabilityProgress(0);
        lockStateRef.current = createInitialGuidedLockState();
        setOverlayBox(null);
        setLockReady(false);
        setSoftAssistReady(false);
        softAssistReadyRef.current = false;

        const capturedUri = rawPhotoUri;
        void normalizeImage(capturedUri)
          .then((normalizedUri) => {
            normalizedObverseRef.current = normalizedUri;
            setStagedCaptures((prev) =>
              prev.obverseUri === capturedUri
                ? { ...prev, obverseUri: normalizedUri }
                : prev
            );
          })
          .catch((err) => {
            console.warn('Obverse normalize deferred failed:', err);
            normalizedObverseRef.current = capturedUri;
          });
      } else {
        // Reverse → Intake: normalize reverse (and obverse if bg normalize still pending).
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
        setAutoSnapEnabled(false);
        setStabilityProgress(0);
        lockStateRef.current = createInitialGuidedLockState();
        setOverlayBox(null);
        setLockReady(false);
        setStep('obverse');
        setStagedCaptures({ obverseUri: null, reverseUri: null });
        normalizedObverseRef.current = null;

        navigation.navigate('IntakeReview', {
          captures: finalCaptures,
          shapeMode: shapeModeRef.current,
          identifySession: identifySessionRef.current,
        });
        identifySessionRef.current = {};
        setLiveIdentifyChip(null);
      }
    } catch (err: any) {
      console.warn('Capture error:', err);
      setErrorMessage('Camera capture was interrupted. Tap shutter again or pick from gallery.');
      await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning);
    } finally {
      setIsCapturing(false);
      captureInFlightRef.current = false;
      capturingSessionRef.current = false;
    }
  }, [permission?.granted, navigation]);

  handleCaptureRef.current = handleCapture;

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
            shapeMode: shapeModeRef.current,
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
              shapeMode: shapeModeRef.current,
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
      shapeMode: shapeModeRef.current,
    });
  };

  const handleResetFlow = () => {
    setStep('obverse');
    setStabilityProgress(0);
    setStagedCaptures({ obverseUri: null, reverseUri: null });
    normalizedObverseRef.current = null;
    setAutoSnapEnabled(false);
    setIsCapturing(false);
    captureInFlightRef.current = false;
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

  // Reticle geometry follows auto-derived shape (coin default when undetected)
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

  const guideReady = softAssistReady || lockReady || stabilityProgress > 0.7;
  const guideColor = guideReady ? '#10B981' : '#F59E0B';

  return (
    <View style={styles.container}>
      <StatusBar barStyle="light-content" />
      {/* Keep CameraView mounted across Front↔Back; only hide when leaving the tab. */}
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
            accessibilityState={{ selected: autoSnapEnabled }}
            testID="toggle-autosnap-btn"
          >
            <Sparkles color={autoSnapEnabled ? '#10B981' : '#94A3B8'} size={22} />
          </TouchableOpacity>
        </View>

        {/* Error Notification Toast */}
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

        {liveIdentifyChip && (
          <View style={styles.liveIdentifyChip} testID="on-green-identify-chip">
            <Sparkles color="#10B981" size={14} />
            <Text style={styles.liveIdentifyChipText} numberOfLines={1}>
              {liveIdentifyChip}
            </Text>
          </View>
        )}

        {/* Viewfinder Target Reticle with Corner Brackets */}
        <View style={styles.viewfinderContainer}>
          <Animated.View
            style={[
              styles.reticle,
              getReticleStyle(),
              {
                borderColor: guideColor,
                transform: [{ scale: pulseAnim }],
              },
            ]}
            testID="camera-reticle"
            accessibilityState={{ selected: softAssistReady || lockReady }}
          >
            {/* Corner brackets match reticle amber→green so ready is obvious */}
            <View style={[styles.cornerBracket, styles.bracketTopLeft, { borderColor: guideColor }]} />
            <View style={[styles.cornerBracket, styles.bracketTopRight, { borderColor: guideColor }]} />
            <View style={[styles.cornerBracket, styles.bracketBottomLeft, { borderColor: guideColor }]} />
            <View style={[styles.cornerBracket, styles.bracketBottomRight, { borderColor: guideColor }]} />
          </Animated.View>

          {/* Live subject overlay (amber → green); hidden when no subject */}
          {autoSnapEnabled && overlayBox ? (
            <View
              pointerEvents="none"
              testID="subject-overlay"
              style={[
                styles.subjectOverlay,
                {
                  left: overlayBox.x * SCREEN_WIDTH,
                  top: overlayBox.y * SCREEN_HEIGHT * 0.55 + SCREEN_HEIGHT * 0.12,
                  width: overlayBox.width * SCREEN_WIDTH,
                  height: overlayBox.height * SCREEN_WIDTH * (shapeMode === 'coin' ? 1 : 1.35),
                  borderColor: lockReady ? '#10B981' : '#F59E0B',
                  borderRadius:
                    shapeMode === 'coin'
                      ? Math.min(overlayBox.width, overlayBox.height) * SCREEN_WIDTH * 0.5
                      : 10,
                },
              ]}
            />
          ) : null}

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
                accessibilityState={{ selected: zoomFactor === z.val }}
                testID={`zoom-btn-${z.label}`}
              >
                <Text style={[styles.zoomPillText, zoomFactor === z.val && styles.zoomPillTextActive]}>
                  {z.label}
                </Text>
              </TouchableOpacity>
            ))}
          </View>

          {/* Stability Guidance Pill — countdown copy only while lock-ready */}
          <View style={styles.guidanceBox} testID="guided-guidance-pill">
            <Text style={styles.guidanceText} accessibilityLiveRegion="polite">
              {guidanceText}
            </Text>
          </View>
          {autoSnapEnabled && suggestTorch && !torch ? (
            <TouchableOpacity
              style={styles.torchHint}
              onPress={() => setTorch(true)}
              testID="torch-suggestion-pill"
              accessibilityRole="button"
              accessibilityLabel="Enable torch"
            >
              <Zap color="#0B0F19" size={14} />
              <Text style={styles.torchHintText}>Too dark — tap to enable torch</Text>
            </TouchableOpacity>
          ) : null}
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
  liveIdentifyChip: {
    alignSelf: 'center',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    maxWidth: '88%',
    marginTop: 8,
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 999,
    backgroundColor: 'rgba(6, 78, 59, 0.92)',
    borderWidth: 1,
    borderColor: 'rgba(16, 185, 129, 0.55)',
  },
  liveIdentifyChipText: {
    color: '#A7F3D0',
    fontSize: 12,
    fontWeight: '600',
    flexShrink: 1,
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
  subjectOverlay: {
    position: 'absolute',
    borderWidth: 2.5,
    backgroundColor: 'transparent',
  },
  torchHint: {
    marginTop: 10,
    alignSelf: 'center',
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: '#F59E0B',
    paddingHorizontal: 12,
    minHeight: 44,
    borderRadius: 8,
  },
  torchHintText: {
    color: '#0B0F19',
    fontSize: 12,
    fontWeight: '700',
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
