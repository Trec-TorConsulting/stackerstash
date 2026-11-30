import React, { useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  FlatList,
  TextInput,
  TouchableOpacity,
  Image,
  ActivityIndicator,
  RefreshControl,
} from 'react-native';
import { useQuery } from '@tanstack/react-query';
import { api, CollectionItem, resolveMediaUrl } from '../../services/api';
import { Search, Plus, Coins, Tag } from 'lucide-react-native';

export const VaultHomeScreen: React.FC<{ navigation: any }> = ({ navigation }) => {
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState<string>('');

  const { data: items, isLoading, refetch, isRefetching } = useQuery<CollectionItem[]>({
    queryKey: ['items', category, search],
    queryFn: () => api.getItems({ category, search }),
  });

  const categories = [
    { label: 'All', value: '' },
    { label: 'Coins', value: 'COIN' },
    { label: 'Bullion', value: 'BULLION' },
    { label: 'Currency', value: 'CURRENCY' },
    { label: 'Cards', value: 'CARD' },
  ];

  const renderItem = ({ item }: { item: CollectionItem }) => {
    const rawPhoto =
      item.primary_thumbnail_url ||
      item.primary_photo_url ||
      item.photos?.[0]?.thumbnail_url ||
      item.photos?.[0]?.url ||
      item.photos?.[0]?.image_url;
    const photoUrl = resolveMediaUrl(rawPhoto);
    const itemName = item.name || item.title || 'Untitled Item';
    const rawValue = item.market_value || (item.total_market_value != null ? String(item.total_market_value) : null);
    const itemValue = rawValue ? (rawValue.startsWith('$') ? rawValue : `$${rawValue}`) : null;

    return (
      <TouchableOpacity
        style={styles.itemCard}
        onPress={() => navigation.navigate('ItemDetail', { id: item.id })}
      >
        {photoUrl ? (
          <Image source={{ uri: photoUrl }} style={styles.thumbnail} resizeMode="cover" />
        ) : (
          <View style={styles.thumbnailPlaceholder}>
            <Coins color="#64748B" size={24} />
          </View>
        )}

        <View style={styles.itemInfo}>
          <Text style={styles.itemName} numberOfLines={1}>
            {itemName}
          </Text>
          <View style={styles.metaRow}>
            {item.year && <Text style={styles.metaBadge}>{String(item.year)}</Text>}
            <Text style={styles.metaBadge}>{item.category}</Text>
            {item.estimated_grade && (
              <Text style={styles.gradeBadge}>{item.estimated_grade}</Text>
            )}
          </View>
          {itemValue && (
            <Text style={styles.itemValue}>{itemValue}</Text>
          )}
        </View>
      </TouchableOpacity>
    );
  };

  return (
    <View style={styles.container}>
      {/* Search Header */}
      <View style={styles.searchContainer}>
        <Search color="#64748B" size={18} style={styles.searchIcon} />
        <TextInput
          style={styles.searchInput}
          placeholder="Search items by name, mint, year..."
          placeholderTextColor="#64748B"
          value={search}
          onChangeText={setSearch}
        />
      </View>

      {/* Category Pills */}
      <View style={styles.categoryBar}>
        <FlatList
          horizontal
          showsHorizontalScrollIndicator={false}
          data={categories}
          keyExtractor={(c) => c.label}
          renderItem={({ item: c }) => (
            <TouchableOpacity
              style={[
                styles.categoryPill,
                category === c.value && styles.categoryPillActive,
              ]}
              onPress={() => setCategory(c.value)}
            >
              <Text
                style={[
                  styles.categoryPillText,
                  category === c.value && styles.categoryPillTextActive,
                ]}
              >
                {c.label}
              </Text>
            </TouchableOpacity>
          )}
        />
      </View>

      {/* Item List */}
      {isLoading ? (
        <View style={styles.centerContainer}>
          <ActivityIndicator size="large" color="#F59E0B" />
        </View>
      ) : (
        <FlatList
          data={items}
          keyExtractor={(i) => i.id}
          renderItem={renderItem}
          contentContainerStyle={styles.listContent}
          refreshControl={
            <RefreshControl
              refreshing={isRefetching}
              onRefresh={() => {
                refetch();
              }}
              tintColor="#F59E0B"
            />
          }
          ListEmptyComponent={
            <View style={styles.emptyContainer}>
              <Tag color="#475569" size={40} />
              <Text style={styles.emptyTitle}>No Collectibles Found</Text>
              <Text style={styles.emptySubtitle}>
                Use the Scan tab below to photograph and catalog your first item!
              </Text>
            </View>
          }
        />
      )}
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0B0F19',
  },
  searchContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#131B2E',
    marginHorizontal: 16,
    marginTop: 12,
    marginBottom: 8,
    borderRadius: 10,
    paddingHorizontal: 12,
    borderWidth: 1,
    borderColor: '#1E293B',
  },
  searchIcon: {
    marginRight: 8,
  },
  searchInput: {
    flex: 1,
    height: 42,
    color: '#F8FAFC',
    fontSize: 14,
  },
  categoryBar: {
    paddingHorizontal: 16,
    paddingBottom: 8,
  },
  categoryPill: {
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: 16,
    backgroundColor: '#131B2E',
    marginRight: 8,
    borderWidth: 1,
    borderColor: '#1E293B',
  },
  categoryPillActive: {
    borderColor: '#F59E0B',
    backgroundColor: '#F59E0B20',
  },
  categoryPillText: {
    color: '#94A3B8',
    fontSize: 13,
    fontWeight: '600',
  },
  categoryPillTextActive: {
    color: '#F59E0B',
  },
  listContent: {
    padding: 16,
    paddingTop: 8,
  },
  itemCard: {
    flexDirection: 'row',
    backgroundColor: '#131B2E',
    borderRadius: 12,
    padding: 12,
    marginBottom: 10,
    borderWidth: 1,
    borderColor: '#1E293B',
    alignItems: 'center',
  },
  thumbnail: {
    width: 64,
    height: 64,
    borderRadius: 8,
    backgroundColor: '#000',
  },
  thumbnailPlaceholder: {
    width: 64,
    height: 64,
    borderRadius: 8,
    backgroundColor: '#1E293B',
    justifyContent: 'center',
    alignItems: 'center',
  },
  itemInfo: {
    flex: 1,
    marginLeft: 12,
  },
  itemName: {
    color: '#F8FAFC',
    fontSize: 15,
    fontWeight: '700',
    marginBottom: 4,
  },
  metaRow: {
    flexDirection: 'row',
    gap: 6,
    marginBottom: 4,
  },
  metaBadge: {
    backgroundColor: '#0B0F19',
    color: '#94A3B8',
    fontSize: 11,
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4,
  },
  gradeBadge: {
    backgroundColor: '#10B98120',
    color: '#10B981',
    fontSize: 11,
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4,
    fontWeight: '700',
  },
  itemValue: {
    color: '#F59E0B',
    fontSize: 14,
    fontWeight: '700',
  },
  centerContainer: {
    flex: 1,
    justifyContent: 'center',
    alignItems: 'center',
  },
  emptyContainer: {
    alignItems: 'center',
    paddingVertical: 48,
    paddingHorizontal: 24,
  },
  emptyTitle: {
    color: '#F8FAFC',
    fontSize: 18,
    fontWeight: '700',
    marginTop: 12,
    marginBottom: 6,
  },
  emptySubtitle: {
    color: '#64748B',
    fontSize: 13,
    textAlign: 'center',
    lineHeight: 18,
  },
});
