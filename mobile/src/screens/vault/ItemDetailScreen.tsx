import React, { useRef, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  Image,
  ActivityIndicator,
  TouchableOpacity,
  Alert,
  Modal,
  useWindowDimensions,
  NativeSyntheticEvent,
  NativeScrollEvent,
} from 'react-native';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import * as ImagePicker from 'expo-image-picker';
import { manipulateAsync, SaveFormat } from 'expo-image-manipulator';
import {
  api,
  CollectionItem,
  ContainerNode,
  ValuationHistoryEntry,
  resolveMediaUrl,
  openSafeExternalUrl,
} from '../../services/api';
import { printBleLabel, scanBleDevices } from '../../services/nativeBluetooth';
import { useAuth } from '../../context/AuthContext';
import { useWorkspacePermissions } from '../../hooks/useWorkspacePermissions';
import { useNetworkStatus } from '../../hooks/useNetworkStatus';
import { ZoomableImage } from '../../components/ZoomableImage';
import { CachedMediaImage } from '../../components/CachedMediaImage';
import { PhotoCropModal } from '../../components/PhotoCropModal';
import { ValuationBreakdownCard } from '../../components/ValuationBreakdownCard';
import { DieMarkerOverlay } from '../../components/DieMarkerOverlay';
import { PmdTriageWizard } from '../../components/PmdTriageWizard';
import { VerificationLabCard } from '../../components/VerificationLabCard';
import { EstimatedGradeCard } from '../../components/EstimatedGradeCard';
import { ItemFormModal } from './ItemFormModal';
import { buildSpecCards, formatVaultWeight } from '../../utils/itemSpecs';
import { findSpecificDieMarkerOverlay, isEligibleForCoinTriage } from '../../utils/attribution';
import {
  Trash2,
  Sparkles,
  X,
  Pencil,
  Copy,
  ShieldCheck,
  Star,
  RotateCw,
  RotateCcw,
  Crop,
  ImagePlus,
  Lock,
  Unlock,
  WifiOff,
} from 'lucide-react-native';

const PHOTO_LABEL_DISPLAY: Record<string, string> = {
  OBVERSE: 'Front Coin',
  REVERSE: 'Back Coin',
  SLAB_FRONT: 'Full Slab Front',
  SLAB_BACK: 'Full Slab Back',
  SLAB_LABEL: 'Slab Label',
  ASSAY: 'Assay',
  RECEIPT: 'Receipt',
  OTHER: 'Other',
};
const PHOTO_LABEL_ORDER = [
  'OBVERSE',
  'REVERSE',
  'SLAB_FRONT',
  'SLAB_BACK',
  'SLAB_LABEL',
  'ASSAY',
  'RECEIPT',
  'OTHER',
];
const NEW_PHOTO_LABELS = ['OBVERSE', 'REVERSE', 'SLAB_LABEL', 'ASSAY', 'RECEIPT', 'OTHER'] as const;

