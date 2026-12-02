import React, { useState } from 'react';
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
  Dimensions,
} from 'react-native';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api, CollectionItem, resolveMediaUrl, ItemPhoto } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { Trash2, ShieldCheck, Sparkles, Calendar, DollarSign, X } from 'lucide-react-native';

const { width: SCREEN_WIDTH, height: SCREEN_HEIGHT } = Dimensions.get('window');

export const ItemDetailScreen: React.FC<{ route: any; navigation: any }> = ({
  route,
  navigation,
}) => {
  const { id } = route.params;
  const { currentWorkspace } = useAuth();
  const queryClient = useQueryClient();

  const [lightboxVisible, setLightboxVisible] = useState(false);
  const [activePhotoIndex, setActivePhotoIndex] = useState(0);
  const [isAppraising, setIsAppraising] = useState(false);
  const [appraisalStep, setAppraisalStep] = useState<string | null>(null);

  const { data: item, isLoading } = useQuery<CollectionItem>({
    queryKey: ['item', currentWorkspace?.id, id],
    queryFn: () => api.getItem(id),
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.deleteItem(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['items'] });
      queryClient.invalidateQueries({ queryKey: ['summary'] });
      navigation.goBack();
    },
  });

  const handleDelete = () => {
    Alert.alert('Delete Item', 'Are you sure you want to remove this item from your vault?', [
      { text: 'Cancel', style: 'cancel' },
      {
        text: 'Delete',
        style: 'destructive',
        onPress: () => deleteMutation.mutate(),
      },
    ]);
  };

  const handleAppraise = async () => {
    if (isAppraising) return;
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
          const activeStep = Object.entries(currentJob.steps).find(
            ([, s]) => s === 'RUNNING'
          );
          if (activeStep) {
            setAppraisalStep(`Evaluating: ${activeStep[0].replace(/_/g, ' ').toLowerCase()}...`);
          }
        }
      }
      if (currentJob.status === 'COMPLETED') {
        setAppraisalStep('Appraisal completed!');
        queryClient.invalidateQueries({ queryKey: ['item', id] });
        queryClient.invalidateQueries({ queryKey: ['items'] });
        queryClient.invalidateQueries({ queryKey: ['summary'] });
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

  if (isLoading || !item) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#F59E0B" />
      </View>
    );
  }

  const itemName = item.name || item.title || 'Untitled Item';
  const rawMarketVal = item.market_value || (item.total_market_value != null ? String(item.total_market_value) : null);
  const marketValDisplay = rawMarketVal ? (rawMarketVal.startsWith('$') ? rawMarketVal : `$${rawMarketVal}`) : 'Unvalued';
  const rawMeltVal = item.melt_value || (item.total_melt_value != null ? String(item.total_melt_value) : null);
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
  const validPhotos = [...(item.photos || [])]
    .filter((p) => p && (p.url || p.image_url || p.thumbnail_url))
    .sort((a, b) => {
      const ai = PHOTO_LABEL_ORDER.indexOf(a.label || 'OTHER');
      const bi = PHOTO_LABEL_ORDER.indexOf(b.label || 'OTHER');
      return (ai === -1 ? 99 : ai) - (bi === -1 ? 99 : bi);
    });
  const fallbackPhoto = resolveMediaUrl(item.primary_photo_url || item.primary_thumbnail_url);

  const allPhotos: Array<{ id: string; uri: string; label?: string }> = validPhotos.length > 0
    ? validPhotos.map((p, idx) => ({
        id: p.id || `p_${idx}`,
        uri: resolveMediaUrl(p.url || p.image_url || p.thumbnail_url) || '',
        label: PHOTO_LABEL_DISPLAY[p.label || ''] || p.label,
      }))
    : fallbackPhoto
    ? [{ id: 'fallback', uri: fallbackPhoto, label: 'PRIMARY' }]
    : [];

  const currentLightboxPhoto = allPhotos[activePhotoIndex] || allPhotos[0];

  return (
    <ScrollView style={styles.container}>
      {/* Photos Carousel */}
      {validPhotos.length > 0 ? (
        <ScrollView horizontal pagingEnabled style={styles.photoCarousel}>
          {validPhotos.map((p, idx) => {
            const photoUri = resolveMediaUrl(p.url || p.image_url || p.thumbnail_url);
            return (
              <TouchableOpacity
                key={p.id || idx}
                style={styles.carouselSlide}
                activeOpacity={0.9}
                onPress={() => {
                  setActivePhotoIndex(idx);
                  setLightboxVisible(true);
                }}
                testID={`photo-slide-${idx}`}
              >
                {photoUri ? (
                  <Image source={{ uri: photoUri }} style={styles.heroImage} resizeMode="cover" />
                ) : null}
                {p.label ? (
                  <View style={styles.labelBadge}>
                    <Text style={styles.labelBadgeText}>
                      {PHOTO_LABEL_DISPLAY[p.label] || p.label}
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
            style={styles.carouselSlide}
            activeOpacity={0.9}
            onPress={() => {
              setActivePhotoIndex(0);
              setLightboxVisible(true);
            }}
            testID="photo-slide-fallback"
          >
            <Image source={{ uri: fallbackPhoto }} style={styles.heroImage} resizeMode="cover" />
          </TouchableOpacity>
        </View>
      ) : (
        <View style={styles.noPhotoBox}>
          <Text style={styles.noPhotoText}>No Photos Uploaded</Text>
        </View>
      )}

      {/* Main Details */}
      <View style={styles.body}>
        <View style={styles.titleRow}>
          <View style={{ flex: 1 }}>
            <Text style={styles.name}>{itemName}</Text>
            <Text style={styles.category}>{item.category}</Text>
          </View>
          <TouchableOpacity style={styles.deleteButton} onPress={handleDelete}>
            <Trash2 color="#EF4444" size={20} />
          </TouchableOpacity>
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

          <TouchableOpacity
            style={[styles.appraiseButton, isAppraising && styles.appraiseButtonDisabled]}
            onPress={handleAppraise}
            disabled={isAppraising}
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
        </View>

        {/* Live Appraisal Progress Banner */}
        {appraisalStep && (
          <View style={styles.appraisalBanner} testID="appraisal-progress-banner">
            <ActivityIndicator size="small" color="#F59E0B" style={{ marginRight: 8 }} />
            <Text style={styles.appraisalBannerText}>{appraisalStep}</Text>
          </View>
        )}

        {/* Specifications Table */}
        <Text style={styles.sectionHeader}>SPECIFICATIONS</Text>
        <View style={styles.specsCard}>
          {item.year && (
            <View style={styles.specRow}>
              <Text style={styles.specLabel}>Year</Text>
              <Text style={styles.specValue}>{item.year}</Text>
            </View>
          )}
          {item.mint_mark && (
            <View style={styles.specRow}>
              <Text style={styles.specLabel}>Mint Mark</Text>
              <Text style={styles.specValue}>{item.mint_mark}</Text>
            </View>
          )}
          {item.denomination && (
            <View style={styles.specRow}>
              <Text style={styles.specLabel}>Denomination</Text>
              <Text style={styles.specValue}>{item.denomination}</Text>
            </View>
          )}
          {item.metal_type && (
            <View style={styles.specRow}>
              <Text style={styles.specLabel}>Composition</Text>
              <Text style={styles.specValue}>{item.metal_type}</Text>
            </View>
          )}
          {item.grading_service && item.grading_service !== 'NONE' && (
            <View style={styles.specRow}>
              <Text style={styles.specLabel}>Grading Service</Text>
              <Text style={styles.specValue}>{item.grading_service}</Text>
            </View>
          )}
          {item.grade && (
            <View style={styles.specRow}>
              <Text style={styles.specLabel}>Grade</Text>
              <Text style={styles.specGrade}>{item.grade}</Text>
            </View>
          )}
          {item.cert_number && (
            <View style={styles.specRow}>
              <Text style={styles.specLabel}>Cert Number</Text>
              <Text style={styles.specValue}>{item.cert_number}</Text>
            </View>
          )}
          {item.purchase_price != null && (
            <View style={styles.specRow}>
              <Text style={styles.specLabel}>Purchase Price</Text>
              <Text style={styles.specValue}>${item.purchase_price}</Text>
            </View>
          )}
          {item.estimated_grade && !item.grade && (
            <View style={styles.specRow}>
              <Text style={styles.specLabel}>Estimated Grade</Text>
              <Text style={styles.specGrade}>{item.estimated_grade}</Text>
            </View>
          )}
        </View>

        {/* Notes */}
        {item.notes && (
          <>
            <Text style={styles.sectionHeader}>COLLECTOR NOTES</Text>
            <View style={styles.specsCard}>
              <Text style={styles.notesText}>{item.notes}</Text>
            </View>
          </>
        )}
      </View>

      {/* Full-Screen Interactive Lightbox Modal */}
      <Modal
        visible={lightboxVisible}
        transparent={false}
        animationType="fade"
        onRequestClose={() => setLightboxVisible(false)}
        testID="photo-lightbox-modal"
      >
        <View style={styles.lightboxContainer}>
          {/* Header with counter and close button */}
          <View style={styles.lightboxHeader}>
            <Text style={styles.lightboxCounter}>
              {allPhotos.length > 1 ? `${activePhotoIndex + 1} / ${allPhotos.length}` : ''}
            </Text>
            <TouchableOpacity
              style={styles.lightboxCloseButton}
              onPress={() => setLightboxVisible(false)}
              testID="lightbox-close-button"
            >
              <X color="#F8FAFC" size={24} />
            </TouchableOpacity>
          </View>

          {/* Native UIScrollView Zoom Container */}
          <ScrollView
            style={styles.lightboxScroll}
            contentContainerStyle={styles.lightboxScrollContent}
            maximumZoomScale={4}
            minimumZoomScale={1}
            showsHorizontalScrollIndicator={false}
            showsVerticalScrollIndicator={false}
            centerContent
          >
            {currentLightboxPhoto?.uri ? (
              <Image
                source={{ uri: currentLightboxPhoto.uri }}
                style={styles.lightboxImage}
                resizeMode="contain"
                testID="lightbox-active-image"
              />
            ) : null}
          </ScrollView>

          {/* Photo label / thumb switch pills */}
          {allPhotos.length > 1 && (
            <View style={styles.lightboxThumbRow}>
              {allPhotos.map((p, idx) => (
                <TouchableOpacity
                  key={p.id || idx}
                  style={[
                    styles.lightboxThumbPill,
                    activePhotoIndex === idx && styles.lightboxThumbPillActive,
                  ]}
                  onPress={() => setActivePhotoIndex(idx)}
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
  },
  photoCarousel: {
    height: 300,
  },
  carouselSlide: {
    width: 380,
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
    height: 180,
    backgroundColor: '#131B2E',
    justifyContent: 'center',
    alignItems: 'center',
  },
  noPhotoText: {
    color: '#64748B',
    fontSize: 14,
  },
  body: {
    padding: 16,
  },
  titleRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
    marginBottom: 16,
  },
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
  deleteButton: {
    padding: 8,
    borderRadius: 8,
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
  },
  specLabel: {
    color: '#94A3B8',
    fontSize: 14,
  },
  specValue: {
    color: '#F8FAFC',
    fontSize: 14,
    fontWeight: '600',
  },
  specGrade: {
    color: '#10B981',
    fontSize: 14,
    fontWeight: '700',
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
    top: 50,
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
    padding: 8,
    borderRadius: 20,
    backgroundColor: '#1E293B80',
  },
  lightboxScroll: {
    flex: 1,
  },
  lightboxScrollContent: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  lightboxImage: {
    width: SCREEN_WIDTH,
    height: SCREEN_HEIGHT * 0.75,
  },
  lightboxThumbRow: {
    position: 'absolute',
    bottom: 40,
    left: 0,
    right: 0,
    flexDirection: 'row',
    justifyContent: 'center',
    gap: 10,
    zIndex: 10,
  },
  lightboxThumbPill: {
    backgroundColor: '#1E293B90',
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: 20,
  },
  lightboxThumbPillActive: {
    backgroundColor: '#F59E0B',
  },
  lightboxThumbText: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '600',
  },
  lightboxThumbTextActive: {
    color: '#000000',
    fontWeight: '700',
  },
});
