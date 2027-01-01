import React, { useState, useRef, useEffect, useCallback } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  useWindowDimensions,
  StatusBar,
  Linking,
  ActivityIndicator,
  Image,
  Animated,
} from 'react-native';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import { useCameraPermission } from 'react-native-vision-camera';
import {
  nearestZoomPreset,
  recommendOpticalZoom,
  type OpticalZoom,
} from '../../scan/assist/captureZoom';
import {
  advanceGuidedLock,
  createInitialGuidedLockState,
  DEFAULT_GUIDED_LOCK_CONFIG,
  subjectLeavesFrame,
  type GuidedLockConfig,
  type ScanShapeMode,
  type SubjectBox,
} from '../../scan/assist/guidedLock';
import { subscribeLiveFrames } from '../../scan/assist/liveFrameBridge';
import {
  GuidedFrameCamera,
  type GuidedCameraHandle,
  type StillFlashMode,
} from '../../scan/camera/GuidedFrameCamera';
import { ANALYSIS_FRAME_ASPECT, mapFrameBoxToView } from '../../scan/camera/previewMapping';
import { useIsFocused } from '@react-navigation/native';
import * as Haptics from 'expo-haptics';
import * as ImagePicker from 'expo-image-picker';
import {
  Zap,
  ZapOff,
  RotateCcw,
  Camera as CameraIcon,
  Image as ImageIcon,
  AlertCircle,
} from 'lucide-react-native';
import { registerTempFile } from '../../services/storage';
import { normalizeImage } from '../../scan/normalizeImage';
import { capturesAreSameSide } from '../../scan/sideDifference';
import { useWorkspacePermissions } from '../../hooks/useWorkspacePermissions';
import { ViewOnlyNotice } from '../../components/ViewOnlyNotice';
import { useCameraLevel } from '../../hooks/useCameraLevel';
import { parseSlabBarcode, type ParsedSlabBarcode } from '../../lib/certPatterns';
import { isNfcSupported, scanNfcTag } from '../../services/nativeNfc';

export type { ScanShapeMode };

export interface StagedCapture {
  obverseUri: string | null;
  reverseUri: string | null;
}

type CaptureScreenProps = {
  navigation: any;
  route?: any;
  /** @deprecated Kept for test API compat; live still-sampling / autosnap removed. */
  analyzer?: unknown;
};

/** Time to turn the item over before the back photo can arm. */
const REVERSE_ARM_MS = 4000;
/** Front lock config tuned for portrait iPhone 4:3 crop where a framed item is ~4–8% of full 4:3 area. */
const FRONT_LOCK_CONFIG: GuidedLockConfig = {
  ...DEFAULT_GUIDED_LOCK_CONFIG,
  fillMin: 0.04,
  sharpnessMin: 0.26,
};
/** Back needs a bit longer than the front so a flipping hand does not auto-snap. */
const REVERSE_LOCK_CONFIG: GuidedLockConfig = {
  ...DEFAULT_GUIDED_LOCK_CONFIG,
  lockReadyMs: 400,
  softFailTolerance: 6,
  maxCenterDelta: 0.18,
  minIoU: 0.28,
  sharpnessMin: 0.26,
  fillMin: 0.04,
};
/**
 * Locked AF on a steady front shot is quick. Cap it anyway so a hunting lens
 * cannot hold the shutter. The back skips this pass — continuous AF already
 * ran while the guide turned green, and a new lock there waits 10–20s.
 */
const FOCUS_BEFORE_SHUTTER_MS = 400;
/** Same-side compare resizes both stills. A slow decode must not hold the shutter. */
const SAME_SIDE_CHECK_MS = 1500;
const PRESENCE_SHOW_STREAK = 2;
const PRESENCE_HIDE_STREAK = 3;
const SHAPE_HOLD_FRAMES = 4;
const GUIDANCE_HOLD_MS = 700;
const AUTO_ZOOM_IN_DWELL = 6;
const AUTO_ZOOM_OUT_DWELL = 4;
const COLOR_SEARCHING = '#E2E8F0';
const COLOR_ALIGNING = '#F59E0B';
const COLOR_LOCKED = '#22C55E';

function withTimeout<T>(work: Promise<T>, ms: number, fallback: T): Promise<T> {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (value: T) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve(value);
    };
    const timer = setTimeout(() => finish(fallback), ms);
    work.then(
      (value) => finish(value),
      () => finish(fallback),
    );
  });
}

/** Fail-closed RBAC gate: only OWNER / EDITOR may capture items. */
export const CaptureScreen: React.FC<CaptureScreenProps> = (props) => {
  const { canEdit } = useWorkspacePermissions();
  if (!canEdit) return <ViewOnlyNotice />;
  return <CaptureSession {...props} />;
};

