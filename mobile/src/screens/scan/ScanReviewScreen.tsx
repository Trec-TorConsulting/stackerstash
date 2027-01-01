import React, { useState, useEffect, useRef } from 'react';
import {
  View,
  Text,
  StyleSheet,
  Image,
  TouchableOpacity,
  ScrollView,
  TextInput,
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { api, ApiError, SpotCheckItem, VisionIdentifyCandidate } from '../../services/api';
import { canonicalizeClientCandidate } from '../../lib/canonicalIdentity';
import { DieMarkerOverlay } from '../../components/DieMarkerOverlay';
import { PmdTriageWizard } from '../../components/PmdTriageWizard';
import { GradingModifiersSection, type GradingModifiersValue } from '../../components/GradingModifiersSection';
import { ExperienceModeSwitcher } from '../../components/ExperienceModeSwitcher';
import { formatBeginnerCallouts, normalizeExperienceMode, type ExperienceMode } from '../../utils/experienceMode';
import {
  findSpecificDieMarkerOverlay,
  isEligibleForCoinTriage,
  routeCatalogCodeToField,
  type AttributionPatch,
} from '../../utils/attribution';
import { useAuth } from '../../context/AuthContext';
import {
  getAskBeforeByokEscalation,
  runMobileOfflinePrecheck,
} from '../../services/offlineCorpus';
import { useWorkspacePermissions } from '../../hooks/useWorkspacePermissions';
import { ViewOnlyNotice } from '../../components/ViewOnlyNotice';
import { PhotoCropModal } from '../../components/PhotoCropModal';
import { enqueueScan } from '../../services/offlineQueue';
import { isDeviceOffline } from '../../hooks/useNetworkStatus';
import { cleanupTempFile } from '../../services/storage';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { manipulateAsync, SaveFormat } from 'expo-image-manipulator';
import * as Haptics from 'expo-haptics';
import * as ImagePicker from 'expo-image-picker';
import {
  Sparkles,
  CheckCircle2,
  RotateCw,
  Crop,
  ArrowLeftRight,
  Award,
  AlertCircle,
  DollarSign,
  ChevronDown,
  ChevronUp,
} from 'lucide-react-native';
import { mergeIdentifyFaces, type FieldConflict } from '../../scan/identifyMerge';
import {
  detectTitleDenominationMismatch,
  syncFieldsFromTitle,
} from '../../scan/identityMismatch';
import { normalizeImage } from '../../scan/normalizeImage';
import { evaluateImageUriGlare } from '../../scan/assist/reviewGlare';
import {
  extractOnDeviceScanInfo,
  isNativeVisionAvailable,
  liftSubjectFromImage,
} from '../../services/nativeVision';
import { recordSuccessfulScanSave } from '../../services/storeReview';
import {
  GEIGER_SERIAL_REQUIRED_MESSAGE,
  isGeigerSilverBar,
  normalizeSerialForCompare,
} from '../../utils/barSerial';

const GRADING_SERVICES = [
  'PCGS',
  'NGC',
  'ANACS',
  'CACG',
  'ICG',
  'SEGS',
  'PMG',
  'PCGS_BANKNOTE',
  'PSA',
  'BGS',
  'CGC',
  'SGC',
  'TAG',
  'OTHER',
];
const CARD_GRADING_SERVICES = new Set(['PSA', 'BGS', 'CGC', 'SGC', 'TAG']);
const PAPER_GRADING_SERVICES = new Set(['PMG', 'PCGS_BANKNOTE']);
const INTAKE_CATEGORIES = ['COIN', 'PAPER', 'BAR', 'ROUND', 'CARD', 'SLAB', 'FLIPPER', 'OTHER'] as const;
const METAL_TYPES = ['NONE', 'GOLD', 'SILVER', 'PLATINUM', 'PALLADIUM', 'COPPER'] as const;

function normalizeIntakeCategory(raw: string | undefined | null, fallback = 'COIN'): string {
  const cat = (raw || fallback).toUpperCase().trim();
  if (cat === 'CURRENCY' || cat === 'BANKNOTE' || cat === 'NOTE' || cat === 'NOVELTY_NOTE') {
    return 'PAPER';
  }
  if (cat === 'BULLION' || cat === 'INGOT') return 'BAR';
  if ((INTAKE_CATEGORIES as readonly string[]).includes(cat)) return cat;
  return fallback;
}

/** Infer intake category from Vision taxonomy when AI returns OTHER/COIN/empty. */
function categoryFromTaxonomyOrTitle(
  taxonomyPath: string | undefined | null,
  title: string | undefined | null
): string | null {
  const tax = (taxonomyPath || '').toLowerCase();
  const titleL = (title || '').toLowerCase();
  const blob = `${tax} ${titleL}`;
  if (
    tax.startsWith('paper') ||
    tax.includes('paper currency') ||
    tax.includes('banknote') ||
    /\b(goldback|silverback|banknote|bank note|novelty .*(bill|note|currency)|mythic bucks|playboy|payboy)\b/.test(
      blob
    ) ||
    /\$\d+/.test(titleL) ||
    /\b(bill|note|currency)\b/.test(titleL)
  ) {
    return 'PAPER';
  }
  if (tax.includes('trading card') || tax.includes('/cards') || /\b(psa|bgs|cgc)\b/.test(blob)) {
    return 'CARD';
  }
  if (tax.includes('slab') || /\b(ngc|pcgs|anacs)\b/.test(blob)) {
    return 'SLAB';
  }
  if (
    tax.startsWith('bars') ||
    tax.includes('/bars') ||
    tax.includes('ingot') ||
    /\b(bar|ingot|kilo bar|minted bar)\b/.test(blob)
  ) {
    return 'BAR';
  }
  return null;
}

function initialCategoryForShapeMode(shapeMode: string | undefined): string {
  if (shapeMode === 'note') return 'PAPER';
  if (shapeMode === 'card') return 'CARD';
  if (shapeMode === 'slab') return 'SLAB';
  return 'COIN';
}

type ScanReviewProps = { route: any; navigation: any };

/** Fail-closed RBAC gate: only OWNER / EDITOR may save scanned items. */
export const ScanReviewScreen: React.FC<ScanReviewProps> = (props) => {
  const { canEdit } = useWorkspacePermissions();
  if (!canEdit) return <ViewOnlyNotice />;
  return <ScanReviewForm {...props} />;
};

const ScanReviewForm: React.FC<ScanReviewProps> = ({ route, navigation }) => {
  const { captures, shapeMode, identifySession, prefilledCert } = route.params || {};
  const queryClient = useQueryClient();
  const insets = useSafeAreaInsets();
  const { user, currentWorkspace } = useAuth();
  const [expMode, setExpMode] = useState<ExperienceMode>(() =>
    normalizeExperienceMode(user?.experience_mode),
  );
  const { data: billingStatus } = useQuery({
    queryKey: ['billing-status', currentWorkspace?.id],
    queryFn: () => api.getBillingStatus(),
  });
  const { data: credentials = [] } = useQuery({
    queryKey: ['credentials', currentWorkspace?.id],
    queryFn: () => api.getCredentials(),
  });
  const hasVisionByok = credentials.some(
    (c: { provider: string; is_configured?: boolean }) =>
      [
        'GEMINI',
        'OPENAI_API_KEY',
        'ANTHROPIC_API_KEY',
        'GROQ_API_KEY',
        'OPENROUTER_API_KEY',
        'OLLAMA_URL',
      ].includes(c.provider) && Boolean(c.is_configured)
  );
  const platformScansLimit =
    typeof billingStatus?.platform_vision_limit === 'number'
      ? billingStatus.platform_vision_limit
      : null;
  const platformScansRemaining =
    !hasVisionByok &&
    billingStatus?.platform_vision_configured &&
    billingStatus.platform_vision_enforced &&
    typeof billingStatus.platform_vision_remaining === 'number'
      ? billingStatus.platform_vision_remaining
      : null;
  const platformScansLowThreshold =
    platformScansLimit != null
      ? Math.max(2, Math.min(10, Math.floor(platformScansLimit * 0.1)))
      : 2;
  const showLowPlatformScansWarning =
    platformScansRemaining != null && platformScansRemaining <= platformScansLowThreshold;
  const [cropTarget, setCropTarget] = useState<'obverse' | 'reverse' | null>(null);

  const [obverseUri, setObverseUri] = useState<string | null>(captures?.obverseUri || null);
  const [reverseUri, setReverseUri] = useState<string | null>(captures?.reverseUri || null);
  const [glareWarningSides, setGlareWarningSides] = useState<string[]>([]);
  const [photosReady, setPhotosReady] = useState(false);
  const [photoPrepError, setPhotoPrepError] = useState<string | null>(null);
  const initialObverseRef = useRef<string | null>(captures?.obverseUri || null);
  const initialReverseRef = useRef<string | null>(captures?.reverseUri || null);
  const userTouchedPhotosRef = useRef(false);
  const normalizePromiseRef = useRef<Promise<{
    obverseUri: string | null;
    reverseUri: string | null;
  }> | null>(null);

  // Capture navigates here ASAP — bake JPEG/orientation here before identify or cutout upload.
  // Do NOT fall back to raw capture URIs on failure (skipProcessing/EXIF-raw stills mis-ID/mis-crop).
  useEffect(() => {
    let cancelled = false;
    const startObverse = initialObverseRef.current;
    const startReverse = initialReverseRef.current;
    const obverseAlreadyNormalized = Boolean((captures as any)?.obversePreNormalized);
    normalizePromiseRef.current = (async () => {
      const [nextObverse, nextReverse] = await Promise.all([
        startObverse
          ? obverseAlreadyNormalized
            ? Promise.resolve(startObverse)
            : normalizeImage(startObverse)
          : Promise.resolve(null),
        startReverse ? normalizeImage(startReverse) : Promise.resolve(null),
      ]);
      return { obverseUri: nextObverse, reverseUri: nextReverse };
    })();

    void normalizePromiseRef.current
      .then((normalized) => {
        if (cancelled) return;
        if (!userTouchedPhotosRef.current) {
          if (normalized.obverseUri) setObverseUri(normalized.obverseUri);
          if (normalized.reverseUri) setReverseUri(normalized.reverseUri);
        }
        setPhotosReady(true);
        setPhotoPrepError(null);
      })
      .catch((err) => {
        console.warn('Photo normalize failed:', err);
        if (!cancelled) {
          setPhotoPrepError(
            'Could not prepare photos for identification. Tap AI Identify to retry after photos load.'
          );
          setPhotosReady(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      const [obv, rev] = await Promise.all([
        obverseUri ? evaluateImageUriGlare(obverseUri) : Promise.resolve(null),
        reverseUri ? evaluateImageUriGlare(reverseUri) : Promise.resolve(null),
      ]);
      if (cancelled) return;
      const sides: string[] = [];
      if (obv?.hasGlare) sides.push('Front');
      if (rev?.hasGlare) sides.push('Back');
      setGlareWarningSides(sides);
    })();
    return () => {
      cancelled = true;
    };
  }, [obverseUri, reverseUri]);

  const ensureNormalizedPhotos = async (): Promise<{
    obverseUri: string | null;
    reverseUri: string | null;
  }> => {
    if (userTouchedPhotosRef.current) {
      return { obverseUri, reverseUri };
    }
    if (!normalizePromiseRef.current) {
      throw new Error('Photo preparation has not started.');
    }
    const normalized = await normalizePromiseRef.current;
    return {
      obverseUri: normalized.obverseUri || obverseUri,
      reverseUri: normalized.reverseUri || reverseUri,
    };
  };

  const [category, setCategory] = useState<string>(initialCategoryForShapeMode(shapeMode));
  const [name, setName] = useState('');
  const [year, setYear] = useState('');
  const [denomination, setDenomination] = useState('');
  const [metalType, setMetalType] = useState('NONE');
  const [obverseUploaded, setObverseUploaded] = useState(false);
  const [reverseUploaded, setReverseUploaded] = useState(false);
  const [country, setCountry] = useState('');
  const [mintOrRefiner, setMintOrRefiner] = useState('');
  const [series, setSeries] = useState('');
  const [weightValue, setWeightValue] = useState<number | undefined>(undefined);
  const [weightUnit, setWeightUnit] = useState<string | undefined>(undefined);
  const [purity, setPurity] = useState<number | undefined>(undefined);
  const [estimatedGrade, setEstimatedGrade] = useState('');
  const [aiConfidence, setAiConfidence] = useState<number | undefined>(undefined);
  const [notes, setNotes] = useState('');
  const [taxonomyPath, setTaxonomyPath] = useState('');
  const [fsNumber, setFsNumber] = useState('');
  const [vamNumber, setVamNumber] = useState('');
  const [overtonNumber, setOvertonNumber] = useState('');
  const [sheldonNumber, setSheldonNumber] = useState('');
  const [conecaNumber, setConecaNumber] = useState('');
  const [breenNumber, setBreenNumber] = useState('');
  const [snowNumber, setSnowNumber] = useState('');
  const [errorType, setErrorType] = useState('');
  const [attributionStatus, setAttributionStatus] = useState('UNCHECKED');
  const [errorClassification, setErrorClassification] = useState('NONE');
  const [pmdType, setPmdType] = useState('NONE');
  const [modifiers, setModifiers] = useState<GradingModifiersValue>({
    strike_designation: 'NONE',
    color_designation: 'NONE',
    cac_sticker: 'NONE',
    eye_appeal_tier: 'UNRATED',
    slab_generation: '',
    is_details_grade: false,
    details_reason: 'NONE',
    surface_problems: [],
  });
  const [spotChecks, setSpotChecks] = useState<SpotCheckItem[]>([]);
  const [triageOpen, setTriageOpen] = useState(false);
  const [identifyConflicts, setIdentifyConflicts] = useState<FieldConflict[]>([]);
  const [staticRefKey, setStaticRefKey] = useState<string>('');
  const [stagedMediaIds, setStagedMediaIds] = useState<{ obverse?: string; reverse?: string }>({});

  // Contextual Slab / Graded state
  const [isGraded, setIsGraded] = useState<boolean>(shapeMode === 'slab' || Boolean(prefilledCert));
  const [gradingService, setGradingService] = useState<string>(
    prefilledCert?.grading_service ? String(prefilledCert.grading_service).toUpperCase() : 'PCGS',
  );
  const [grade, setGrade] = useState<string>(prefilledCert?.grade ? String(prefilledCert.grade) : '');
  const [certNumber, setCertNumber] = useState<string>(
    prefilledCert?.cert_number ? String(prefilledCert.cert_number) : '',
  );
  const [serialNumber, setSerialNumber] = useState<string>('');
  const [duplicateSerialMatch, setDuplicateSerialMatch] = useState<{
    id: string;
    title: string;
    value: string;
  } | null>(null);
  const [apiRecommendedShapeHint, setApiRecommendedShapeHint] = useState<string | null>(null);
  const [apiRequiredFields, setApiRequiredFields] = useState<string[]>([]);
  const [visionBusy, setVisionBusy] = useState(false);

  const geigerBar = isGeigerSilverBar({
    title: name,
    mint_or_refiner: mintOrRefiner,
    series,
    taxonomy_path: taxonomyPath,
    metal_type: metalType,
    category,
  });
  const geigerSerialMissing =
    (geigerBar || apiRequiredFields.includes('serial_number')) && !serialNumber.trim();

  useEffect(() => {
    const trimmed = serialNumber.trim();
    const targetNorm = normalizeSerialForCompare(trimmed);
    const trimmedCert = certNumber.trim();
    if ((!targetNorm || targetNorm.length < 3) && trimmedCert.length < 4) {
      setDuplicateSerialMatch(null);
      return;
    }
    setDuplicateSerialMatch(null);
    let active = true;
    const timer = setTimeout(() => {
      void (async () => {
        try {
          if (typeof api.checkDuplicate === 'function') {
            const check = await api.checkDuplicate({
              cert_number: trimmedCert,
              serial_number: trimmed,
              category,
              title: name,
            });
            if (!active) return;
            setDuplicateSerialMatch(
              check?.duplicate && check.match
                ? {
                    id: check.match.id,
                    title: check.match.title || 'Existing Item',
                    value: check.match.matched_value,
                  }
                : null,
            );
            return;
          }
          if (!targetNorm || typeof api.getItems !== 'function') return;
          const res = await api.getItems({ q: trimmed });
          if (!active || !Array.isArray(res)) return;
          const lowerTitle = name.trim().toLowerCase();
          const match = res.find((item) => {
            const snNorm = normalizeSerialForCompare(item.serial_number);
            const assayNorm = normalizeSerialForCompare(item.assay_serial);
            const hits = snNorm === targetNorm || assayNorm === targetNorm;
            if (!hits) return false;
            if (category === 'CARD' && item.category === 'CARD') {
              return !lowerTitle || (item.title || '').trim().toLowerCase() === lowerTitle;
            }
            return item.category !== 'CARD';
          });
          setDuplicateSerialMatch(
            match ? { id: match.id, title: match.title || 'Existing Item', value: trimmed } : null,
          );
        } catch {
          // Non-blocking pre-check; backend enforces duplicate checks on save.
        }
      })();
    }, 350);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [serialNumber, certNumber, category, name, currentWorkspace?.id]);

  const handlePickBackPhoto = async () => {
    try {
      const { status } = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (status !== 'granted') {
        Alert.alert('Permission Needed', 'Allow photo library access to add the back photo.');
        return;
      }
      const picked = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ImagePicker.MediaTypeOptions.Images,
        quality: 0.92,
      });
      if (!picked.canceled && picked.assets?.[0]?.uri) {
        userTouchedPhotosRef.current = true;
        setReverseUri(picked.assets[0].uri);
      }
    } catch {
      Alert.alert('Photo Picker Error', 'Could not select back photo.');
    }
  };

  const handleOnDeviceOcr = async () => {
    // Check reverse (back) first for bars / Geiger bars where serials are stamped.
    const preferReverse = category === 'BAR' || geigerBar;
    const orderedUris = (
      preferReverse ? [reverseUri, obverseUri] : [obverseUri, reverseUri]
    ).filter(Boolean) as string[];
    if (!orderedUris.length) return;
    setVisionBusy(true);
    try {
      const info = await extractOnDeviceScanInfo(orderedUris);
      const { cert, serialCandidates: allSerials, available: anyAvailable } = info;
      if (cert) {
        setIsGraded(true);
        if (cert.grading_service) setGradingService(cert.grading_service);
        if (cert.grade) setGrade(cert.grade);
        setCertNumber(cert.cert_number);
      }
      if (allSerials.length > 0) {
        setSerialNumber(allSerials[0]);
      }
      setAiNotice(
        cert
          ? `On-Device Vision found ${cert.grading_service || 'cert'} #${cert.cert_number}.`
          : allSerials.length > 0
            ? `On-Device Vision found serial ${allSerials[0]}.`
            : anyAvailable
              ? 'On-Device Vision ran — no cert or serial detected.'
              : 'On-Device Apple Vision is only available on iOS.',
      );
    } catch (err: any) {
      setAiNotice(err?.message || 'On-Device OCR failed.');
    } finally {
      setVisionBusy(false);
    }
  };

  const handleLiftSubject = async (side: 'obverse' | 'reverse') => {
    const uri = side === 'obverse' ? obverseUri : reverseUri;
    if (!uri) return;
    setVisionBusy(true);
    try {
      const cutoutUri = await liftSubjectFromImage(uri);
      if (!cutoutUri) {
        setAiNotice('Foreground subject lifting is only available on iOS 17+.');
        return;
      }
      userTouchedPhotosRef.current = true;
      if (side === 'obverse') setObverseUri(cutoutUri);
      else setReverseUri(cutoutUri);
      setAiNotice(`Background removed for ${side} photo via Apple Vision.`);
    } catch (err: any) {
      setAiNotice(err?.message || 'Could not isolate subject foreground.');
    } finally {
      setVisionBusy(false);
    }
  };

  // Financial fields
  const [purchasePrice, setPurchasePrice] = useState<string>('');
  const [valuation, setValuation] = useState<string>('');

  // AI & Upload state machine
  const [isIdentifying, setIsIdentifying] = useState(false);
  const [aiSuggestions, setAiSuggestions] = useState<VisionIdentifyCandidate[]>([]);
  const [aiNotice, setAiNotice] = useState<string | null>(null);
  const [lastGateDecision, setLastGateDecision] = useState<string | null>(null);
  const [lastProviderUsed, setLastProviderUsed] = useState<string | null>(null);

  const [uploadStatus, setUploadStatus] = useState<
    'idle' | 'creating_item' | 'uploading_obverse' | 'uploading_reverse' | 'success' | 'error'
  >('idle');
  const [createdItemId, setCreatedItemId] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  // 90-degree clockwise image rotation
  const handleRotate = async (target: 'obverse' | 'reverse') => {
    const currentUri = target === 'obverse' ? obverseUri : reverseUri;
    if (!currentUri) return;

    try {
      await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
      const manipResult = await manipulateAsync(
        currentUri,
        [{ rotate: 90 }],
        { compress: 0.92, format: SaveFormat.JPEG }
      );
      userTouchedPhotosRef.current = true;
      if (target === 'obverse') {
        setObverseUri(manipResult.uri);
      } else {
        setReverseUri(manipResult.uri);
      }
    } catch (err) {
      console.warn('Rotation failed:', err);
    }
  };

  const handleCropApplied = (uri: string) => {
    userTouchedPhotosRef.current = true;
    if (cropTarget === 'obverse') setObverseUri(uri);
    else if (cropTarget === 'reverse') setReverseUri(uri);
    setCropTarget(null);
  };

  // Swap front & back photos
  const handleSwapPhotos = async () => {
    await Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium);
    userTouchedPhotosRef.current = true;
    const temp = obverseUri;
    setObverseUri(reverseUri);
    setReverseUri(temp);
  };

  // AI Smart Identification
  const handleAiIdentify = async (override?: {
    obverseUri?: string | null;
    reverseUri?: string | null;
    forceVisionAi?: boolean;
  }) => {
    setIsIdentifying(true);
    setAiNotice(null);
    setAiSuggestions([]);

    try {
      const ready =
        override && (override.obverseUri !== undefined || override.reverseUri !== undefined)
          ? override
          : await ensureNormalizedPhotos();
      const nextObverse = ready.obverseUri ?? obverseUri;
      const nextReverse = ready.reverseUri ?? reverseUri;
      if (nextObverse && nextObverse !== obverseUri) setObverseUri(nextObverse);
      if (nextReverse && nextReverse !== reverseUri) setReverseUri(nextReverse);
      const uris = [nextObverse, nextReverse].filter(Boolean) as string[];
      if (uris.length === 0) {
        setAiNotice('No photos available to identify.');
        return;
      }

      // Run On-Device OCR first when available to maximize local extraction before calling AI.
      let onDeviceText = '';
      let onDeviceCert: {
        grading_service?: string | null;
        grade?: string | null;
        cert_number: string;
      } | null = null;
      if (isNativeVisionAvailable()) {
        try {
          const ocrOrderedUris = (
            category === 'BAR' || geigerBar || shapeMode === 'bar'
              ? [nextReverse, nextObverse]
              : [nextObverse, nextReverse]
          ).filter(Boolean) as string[];
          const onDevice = await extractOnDeviceScanInfo(ocrOrderedUris);
          onDeviceText = onDevice.fullText;
          onDeviceCert = onDevice.cert;
          if (onDevice.cert && !certNumber.trim()) {
            setIsGraded(true);
            if (onDevice.cert.grading_service) setGradingService(onDevice.cert.grading_service);
            if (onDevice.cert.grade) setGrade(onDevice.cert.grade);
            setCertNumber(onDevice.cert.cert_number);
          }
          if (onDevice.serialCandidates.length > 0 && !serialNumber.trim()) {
            setSerialNumber(onDevice.serialCandidates[0]);
          }
          if (onDevice.fullText || onDevice.cert || onDevice.serialCandidates.length > 0) {
            setAiNotice('On-Device OCR extracted details — running AI identification…');
          }
        } catch {
          // Fail open to AI identification if on-device OCR errors.
        }
      }

      const effectiveBarcodeHint =
        certNumber.trim() || onDeviceCert?.cert_number || prefilledCert?.cert_number || '';
      const effectiveQueryText = [name?.trim() || '', onDeviceText].filter(Boolean).join('\n').trim();

      const askBeforeByok = override?.forceVisionAi ? false : await getAskBeforeByokEscalation();
      if (!override?.forceVisionAi && !effectiveBarcodeHint && effectiveQueryText) {
        const pre = await runMobileOfflinePrecheck({
          queryText: effectiveQueryText,
          barcodeHint: effectiveBarcodeHint,
        });
        if (pre.matched && pre.candidate && askBeforeByok) {
          setLastGateDecision('DEFERRED_OFFLINE');
          setLastProviderUsed('LOCAL_OFFLINE_CORPUS');
          applyCandidate(pre.candidate as any, {
            preserveCert: Boolean(prefilledCert || onDeviceCert),
          });
          setAiNotice('Matched locally from offline corpus (0 network / AI tokens).');
          return;
        }
      }
      const response = await api.identifyImages(uris, 'camera', {
        forceVisionAi: override?.forceVisionAi,
        allowAiEscalation: override?.forceVisionAi ? true : !askBeforeByok,
        ...(effectiveBarcodeHint ? { barcodeHint: effectiveBarcodeHint } : {}),
        ...(onDeviceText ? { ocrTextHint: onDeviceText } : {}),
      });
      setLastGateDecision(response.gate_decision ?? null);
      setLastProviderUsed(response.provider_used ?? null);
      setApiRecommendedShapeHint(response.recommended_shape_hint ?? null);
      setApiRequiredFields(Array.isArray(response.required_fields) ? response.required_fields : []);
      if (Array.isArray(response.staged_media_ids) && response.staged_media_ids.length > 0 && !userTouchedPhotosRef.current) {
        const nextStaged: { obverse?: string; reverse?: string } = {};
        if (obverseUri && response.staged_media_ids[0]) {
          nextStaged.obverse = response.staged_media_ids[0];
          if (reverseUri && response.staged_media_ids[1]) {
            nextStaged.reverse = response.staged_media_ids[1];
          }
        } else if (reverseUri && response.staged_media_ids[0]) {
          nextStaged.reverse = response.staged_media_ids[0];
        }
        setStagedMediaIds(nextStaged);
      }
      if (response.duplicate_match) {
        setDuplicateSerialMatch({
          id: response.duplicate_match.id,
          title: response.duplicate_match.title || 'Existing Item',
          value: response.duplicate_match.matched_value,
        });
      }
      const candidates =
        response.candidates && response.candidates.length > 0
          ? response.candidates
          : response.candidate
          ? [response.candidate]
          : [];

      if (candidates.length > 0) {
        setAiSuggestions(candidates);
        applyCandidate(candidates[0], {
          preserveCert: Boolean(prefilledCert || onDeviceCert),
        });
        if (response.warning) {
          const w = String(response.warning);
          // Cascade/OCR-skip telemetry is noisy — keep a short user-facing notice.
          if (/OCR fallback skipped|time budget|quota|HTTP 429|Vision AI unavailable/i.test(w)) {
            setAiNotice('AI identification had trouble just now. Please verify the details.');
          } else {
            setAiNotice(w);
          }
        }
        await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
      } else {
        setAiNotice(
          response.warning || 'No confident match found. Please verify details manually.'
        );
      }
    } catch (err: any) {
      console.warn('AI identification error:', err);
      if (err instanceof ApiError && err.code === 'PLATFORM_VISION_QUOTA') {
        const details = (err.details || {}) as {
          current_usage?: number;
          limit?: number;
          reset_at?: string;
        };
        const resetHint = details.reset_at
          ? ` Resets ${new Date(details.reset_at).toLocaleDateString()}.`
          : '';
        setAiNotice(
          `Platform scan allowance used (${details.current_usage ?? '?'}/${details.limit ?? '?'}). Upgrade or add a BYOK vision key.${resetHint}`
        );
        void queryClient.invalidateQueries({ queryKey: ['billing-status'] });
      } else {
        setAiNotice(
          err?.message?.includes('prepar') || err?.message?.includes('normalize')
            ? 'Photos are still preparing. Try AI Identify again in a moment.'
            : 'Could not reach AI identification service. Please check network.'
        );
      }
    } finally {
      setIsIdentifying(false);
    }
  };

  // Auto-trigger AI identify once photos are normalized (never on EXIF-raw capture URIs).
  const autoIdentifiedRef = useRef(false);

  useEffect(() => {
    if (autoIdentifiedRef.current) return;
    const session = identifySession as
      | { obverse?: VisionIdentifyCandidate; reverse?: VisionIdentifyCandidate }
      | undefined;
    if (session?.obverse || session?.reverse) {
      autoIdentifiedRef.current = true;
      const merged = mergeIdentifyFaces(
        (session.obverse || null) as Record<string, unknown> | null,
        (session.reverse || null) as Record<string, unknown> | null,
      );
      setIdentifyConflicts(merged.conflicts);
      applyCandidate(merged.merged as VisionIdentifyCandidate);
      return;
    }
    if (!photosReady) return;
    if (!(obverseUri || reverseUri)) return;
    autoIdentifiedRef.current = true;
    void handleAiIdentify();
  }, [photosReady]);

  // Apply candidate metadata to form (never auto-creates vault items)
  const applyCandidate = (
    rawCandidate: VisionIdentifyCandidate,
    opts?: { preserveCert?: boolean },
  ) => {
    const candidate = canonicalizeClientCandidate(
      rawCandidate as unknown as Record<string, unknown>,
    ) as unknown as VisionIdentifyCandidate;
    if (candidate.title || candidate.name) {
      setName((candidate.title || candidate.name || '').trim());
    }
    if (candidate.year) setYear(String(candidate.year));
    if (candidate.denomination) setDenomination(candidate.denomination);
    if (candidate.country) setCountry(String(candidate.country));
    if (candidate.mint_or_refiner) setMintOrRefiner(String(candidate.mint_or_refiner));
    if (candidate.series) setSeries(String(candidate.series));
    if (candidate.weight_value !== undefined && candidate.weight_value !== null && Number(candidate.weight_value) > 0) {
      setWeightValue(Number(candidate.weight_value));
    }
    if (candidate.weight_unit) {
      const unit = String(candidate.weight_unit).trim().toUpperCase();
      if (['OZ_T', 'G', 'KG', 'OZ_AVDP'].includes(unit)) {
        setWeightUnit(unit);
      }
    }
    if (candidate.purity !== undefined && candidate.purity !== null && Number(candidate.purity) > 0) {
      setPurity(Number(candidate.purity));
    }
    if (candidate.estimated_grade) setEstimatedGrade(String(candidate.estimated_grade));
    const conf = candidate.ai_confidence ?? candidate.confidence;
    if (conf !== undefined && conf !== null && Number.isFinite(Number(conf))) {
      setAiConfidence(Number(conf));
    }
    if (candidate.metal_type && candidate.metal_type !== 'NONE') {
      setMetalType(candidate.metal_type.toUpperCase());
    }
    if (candidate.taxonomy_path) {
      setTaxonomyPath(String(candidate.taxonomy_path));
    }
    if (candidate.fs_number) setFsNumber(String(candidate.fs_number));
    if (candidate.vam_number) setVamNumber(String(candidate.vam_number));
    if (candidate.static_ref_key) setStaticRefKey(String(candidate.static_ref_key));
    if (candidate.overton_number) setOvertonNumber(String(candidate.overton_number));
    if (candidate.sheldon_number) setSheldonNumber(String(candidate.sheldon_number));
    if (candidate.coneca_number) setConecaNumber(String(candidate.coneca_number));
    if (candidate.breen_number) setBreenNumber(String(candidate.breen_number));
    if (candidate.snow_number) setSnowNumber(String(candidate.snow_number));
    if (candidate.error_type) setErrorType(String(candidate.error_type));
    if (Array.isArray(candidate.spot_checks)) setSpotChecks(candidate.spot_checks);

    // Set estimated valuation if returned by AI
    if (
      candidate.estimated_value_usd !== undefined &&
      candidate.estimated_value_usd !== null &&
      Number(candidate.estimated_value_usd) > 0
    ) {
      setValuation(String(candidate.estimated_value_usd));
    }

    // Populate slab info if detected by vision AI and grading service is valid
    const rawService = candidate.grading_service ? candidate.grading_service.toUpperCase().trim() : '';
    const hasValidService = rawService !== '' && rawService !== 'NONE';
    const normalizedCandCategory = candidate.category
      ? normalizeIntakeCategory(candidate.category)
      : '';

    if (hasValidService || normalizedCandCategory === 'SLAB') {
      setIsGraded(true);
      if (hasValidService) {
        setGradingService(rawService);
      }
      if (candidate.grade) setGrade(candidate.grade);
      if (candidate.cert_number) {
        const pcgsComp = String(candidate.cert_number).trim().match(/^\d{3,8}\.\d{1,2}\/(\d{7,9})$/);
        setCertNumber(pcgsComp ? pcgsComp[1] : candidate.cert_number);
      }
    } else if (!prefilledCert && !opts?.preserveCert) {
      // Clear stale slab mode when AI identifies an ungraded raw coin/item.
      setIsGraded(false);
      setCertNumber('');
      setGrade('');
    }
    const candSerial =
      (candidate as { serial_number?: string; assay_serial?: string }).serial_number ||
      (candidate as { assay_serial?: string }).assay_serial;
    if (candSerial && String(candSerial).trim()) {
      setSerialNumber(String(candSerial).trim());
    }

    // Coin/card graders must stay SLAB/CARD — never keep a mistaken PAPER category for cutouts.
    // SGC/PSA also slab coins (Jefferson nickels, quarters) — only force CARD with card cues.
    const coinCue = /cent|penny|nickel|dime|quarter|dollar|wheat|jefferson|lincoln|roosevelt|washington|sacagawea|5\s*c|10\s*c|25\s*c/i.test(
      `${candidate.title || candidate.name || ''} ${candidate.denomination || ''} ${candidate.series || ''}`
    );
    const cardCue = Boolean(candidate.card_game || candidate.card_number || candidate.set_name);
    let nextCategory = normalizeIntakeCategory(candidate.category, category);
    if (hasValidService && CARD_GRADING_SERVICES.has(rawService) && cardCue && !coinCue) {
      nextCategory = 'CARD';
    } else if (hasValidService && PAPER_GRADING_SERVICES.has(rawService)) {
      nextCategory = 'PAPER';
    } else if (hasValidService && !PAPER_GRADING_SERVICES.has(rawService)) {
      nextCategory = 'SLAB';
    }
    // Vision often returns OTHER for novelty foil notes while taxonomy is Paper Currency —
    // without this, upload shape_hint stays "coin" and circular-masks the bill.
    // Do not let a bad trading-card taxonomy wipe a Capture shapeMode of note/card.
    const inferred = categoryFromTaxonomyOrTitle(
      candidate.taxonomy_path || taxonomyPath,
      candidate.title || candidate.name || name
    );
    const shapeSeed = initialCategoryForShapeMode(shapeMode);
    const inferredConflictsWithShape =
      (shapeSeed === 'PAPER' && inferred === 'CARD') ||
      (shapeSeed === 'CARD' && inferred === 'PAPER');
    if (
      inferred &&
      !inferredConflictsWithShape &&
      (nextCategory === 'OTHER' || nextCategory === 'COIN' || !candidate.category)
    ) {
      nextCategory = inferred;
    }
    // Prefer Capture geometry over a conflicting / vague AI category.
    if (
      !hasValidService &&
      shapeSeed === 'PAPER' &&
      (nextCategory === 'CARD' || nextCategory === 'OTHER' || inferredConflictsWithShape)
    ) {
      nextCategory = 'PAPER';
    } else if (
      !hasValidService &&
      shapeSeed === 'CARD' &&
      (nextCategory === 'PAPER' || nextCategory === 'OTHER' || inferredConflictsWithShape)
    ) {
      nextCategory = 'CARD';
    }
    if (candidate.category || hasValidService || inferred || shapeSeed) {
      setCategory(nextCategory);
    }

    // Keep `notes` strictly for freeform collector notes; structured fields live in DB columns.
    if (candidate.notes && candidate.notes.trim()) {
      setNotes(candidate.notes.trim());
    }
  };

  const computeShapeHint = (): string => {
    if (apiRecommendedShapeHint) return apiRecommendedShapeHint;
    const resolvedCategory = normalizeIntakeCategory(category);
    const inferred =
      resolvedCategory === 'OTHER' || resolvedCategory === 'COIN'
        ? categoryFromTaxonomyOrTitle(taxonomyPath, name)
        : null;
    const effectiveCategory = inferred || resolvedCategory;
    let shapeHint: string = 'coin';
    if (isGraded || effectiveCategory === 'SLAB') {
      if (effectiveCategory === 'CARD' || CARD_GRADING_SERVICES.has(gradingService)) {
        shapeHint = 'rect';
      } else if (effectiveCategory === 'PAPER' || PAPER_GRADING_SERVICES.has(gradingService)) {
        shapeHint = 'note';
      } else {
        shapeHint = 'slab';
      }
    } else if (effectiveCategory === 'CARD') {
      shapeHint = 'rect';
    } else if (effectiveCategory === 'PAPER') {
      shapeHint = 'note';
    } else if (effectiveCategory === 'BAR') {
      shapeHint = 'bar';
    }
    return shapeHint;
  };

  const buildCreatePayload = () => {
    const resolvedCategory = normalizeIntakeCategory(category);
    const allowedWeightUnits = new Set(['OZ_T', 'G', 'KG', 'OZ_AVDP']);
    const rawUnit = (weightUnit || '').trim().toUpperCase();
    // Vision returns "none" for paper/novelty; API WeightUnit has no NONE choice.
    const safeWeightUnit = allowedWeightUnits.has(rawUnit) ? rawUnit : 'OZ_T';
    return {
      title: name.trim(),
      name: name.trim(),
      category: resolvedCategory,
      year: year.trim() || undefined,
      country: country.trim() || undefined,
      mint_or_refiner: mintOrRefiner.trim() || undefined,
      series: series.trim() || undefined,
      denomination: denomination.trim() || undefined,
      static_ref_key: staticRefKey.trim() || undefined,
      metal_type: metalType || 'NONE',
      weight_value: weightValue,
      weight_unit: safeWeightUnit,
      purity,
      grading_service: isGraded ? gradingService : 'NONE',
      grade: isGraded ? grade.trim() || undefined : undefined,
      estimated_grade: estimatedGrade.trim() || undefined,
      ai_confidence: aiConfidence,
      cert_number: isGraded ? certNumber.trim() || undefined : undefined,
      serial_number: serialNumber.trim() || undefined,
      purchase_price: purchasePrice.trim() || undefined,
      market_value_unit: valuation.trim() || undefined,
      notes: notes.trim() || undefined,
      taxonomy_path: taxonomyPath.trim() || undefined,
      fs_number: fsNumber.trim() || undefined,
      vam_number: vamNumber.trim() || undefined,
      overton_number: overtonNumber.trim() || undefined,
      sheldon_number: sheldonNumber.trim() || undefined,
      coneca_number: conecaNumber.trim() || undefined,
      breen_number: breenNumber.trim() || undefined,
      snow_number: snowNumber.trim() || undefined,
      error_type: errorType.trim() || undefined,
      attribution_status: attributionStatus,
      error_classification: errorClassification,
      pmd_type: pmdType,
      strike_designation: modifiers.strike_designation || 'NONE',
      color_designation: modifiers.color_designation || 'NONE',
      cac_sticker: modifiers.cac_sticker || 'NONE',
      eye_appeal_tier: modifiers.eye_appeal_tier || 'UNRATED',
      slab_generation: modifiers.slab_generation || '',
      is_details_grade: Boolean(modifiers.is_details_grade),
      details_reason: modifiers.details_reason || 'NONE',
      surface_problems: modifiers.surface_problems || [],
      intake_source: 'CAMERA',
      auto_appraise: false,
    };
  };

  const queueForLater = async (photoUris?: {
    obverseUri?: string | null;
    reverseUri?: string | null;
  }): Promise<boolean> => {
    if (!user?.id || !currentWorkspace?.id) return false;
    try {
      const queuedObverse = photoUris?.obverseUri ?? obverseUri;
      const queuedReverse = photoUris?.reverseUri ?? reverseUri;
      const photos = [
        queuedObverse && !obverseUploaded
          ? { uri: queuedObverse, label: 'OBVERSE' as const, isPrimary: true }
          : null,
        queuedReverse && !reverseUploaded
          ? { uri: queuedReverse, label: 'REVERSE' as const, isPrimary: false }
          : null,
      ].filter(Boolean) as { uri: string; label: 'OBVERSE' | 'REVERSE'; isPrimary: boolean }[];
      await enqueueScan({
        userId: String(user.id),
        workspaceId: String(currentWorkspace.id),
        item: buildCreatePayload() as any,
        photos,
        shapeHint: computeShapeHint(),
      });
      setUploadStatus('idle');
      setUploadError(null);
      await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
      Alert.alert(
        'Saved Offline',
        'You are offline. This item was queued and will upload automatically when your connection returns.',
        [
          {
            text: 'Scan Next',
            onPress: () => {
              navigation.reset({
                index: 0,
                routes: [{ name: 'Capture', params: { resetToken: Date.now() } }],
              });
            },
          },
          { text: 'View in Vault', onPress: () => navigation.navigate('VaultTab') },
        ]
      );
      return true;
    } catch (queueErr) {
      console.warn('Offline queue failed:', queueErr);
      return false;
    }
  };

  // Resilient multi-step upload
  const handleSaveToVault = async () => {
    if (!name.trim()) {
      Alert.alert('Required', 'Please enter a name for the collectible.');
      return;
    }
    if (geigerSerialMissing) {
      Alert.alert('Serial Number Required', GEIGER_SERIAL_REQUIRED_MESSAGE);
      return;
    }
    if (duplicateSerialMatch) {
      Alert.alert(
        'Duplicate Serial Number',
        `Serial #${duplicateSerialMatch.value} already exists in your vault (${duplicateSerialMatch.title}).`,
      );
      return;
    }

    setUploadError(null);

    const ready = await ensureNormalizedPhotos();
    const uploadObverseUri = ready.obverseUri;
    const uploadReverseUri = ready.reverseUri;
    if (uploadObverseUri && uploadObverseUri !== obverseUri) setObverseUri(uploadObverseUri);
    if (uploadReverseUri && uploadReverseUri !== reverseUri) setReverseUri(uploadReverseUri);

    // Offline: queue the whole scan (item + photos) for replay on reconnect.
    if (!createdItemId && (await isDeviceOffline())) {
      if (await queueForLater({ obverseUri: uploadObverseUri, reverseUri: uploadReverseUri })) {
        return;
      }
    }

    // Tracked outside the try block so the catch can tell whether the item already exists server-side.
    let itemId = createdItemId;
    try {
      // 1. Create Item if not already created
      if (!itemId) {
        setUploadStatus('creating_item');
        const createdItem = await api.createItem(buildCreatePayload() as any);
        itemId = createdItem.id;
        setCreatedItemId(itemId);
      }

      const resolvedCategory = normalizeIntakeCategory(category);
      const shapeHint = computeShapeHint();

      const dualSlab =
        shapeHint === 'slab' && (isGraded || resolvedCategory === 'SLAB');

      const needObverse = Boolean(uploadObverseUri && !obverseUploaded);
      const needReverse = Boolean(uploadReverseUri && !reverseUploaded);
      let attachedViaStaged = false;
      if (
        !userTouchedPhotosRef.current &&
        typeof api.attachStagedPhotos === 'function' &&
        (needObverse || needReverse) &&
        (!needObverse || Boolean(stagedMediaIds.obverse)) &&
        (!needReverse || Boolean(stagedMediaIds.reverse))
      ) {
        try {
          setUploadStatus(needObverse ? 'uploading_obverse' : 'uploading_reverse');
          const stagedPayload: Array<{
            staged_id: string;
            label: 'OBVERSE' | 'REVERSE';
            is_primary: boolean;
            auto_crop: boolean;
            clean_cutout: boolean;
            shape_hint?: string;
          }> = [];
          if (needObverse && stagedMediaIds.obverse) {
            stagedPayload.push({
              staged_id: stagedMediaIds.obverse,
              label: 'OBVERSE',
              is_primary: true,
              auto_crop: true,
              clean_cutout: true,
              ...(shapeHint ? { shape_hint: shapeHint } : {}),
            });
          }
          if (needReverse && stagedMediaIds.reverse) {
            stagedPayload.push({
              staged_id: stagedMediaIds.reverse,
              label: 'REVERSE',
              is_primary: false,
              auto_crop: true,
              clean_cutout: true,
              ...(shapeHint ? { shape_hint: shapeHint } : {}),
            });
          }
          await api.attachStagedPhotos(itemId, stagedPayload);
          if (needObverse && uploadObverseUri) {
            setObverseUploaded(true);
            void cleanupTempFile(uploadObverseUri);
          }
          if (needReverse && uploadReverseUri) {
            setReverseUploaded(true);
            void cleanupTempFile(uploadReverseUri);
          }
          attachedViaStaged = true;
        } catch {
          // Staged media expired or unavailable — fall back seamlessly to standard uploadPhoto.
          attachedViaStaged = false;
        }
      }

      if (!attachedViaStaged) {
        // 2. Upload Obverse photo (graded slabs also derive full-holder SLAB_FRONT server-side)
        if (uploadObverseUri && !obverseUploaded) {
          setUploadStatus('uploading_obverse');
          await api.uploadPhoto(itemId, uploadObverseUri, 'OBVERSE', true, shapeHint, true);
          setObverseUploaded(true);
          void cleanupTempFile(uploadObverseUri);
        }

        // 3. Upload Reverse photo (graded slabs also derive full-holder SLAB_BACK server-side)
        if (uploadReverseUri && !reverseUploaded) {
          setUploadStatus('uploading_reverse');
          await api.uploadPhoto(itemId, uploadReverseUri, 'REVERSE', false, shapeHint, true);
          setReverseUploaded(true);
          void cleanupTempFile(uploadReverseUri);
        }
      }

      if (dualSlab) {
        // Ensure vault detail sees coin + full-slab companions from the dual extract.
        queryClient.invalidateQueries({ queryKey: ['item', itemId] });
      }

      // 4. Trigger auto-appraisal so pricing guides, melt, and vision comps run with uploaded photos
      try {
        await api.appraiseItem(itemId);
      } catch (appraisalErr) {
        console.warn('Auto-appraisal trigger error:', appraisalErr);
      }

      setUploadStatus('success');
      await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success);
      void recordSuccessfulScanSave();

      queryClient.invalidateQueries({ queryKey: ['items'] });
      queryClient.invalidateQueries({ queryKey: ['summary'] });
      queryClient.invalidateQueries({ queryKey: ['item', itemId] });

      Alert.alert('Success', 'Item successfully cataloged into your vault!', [
        {
          text: 'Scan Next',
          onPress: () => {
            navigation.reset({
              index: 0,
              routes: [{ name: 'Capture', params: { resetToken: Date.now() } }],
            });
          },
        },
        {
          text: 'View in Vault',
          onPress: () => navigation.navigate('VaultTab'),
        },
      ]);
    } catch (err: any) {
      console.warn('Save or upload failed:', err);
      // Network-level failure before the item existed server-side: queue it.
      if (!itemId && !(err instanceof ApiError) && (await queueForLater())) {
        return;
      }
      setUploadStatus('error');
      setUploadError(
        err?.message ||
          'Upload was interrupted. Your item details are saved. Tap below to retry uploading photos.'
      );
      await Haptics.notificationAsync(Haptics.NotificationFeedbackType.Warning);
    }
  };

  const isSaving = uploadStatus !== 'idle' && uploadStatus !== 'error' && uploadStatus !== 'success';

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      keyboardVerticalOffset={Platform.OS === 'ios' ? 90 : 0}
    >
    <ScrollView
      style={styles.container}
      contentContainerStyle={[styles.contentContainer, { paddingBottom: insets.bottom + 40 }]}
      keyboardShouldPersistTaps="handled"
    >
      {!photosReady && !photoPrepError && (obverseUri || reverseUri) ? (
        <View style={styles.noticeBanner} testID="photos-preparing-banner">
          <ActivityIndicator color="#F59E0B" size="small" />
          <Text style={styles.noticeText}>Preparing photos for identification…</Text>
        </View>
      ) : null}
      {photoPrepError ? (
        <View style={styles.noticeBanner} testID="photos-prep-error-banner">
          <AlertCircle color="#F59E0B" size={16} />
          <Text style={styles.noticeText}>{photoPrepError}</Text>
        </View>
      ) : null}

      {/* Captured Photos Preview with Rotation and Swap Controls */}
      <View style={styles.photosRow}>
        {/* Obverse Box */}
        <View style={styles.photoBox}>
          <View style={styles.photoBoxHeader}>
            <Text style={styles.photoLabel}>Front (Obverse)</Text>
            {obverseUri && (
              <View style={{ flexDirection: 'row', gap: 4 }}>
                <TouchableOpacity
                  onPress={() => setCropTarget('obverse')}
                  style={styles.rotateBtn}
                  accessibilityRole="button"
                  accessibilityLabel="Crop front photo"
                  testID="crop-obverse-btn"
                >
                  <Crop color="#94A3B8" size={16} />
                </TouchableOpacity>
                <TouchableOpacity
                  onPress={() => handleRotate('obverse')}
                  style={styles.rotateBtn}
                  accessibilityRole="button"
                  accessibilityLabel="Rotate front photo"
                  testID="rotate-obverse-btn"
                >
                  <RotateCw color="#94A3B8" size={16} />
                </TouchableOpacity>
              </View>
            )}
          </View>
          {obverseUri ? (
            <Image source={{ uri: obverseUri }} style={styles.photo} />
          ) : (
            <View style={styles.emptyPhoto}><Text style={styles.emptyText}>No Photo</Text></View>
          )}
        </View>

        {/* Swap Control */}
        {obverseUri && reverseUri && (
          <TouchableOpacity
            style={styles.swapBtn}
            onPress={handleSwapPhotos}
            accessibilityRole="button"
            accessibilityLabel="Swap front and back photos"
            testID="swap-photos-btn"
          >
            <ArrowLeftRight color="#F59E0B" size={16} />
          </TouchableOpacity>
        )}

        {/* Reverse Box */}
        <View style={styles.photoBox}>
          <View style={styles.photoBoxHeader}>
            <Text style={styles.photoLabel}>Back (Reverse)</Text>
            {reverseUri && (
              <View style={{ flexDirection: 'row', gap: 4 }}>
                <TouchableOpacity
                  onPress={() => setCropTarget('reverse')}
                  style={styles.rotateBtn}
                  accessibilityRole="button"
                  accessibilityLabel="Crop back photo"
                  testID="crop-reverse-btn"
                >
                  <Crop color="#94A3B8" size={16} />
                </TouchableOpacity>
                <TouchableOpacity
                  onPress={() => handleRotate('reverse')}
                  style={styles.rotateBtn}
                  accessibilityRole="button"
                  accessibilityLabel="Rotate back photo"
                  testID="rotate-reverse-btn"
                >
                  <RotateCw color="#94A3B8" size={16} />
                </TouchableOpacity>
              </View>
            )}
          </View>
          {reverseUri ? (
            <Image source={{ uri: reverseUri }} style={styles.photo} />
          ) : (
            <View style={styles.emptyPhoto}><Text style={styles.emptyText}>No Photo</Text></View>
          )}
        </View>
      </View>

      {/* Non-blocking post-capture glare warning */}
      {glareWarningSides.length > 0 && (
        <View
          style={styles.noticeBox}
          testID="review-glare-warning"
          accessibilityRole="alert"
          accessibilityLiveRegion="polite"
        >
          <AlertCircle color="#F59E0B" size={16} />
          <View style={{ flex: 1 }}>
            <Text style={styles.noticeText}>
              {`Glare detected on ${glareWarningSides.join(' & ')} — consider retaking with angled light.`}
            </Text>
          </View>
          <TouchableOpacity
            onPress={() => navigation.goBack()}
            accessibilityRole="button"
            accessibilityLabel="Retake photo"
            testID="review-glare-retake-btn"
          >
            <Text style={{ color: '#F59E0B', fontWeight: '700', fontSize: 13 }}>Retake</Text>
          </TouchableOpacity>
        </View>
      )}

      {/* AI Identify Action */}
      <TouchableOpacity
        testID="ai-identify-btn"
        style={styles.aiButton}
        onPress={() => {
          void handleAiIdentify();
        }}
        disabled={isIdentifying || isSaving}
        accessibilityRole="button"
        accessibilityLabel="AI Smart Identify Item"
        accessibilityState={{ disabled: isIdentifying || isSaving, busy: isIdentifying }}
      >
        {isIdentifying ? (
          <ActivityIndicator color="#0B0F19" />
        ) : (
          <>
            <Sparkles color="#0B0F19" size={18} />
            <Text style={styles.aiButtonText}>AI Smart Identify Item</Text>
          </>
        )}
      </TouchableOpacity>
      {isNativeVisionAvailable() && (obverseUri || reverseUri) ? (
        <View style={{ flexDirection: 'row', gap: 8, marginTop: 8 }}>
          <TouchableOpacity
            testID="vision-ocr-btn"
            style={[
              styles.rotateBtn,
              {
                flex: 1,
                backgroundColor: '#1E293B',
                borderRadius: 10,
                paddingVertical: 10,
                alignItems: 'center',
              },
            ]}
            disabled={visionBusy}
            onPress={() => void handleOnDeviceOcr()}
            accessibilityRole="button"
            accessibilityLabel="Run on-device Vision OCR and barcode scan"
          >
            <Text style={{ color: '#FDE68A', fontSize: 12, fontWeight: '700' }}>
              {visionBusy ? 'Analyzing…' : 'On-Device OCR'}
            </Text>
          </TouchableOpacity>
          {obverseUri ? (
            <TouchableOpacity
              testID="vision-cutout-btn"
              style={[
                styles.rotateBtn,
                {
                  flex: 1,
                  backgroundColor: '#1E293B',
                  borderRadius: 10,
                  paddingVertical: 10,
                  alignItems: 'center',
                },
              ]}
              disabled={visionBusy}
              onPress={() => void handleLiftSubject('obverse')}
              accessibilityRole="button"
              accessibilityLabel="Remove background with Apple Vision"
            >
              <Text style={{ color: '#CBD5E1', fontSize: 12, fontWeight: '700' }}>
                Remove Background
              </Text>
            </TouchableOpacity>
          ) : null}
        </View>
      ) : null}
      {showLowPlatformScansWarning ? (
        <Text style={{ color: '#F59E0B', fontSize: 12, marginTop: 8 }} testID="platform-scans-remaining">
          {platformScansRemaining} platform scans left this month
          {platformScansRemaining === 0
            ? ' — upgrade or add a BYOK vision key'
            : ' (running low — view usage in Settings)'}
        </Text>
      ) : null}

      {/* AI Feedback Notice */}
      {aiNotice && (
        <View style={styles.noticeBox} testID="ai-notice-box" accessibilityLiveRegion="polite">
          <AlertCircle color="#F59E0B" size={14} />
          <View style={{ flex: 1 }}>
            <Text style={styles.noticeText}>{aiNotice}</Text>
            {!isIdentifying &&
              (lastGateDecision === 'LOCAL_PASS' ||
                lastGateDecision === 'DEFERRED_OFFLINE' ||
                lastProviderUsed === 'LOCAL_CATALOG') && (
                <TouchableOpacity
                  onPress={() => void handleAiIdentify({ forceVisionAi: true })}
                  style={{ marginTop: 6, alignSelf: 'flex-start' }}
                  accessibilityRole="button"
                  accessibilityLabel="Escalate to Vision AI anyway"
                  testID="escalate-vision-anyway-btn"
                >
                  <Text style={{ color: '#FCD34D', fontSize: 12, fontWeight: '600' }}>
                    Escalate to Vision AI anyway
                  </Text>
                </TouchableOpacity>
              )}
          </View>
        </View>
      )}

      {/* Interactive AI Candidate Selector */}
      {aiSuggestions.length > 1 && (
        <View style={styles.candidatesCard} testID="ai-candidates-list">
          <Text style={styles.candidatesTitle}>Alternative AI Matches</Text>
          {aiSuggestions.map((c, i) => (
            <TouchableOpacity
              key={i}
              style={styles.candidateRow}
              onPress={() => applyCandidate(c)}
              accessibilityRole="button"
              accessibilityLabel={`Select candidate ${c.title || c.name}`}
              testID={`candidate-option-${i}`}
            >
              <View style={{ flex: 1 }}>
                <Text style={styles.candidateName}>{c.title || c.name}</Text>
                <Text style={styles.candidateDetail}>
                  {[c.year, c.category, c.metal_type].filter(Boolean).join(' • ')}
                </Text>
              </View>
              {c.confidence && (
                <View style={styles.confidencePill}>
                  <Text style={styles.confidenceText}>{Math.round(c.confidence * 100)}% Match</Text>
                </View>
              )}
            </TouchableOpacity>
          ))}
        </View>
      )}

      {/* Form Details Card */}
      <View style={styles.formCard}>
        <Text style={styles.formTitle}>Collectible Information</Text>

        <Text style={styles.label}>Item Name *</Text>
        <TextInput
          testID="item-name-input"
          style={styles.input}
          value={name}
          onChangeText={setName}
          placeholder="e.g. 1921 Morgan Silver Dollar"
          placeholderTextColor="#94A3B8"
        />

        {geigerSerialMissing && (
          <View
            testID="geiger-serial-required-banner"
            style={[
              styles.noticeBox,
              { borderColor: '#F59E0B', backgroundColor: 'rgba(245,158,11,0.12)', marginTop: 10 },
            ]}
            accessibilityRole="alert"
            accessibilityLiveRegion="polite"
          >
            <AlertCircle color="#F59E0B" size={16} />
            <View style={{ flex: 1, gap: 6 }}>
              <Text style={[styles.noticeText, { color: '#FDE68A' }]}>
                {GEIGER_SERIAL_REQUIRED_MESSAGE}
              </Text>
              {!reverseUri && (
                <TouchableOpacity
                  testID="geiger-add-back-photo-btn"
                  onPress={() => void handlePickBackPhoto()}
                  style={{
                    alignSelf: 'flex-start',
                    paddingHorizontal: 10,
                    paddingVertical: 6,
                    borderRadius: 8,
                    backgroundColor: '#F59E0B',
                  }}
                  accessibilityRole="button"
                >
                  <Text style={{ color: '#0B0F19', fontSize: 12, fontWeight: '700' }}>
                    Add Back Photo
                  </Text>
                </TouchableOpacity>
              )}
            </View>
          </View>
        )}

        {duplicateSerialMatch && (
          <View
            testID="duplicate-serial-banner"
            style={[
              styles.noticeBox,
              { borderColor: '#EF4444', backgroundColor: 'rgba(239,68,68,0.12)', marginTop: 10 },
            ]}
            accessibilityRole="alert"
            accessibilityLiveRegion="assertive"
          >
            <AlertCircle color="#EF4444" size={16} />
            <Text style={[styles.noticeText, { color: '#FECACA', flex: 1 }]}>
              {`Duplicate serial #${duplicateSerialMatch.value} already exists in your vault (${duplicateSerialMatch.title}).`}
            </Text>
          </View>
        )}

        <Text style={styles.label}>
          {geigerBar ? 'Serial Number (Required — Stamped on Back) *' : 'Serial Number'}
        </Text>
        <TextInput
          testID="serial-number-input"
          style={[
            styles.input,
            duplicateSerialMatch
              ? { borderColor: '#EF4444', borderWidth: 1.5 }
              : geigerSerialMissing
                ? { borderColor: '#F59E0B', borderWidth: 1.5 }
                : null,
          ]}
          value={serialNumber}
          onChangeText={setSerialNumber}
          placeholder={geigerBar ? 'Stamped back serial (e.g. A1234567)' : 'Note / Bar / Edition serial #'}
          placeholderTextColor="#94A3B8"
          autoCapitalize="characters"
        />

        <Text style={styles.label}>Taxonomy path</Text>
        <TextInput
          testID="taxonomy-path-input"
          style={styles.input}
          value={taxonomyPath}
          onChangeText={setTaxonomyPath}
          placeholder="e.g. Coins/United States"
          placeholderTextColor="#94A3B8"
          autoCapitalize="none"
        />
        {identifyConflicts.length > 0 && (
          <View style={styles.noticeBanner} testID="identify-conflicts">
            <AlertCircle color="#F59E0B" size={14} />
            <Text style={styles.noticeText}>
              Review conflicts: {identifyConflicts.map((c) => c.field).join(', ')}
            </Text>
          </View>
        )}

        <View style={styles.row}>
          <View style={{ flex: 1, marginRight: 8 }}>
            <Text style={styles.label}>Year</Text>
            <TextInput
              style={styles.input}
              value={year}
              onChangeText={setYear}
              placeholder="1921"
              placeholderTextColor="#94A3B8"
              keyboardType="numeric"
            />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={styles.label}>Denomination</Text>
            <TextInput
              style={styles.input}
              value={denomination}
              onChangeText={setDenomination}
              placeholder="$1"
              placeholderTextColor="#94A3B8"
            />
          </View>
        </View>

        <Text style={styles.label}>Category</Text>
        <View style={styles.categoryRow}>
          {INTAKE_CATEGORIES.map((cat) => (
            <TouchableOpacity
              key={cat}
              style={[styles.categoryPill, category === cat && styles.categoryPillActive]}
              onPress={() => {
                setCategory(cat);
                if (cat === 'SLAB') setIsGraded(true);
              }}
              accessibilityRole="button"
              accessibilityLabel={`Category ${cat}`}
              accessibilityState={{ selected: category === cat }}
            >
              <Text
                style={[
                  styles.categoryPillText,
                  category === cat && styles.categoryPillTextActive,
                ]}
              >
                {cat}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* Clean Contextual Graded Slab Section */}
        <TouchableOpacity
          style={styles.slabToggleHeader}
          onPress={() => setIsGraded(!isGraded)}
          accessibilityRole="button"
          accessibilityLabel="Toggle graded slab attributes"
          accessibilityState={{ expanded: isGraded }}
          testID="toggle-slab-section-btn"
        >
          <View style={styles.slabToggleLeft}>
            <Award color={isGraded ? '#F59E0B' : '#94A3B8'} size={18} />
            <Text style={[styles.slabToggleTitle, isGraded && styles.slabToggleTitleActive]}>
              Graded Slab Details
            </Text>
          </View>
          {isGraded ? <ChevronUp color="#94A3B8" size={16} /> : <ChevronDown color="#94A3B8" size={16} />}
        </TouchableOpacity>

        {isGraded && (
          <View style={styles.slabFieldsBox} testID="slab-fields-container">
            <Text style={styles.subLabel}>Grading Service</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.gradingScroll}>
              {GRADING_SERVICES.map((srv) => (
                <TouchableOpacity
                  key={srv}
                  style={[styles.servicePill, gradingService === srv && styles.servicePillActive]}
                  onPress={() => setGradingService(srv)}
                  testID={`grading-service-${srv}`}
                  accessibilityRole="button"
                  accessibilityLabel={`Grading service ${srv}`}
                  accessibilityState={{ selected: gradingService === srv }}
                >
                  <Text
                    style={[
                      styles.servicePillText,
                      gradingService === srv && styles.servicePillTextActive,
                    ]}
                  >
                    {srv}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>

            <View style={styles.row}>
              <View style={{ flex: 1, marginRight: 8 }}>
                <Text style={styles.subLabel}>Grade</Text>
                <TextInput
                  testID="grade-input"
                  style={styles.input}
                  value={grade}
                  onChangeText={setGrade}
                  placeholder="e.g. MS 65"
                  placeholderTextColor="#94A3B8"
                />
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.subLabel}>Cert Number</Text>
                <TextInput
                  testID="cert-number-input"
                  style={styles.input}
                  value={certNumber}
                  onChangeText={setCertNumber}
                  placeholder="e.g. 4829104"
                  placeholderTextColor="#94A3B8"
                />
              </View>
            </View>
          </View>
        )}

        {(category === 'COIN' ||
          category === 'BAR' ||
          category === 'ROUND' ||
          category === 'FLIPPER' ||
          category === 'OTHER' ||
          category === 'CARD' ||
          category === 'PAPER' ||
          category === 'SLAB') && (
          <View style={{ marginBottom: 14 }}>
            <Text style={styles.subLabel}>Metal Type</Text>
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ marginTop: 4 }}>
              {METAL_TYPES.map((m) => (
                <TouchableOpacity
                  key={m}
                  onPress={() => setMetalType(m)}
                  accessibilityRole="button"
                  accessibilityLabel={`Metal ${m}`}
                  accessibilityState={{ selected: metalType === m }}
                  style={[
                    styles.servicePill,
                    metalType === m && styles.servicePillActive,
                  ]}
                >
                  <Text
                    style={[
                      styles.servicePillText,
                      metalType === m && styles.servicePillTextActive,
                    ]}
                  >
                    {m}
                  </Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
          </View>
        )}

        {/* Financial & Valuation Section */}
        <View style={styles.row}>
          <View style={{ flex: 1, marginRight: 8 }}>
            <Text style={styles.label}>Purchase Price ($)</Text>
            <TextInput
              testID="purchase-price-input"
              style={styles.input}
              value={purchasePrice}
              onChangeText={setPurchasePrice}
              placeholder="0.00"
              placeholderTextColor="#94A3B8"
              keyboardType="decimal-pad"
            />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={styles.label}>Current Valuation ($)</Text>
            <TextInput
              testID="valuation-input"
              style={styles.input}
              value={valuation}
              onChangeText={setValuation}
              placeholder="0.00"
              placeholderTextColor="#94A3B8"
              keyboardType="decimal-pad"
            />
          </View>
        </View>

        <Text style={styles.label}>Notes</Text>
        <TextInput
          style={[styles.input, { minHeight: 60 }]}
          value={notes}
          onChangeText={setNotes}
          placeholder="Condition, luster, or provenance..."
          placeholderTextColor="#94A3B8"
          multiline
        />

        {/* Attribution & PMD Triage Section */}
        <View style={{ marginTop: 8, gap: 8 }}>
          <View style={styles.row}>
            <View style={{ flex: 1, marginRight: 8 }}>
              <Text style={styles.label}>FS #</Text>
              <TextInput
                style={styles.input}
                value={fsNumber}
                onChangeText={setFsNumber}
                placeholder="FS-101"
                placeholderTextColor="#94A3B8"
                autoCapitalize="characters"
              />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.label}>VAM #</Text>
              <TextInput
                style={styles.input}
                value={vamNumber}
                onChangeText={setVamNumber}
                placeholder="VAM-14"
                placeholderTextColor="#94A3B8"
                autoCapitalize="characters"
              />
            </View>
          </View>
          <View style={styles.row}>
            <View style={{ flex: 1, marginRight: 8 }}>
              <Text style={styles.label}>Overton #</Text>
              <TextInput
                style={styles.input}
                value={overtonNumber}
                onChangeText={setOvertonNumber}
                placeholder="O-101"
                placeholderTextColor="#94A3B8"
                autoCapitalize="characters"
              />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.label}>Sheldon #</Text>
              <TextInput
                style={styles.input}
                value={sheldonNumber}
                onChangeText={setSheldonNumber}
                placeholder="S-1"
                placeholderTextColor="#94A3B8"
                autoCapitalize="characters"
              />
            </View>
          </View>
          <Text style={styles.label}>CONECA #</Text>
          <TextInput
            style={styles.input}
            value={conecaNumber}
            onChangeText={setConecaNumber}
            placeholder="DDO-001"
            placeholderTextColor="#94A3B8"
            autoCapitalize="characters"
          />

          {category !== 'CARD' && category !== 'PAPER' ? (
            <View style={{ marginVertical: 6, gap: 8 }}>
              <ExperienceModeSwitcher
                value={expMode}
                onChange={(mode) => {
                  setExpMode(mode);
                  void api.updateProfile({ experience_mode: mode }).catch(() => {});
                }}
              />
              {expMode === 'BEGINNER' ? (() => {
                const callouts = formatBeginnerCallouts({
                  title: name,
                  series,
                  year,
                  denomination,
                  metal_type: metalType,
                  purity,
                });
                return callouts.length > 0 ? (
                  <View style={{ padding: 10, borderRadius: 10, borderWidth: 1, borderColor: 'rgba(245,158,11,0.4)', backgroundColor: 'rgba(245,158,11,0.1)', gap: 4 }}>
                    {callouts.map((c, idx) => (
                      <View key={`${c.kind}-${idx}`}>
                        <Text style={{ color: '#FDE68A', fontSize: 12, fontWeight: '700' }}>{c.title}</Text>
                        <Text style={{ color: '#CBD5E1', fontSize: 11 }}>{c.body}</Text>
                      </View>
                    ))}
                  </View>
                ) : null;
              })() : null}
              <GradingModifiersSection
                series={series}
                title={name}
                grade={grade || estimatedGrade}
                value={modifiers}
                onChange={(patch) => setModifiers((prev) => ({ ...prev, ...patch }))}
              />
            </View>
          ) : null}

          {(() => {
          const mismatch = detectTitleDenominationMismatch(name, denomination, series);
          if (!mismatch) return null;
          return (
            <View
              testID="title-denom-mismatch-banner"
              style={[
                styles.noticeBox,
                { borderColor: '#F59E0B', backgroundColor: 'rgba(245,158,11,0.12)', marginTop: 10 },
              ]}
              accessibilityRole="alert"
              accessibilityLiveRegion="polite"
            >
              <AlertCircle color="#F59E0B" size={16} />
              <View style={{ flex: 1, gap: 6 }}>
                <Text style={[styles.noticeText, { color: '#FDE68A' }]}>{mismatch.message}</Text>
                <TouchableOpacity
                  testID="sync-title-denom-btn"
                  onPress={() => {
                    const synced = syncFieldsFromTitle(name, {
                      denomination,
                      series,
                      staticRefKey,
                    });
                    setDenomination(synced.denomination);
                    setSeries(synced.series);
                    setStaticRefKey(synced.staticRefKey);
                  }}
                  style={{
                    alignSelf: 'flex-start',
                    paddingHorizontal: 10,
                    paddingVertical: 6,
                    borderRadius: 8,
                    backgroundColor: '#F59E0B',
                  }}
                  accessibilityRole="button"
                >
                  <Text style={{ color: '#0B0F19', fontSize: 12, fontWeight: '700' }}>
                    Sync to {mismatch.label} ({mismatch.expectedDenomination})
                  </Text>
                </TouchableOpacity>
              </View>
            </View>
          );
        })()}
        {(() => {
            const scanCatalogCode =
              spotChecks.find((c) => c.kind === 'VARIETY' && c.catalog_code)?.catalog_code ||
              fsNumber ||
              vamNumber ||
              overtonNumber ||
              sheldonNumber ||
              conecaNumber;
            const specificOverlay = findSpecificDieMarkerOverlay({
              series,
              title: name,
              year,
              catalogCode: scanCatalogCode,
            });
            const canTriageScan = isEligibleForCoinTriage({
              category,
              title: name,
              series,
              error_type: errorType,
              fs_number: fsNumber,
              vam_number: vamNumber,
              overton_number: overtonNumber,
              sheldon_number: sheldonNumber,
              coneca_number: conecaNumber,
              error_classification: errorClassification,
            });
            if (!canTriageScan) return null;
            return (
              <>
                <TouchableOpacity
                  style={styles.aiButton}
                  onPress={() => setTriageOpen((o) => !o)}
                  accessibilityRole="button"
                >
                  <Text style={styles.aiButtonText}>
                    {triageOpen ? 'Hide PMD vs Error Triage' : 'PMD vs Error Triage'}
                  </Text>
                </TouchableOpacity>

                {triageOpen ? (
                  <PmdTriageWizard
                    seriesHint={series || name}
                    itemTitle={name}
                    knownVarietyTitle={specificOverlay?.title || null}
                    onApplyOutcome={(patch: AttributionPatch) => {
                      setAttributionStatus(patch.attribution_status);
                      setErrorClassification(patch.error_classification);
                      setPmdType(patch.pmd_type);
                      if (patch.fs_number) setFsNumber(patch.fs_number);
                      if (patch.vam_number) setVamNumber(patch.vam_number);
                      if (patch.overton_number) setOvertonNumber(patch.overton_number);
                      if (patch.sheldon_number) setSheldonNumber(patch.sheldon_number);
                      if (patch.coneca_number) setConecaNumber(patch.coneca_number);
                      setTriageOpen(false);
                    }}
                    onClose={() => setTriageOpen(false)}
                  />
                ) : null}
              </>
            );
          })()}

          {spotChecks.length > 0 ? (
            <View style={{ gap: 8 }}>
              {(() => {
          const mismatch = detectTitleDenominationMismatch(name, denomination, series);
          if (!mismatch) return null;
          return (
            <View
              testID="title-denom-mismatch-banner"
              style={[
                styles.noticeBox,
                { borderColor: '#F59E0B', backgroundColor: 'rgba(245,158,11,0.12)', marginTop: 10 },
              ]}
              accessibilityRole="alert"
              accessibilityLiveRegion="polite"
            >
              <AlertCircle color="#F59E0B" size={16} />
              <View style={{ flex: 1, gap: 6 }}>
                <Text style={[styles.noticeText, { color: '#FDE68A' }]}>{mismatch.message}</Text>
                <TouchableOpacity
                  testID="sync-title-denom-btn"
                  onPress={() => {
                    const synced = syncFieldsFromTitle(name, {
                      denomination,
                      series,
                      staticRefKey,
                    });
                    setDenomination(synced.denomination);
                    setSeries(synced.series);
                    setStaticRefKey(synced.staticRefKey);
                  }}
                  style={{
                    alignSelf: 'flex-start',
                    paddingHorizontal: 10,
                    paddingVertical: 6,
                    borderRadius: 8,
                    backgroundColor: '#F59E0B',
                  }}
                  accessibilityRole="button"
                >
                  <Text style={{ color: '#0B0F19', fontSize: 12, fontWeight: '700' }}>
                    Sync to {mismatch.label} ({mismatch.expectedDenomination})
                  </Text>
                </TouchableOpacity>
              </View>
            </View>
          );
        })()}
        {(() => {
                if (!spotChecks.some((c) => c.kind === 'VARIETY')) return null;
                const overlayDef = findSpecificDieMarkerOverlay({
                  series,
                  title: name,
                  year,
                  catalogCode: spotChecks.find((c) => c.kind === 'VARIETY' && c.catalog_code)?.catalog_code,
                });
                if (!overlayDef) return null;
                return (
                  <DieMarkerOverlay
                    overlay={overlayDef}
                    series={series}
                    title={name}
                    year={year}
                    catalogCode={spotChecks.find((c) => c.kind === 'VARIETY' && c.catalog_code)?.catalog_code}
                    obverseImageUrl={obverseUri}
                    reverseImageUrl={reverseUri}
                  />
                );
              })()}
              {spotChecks.map((chk, idx) => (
                <View key={`${chk.kind}-${idx}`} style={styles.errorBox}>
                  <View style={{ flex: 1, gap: 4 }}>
                    <Text style={{ color: '#FDE68A', fontWeight: '700', fontSize: 12 }}>{chk.title}</Text>
                    {chk.how_to_check.map((line, i) => (
                      <Text key={i} style={{ color: '#CBD5E1', fontSize: 11 }}>
                        • {line}
                      </Text>
                    ))}
                    {chk.kind === 'VARIETY' ? (
                      <TouchableOpacity
                        style={{ marginTop: 4, alignSelf: 'flex-start', paddingHorizontal: 10, paddingVertical: 6, borderRadius: 6, backgroundColor: '#F59E0B' }}
                        onPress={() => {
                          const routed = routeCatalogCodeToField(chk.catalog_code, series || name);
                          setAttributionStatus('CONFIRMED');
                          setErrorClassification('DIE_VARIETY');
                          setPmdType('NONE');
                          if (chk.error_type) setErrorType(chk.error_type);
                          if (routed.fs_number) setFsNumber(routed.fs_number);
                          if (routed.vam_number) setVamNumber(routed.vam_number);
                          if (routed.overton_number) setOvertonNumber(routed.overton_number);
                          if (routed.sheldon_number) setSheldonNumber(routed.sheldon_number);
                          if (routed.coneca_number) setConecaNumber(routed.coneca_number);
                        }}
                      >
                        <Text style={{ color: '#0B0F19', fontWeight: '700', fontSize: 11 }}>Confirm variety</Text>
                      </TouchableOpacity>
                    ) : null}
                  </View>
                </View>
              ))}
            </View>
          ) : null}
        </View>

        {/* Upload Error & Resilient Retry Banner */}
        {uploadError && (
          <View
            style={styles.errorBox}
            testID="upload-retry-banner"
            accessibilityRole="alert"
            accessibilityLiveRegion="polite"
          >
            <AlertCircle color="#EF4444" size={18} />
            <View style={{ flex: 1 }}>
              <Text style={styles.errorBoxText}>{uploadError}</Text>
            </View>
          </View>
        )}

        {/* Action Button: Save / Retry */}
        <TouchableOpacity
          testID="save-to-vault-btn"
          style={[styles.saveButton, isSaving && styles.buttonDisabled]}
          onPress={handleSaveToVault}
          disabled={isSaving}
          accessibilityRole="button"
          accessibilityLabel={uploadError ? 'Retry Photo Upload' : 'Add to Vault'}
          accessibilityState={{ disabled: isSaving, busy: isSaving }}
        >
          {isSaving ? (
            <View style={styles.loadingRow}>
              <ActivityIndicator color="#0B0F19" />
              <Text style={styles.saveButtonText}>
                {uploadStatus === 'creating_item'
                  ? 'Creating Item...'
                  : uploadStatus === 'uploading_obverse'
                  ? isGraded || category === 'SLAB'
                    ? 'Saving coin + full slab (Front)...'
                    : 'Uploading Front Photo...'
                  : isGraded || category === 'SLAB'
                    ? 'Saving coin + full slab (Back)...'
                    : 'Uploading Back Photo...'}
              </Text>
            </View>
          ) : (
            <>
              <CheckCircle2 color="#0B0F19" size={18} />
              <Text style={styles.saveButtonText}>
                {uploadError ? 'Retry Photo Upload' : 'Add to Vault'}
              </Text>
            </>
          )}
        </TouchableOpacity>
      </View>
    </ScrollView>

    <PhotoCropModal
      visible={cropTarget !== null}
      uri={cropTarget === 'obverse' ? obverseUri : cropTarget === 'reverse' ? reverseUri : null}
      title={cropTarget === 'obverse' ? 'Crop front photo' : 'Crop back photo'}
      onCancel={() => setCropTarget(null)}
      onApply={handleCropApplied}
    />
    </KeyboardAvoidingView>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0B0F19',
  },
  contentContainer: {
    padding: 16,
    paddingBottom: 40,
  },
  photosRow: {
    flexDirection: 'row',
    gap: 8,
    marginBottom: 16,
    alignItems: 'center',
  },
  photoBox: {
    flex: 1,
    backgroundColor: '#131B2E',
    borderRadius: 12,
    padding: 8,
    borderWidth: 1,
    borderColor: '#1E293B',
    alignItems: 'center',
  },
  photoBoxHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    width: '100%',
    alignItems: 'center',
    marginBottom: 6,
  },
  photoLabel: {
    color: '#94A3B8',
    fontSize: 11,
    fontWeight: '600',
  },
  rotateBtn: {
    minWidth: 44,
    minHeight: 44,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#1E293B',
    borderRadius: 8,
  },
  swapBtn: {
    width: 44,
    height: 44,
    borderRadius: 22,
    backgroundColor: '#1E293B',
    borderWidth: 1,
    borderColor: '#334155',
    justifyContent: 'center',
    alignItems: 'center',
  },
  photo: {
    width: '100%',
    height: 130,
    borderRadius: 8,
    backgroundColor: '#000',
  },
  emptyPhoto: {
    width: '100%',
    minHeight: 130,
    borderRadius: 8,
    backgroundColor: '#0B0F19',
    justifyContent: 'center',
    alignItems: 'center',
  },
  emptyText: {
    color: '#94A3B8',
    fontSize: 12,
  },
  aiButton: {
    backgroundColor: '#38BDF8',
    borderRadius: 8,
    minHeight: 48,
    padding: 14,
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: 8,
    marginBottom: 12,
  },
  aiButtonText: {
    color: '#0B0F19',
    fontWeight: '700',
    fontSize: 14,
  },
  noticeBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: '#78350F25',
    borderWidth: 1,
    borderColor: '#F59E0B',
    padding: 10,
    borderRadius: 8,
    marginBottom: 12,
  },
  noticeText: {
    color: '#FDE68A',
    fontSize: 12,
    flex: 1,
  },
  candidatesCard: {
    backgroundColor: '#131B2E',
    borderRadius: 12,
    padding: 12,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#38BDF840',
  },
  candidatesTitle: {
    color: '#38BDF8',
    fontSize: 12,
    fontWeight: '700',
    marginBottom: 8,
    textTransform: 'uppercase',
  },
  candidateRow: {
    flexDirection: 'row',
    alignItems: 'center',
    minHeight: 44,
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: '#1E293B',
  },
  candidateName: {
    color: '#F8FAFC',
    fontSize: 13,
    fontWeight: '600',
  },
  candidateDetail: {
    color: '#94A3B8',
    fontSize: 11,
    marginTop: 2,
  },
  confidencePill: {
    backgroundColor: '#10B98125',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#10B981',
  },
  confidenceText: {
    color: '#10B981',
    fontSize: 10,
    fontWeight: '700',
  },
  formCard: {
    backgroundColor: '#131B2E',
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: '#1E293B',
    marginBottom: 24,
  },
  formTitle: {
    color: '#F8FAFC',
    fontSize: 16,
    fontWeight: '700',
    marginBottom: 16,
  },
  label: {
    color: '#94A3B8',
    fontSize: 13,
    fontWeight: '600',
    marginBottom: 6,
  },
  subLabel: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '600',
    marginBottom: 4,
  },
  input: {
    backgroundColor: '#0B0F19',
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#334155',
    color: '#F8FAFC',
    padding: 12,
    fontSize: 14,
    marginBottom: 14,
  },
  row: {
    flexDirection: 'row',
  },
  categoryRow: {
    flexDirection: 'row',
    gap: 6,
    marginBottom: 14,
    flexWrap: 'wrap',
  },
  categoryPill: {
    paddingHorizontal: 12,
    minHeight: 44,
    justifyContent: 'center',
    borderRadius: 8,
    backgroundColor: '#0B0F19',
    borderWidth: 1,
    borderColor: '#334155',
  },
  categoryPillActive: {
    borderColor: '#F59E0B',
    backgroundColor: '#F59E0B20',
  },
  categoryPillText: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '600',
  },
  categoryPillTextActive: {
    color: '#F59E0B',
  },
  slabToggleHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    minHeight: 44,
    paddingHorizontal: 12,
    backgroundColor: '#0B0F19',
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#334155',
    marginBottom: 12,
  },
  slabToggleLeft: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  slabToggleTitle: {
    color: '#94A3B8',
    fontSize: 13,
    fontWeight: '600',
  },
  slabToggleTitleActive: {
    color: '#F8FAFC',
  },
  slabFieldsBox: {
    backgroundColor: '#0B0F1980',
    padding: 12,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#1E293B',
    marginBottom: 14,
  },
  gradingScroll: {
    flexDirection: 'row',
    marginBottom: 12,
  },
  servicePill: {
    paddingHorizontal: 12,
    minHeight: 44,
    justifyContent: 'center',
    borderRadius: 6,
    backgroundColor: '#1E293B',
    marginRight: 6,
    borderWidth: 1,
    borderColor: '#334155',
  },
  servicePillActive: {
    borderColor: '#F59E0B',
    backgroundColor: '#F59E0B25',
  },
  servicePillText: {
    color: '#94A3B8',
    fontSize: 11,
    fontWeight: '700',
  },
  servicePillTextActive: {
    color: '#F59E0B',
  },
  errorBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: '#450A0AE0',
    borderWidth: 1,
    borderColor: '#EF4444',
    padding: 12,
    borderRadius: 8,
    marginBottom: 14,
  },
  errorBoxText: {
    color: '#FEE2E2',
    fontSize: 12,
  },
  saveButton: {
    backgroundColor: '#F59E0B',
    borderRadius: 8,
    minHeight: 48,
    padding: 14,
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: 8,
    marginTop: 4,
  },
  buttonDisabled: {
    opacity: 0.6,
  },
  loadingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  saveButtonText: {
    color: '#0B0F19',
    fontWeight: '700',
    fontSize: 15,
  },
  noticeBanner: {
    backgroundColor: '#1E293B',
    borderRadius: 8,
    padding: 10,
    borderWidth: 1,
    borderColor: '#334155',
    marginBottom: 12,
  },
});