export const ItemDetailScreen: React.FC<{ route: any; navigation: any }> = ({
  route,
  navigation,
}) => {
  const { id } = route.params;
  const { currentWorkspace } = useAuth();
  const { canEdit } = useWorkspacePermissions();
  const { isOffline } = useNetworkStatus();
  const queryClient = useQueryClient();
  const insets = useSafeAreaInsets();
  const { width: windowWidth, height: windowHeight } = useWindowDimensions();

  const [lightboxVisible, setLightboxVisible] = useState(false);
  const [activePhotoIndex, setActivePhotoIndex] = useState(0);
  const [isAppraising, setIsAppraising] = useState(false);
  const [appraisalStep, setAppraisalStep] = useState<string | null>(null);
  const [editVisible, setEditVisible] = useState(false);
  const [showOverlay, setShowOverlay] = useState(false);
  const [showTriage, setShowTriage] = useState(false);
  const [cropUri, setCropUri] = useState<string | null>(null);
  const [cropPhotoId, setCropPhotoId] = useState<string | null>(null);
  const [newPhotoLabel, setNewPhotoLabel] = useState<string>('OTHER');
  const [photoBusy, setPhotoBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [editError, setEditError] = useState<string | null>(null);
  const carouselRef = useRef<React.ComponentRef<typeof ScrollView>>(null);

  const itemKey = ['item', currentWorkspace?.id, id];

  const {
    data: item,
    isLoading,
    isError,
    error,
    refetch,
    isRefetching,
    fetchStatus,
  } = useQuery<CollectionItem>({
    queryKey: itemKey,
    queryFn: () => api.getItem(id),
  });

  const { data: valuations = [] } = useQuery<ValuationHistoryEntry[]>({
    queryKey: ['item-valuations', currentWorkspace?.id, id],
    queryFn: async () => {
      if (typeof api.getItemValuations !== 'function') return [];
      return (await api.getItemValuations(id)) || [];
    },
    enabled: Boolean(item),
  });

  const { data: containers = [] } = useQuery<ContainerNode[]>({
    queryKey: ['containers', currentWorkspace?.id],
    queryFn: async () => {
      if (typeof api.getContainers !== 'function') return [];
      return (await api.getContainers()) || [];
    },
    enabled: canEdit && Boolean(item),
  });

  const refreshItem = () => {
    queryClient.invalidateQueries({ queryKey: itemKey });
    queryClient.invalidateQueries({ queryKey: ['item-valuations', currentWorkspace?.id, id] });
    queryClient.invalidateQueries({ queryKey: ['items'] });
    queryClient.invalidateQueries({ queryKey: ['summary'] });
    queryClient.invalidateQueries({ queryKey: ['containers'] });
  };

  const deleteMutation = useMutation({
    mutationFn: () => api.deleteItem(id),
    onSuccess: async () => {
      // Drop the item from cached vault pages immediately so Vault doesn't show a ghost row.
      queryClient.setQueriesData({ queryKey: ['items'] }, (old: unknown) => {
        if (!old || typeof old !== 'object' || !('pages' in old)) return old;
        const data = old as {
          pages: Array<{ items: Array<{ id: string }>; total?: number; [k: string]: unknown }>;
          pageParams: unknown;
        };
        return {
          ...data,
          pages: data.pages.map((page) => {
            const nextItems = page.items.filter((item) => item.id !== id);
            const removed = page.items.length - nextItems.length;
            return {
              ...page,
              items: nextItems,
              total:
                typeof page.total === 'number' ? Math.max(0, page.total - removed) : page.total,
            };
          }),
        };
      });
      queryClient.removeQueries({ queryKey: itemKey });
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['items'] }),
        queryClient.invalidateQueries({ queryKey: ['summary'] }),
        queryClient.invalidateQueries({ queryKey: ['containers'] }),
      ]);
      navigation.goBack();
    },
    onError: (err: any) => setActionError(err?.message || 'Failed to delete item.'),
  });

  const updateMutation = useMutation({
    mutationFn: (payload: Partial<CollectionItem>) => api.updateItem(id, payload),
    onSuccess: () => {
      setEditVisible(false);
      setEditError(null);
      refreshItem();
    },
    onError: (err: any) => setEditError(err?.message || 'Failed to save changes.'),
  });

  const lockMutation = useMutation({
    mutationFn: (locked: boolean) =>
      api.updateItem(id, { lock_market_value: locked } as Partial<CollectionItem>),
    onSuccess: refreshItem,
    onError: (err: any) => setActionError(err?.message || 'Failed to update value lock.'),
  });

  const itemLockMutation = useMutation({
    mutationFn: (locked: boolean) =>
      api.updateItem(id, { is_locked: locked } as Partial<CollectionItem>),
    onSuccess: refreshItem,
    onError: (err: any) => setActionError(err?.message || 'Failed to update item lock.'),
  });

  const handleDelete = () => {
    if (!canEdit) return;
    Alert.alert('Delete Item', 'Are you sure you want to remove this item from your vault?', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Delete',
        style: 'destructive',
        onPress: () => deleteMutation.mutate(),
      },
    ]);
  };

  const handleDuplicate = () => {
    if (!canEdit) return;
    Alert.alert('Duplicate Item', 'Create a copy of this item in your vault?', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Duplicate',
        onPress: async () => {
          setActionError(null);
          try {
            const copy = await api.duplicateItem(id);
            queryClient.invalidateQueries({ queryKey: ['items'] });
            queryClient.invalidateQueries({ queryKey: ['summary'] });
            const go = navigation.push || navigation.navigate;
            go?.call(navigation, 'ItemDetail', { id: copy.id });
          } catch (err: any) {
            setActionError(err?.message || 'Failed to duplicate item.');
          }
        },
      },
    ]);
  };

  const handleVerifyCert = async () => {
    setActionError(null);
    try {
      const res = await api.getCertUrl(id);
      if (!res?.url) {
        Alert.alert('Verification Unavailable', 'No verification link is available for this grading service.');
        return;
      }
      const opened = await openSafeExternalUrl(res.url);
      if (!opened) {
        Alert.alert('Could Not Open Link', 'The verification link could not be opened safely.');
      }
    } catch (err: any) {
      setActionError(err?.message || 'Failed to look up certificate.');
    }
  };

  const handleAppraise = async () => {
    if (isAppraising || !canEdit) return;
    setIsAppraising(true);
    setAppraisalStep('Requesting valuation...');
    try {
      const job = await api.appraiseItem(id);
      let currentJob = job;
      let pollCount = 0;
      // AI cascade (Gemini→Groq→OpenRouter→Ollama) can exceed 60s when primary providers
      // are rate-limited; keep polling long enough to avoid a false "failed" banner.
      while (
        (currentJob.status === 'PENDING' || currentJob.status === 'RUNNING') &&
        pollCount < 90
      ) {
        await new Promise((r) => setTimeout(r, 1200));
        pollCount++;
        currentJob = await api.getAppraisalJob(job.id);
        if (currentJob.steps) {
          const activeStep = Object.entries(currentJob.steps).find(([, s]) => s === 'RUNNING');
          if (activeStep) {
            setAppraisalStep(`Evaluating: ${activeStep[0].replace(/_/g, ' ').toLowerCase()}...`);
          }
        }
      }
      if (currentJob.status === 'COMPLETED') {
        setAppraisalStep('Appraisal completed!');
        refreshItem();
        setTimeout(() => {
          setAppraisalStep(null);
          setIsAppraising(false);
        }, 1500);
      } else {
        setAppraisalStep(currentJob.error_message || 'Appraisal failed');
        setTimeout(() => {
          setAppraisalStep(null);
          setIsAppraising(false);
        }, 2500);
      }
    } catch (err: any) {
      setAppraisalStep(err?.message || 'Failed to start appraisal');
      setTimeout(() => {
        setAppraisalStep(null);
        setIsAppraising(false);
      }, 2500);
    }
  };

  const runPhotoOp = async (op: () => Promise<unknown>, failMessage: string) => {
    if (!canEdit) return;
    setPhotoBusy(true);
    setActionError(null);
    try {
      await op();
      refreshItem();
    } catch (err: any) {
      setActionError(err?.message || failMessage);
    } finally {
      setPhotoBusy(false);
    }
  };

  const handleAddPhoto = async () => {
    if (!canEdit) return;
    try {
      const perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!perm.granted) {
        setActionError('Photo library permission is needed to add photos.');
        return;
      }
      const picked = await ImagePicker.launchImageLibraryAsync({
        mediaTypes: ['images'],
        allowsMultipleSelection: false,
        quality: 0.9,
      });
      if (picked.canceled || !picked.assets?.length) return;
      const asset = picked.assets[0];
      await runPhotoOp(async () => {
        const jpeg = await manipulateAsync(asset.uri, [], {
          compress: 0.92,
          format: SaveFormat.JPEG,
        });
        await api.uploadPhoto(id, jpeg.uri, newPhotoLabel as any, !(item?.photos?.length));
      }, 'Failed to upload photo.');
    } catch (err: any) {
      setActionError(err?.message || 'Could not open photo library.');
    }
  };

  const handleDeletePhoto = (photoId: string) => {
    Alert.alert('Delete Photo', 'Remove this photo from the item?', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Delete',
        style: 'destructive',
        onPress: () => {
          setActivePhotoIndex(0);
          void runPhotoOp(() => api.deletePhoto(id, photoId), 'Failed to delete photo.');
        },
      },
    ]);
  };

  const handleCropApplied = async (uri: string) => {
    const photo = (item?.photos || []).find((p) => p.id === cropPhotoId);
    setCropUri(null);
    setCropPhotoId(null);
    if (!photo) return;
    await runPhotoOp(
      async () => {
        // Replace the cropped photo in-place via replacePhotoId; primary flag is preserved.
        const uploaded = await api.uploadPhoto(
          id,
          uri,
          (photo.label as any) || 'OTHER',
          photo.is_primary,
          undefined,
          false,
          { autoCrop: false, replacePhotoId: photo.id }
        );
        // Fallback cleanup if talking to an older backend that ignores replace_photo_id.
        if (uploaded?.id && uploaded.id !== photo.id) {
          await api.deletePhoto(id, photo.id);
        }
      },
      'Failed to save cropped photo.'
    );
  };

  if (isLoading || (!item && fetchStatus === 'paused' && !isError)) {
    return (
      <View style={styles.center} testID="item-loading">
        {isOffline ? (
          <>
            <WifiOff color="#94A3B8" size={28} />
            <Text style={styles.centerText}>You're offline and this item isn't saved on your device yet.</Text>
          </>
        ) : (
          <ActivityIndicator size="large" color="#F59E0B" />
        )}
      </View>
    );
  }

  if (isError && !item) {
    return (
      <View style={styles.center} testID="item-error">
        <Text style={styles.errorTitle} accessibilityRole="header">
          Failed to load item
        </Text>
        <Text style={styles.centerText} accessibilityLiveRegion="polite">
          {error instanceof Error ? error.message : 'Please check your connection and try again.'}
        </Text>
        <TouchableOpacity
          style={styles.retryButton}
          onPress={() => refetch()}
          disabled={isRefetching}
          accessibilityRole="button"
          accessibilityLabel="Retry loading item"
          accessibilityState={{ disabled: isRefetching, busy: isRefetching }}
          testID="item-retry-button"
        >
          {isRefetching ? (
            <ActivityIndicator color="#0B0F19" />
          ) : (
            <Text style={styles.retryButtonText}>Retry</Text>
          )}
        </TouchableOpacity>
      </View>
    );
  }

  if (!item) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#F59E0B" />
      </View>
    );
  }

  const itemName = item.name || item.title || 'Untitled Item';
  const rawMarketVal =
    item.market_value || (item.total_market_value != null ? String(item.total_market_value) : null);
  const marketValDisplay = rawMarketVal
    ? rawMarketVal.startsWith('$')
      ? rawMarketVal
      : `$${rawMarketVal}`
    : 'Unvalued';
  const rawMeltVal =
    item.melt_value || (item.total_melt_value != null ? String(item.total_melt_value) : null);
  const showMelt = Boolean(
    item.metal_type &&
      item.metal_type !== 'NONE' &&
      rawMeltVal != null &&
      Number(rawMeltVal) > 0
  );
  const meltValDisplay = showMelt
    ? rawMeltVal!.startsWith('$')
      ? rawMeltVal!
      : `$${rawMeltVal}`
    : null;

  const validPhotos = [...(item.photos || [])]
    .filter((p) => p && (p.url || p.image_url || p.thumbnail_url))
    .sort((a, b) => {
      const ai = PHOTO_LABEL_ORDER.indexOf(a.label || 'OTHER');
      const bi = PHOTO_LABEL_ORDER.indexOf(b.label || 'OTHER');
      return (ai === -1 ? 99 : ai) - (bi === -1 ? 99 : bi);
    });
  const fallbackPhoto = resolveMediaUrl(item.primary_photo_url || item.primary_thumbnail_url);

  const allPhotos: Array<{ id: string; uri: string; label?: string }> =
    validPhotos.length > 0
      ? validPhotos.map((p, idx) => ({
          id: p.id || `p_${idx}`,
          uri: resolveMediaUrl(p.url || p.image_url || p.thumbnail_url) || '',
          label: PHOTO_LABEL_DISPLAY[p.label || ''] || p.label,
        }))
      : fallbackPhoto
      ? [{ id: 'fallback', uri: fallbackPhoto, label: 'PRIMARY' }]
      : [];

  const currentLightboxPhoto = allPhotos[activePhotoIndex] || allPhotos[0];
  const activePhoto = validPhotos[Math.min(activePhotoIndex, Math.max(validPhotos.length - 1, 0))];
  const slideWidth = windowWidth;
  const hasCert =
    item.grading_service && item.grading_service !== 'NONE' && Boolean(item.cert_number);
  const specCards = buildSpecCards(item);

  const onCarouselScrollEnd = (e: NativeSyntheticEvent<NativeScrollEvent>) => {
    const idx = Math.round(e.nativeEvent.contentOffset.x / Math.max(slideWidth, 1));
    if (!Number.isNaN(idx)) setActivePhotoIndex(idx);
  };

  const lightboxImageWidth = windowWidth;
  const lightboxImageHeight = Math.max(200, (windowHeight - insets.top - insets.bottom) * 0.75);

  return (
    <ScrollView style={styles.container} testID="item-detail-scroll">
      {!canEdit ? (
        <View
          style={styles.viewOnlyBanner}
          testID="view-only-banner"
          accessibilityRole="alert"
          accessibilityLabel="View-only access. You cannot edit this item."
        >
          <Lock color="#94A3B8" size={14} />
          <Text style={styles.viewOnlyText}>View-only access</Text>
        </View>
      ) : null}

      {/* Photos Carousel */}
      {validPhotos.length > 0 ? (
        <ScrollView
          ref={carouselRef}
          horizontal
          pagingEnabled
          showsHorizontalScrollIndicator={false}
          style={styles.photoCarousel}
          onMomentumScrollEnd={onCarouselScrollEnd}
        >
          {validPhotos.map((p, idx) => {
            const photoUri = resolveMediaUrl(p.url || p.image_url || p.thumbnail_url);
            const thumbUri = resolveMediaUrl(p.variants?.['320']?.url || p.thumbnail_url);
            return (
              <TouchableOpacity
                key={p.id || idx}
                style={[styles.carouselSlide, { width: slideWidth }]}
                activeOpacity={0.9}
                onPress={() => {
                  setActivePhotoIndex(idx);
                  setLightboxVisible(true);
                }}
                accessibilityRole="imagebutton"
                accessibilityLabel={`${PHOTO_LABEL_DISPLAY[p.label] || p.label || 'Item'} photo ${idx + 1} of ${validPhotos.length}${p.is_primary ? ', primary' : ''}. Double tap to enlarge.`}
                testID={`photo-slide-${idx}`}
              >
                {photoUri ? (
                  <CachedMediaImage
                    uri={photoUri}
                    placeholderUri={thumbUri}
                    variants={p.variants}
                    displayWidth={slideWidth}
                    blurPlaceholder={p.placeholder}
                    style={styles.heroImage}
                    contentFit="cover"
                    recyclingKey={p.id || `${id}-${idx}`}
                    invalidateQueryKeys={[itemKey, ['items']]}
                  />
                ) : null}
                {p.label ? (
                  <View style={styles.labelBadge}>
                    <Text style={styles.labelBadgeText}>
                      {PHOTO_LABEL_DISPLAY[p.label] || p.label}
                      {p.is_primary ? '  ★' : ''}
                    </Text>
                  </View>
                ) : null}
              </TouchableOpacity>
            );
          })}
        </ScrollView>
      ) : fallbackPhoto ? (
        <View style={styles.photoCarousel}>
          <TouchableOpacity
            style={[styles.carouselSlide, { width: slideWidth }]}
            activeOpacity={0.9}
            onPress={() => {
              setActivePhotoIndex(0);
              setLightboxVisible(true);
            }}
            accessibilityRole="imagebutton"
            accessibilityLabel="Item photo. Double tap to enlarge."
            testID="photo-slide-fallback"
          >
            <CachedMediaImage
              uri={fallbackPhoto}
              placeholderUri={resolveMediaUrl(item.primary_thumbnail_url)}
              variants={item.primary_variants}
              displayWidth={slideWidth}
              blurPlaceholder={item.primary_placeholder}
              style={styles.heroImage}
              contentFit="cover"
              recyclingKey={`fallback-${id}`}
              invalidateQueryKeys={[itemKey, ['items']]}
            />
          </TouchableOpacity>
        </View>
      ) : (
        <View style={styles.noPhotoBox}>
          <Text style={styles.noPhotoText}>No Photos Uploaded</Text>
        </View>
      )}

      {/* Photo management (OWNER / EDITOR only) */}
      {canEdit ? (
        <View style={styles.photoTools} testID="photo-tools">
          {activePhoto ? (
            <View style={styles.photoToolRow}>
              <TouchableOpacity
                style={[styles.toolBtn, photoBusy && styles.disabled]}
                disabled={photoBusy || activePhoto.is_primary}
                onPress={() =>
                  void runPhotoOp(() => api.setPrimaryPhoto(id, activePhoto.id), 'Failed to set primary photo.')
                }
                accessibilityRole="button"
                accessibilityLabel="Set as primary photo"
                accessibilityState={{ disabled: photoBusy || activePhoto.is_primary, selected: activePhoto.is_primary }}
                testID="photo-set-primary-btn"
              >
                <Star color={activePhoto.is_primary ? '#F59E0B' : '#94A3B8'} size={18} />
                <Text style={styles.toolBtnText}>{activePhoto.is_primary ? 'Primary' : 'Set Primary'}</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.toolBtn, photoBusy && styles.disabled]}
                disabled={photoBusy}
                onPress={() =>
                  void runPhotoOp(() => api.rotatePhoto(id, activePhoto.id, 90), 'Failed to rotate photo.')
                }
                accessibilityRole="button"
                accessibilityLabel="Rotate photo 90 degrees"
                accessibilityState={{ disabled: photoBusy }}
                testID="photo-rotate-btn"
              >
                <RotateCw color="#94A3B8" size={18} />
                <Text style={styles.toolBtnText}>Rotate</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.toolBtn, photoBusy && styles.disabled]}
                disabled={photoBusy}
                onPress={() =>
                  void runPhotoOp(
                    () => api.togglePhotoLock(id, activePhoto.id, !activePhoto.is_locked),
                    'Failed to update photo lock.'
                  )
                }
                accessibilityRole="button"
                accessibilityLabel={activePhoto.is_locked ? 'Unlock photo' : 'Lock photo'}
                accessibilityState={{ disabled: photoBusy }}
                testID="photo-lock-btn"
              >
                {activePhoto.is_locked ? <Lock color="#F59E0B" size={18} /> : <Unlock color="#94A3B8" size={18} />}
                <Text style={styles.toolBtnText}>{activePhoto.is_locked ? 'Locked' : 'Lock'}</Text>
              </TouchableOpacity>
              {activePhoto.has_reversible_original ? (
                <TouchableOpacity
                  style={[styles.toolBtn, photoBusy && styles.disabled]}
                  disabled={photoBusy}
                  onPress={() =>
                    void runPhotoOp(() => api.revertPhoto(id, activePhoto.id), 'Failed to revert photo.')
                  }
                  accessibilityRole="button"
                  accessibilityLabel="Revert to Original"
                  accessibilityState={{ disabled: photoBusy }}
                  testID="photo-revert-btn"
                >
                  <RotateCcw color="#38BDF8" size={18} />
                  <Text style={styles.toolBtnText}>Revert</Text>
                </TouchableOpacity>
              ) : null}
              <TouchableOpacity
                style={[styles.toolBtn, photoBusy && styles.disabled]}
                disabled={photoBusy}
                onPress={() => {
                  const uri = resolveMediaUrl(activePhoto.url || activePhoto.image_url || activePhoto.thumbnail_url);
                  if (uri) {
                    setCropPhotoId(activePhoto.id);
                    setCropUri(uri);
                  }
                }}
                accessibilityRole="button"
                accessibilityLabel="Crop photo"
                accessibilityState={{ disabled: photoBusy }}
                testID="photo-crop-btn"
              >
                <Crop color="#94A3B8" size={18} />
                <Text style={styles.toolBtnText}>Crop</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.toolBtn, styles.toolBtnDanger, photoBusy && styles.disabled]}
                disabled={photoBusy}
                onPress={() => handleDeletePhoto(activePhoto.id)}
                accessibilityRole="button"
                accessibilityLabel="Delete photo"
                accessibilityState={{ disabled: photoBusy }}
                testID="photo-delete-btn"
              >
                <Trash2 color="#EF4444" size={18} />
                <Text style={[styles.toolBtnText, { color: '#FCA5A5' }]}>Delete</Text>
              </TouchableOpacity>
            </View>
          ) : null}

          <Text style={styles.toolLabel}>New photo label</Text>
          <ScrollView horizontal showsHorizontalScrollIndicator={false} keyboardShouldPersistTaps="handled">
            {NEW_PHOTO_LABELS.map((l) => (
              <TouchableOpacity
                key={l}
                style={[styles.labelPill, newPhotoLabel === l && styles.labelPillActive]}
                onPress={() => setNewPhotoLabel(l)}
                accessibilityRole="button"
                accessibilityLabel={`Label new photo as ${PHOTO_LABEL_DISPLAY[l]}`}
                accessibilityState={{ selected: newPhotoLabel === l }}
                testID={`new-photo-label-${l}`}
              >
                <Text style={[styles.labelPillText, newPhotoLabel === l && styles.labelPillTextActive]}>
                  {PHOTO_LABEL_DISPLAY[l]}
                </Text>
              </TouchableOpacity>
            ))}
          </ScrollView>
          <TouchableOpacity
            style={[styles.addPhotoBtn, photoBusy && styles.disabled]}
            disabled={photoBusy}
            onPress={handleAddPhoto}
            accessibilityRole="button"
            accessibilityLabel="Add photo from library"
            accessibilityState={{ disabled: photoBusy, busy: photoBusy }}
            testID="photo-add-btn"
          >
            {photoBusy ? <ActivityIndicator size="small" color="#0B0F19" /> : <ImagePlus color="#0B0F19" size={18} />}
            <Text style={styles.addPhotoText}>{photoBusy ? 'Working…' : 'Add Photo'}</Text>
          </TouchableOpacity>
        </View>
      ) : null}

      {/* Main Details */}
      <View style={styles.body}>
        {actionError ? (
          <View style={styles.errorBanner} accessibilityRole="alert" accessibilityLiveRegion="polite" testID="item-action-error">
            <Text style={styles.errorBannerText}>{actionError}</Text>
          </View>
        ) : null}

        <View style={styles.titleRow}>
          <View style={{ flex: 1 }}>
            <Text style={styles.name} accessibilityRole="header">
              {itemName}
            </Text>
            <Text style={styles.category}>{item.category}</Text>
            {formatVaultWeight(item) ? (
              <Text style={styles.containerText} testID="item-weight">
                {formatVaultWeight(item)}
              </Text>
            ) : null}
            {item.container_name ? (
              <Text style={styles.containerText}>In: {item.container_name}</Text>
            ) : null}
          </View>
          {canEdit ? (
            <View style={styles.titleActions}>
              <TouchableOpacity
                style={styles.iconAction}
                onPress={() => {
                  setEditError(null);
                  setEditVisible(true);
                }}
                accessibilityRole="button"
                accessibilityLabel="Edit item"
                testID="edit-item-button"
              >
                <Pencil color="#F8FAFC" size={20} />
              </TouchableOpacity>
              <TouchableOpacity
                style={styles.iconAction}
                onPress={handleDuplicate}
                accessibilityRole="button"
                accessibilityLabel="Duplicate item"
                testID="duplicate-item-button"
              >
                <Copy color="#F8FAFC" size={20} />
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.iconAction, styles.deleteButton]}
                onPress={handleDelete}
                accessibilityRole="button"
                accessibilityLabel="Delete item"
                testID="delete-item-button"
              >
                <Trash2 color="#EF4444" size={20} />
              </TouchableOpacity>
            </View>
          ) : null}
        </View>

        {/* Valuation Card with Appraise Trigger */}
        <View style={styles.valuationCard}>
          <View style={styles.valCol}>
            <Text style={styles.valLabel}>Estimated Market Value</Text>
            <Text style={styles.valValue}>{marketValDisplay}</Text>
          </View>
          {meltValDisplay && (
            <View style={styles.valCol}>
              <Text style={styles.valLabel}>Melt Value</Text>
              <Text style={styles.valSubValue}>{meltValDisplay}</Text>
            </View>
          )}

          {canEdit ? (
            <TouchableOpacity
              style={[styles.appraiseButton, isAppraising && styles.appraiseButtonDisabled]}
              onPress={handleAppraise}
              disabled={isAppraising}
              accessibilityRole="button"
              accessibilityLabel={isAppraising ? 'Appraising' : 'Appraise value'}
              accessibilityState={{ disabled: isAppraising, busy: isAppraising }}
              testID="appraise-button"
            >
              {isAppraising ? (
                <ActivityIndicator size="small" color="#F59E0B" />
              ) : (
                <Sparkles color="#F59E0B" size={16} />
              )}
              <Text style={styles.appraiseButtonText}>
                {isAppraising ? 'Appraising...' : 'Appraise Value'}
              </Text>
            </TouchableOpacity>
          ) : null}
        </View>

        {/* Live Appraisal Progress Banner */}
        {appraisalStep && (
          <View
            style={styles.appraisalBanner}
            testID="appraisal-progress-banner"
            accessibilityLiveRegion="polite"
            accessibilityRole="alert"
          >
            <ActivityIndicator size="small" color="#F59E0B" style={{ marginRight: 8 }} />
            <Text style={styles.appraisalBannerText}>{appraisalStep}</Text>
          </View>
        )}

        {/* Valuation Breakdown + History */}
        <ValuationBreakdownCard
          item={item}
          history={valuations}
          canEdit={canEdit}
          onReappraise={handleAppraise}
          reappraising={isAppraising}
          onToggleLock={(locked) => lockMutation.mutate(locked)}
          lockBusy={lockMutation.isPending}
        />

        {canEdit ? (
          <TouchableOpacity
            style={styles.toolBtn}
            disabled={itemLockMutation.isPending}
            onPress={() => itemLockMutation.mutate(!item.is_locked)}
            accessibilityRole="button"
            accessibilityLabel={item.is_locked ? 'Unlock item' : 'Lock item'}
            testID="item-lock-btn"
          >
            {item.is_locked ? <Lock color="#F59E0B" size={16} /> : <Unlock color="#94A3B8" size={16} />}
            <Text style={styles.toolBtnText}>
              {item.is_locked ? 'Item Locked (melt updates only)' : 'Lock Item'}
            </Text>
          </TouchableOpacity>
        ) : null}

        {/* Cert Verification */}
        {hasCert ? (
          <TouchableOpacity
            style={styles.certButton}
            onPress={handleVerifyCert}
            accessibilityRole="link"
            accessibilityLabel={`Verify ${item.grading_service} certificate ${item.cert_number}`}
            testID="verify-cert-button"
          >
            <ShieldCheck color="#38BDF8" size={18} />
            <Text style={styles.certButtonText}>
              Verify {item.grading_service} Cert #{item.cert_number}
            </Text>
          </TouchableOpacity>
        ) : null}

        <TouchableOpacity
          style={styles.toolBtn}
          testID="print-ble-label-btn"
          onPress={() => {
            void (async () => {
              setActionError(null);
              try {
                const printers = await scanBleDevices('printer', 3000);
                if (!printers.length) {
                  setActionError('No BLE thermal label printer found nearby.');
                  return;
                }
                await printBleLabel(printers[0].id, {
                  title: itemName,
                  subtitle: [item.category, item.metal_type, item.grade || item.estimated_grade]
                    .filter(Boolean)
                    .join(' · '),
                  barcode: item.cert_number || String(item.id).slice(0, 12),
                  price: marketValDisplay,
                });
                Alert.alert('Label Printed', `Sent label to ${printers[0].name}.`);
              } catch (err: any) {
                setActionError(err?.message || 'BLE label print failed.');
              }
            })();
          }}
          accessibilityRole="button"
          accessibilityLabel="Print BLE thermal label"
        >
          <Text style={styles.toolBtnText}>Print BLE Label</Text>
        </TouchableOpacity>

        {/* Die Marker Overlay & PMD Triage Controls */}
        {(() => {
          const itemCatalogCode =
            item.fs_number ||
            item.vam_number ||
            item.overton_number ||
            item.sheldon_number ||
            item.coneca_number;
          const specificOverlay = findSpecificDieMarkerOverlay({
            series: item.series,
            title: item.title,
            year: item.year,
            mintMark: item.mint_mark,
            catalogCode: itemCatalogCode,
          });
          const showDieMarkersBtn = specificOverlay !== null;
          const showPmdTriageBtn = canEdit && isEligibleForCoinTriage(item);

          return (
            <>
              {showDieMarkersBtn || showPmdTriageBtn ? (
                <View style={{ flexDirection: 'row', gap: 8, marginBottom: 12 }}>
                  {showDieMarkersBtn ? (
                    <TouchableOpacity
                      style={styles.triageRowButton}
                      onPress={() => setShowOverlay((v) => !v)}
                      accessibilityRole="button"
                      testID="toggle-die-markers-btn"
                    >
                      <Text style={styles.triageRowButtonText}>
                        {showOverlay ? 'Hide Die Markers' : 'Die Markers'}
                      </Text>
                    </TouchableOpacity>
                  ) : null}
                  {showPmdTriageBtn ? (
                    <TouchableOpacity
                      style={styles.triageRowButton}
                      onPress={() => setShowTriage((v) => !v)}
                      accessibilityRole="button"
                      testID="toggle-pmd-triage-btn"
                    >
                      <Text style={styles.triageRowButtonText}>
                        {showTriage ? 'Hide PMD Triage' : 'PMD Triage'}
                      </Text>
                    </TouchableOpacity>
                  ) : null}
                </View>
              ) : null}
              {showOverlay && specificOverlay ? (
                <View style={{ marginBottom: 12 }}>
                  <DieMarkerOverlay
                    overlay={specificOverlay}
                    series={item.series}
                    title={item.title}
                    year={item.year}
                    mintMark={item.mint_mark}
                    catalogCode={itemCatalogCode}
                    obverseImageUrl={resolveMediaUrl(
                      item.photos?.find((p) => p.label === 'OBVERSE')?.image_url || item.primary_photo_url
                    )}
                    reverseImageUrl={resolveMediaUrl(
                      item.photos?.find((p) => p.label === 'REVERSE')?.image_url || null
                    )}
                  />
                </View>
              ) : null}
              {showTriage && showPmdTriageBtn ? (
                <View style={{ marginBottom: 12 }}>
                  <PmdTriageWizard
                    seriesHint={item.series || item.title || ''}
                    itemTitle={item.title || ''}
                    knownVarietyTitle={specificOverlay?.title || null}
                    onApplyOutcome={(patch) => {
                      updateMutation.mutate(patch as Partial<CollectionItem>);
                      setShowTriage(false);
                    }}
                    onClose={() => setShowTriage(false)}
                  />
                </View>
              ) : null}
            </>
          );
        })()}

        <View style={{ marginBottom: 12 }}>
          <EstimatedGradeCard
            item={item}
            isSaving={updateMutation.isPending}
            onUpdateItem={
              canEdit
                ? async (patch) => {
                    await updateMutation.mutateAsync(patch as Partial<CollectionItem>);
                  }
                : undefined
            }
          />
        </View>

        <View style={{ marginBottom: 12 }}>
          <VerificationLabCard
            item={item}
            onSaved={() => queryClient.invalidateQueries({ queryKey: ['item', id] })}
          />
        </View>

        {/* Category specification cards */}
        {specCards.map((card) => (
          <View key={card.key} testID={`spec-card-${card.key}`}>
            <Text style={styles.sectionHeader} accessibilityRole="header">
              {card.title}
            </Text>
            <View style={styles.specsCard}>
              {card.rows.map((row) => (
                <View
                  style={styles.specRow}
                  key={`${card.key}_${row.label}`}
                  accessible
                  accessibilityLabel={`${row.label}: ${row.value}`}
                >
                  <Text style={styles.specLabel}>{row.label}</Text>
                  <Text
                    style={row.label === 'Grade' ? styles.specGrade : styles.specValue}
                  >
                    {row.value}
                  </Text>
                </View>
              ))}
            </View>
          </View>
        ))}

        {/* Notes */}
        {item.notes ? (
          <>
            <Text style={styles.sectionHeader} accessibilityRole="header">
              COLLECTOR NOTES
            </Text>
            <View style={styles.specsCard}>
              <Text style={styles.notesText}>{item.notes}</Text>
            </View>
          </>
        ) : null}
      </View>

      {/* Edit Item Modal */}
      {canEdit ? (
        <ItemFormModal
          visible={editVisible}
          mode="edit"
          item={item}
          containers={containers}
          submitting={updateMutation.isPending}
          errorMessage={editError}
          onClose={() => setEditVisible(false)}
          onSubmit={(payload) => updateMutation.mutate(payload)}
        />
      ) : null}

      {/* Crop / Rotate tool for existing photos */}
      <PhotoCropModal
        visible={Boolean(cropUri)}
        uri={cropUri}
        onCancel={() => {
          setCropUri(null);
          setCropPhotoId(null);
        }}
        onApply={handleCropApplied}
      />

      {/* Full-Screen Interactive Lightbox Modal */}
      <Modal
        visible={lightboxVisible}
        transparent={false}
        animationType="fade"
        onRequestClose={() => setLightboxVisible(false)}
        testID="photo-lightbox-modal"
      >
        <View style={styles.lightboxContainer}>
          <View style={[styles.lightboxHeader, { top: insets.top + 8 }]}>
            <Text style={styles.lightboxCounter} accessibilityLiveRegion="polite">
              {allPhotos.length > 1 ? `${activePhotoIndex + 1} / ${allPhotos.length}` : ''}
            </Text>
            <TouchableOpacity
              style={styles.lightboxCloseButton}
              onPress={() => setLightboxVisible(false)}
              hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
              accessibilityRole="button"
              accessibilityLabel="Close photo viewer"
              testID="lightbox-close-button"
            >
              <X color="#F8FAFC" size={24} />
            </TouchableOpacity>
          </View>

          <View style={styles.lightboxScrollContent}>
            {currentLightboxPhoto?.uri ? (
              <ZoomableImage
                key={currentLightboxPhoto.id}
                uri={currentLightboxPhoto.uri}
                width={lightboxImageWidth}
                height={lightboxImageHeight}
                testID="lightbox-active-image"
                accessibilityLabel={`${currentLightboxPhoto.label || 'Item'} photo. Pinch or double tap to zoom.`}
                invalidateQueryKeys={[itemKey, ['items']]}
              />
            ) : null}
          </View>

          {allPhotos.length > 1 && (
            <View style={[styles.lightboxThumbRow, { bottom: insets.bottom + 24 }]}>
              {allPhotos.map((p, idx) => (
                <TouchableOpacity
                  key={p.id || idx}
                  style={[
                    styles.lightboxThumbPill,
                    activePhotoIndex === idx && styles.lightboxThumbPillActive,
                  ]}
                  onPress={() => setActivePhotoIndex(idx)}
                  accessibilityRole="button"
                  accessibilityLabel={`Show ${p.label || `photo ${idx + 1}`}`}
                  accessibilityState={{ selected: activePhotoIndex === idx }}
                  testID={`lightbox-pill-${idx}`}
                >
                  <Text
                    style={[
                      styles.lightboxThumbText,
                      activePhotoIndex === idx && styles.lightboxThumbTextActive,
                    ]}
                  >
                    {p.label || `Photo ${idx + 1}`}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>
          )}
        </View>
      </Modal>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0B0F19',
  },
  center: {
    flex: 1,
    backgroundColor: '#0B0F19',
    justifyContent: 'center',
    alignItems: 'center',
    padding: 24,
    gap: 10,
  },
  centerText: { color: '#94A3B8', fontSize: 14, textAlign: 'center' },
  errorTitle: { color: '#F8FAFC', fontSize: 18, fontWeight: '700' },
  retryButton: {
    minHeight: 48,
    minWidth: 120,
    paddingHorizontal: 20,
    borderRadius: 10,
    backgroundColor: '#F59E0B',
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 6,
  },
  retryButtonText: { color: '#0B0F19', fontWeight: '700', fontSize: 15 },
  viewOnlyBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    minHeight: 36,
    paddingHorizontal: 16,
    backgroundColor: '#1E293B',
  },
  viewOnlyText: { color: '#CBD5E1', fontSize: 12, fontWeight: '700' },
  photoCarousel: {
    minHeight: 300,
  },
  carouselSlide: {
    minHeight: 300,
    height: 300,
    position: 'relative',
  },
  heroImage: {
    width: '100%',
    height: '100%',
    resizeMode: 'cover',
  },
  labelBadge: {
    position: 'absolute',
    bottom: 12,
    left: 12,
    backgroundColor: '#000000B0',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 6,
  },
  labelBadgeText: {
    color: '#F8FAFC',
    fontSize: 12,
    fontWeight: '700',
  },
  noPhotoBox: {
    minHeight: 180,
    backgroundColor: '#131B2E',
    justifyContent: 'center',
    alignItems: 'center',
  },
  noPhotoText: {
    color: '#94A3B8',
    fontSize: 14,
  },
  photoTools: {
    padding: 12,
    backgroundColor: '#0F172A',
    borderBottomWidth: 1,
    borderBottomColor: '#1E293B',
    gap: 8,
  },
  photoToolRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  toolBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    minHeight: 44,
    paddingHorizontal: 12,
    borderRadius: 10,
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#334155',
  },
  toolBtnDanger: { borderColor: '#7F1D1D' },
  toolBtnText: { color: '#E2E8F0', fontSize: 13, fontWeight: '600' },
  toolLabel: { color: '#94A3B8', fontSize: 11, fontWeight: '700', letterSpacing: 0.8 },
  labelPill: {
    minHeight: 44,
    paddingHorizontal: 12,
    borderRadius: 8,
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#334155',
    marginRight: 8,
    justifyContent: 'center',
  },
  labelPillActive: { borderColor: '#F59E0B', backgroundColor: '#F59E0B20' },
  labelPillText: { color: '#94A3B8', fontSize: 12, fontWeight: '700' },
  labelPillTextActive: { color: '#F59E0B' },
  addPhotoBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    minHeight: 48,
    borderRadius: 10,
    backgroundColor: '#F59E0B',
  },
  addPhotoText: { color: '#0B0F19', fontWeight: '800', fontSize: 14 },
  disabled: { opacity: 0.55 },
  body: {
    padding: 16,
  },
  errorBanner: {
    backgroundColor: '#450A0AE0',
    borderWidth: 1,
    borderColor: '#EF4444',
    padding: 10,
    borderRadius: 8,
    marginBottom: 12,
  },
  errorBannerText: { color: '#FEE2E2', fontSize: 13 },
  titleRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: 16,
    gap: 8,
  },
  titleActions: { flexDirection: 'row', gap: 8 },
  name: {
    color: '#F8FAFC',
    fontSize: 22,
    fontWeight: '700',
  },
  category: {
    color: '#F59E0B',
    fontSize: 13,
    fontWeight: '600',
    marginTop: 2,
  },
  containerText: { color: '#94A3B8', fontSize: 12, marginTop: 2 },
  iconAction: {
    minWidth: 44,
    minHeight: 44,
    borderRadius: 10,
    backgroundColor: '#1E293B',
    alignItems: 'center',
    justifyContent: 'center',
  },
  deleteButton: {
    backgroundColor: '#7F1D1D20',
  },
  valuationCard: {
    backgroundColor: '#131B2E',
    borderRadius: 14,
    padding: 16,
    borderWidth: 1,
    borderColor: '#1E293B',
    marginBottom: 16,
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 12,
  },
  valCol: {
    minWidth: 120,
  },
  valLabel: {
    color: '#94A3B8',
    fontSize: 12,
    marginBottom: 4,
  },
  valValue: {
    color: '#10B981',
    fontSize: 24,
    fontWeight: '800',
  },
  valSubValue: {
    color: '#F59E0B',
    fontSize: 18,
    fontWeight: '700',
  },
  appraiseButton: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    minHeight: 44,
    backgroundColor: '#F59E0B20',
    borderColor: '#F59E0B40',
    borderWidth: 1,
    paddingHorizontal: 12,
    paddingVertical: 8,
    borderRadius: 8,
    gap: 6,
  },
  appraiseButtonDisabled: {
    opacity: 0.7,
  },
  appraiseButtonText: {
    color: '#F59E0B',
    fontSize: 13,
    fontWeight: '700',
  },
  appraisalBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#1E293B',
    borderColor: '#F59E0B',
    borderWidth: 1,
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: 10,
    marginBottom: 20,
  },
  appraisalBannerText: {
    color: '#F8FAFC',
    fontSize: 13,
    fontWeight: '500',
  },
  certButton: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    minHeight: 48,
    paddingHorizontal: 14,
    borderRadius: 10,
    backgroundColor: '#38BDF815',
    borderWidth: 1,
    borderColor: '#38BDF840',
    marginBottom: 20,
  },
  certButtonText: { color: '#38BDF8', fontSize: 14, fontWeight: '700', flex: 1 },
  triageRowButton: {
    flex: 1,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    minHeight: 44,
    paddingHorizontal: 12,
    borderRadius: 10,
    backgroundColor: '#38BDF815',
    borderWidth: 1,
    borderColor: '#38BDF840',
  },
  triageRowButtonText: { color: '#38BDF8', fontSize: 13, fontWeight: '700', textAlign: 'center' },
  sectionHeader: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 1,
    marginBottom: 8,
  },
  specsCard: {
    backgroundColor: '#131B2E',
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: '#1E293B',
    marginBottom: 20,
  },
  specRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderBottomColor: '#1E293B',
    gap: 12,
  },
  specLabel: {
    color: '#94A3B8',
    fontSize: 14,
  },
  specValue: {
    color: '#F8FAFC',
    fontSize: 14,
    fontWeight: '600',
    flexShrink: 1,
    textAlign: 'right',
  },
  specGrade: {
    color: '#10B981',
    fontSize: 14,
    fontWeight: '700',
    flexShrink: 1,
    textAlign: 'right',
  },
  notesText: {
    color: '#E2E8F0',
    fontSize: 14,
    lineHeight: 20,
  },
  lightboxContainer: {
    flex: 1,
    backgroundColor: '#000000',
    position: 'relative',
  },
  lightboxHeader: {
    position: 'absolute',
    left: 16,
    right: 16,
    zIndex: 10,
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  lightboxCounter: {
    color: '#F8FAFC',
    fontSize: 14,
    fontWeight: '600',
  },
  lightboxCloseButton: {
    minWidth: 44,
    minHeight: 44,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 22,
    backgroundColor: '#1E293B80',
  },
  lightboxScrollContent: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  lightboxThumbRow: {
    position: 'absolute',
    left: 0,
    right: 0,
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'center',
    gap: 10,
    zIndex: 10,
  },
  lightboxThumbPill: {
    backgroundColor: '#1E293B90',
    minHeight: 44,
    paddingHorizontal: 14,
    justifyContent: 'center',
    borderRadius: 22,
  },
  lightboxThumbPillActive: {
    backgroundColor: '#F59E0B',
  },
  lightboxThumbText: {
    color: '#CBD5E1',
    fontSize: 12,
    fontWeight: '600',
  },
  lightboxThumbTextActive: {
    color: '#000000',
    fontWeight: '700',
  },
});