/**
 * Capture: Vision Camera frame stream drives subject overlay, soft-assist, and
 * subject-gated auto-snap. The shutter still takes one high-resolution photo.
 */
const CaptureSession: React.FC<CaptureScreenProps> = ({ navigation, route }) => {
  const { width: SCREEN_WIDTH, height: SCREEN_HEIGHT } = useWindowDimensions();
  const insets = useSafeAreaInsets();
  const isFocused = useIsFocused();
  const cameraPermission = useCameraPermission();
  const permission = {
    granted: cameraPermission.hasPermission,
    canAskAgain: cameraPermission.canRequestPermission,
  };
  const requestPermission = cameraPermission.requestPermission;
  const [torch, setTorch] = useState(false);
  const [suggestTorch, setSuggestTorch] = useState(false);
  const [autoTorch, setAutoTorch] = useState(false);
  const [flashMode, setFlashMode] = useState<StillFlashMode>('off');
  const [opticalZoom, setOpticalZoom] = useState(1);
  const [step, setStep] = useState<'obverse' | 'reverse'>('obverse');
  const [stagedCaptures, setStagedCaptures] = useState<StagedCapture>({
    obverseUri: null,
    reverseUri: null,
  });
  const [isCapturing, setIsCapturing] = useState(false);
  const [guidanceText, setGuidanceText] = useState('Hold camera directly above the item');
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [autoSnap, setAutoSnap] = useState(true);
  const [overlay, setOverlay] = useState<SubjectBox | null>(null);
  const [guideColor, setGuideColor] = useState(COLOR_SEARCHING);
  const [lockProgress, setLockProgress] = useState(0);
  const [detectedShape, setDetectedShape] = useState<ScanShapeMode>('coin');
  const [frameAspect, setFrameAspect] = useState(ANALYSIS_FRAME_ASPECT);
  const [detectedCert, setDetectedCert] = useState<ParsedSlabBarcode | null>(null);
  const detectedCertRef = useRef<ParsedSlabBarcode | null>(null);
  detectedCertRef.current = detectedCert;
  const cameraLevel = useCameraLevel(isFocused);
  const nfcSupported = isNfcSupported();

  const handleBarcodeScanned = useCallback((rawValue: string) => {
    const parsed = parseSlabBarcode(rawValue, 'SLAB');
    if (!parsed) return;
    if (detectedCertRef.current?.cert_number === parsed.cert_number) return;
    setDetectedCert(parsed);
    void Promise.resolve(
      Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success),
    ).catch(() => undefined);
    // Opportunistically refine via canonical backend parser when online.
    void (async () => {
      try {
        const { api } = await import('../../services/api');
        if (typeof api.parseCode === 'function') {
          const remote = await api.parseCode(rawValue, 'SLAB');
          if (remote?.parsed && detectedCertRef.current?.cert_number === parsed.cert_number) {
            setDetectedCert(remote.parsed as ParsedSlabBarcode);
          }
        }
      } catch {
        // Keep instant local parse when offline.
      }
    })();
  }, []);

  const handleNfcSlabTap = useCallback(async () => {
    try {
      const scan = await scanNfcTag('Hold your iPhone near the NFC slab tag.');
      if (scan.parsedCert) {
        setDetectedCert(scan.parsedCert);
        void Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success).catch(() => undefined);
      } else if (scan.url) {
        setGuidanceText(`NFC tag read: ${scan.url}`);
      } else {
        setGuidanceText('NFC tag read — no slab certificate URL found.');
      }
    } catch (err: any) {
      setErrorMessage(err?.message || 'NFC scan cancelled or unavailable.');
    }
  }, []);

  const cameraRef = useRef<GuidedCameraHandle>(null);
  const frameAspectRef = useRef(ANALYSIS_FRAME_ASPECT);
  const viewSizeRef = useRef({ width: SCREEN_WIDTH, height: SCREEN_HEIGHT });
  viewSizeRef.current = { width: SCREEN_WIDTH, height: SCREEN_HEIGHT };
  const capturingSessionRef = useRef(false);
  const stepRef = useRef(step);
  stepRef.current = step;
  const stagedCapturesRef = useRef(stagedCaptures);
  stagedCapturesRef.current = stagedCaptures;
  const normalizedObverseRef = useRef<string | null>(null);
  const shapeRef = useRef<ScanShapeMode>('coin');
  const frontShapeRef = useRef<ScanShapeMode | null>(null);
  const autoSnapRef = useRef(true);
  autoSnapRef.current = autoSnap;
  const torchRef = useRef(false);
  torchRef.current = torch;
  const autoTorchRef = useRef(false);
  autoTorchRef.current = autoTorch;
  const autoTorchEnabledAtRef = useRef(0);
  const autoTorchLockedOutRef = useRef(false);
  const lockRef = useRef(createInitialGuidedLockState());
  const snapCooldownUntil = useRef(0);
  const lastFocusAt = useRef(0);
  const opticalZoomRef = useRef(1);
  const manualZoomRef = useRef(false);
  const zoomHoldRef = useRef<{ target: OpticalZoom | null; count: number }>({
    target: null,
    count: 0,
  });
  const zoomRampToken = useRef(0);
  const zoomRampingUntil = useRef(0);
  const zoomGuidanceUntil = useRef(0);
  const focusPointRef = useRef<{ x: number; y: number } | null>(null);
  const wasLockReady = useRef(false);
  const presenceStreakRef = useRef(0);
  const missStreakRef = useRef(0);
  const shapeStreakRef = useRef<{ shape: ScanShapeMode; count: number }>({
    shape: 'coin',
    count: 0,
  });
  const lastGuidanceRef = useRef<{ text: string; at: number }>({
    text: 'Hold camera directly above the item',
    at: 0,
  });
  const overlayAnimX = useRef(new Animated.Value(0)).current;
  const overlayAnimY = useRef(new Animated.Value(0)).current;
  const overlayAnimW = useRef(new Animated.Value(0)).current;
  const overlayAnimH = useRef(new Animated.Value(0)).current;
  const overlayAnimInitRef = useRef(false);
  const handleCaptureRef = useRef<() => Promise<void>>(async () => undefined);
  const resetToken = route?.params?.resetToken;
  const hasAutoRequestedRef = useRef(false);

  const setGuidanceDebounced = useCallback((text: string, immediate = false) => {
    const now = Date.now();
    if (text === lastGuidanceRef.current.text) return;
    if (!immediate && now - lastGuidanceRef.current.at < GUIDANCE_HOLD_MS) return;
    lastGuidanceRef.current = { text, at: now };
    setGuidanceText(text);
  }, []);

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
    setSuggestTorch(false);
    setFlashMode('off');
    autoTorchEnabledAtRef.current = 0;
    autoTorchLockedOutRef.current = false;
    manualZoomRef.current = false;
    opticalZoomRef.current = 1;
    zoomRampToken.current += 1;
    zoomHoldRef.current = { target: null, count: 0 };
    setOpticalZoom(1);
    lockRef.current = createInitialGuidedLockState();
    setOverlay(null);
    setLockProgress(0);
    setGuideColor(COLOR_SEARCHING);
    presenceStreakRef.current = 0;
    missStreakRef.current = 0;
    overlayAnimInitRef.current = false;
    setDetectedShape('coin');
    shapeRef.current = 'coin';
    shapeStreakRef.current = { shape: 'coin', count: 0 };
    frontShapeRef.current = null;
    wasLockReady.current = false;
    lastGuidanceRef.current = { text: 'Hold camera directly above the item', at: Date.now() };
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
    lockRef.current = createInitialGuidedLockState();
    setOverlay(null);
    setLockProgress(0);
    presenceStreakRef.current = 0;
    missStreakRef.current = 0;
    overlayAnimInitRef.current = false;
    wasLockReady.current = false;
    setGuideColor(COLOR_SEARCHING);
    setSuggestTorch(false);
    autoTorchEnabledAtRef.current = 0;
    autoTorchLockedOutRef.current = false;
    // Back starts at 1x, same as the front. Inherited 2x/3x hunts focus and
    // holds the shutter long after the guide turns green.
    manualZoomRef.current = false;
    opticalZoomRef.current = 1;
    zoomRampToken.current += 1;
    zoomHoldRef.current = { target: null, count: 0 };
    zoomRampingUntil.current = 0;
    setOpticalZoom(1);
    const stepText =
      step === 'reverse'
        ? 'Flip item over • Hold steady for the back'
        : 'Hold camera directly above the item';
    setGuidanceDebounced(stepText, true);
  }, [step, setGuidanceDebounced]);

  useEffect(() => {
    return subscribeLiveFrames((sample, shape, nextOverlay, nextAspect) => {
      if (capturingSessionRef.current) return;
      if (stepRef.current === 'reverse' && Date.now() < snapCooldownUntil.current) {
        lockRef.current = createInitialGuidedLockState();
        wasLockReady.current = false;
        presenceStreakRef.current = 0;
        missStreakRef.current = 0;
        setOverlay(null);
        setLockProgress(0);
        setGuideColor(COLOR_SEARCHING);
        setGuidanceDebounced('Flip the item over, then hold it steady', false);
        return;
      }
      // Stick to the front shape on reverse so coin-cards / soft reverses do not
      // bounce coin↔card and stall Auto-Snap waiting for an exact rematch.
      // On obverse, apply shape hysteresis so border-radius doesn't flicker.
      let lockShape: ScanShapeMode;
      if (stepRef.current === 'reverse' && frontShapeRef.current) {
        lockShape = frontShapeRef.current;
      } else if (shape === shapeRef.current) {
        shapeStreakRef.current = { shape, count: 0 };
        lockShape = shape;
      } else if (
        shapeStreakRef.current.shape === shape &&
        shapeStreakRef.current.count + 1 >= SHAPE_HOLD_FRAMES
      ) {
        shapeStreakRef.current = { shape, count: 0 };
        lockShape = shape;
      } else {
        shapeStreakRef.current = {
          shape,
          count: shapeStreakRef.current.shape === shape ? shapeStreakRef.current.count + 1 : 1,
        };
        lockShape = shapeRef.current;
      }
      shapeRef.current = lockShape;
      setDetectedShape(lockShape);
      const aspect = nextAspect && nextAspect > 0 ? nextAspect : ANALYSIS_FRAME_ASPECT;
      if (aspect !== frameAspectRef.current) {
        frameAspectRef.current = aspect;
        setFrameAspect(aspect);
      }
      const lockConfig = stepRef.current === 'reverse' ? REVERSE_LOCK_CONFIG : FRONT_LOCK_CONFIG;
      const next = advanceGuidedLock(lockRef.current, sample, lockShape, lockConfig);
      const holdReady = next.completed && !autoSnapRef.current;
      lockRef.current = holdReady
        ? { ...next, completed: false, progress: 0.9, lockReady: true }
        : next.completed
          ? createInitialGuidedLockState()
          : next;
      const candidateOverlay = next.smoothedPreviewBox ?? nextOverlay;
      const clipped =
        Boolean(sample.edgeClipped) ||
        (candidateOverlay != null &&
          subjectLeavesFrame(candidateOverlay, Boolean(sample.edgeClipped)));
      if (clipped || !candidateOverlay) {
        presenceStreakRef.current = 0;
        missStreakRef.current += 1;
        if (missStreakRef.current >= PRESENCE_HIDE_STREAK) {
          setOverlay(null);
        }
      } else {
        missStreakRef.current = 0;
        presenceStreakRef.current += 1;
        if (presenceStreakRef.current >= PRESENCE_SHOW_STREAK) {
          setOverlay(candidateOverlay);
        }
      }
      const progressVal = holdReady ? 0.9 : next.completed ? 1 : next.progress;
      setLockProgress(progressVal);
      // 3-state color progression: Searching -> Aligning (Amber) -> Locked (Green).
      setGuideColor(
        next.lockReady || next.completed
          ? COLOR_LOCKED
          : progressVal > 0
            ? COLOR_ALIGNING
            : COLOR_SEARCHING,
      );
      setSuggestTorch(next.suggestTorch && !torchRef.current);

      // Auto-Torch assist with anti-oscillation glare backoff
      if (
        autoTorchRef.current &&
        next.suggestTorch &&
        !torchRef.current &&
        !autoTorchLockedOutRef.current
      ) {
        torchRef.current = true;
        autoTorchEnabledAtRef.current = Date.now();
        setTorch(true);
        setSuggestTorch(false);
      } else if (
        autoTorchEnabledAtRef.current > 0 &&
        torchRef.current &&
        Date.now() - autoTorchEnabledAtRef.current <= 1500 &&
        (sample.hotspotFraction ?? 0) >= 0.08
      ) {
        torchRef.current = false;
        autoTorchEnabledAtRef.current = 0;
        autoTorchLockedOutRef.current = true;
        setTorch(false);
        setGuidanceDebounced('Torch caused glare — use angled room light', true);
      } else if (Date.now() >= zoomGuidanceUntil.current && next.guidance) {
        const urgent = Boolean(next.lockReady || next.completed || holdReady || next.suggestTorch);
        setGuidanceDebounced(next.guidance, urgent);
      }
      // Require full lock completion on reverse as well so a brief green flicker
      // during a flip does not fire the shutter prematurely.
      const reverseDone = stepRef.current === 'reverse' && next.completed;
      const frontDone = stepRef.current !== 'reverse' && next.completed;
      const aboutToSnap =
        (reverseDone || frontDone) &&
        autoSnapRef.current &&
        Date.now() >= snapCooldownUntil.current;
      // A zoom ramp on this same frame arms a cooldown and drops the lock,
      // so a green back sits there instead of taking the photo.
      if (!aboutToSnap) applyAutoZoom(sample);
      if ((next.lockReady || holdReady) && !wasLockReady.current) {
        void Promise.resolve(
          Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success),
        ).catch(() => undefined);
      }
      wasLockReady.current = next.lockReady || holdReady;
      if (Date.now() - lastFocusAt.current > 700) {
        lastFocusAt.current = Date.now();
        const view = viewSizeRef.current;
        // A box cut by the frame is usually the table edge, not the coin in
        // the brackets. Focus the bracket center so the lens can sharpen it.
        const trustOverlay = Boolean(nextOverlay) && next.gates.framing && !sample.edgeClipped;
        let cx = 0.5;
        let cy = 0.5;
        if (trustOverlay && nextOverlay) {
          const mapped = mapFrameBoxToView(nextOverlay, view.width, view.height, frameAspectRef.current);
          cx = (mapped.x + mapped.width / 2) / Math.max(1, view.width);
          cy = (mapped.y + mapped.height / 2) / Math.max(1, view.height);
        }
        focusPointRef.current = { x: cx, y: cy };
        void Promise.resolve(cameraRef.current?.focusToNormalized(cx, cy)).catch(() => undefined);
      }
      if (aboutToSnap) {
        void handleCaptureRef.current();
      }
    });
  }, []);

  const applyAutoZoom = (sample: Parameters<typeof recommendOpticalZoom>[1]) => {
    if (manualZoomRef.current || capturingSessionRef.current) return;
    if (Date.now() < zoomRampingUntil.current) return;
    // Never interrupt a user who is already steadying toward a lock.
    if (lockRef.current.lockReady || lockRef.current.progress > 0.25) {
      return;
    }
    const current = nearestZoomPreset(opticalZoomRef.current);
    const nextZoom = recommendOpticalZoom(current, sample);
    if (nextZoom == null || nextZoom === current) {
      zoomHoldRef.current = { target: null, count: 0 };
      return;
    }
    if (zoomHoldRef.current.target !== nextZoom) {
      zoomHoldRef.current = { target: nextZoom, count: 1 };
      return;
    }
    zoomHoldRef.current.count += 1;
    const need = nextZoom < current ? AUTO_ZOOM_OUT_DWELL : AUTO_ZOOM_IN_DWELL;
    if (zoomHoldRef.current.count < need) return;
    zoomHoldRef.current = { target: null, count: 0 };
    beginZoomRamp(current, nextZoom);
  };

  const beginZoomRamp = (from: number, to: OpticalZoom) => {
    const token = ++zoomRampToken.current;
    zoomRampingUntil.current = Date.now() + 280;
    // Soften lock during zoom instead of wiping it — avoids the "touchy" feel
    // where every zoom forces the user to re-settle from zero.
    lockRef.current = {
      ...lockRef.current,
      progress: Math.min(lockRef.current.progress, 0.35),
      lockReady: false,
      completed: false,
      softFailStreak: 0,
    };
    wasLockReady.current = false;
    snapCooldownUntil.current = Date.now() + 450;
    zoomGuidanceUntil.current = Date.now() + 700;
    setGuidanceText(to > from ? 'Zooming in — hold steady' : 'Zooming out to fit the item');
    const steps = 3;
    for (let i = 1; i <= steps; i += 1) {
      setTimeout(() => {
        if (token !== zoomRampToken.current) return;
        const value = i === steps ? to : from + ((to - from) * i) / steps;
        opticalZoomRef.current = value;
        setOpticalZoom(value);
      }, i * 70);
    }
  };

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
        const point = focusPointRef.current;
        // Lock focus/exposure on both obverse and reverse shots before firing shutter
        // so flipping the coin does not snap before AF settles.
        if (point) {
          await withTimeout(
            cameraRef.current.focusToNormalized(point.x, point.y, 'lock').catch(() => undefined),
            FOCUS_BEFORE_SHUTTER_MS,
            undefined,
          );
        }
        const photo = await cameraRef.current.takePictureAsync();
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
        snapCooldownUntil.current = Date.now() + REVERSE_ARM_MS;
        frontShapeRef.current = shapeRef.current;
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
        // Navigate immediately — awaiting normalize here blocked the shutter ~10–30s on
        // large phone stills (and a second obverse pass when Front normalize was still running).
        const reverseUri = rawPhotoUri;
        const obverseUri =
          normalizedObverseRef.current || stagedCapturesRef.current.obverseUri || null;
        const sameSide =
          obverseUri != null &&
          (await withTimeout(
            capturesAreSameSide(obverseUri, reverseUri),
            SAME_SIDE_CHECK_MS,
            false,
          ));
        if (sameSide) {
          setErrorMessage('Flip the item. That photo matches the front.');
          setGuidanceText('Flip the item — front and back must be different');
          await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning);
          return;
        }
        const finalCaptures = {
          obverseUri,
          reverseUri,
          obversePreNormalized: Boolean(normalizedObverseRef.current),
        };
        const capturedShape = shapeRef.current;

        setStep('obverse');
        setStagedCaptures({ obverseUri: null, reverseUri: null });
        normalizedObverseRef.current = null;
        frontShapeRef.current = null;
        shapeRef.current = 'coin';
        setDetectedShape('coin');

        navigation.navigate('ScanReview', {
          captures: finalCaptures,
          shapeMode: capturedShape,
          ...(detectedCertRef.current ? { prefilledCert: detectedCertRef.current } : {}),
        });
        setDetectedCert(null);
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
  handleCaptureRef.current = handleCapture;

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
          if (await capturesAreSameSide(obverseNorm, reverseNorm)) {
            setErrorMessage('Those two photos match. Pick the front and the back.');
            return;
          }

          navigation.navigate('ScanReview', {
            captures: {
              obverseUri: obverseNorm,
              reverseUri: reverseNorm,
            },
            shapeMode: shapeRef.current,
          });
        } else {
          const singleNorm = await normalizeImage(result.assets[0].uri);
          if (step === 'obverse') {
            setStagedCaptures((prev) => ({ ...prev, obverseUri: singleNorm }));
            setStep('reverse');
          } else {
            const frontUri = stagedCaptures.obverseUri;
            if (frontUri && (await capturesAreSameSide(frontUri, singleNorm))) {
              setErrorMessage('Flip the item. That photo matches the front.');
              setGuidanceText('Flip the item — front and back must be different');
              return;
            }
            const finalCaptures = { ...stagedCaptures, reverseUri: singleNorm };
            setStep('obverse');
            setStagedCaptures({ obverseUri: null, reverseUri: null });
            navigation.navigate('ScanReview', {
              captures: finalCaptures,
              shapeMode: shapeRef.current,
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
    navigation.navigate('ScanReview', {
      captures: finalCaptures,
      shapeMode: shapeRef.current,
    });
  };

  const handleResetFlow = () => {
    setStep('obverse');
    setStagedCaptures({ obverseUri: null, reverseUri: null });
    normalizedObverseRef.current = null;
    frontShapeRef.current = null;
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
          Stacker Stash uses your camera to capture high-detail photos of coins, currency, and slabs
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

  // Anchored target reticle in the center; smoothed subject-overlay confirms
  // detection inside the viewfinder without teleporting the corner brackets.
  const searchGuideSize = SCREEN_WIDTH * 0.78;
  const mappedOverlay = overlay
    ? mapFrameBoxToView(overlay, SCREEN_WIDTH, SCREEN_HEIGHT, frameAspect)
    : null;

  useEffect(() => {
    if (!mappedOverlay) {
      overlayAnimInitRef.current = false;
      return;
    }
    const targetW = Math.max(8, mappedOverlay.width);
    const targetH = Math.max(8, mappedOverlay.height);
    if (!overlayAnimInitRef.current) {
      overlayAnimInitRef.current = true;
      overlayAnimX.setValue(mappedOverlay.x);
      overlayAnimY.setValue(mappedOverlay.y);
      overlayAnimW.setValue(targetW);
      overlayAnimH.setValue(targetH);
      return;
    }
    Animated.parallel([
      Animated.timing(overlayAnimX, { toValue: mappedOverlay.x, duration: 90, useNativeDriver: false }),
      Animated.timing(overlayAnimY, { toValue: mappedOverlay.y, duration: 90, useNativeDriver: false }),
      Animated.timing(overlayAnimW, { toValue: targetW, duration: 90, useNativeDriver: false }),
      Animated.timing(overlayAnimH, { toValue: targetH, duration: 90, useNativeDriver: false }),
    ]).start();
  }, [
    mappedOverlay?.x,
    mappedOverlay?.y,
    mappedOverlay?.width,
    mappedOverlay?.height,
    overlayAnimX,
    overlayAnimY,
    overlayAnimW,
    overlayAnimH,
  ]);

  return (
    <View style={styles.container}>
      <StatusBar barStyle="light-content" />
      {isFocused ? (
        <GuidedFrameCamera
          ref={cameraRef}
          active={isFocused}
          torch={torch}
          zoom={opticalZoom}
          flashMode={flashMode}
          onCodeScanned={handleBarcodeScanned}
        />
      ) : null}
      {mappedOverlay ? (
        <Animated.View
          pointerEvents="none"
          testID="subject-overlay"
          style={{
            position: 'absolute',
            left: overlayAnimX,
            top: overlayAnimY,
            width: overlayAnimW,
            height: overlayAnimH,
            borderRadius: detectedShape === 'coin' ? 999 : 10,
            opacity: 0,
          }}
        />
      ) : null}

      <SafeAreaView style={styles.overlay}>
        <View style={styles.topBar}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
            <TouchableOpacity
              style={[
                styles.iconButton,
                suggestTorch && !torch
                  ? { borderWidth: 2, borderColor: '#F59E0B', backgroundColor: 'rgba(245,158,11,0.22)' }
                  : null,
              ]}
              onPress={() => {
                autoTorchEnabledAtRef.current = 0;
                setTorch((on) => !on);
                setSuggestTorch(false);
              }}
              onLongPress={() => setAutoTorch((on) => !on)}
              accessibilityRole="button"
              accessibilityLabel={torch ? 'Turn off flashlight' : 'Turn on flashlight'}
              accessibilityHint={
                suggestTorch && !torch
                  ? 'Low light detected — tap to turn on flashlight'
                  : 'Long press to toggle auto-torch assist'
              }
              testID="toggle-torch-btn"
            >
              {torch ? <Zap color="#F59E0B" size={22} /> : <ZapOff color={suggestTorch ? '#F59E0B' : '#F8FAFC'} size={22} />}
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.autoSnapButton}
              onPress={() =>
                setFlashMode((m) => (m === 'off' ? 'auto' : m === 'auto' ? 'on' : 'off'))
              }
              accessibilityRole="button"
              accessibilityLabel={`Still flash mode: ${flashMode}`}
              testID="cycle-flash-btn"
            >
              <Text style={[styles.autoSnapText, flashMode !== 'off' && styles.autoSnapTextOn]}>
                {flashMode === 'off' ? 'Flash Off' : flashMode === 'auto' ? 'Flash Auto' : 'Flash On'}
              </Text>
            </TouchableOpacity>
          </View>

          <View style={styles.stepBadge}>
            <Text style={styles.stepBadgeText}>
              {step === 'obverse' ? 'STEP 1: FRONT (OBVERSE)' : 'STEP 2: BACK (REVERSE)'}
            </Text>
          </View>

          {/* Spacer mirrors torch button so the step badge stays centered */}
          <TouchableOpacity
            style={styles.autoSnapButton}
            onPress={() => setAutoSnap((on) => !on)}
            accessibilityRole="button"
            accessibilityLabel={autoSnap ? 'Auto-capture on' : 'Auto-capture off'}
            accessibilityState={{ selected: autoSnap }}
            testID="toggle-autosnap-btn"
          >
            <Text style={[styles.autoSnapText, autoSnap && styles.autoSnapTextOn]}>
              {autoSnap ? 'Auto' : 'Manual'}
            </Text>
          </TouchableOpacity>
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
          {/* Subtle outer scrim framing the centered target zone */}
          <View pointerEvents="none" style={styles.scrimOverlay}>
            <View style={styles.scrimBand} />
            <View style={{ height: searchGuideSize, flexDirection: 'row' }}>
              <View style={styles.scrimSide} />
              <View style={{ width: searchGuideSize, height: searchGuideSize }} />
              <View style={styles.scrimSide} />
            </View>
            <View style={styles.scrimBand} />
          </View>

          {cameraLevel.available && (
            <View testID="camera-level-pill" pointerEvents="none" style={styles.levelBadgeTop}>
              <Text
                style={[
                  styles.guidanceText,
                  { fontSize: 11, color: cameraLevel.isLevel ? '#6EE7B7' : '#FCD34D' },
                ]}
              >
                {cameraLevel.hint}
              </Text>
            </View>
          )}

          <View
            style={[styles.guideFrame, { width: searchGuideSize, height: searchGuideSize }]}
            testID="camera-guide-brackets"
            accessibilityState={{ selected: guideColor === COLOR_LOCKED }}
            accessibilityLabel={
              guideColor === COLOR_LOCKED
                ? 'Guide locked green'
                : lockProgress > 0
                  ? 'Guide aligning subject'
                  : 'Guide searching for subject'
            }
          >
            <View style={[styles.cornerBracket, styles.bracketTopLeft, { borderColor: guideColor }]} />
            <View style={[styles.cornerBracket, styles.bracketTopRight, { borderColor: guideColor }]} />
            <View style={[styles.cornerBracket, styles.bracketBottomLeft, { borderColor: guideColor }]} />
            <View style={[styles.cornerBracket, styles.bracketBottomRight, { borderColor: guideColor }]} />
            {lockProgress > 0 && (
              <View testID="lock-progress-bar" style={styles.lockProgressTrack}>
                <View
                  style={[
                    styles.lockProgressFill,
                    {
                      width: `${Math.min(100, Math.round(lockProgress * 100))}%`,
                      backgroundColor: guideColor,
                    },
                  ]}
                />
              </View>
            )}
          </View>

          {step === 'reverse' && stagedCaptures.obverseUri && (
            <View style={styles.obverseRefCard} testID="obverse-thumbnail-ref">
              <Image source={{ uri: stagedCaptures.obverseUri }} style={styles.obverseRefThumb} />
              <View style={styles.obverseRefBadge}>
                <Text style={styles.obverseRefBadgeText}>Front Captured</Text>
              </View>
            </View>
          )}
        </View>

        <View style={styles.bottomAssist} pointerEvents="box-none">
          {detectedCert && (
            <TouchableOpacity
              testID="live-cert-pill"
              style={[
                styles.guidanceBox,
                { borderWidth: 1, borderColor: COLOR_LOCKED, backgroundColor: 'rgba(20,83,45,0.88)' },
              ]}
              onPress={() => setDetectedCert(null)}
              accessibilityRole="button"
              accessibilityLabel={`Detected ${detectedCert.grading_service || 'slab'} cert ${detectedCert.cert_number}. Tap to dismiss.`}
            >
              <Text style={[styles.guidanceText, { color: '#BBF7D0' }]}>
                {`Slab Detected: ${detectedCert.grading_service || 'CERT'} #${detectedCert.cert_number}${detectedCert.grade ? ` · ${detectedCert.grade}` : ''}`}
              </Text>
            </TouchableOpacity>
          )}
          {nfcSupported && (
            <TouchableOpacity
              testID="nfc-slab-scan-btn"
              style={[styles.autoSnapButton, { minHeight: 36, paddingHorizontal: 14 }]}
              onPress={() => void handleNfcSlabTap()}
              accessibilityRole="button"
              accessibilityLabel="Scan NFC slab tag"
            >
              <Text style={styles.autoSnapText}>Tap NFC Slab</Text>
            </TouchableOpacity>
          )}
          <View style={[styles.guidanceBox, styles.guidancePillFixed]} testID="capture-guidance-pill">
            <Text style={styles.guidanceText} accessibilityLiveRegion="polite">
              {guidanceText}
            </Text>
          </View>
          <View style={styles.zoomControlBar} testID="zoom-control-bar">
            {([1, 2, 3] as const).map((z) => (
              <TouchableOpacity
                key={z}
                style={[styles.zoomPill, nearestZoomPreset(opticalZoom) === z && styles.zoomPillActive]}
                onPress={() => {
                  manualZoomRef.current = true;
                  zoomRampToken.current += 1;
                  zoomHoldRef.current = { target: null, count: 0 };
                  opticalZoomRef.current = z;
                  setOpticalZoom(z);
                }}
                accessibilityRole="button"
                accessibilityLabel={`Zoom ${z}x`}
                accessibilityState={{ selected: nearestZoomPreset(opticalZoom) === z }}
                testID={`zoom-btn-${z}x`}
              >
                <Text style={[styles.zoomPillText, nearestZoomPreset(opticalZoom) === z && styles.zoomPillTextActive]}>
                  {z}x
                </Text>
              </TouchableOpacity>
            ))}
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
  autoSnapButton: {
    minWidth: 64,
    minHeight: 44,
    borderRadius: 22,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: 'rgba(15, 23, 42, 0.55)',
    paddingHorizontal: 10,
  },
  autoSnapText: {
    color: '#F8FAFC',
    fontSize: 13,
    fontWeight: '700',
  },
  autoSnapTextOn: {
    color: '#22C55E',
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
  guideFrame: {
    justifyContent: 'center',
    alignItems: 'center',
    position: 'relative',
  },
  scrimOverlay: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    justifyContent: 'center',
    alignItems: 'center',
  },
  scrimBand: {
    flex: 1,
    width: '100%',
    backgroundColor: 'rgba(0, 0, 0, 0.18)',
  },
  scrimSide: {
    flex: 1,
    backgroundColor: 'rgba(0, 0, 0, 0.18)',
  },
  levelBadgeTop: {
    position: 'absolute',
    top: 10,
    alignSelf: 'center',
    backgroundColor: '#00000090',
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 12,
  },
  lockProgressTrack: {
    position: 'absolute',
    bottom: -14,
    width: '68%',
    height: 4,
    borderRadius: 2,
    backgroundColor: 'rgba(255, 255, 255, 0.18)',
    overflow: 'hidden',
  },
  lockProgressFill: {
    height: '100%',
    borderRadius: 2,
  },
  guidancePillFixed: {
    minHeight: 38,
    justifyContent: 'center',
  },
  cornerBracket: {
    position: 'absolute',
    width: 28,
    height: 28,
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
  bottomAssist: {
    alignItems: 'center',
    gap: 10,
    paddingBottom: 10,
    paddingHorizontal: 16,
  },
  zoomControlBar: {
    flexDirection: 'row',
    gap: 8,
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
    backgroundColor: '#000000B0',
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 14,
    maxWidth: '92%',
  },
  guidanceText: {
    color: '#F8FAFC',
    fontSize: 13,
    fontWeight: '600',
    textAlign: 'center',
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
