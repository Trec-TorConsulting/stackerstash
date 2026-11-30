import React from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  Image,
  ActivityIndicator,
  TouchableOpacity,
  Alert,
} from 'react-native';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api, CollectionItem, resolveMediaUrl } from '../../services/api';
import { Trash2, ShieldCheck, Sparkles, Calendar, DollarSign } from 'lucide-react-native';

export const ItemDetailScreen: React.FC<{ route: any; navigation: any }> = ({
  route,
  navigation,
}) => {
  const { id } = route.params;
  const queryClient = useQueryClient();

  const { data: item, isLoading } = useQuery<CollectionItem>({
    queryKey: ['item', id],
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
  const meltValDisplay = rawMeltVal ? (rawMeltVal.startsWith('$') ? rawMeltVal : `$${rawMeltVal}`) : null;

  const validPhotos = (item.photos || []).filter((p) => p && (p.url || p.image_url || p.thumbnail_url));
  const fallbackPhoto = resolveMediaUrl(item.primary_photo_url || item.primary_thumbnail_url);

  return (
    <ScrollView style={styles.container}>
      {/* Photos Carousel */}
      {validPhotos.length > 0 ? (
        <ScrollView horizontal pagingEnabled style={styles.photoCarousel}>
          {validPhotos.map((p) => {
            const photoUri = resolveMediaUrl(p.url || p.image_url || p.thumbnail_url);
            return (
              <View key={p.id} style={styles.carouselSlide}>
                {photoUri ? (
                  <Image source={{ uri: photoUri }} style={styles.heroImage} resizeMode="cover" />
                ) : null}
                {p.label ? (
                  <View style={styles.labelBadge}>
                    <Text style={styles.labelBadgeText}>{p.label}</Text>
                  </View>
                ) : null}
              </View>
            );
          })}
        </ScrollView>
      ) : fallbackPhoto ? (
        <View style={styles.photoCarousel}>
          <View style={styles.carouselSlide}>
            <Image source={{ uri: fallbackPhoto }} style={styles.heroImage} resizeMode="cover" />
          </View>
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

        {/* Valuation Card */}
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
        </View>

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
    marginBottom: 24,
    flexDirection: 'row',
    justifyContent: 'space-between',
  },
  valCol: {
    flex: 1,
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
});
