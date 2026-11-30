import React, { useState, useMemo } from 'react';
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
import { useAuth } from '../../context/AuthContext';
import {
  Search,
  Plus,
  Coins,
  Tag,
  ChevronDown,
  Filter,
  FileSpreadsheet,
  Layers,
} from 'lucide-react-native';
import { VaultManagementModal } from './VaultManagementModal';
import { FilterModal, FilterCriteria } from './FilterModal';

export const VaultHomeScreen: React.FC<{ navigation: any }> = ({ navigation }) => {
  const { currentWorkspace } = useAuth();
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState<string>('');
  const [vaultModalVisible, setVaultModalVisible] = useState(false);
  const [filterModalVisible, setFilterModalVisible] = useState(false);
  const [filters, setFilters] = useState<FilterCriteria>({
    category: '',
    metalType: '',
    gradedStatus: 'all',
    gradingService: '',
    minYear: '',
    maxYear: '',
    sortBy: '-created_at',
  });

  const { data: rawItems, isLoading, refetch, isRefetching } = useQuery<CollectionItem[]>({
    queryKey: ['items', currentWorkspace?.id, category, search],
    queryFn: () => api.getItems({ category, search }),
  });

  const categories = [
    { label: 'All', value: '' },
    { label: 'Coins', value: 'COIN' },
    { label: 'Bullion', value: 'BULLION' },
    { label: 'Currency', value: 'CURRENCY' },
    { label: 'Cards', value: 'CARD' },
  ];

  // Active filter count
  const activeFilterCount = useMemo(() => {
    let count = 0;
    if (filters.metalType) count++;
    if (filters.gradedStatus && filters.gradedStatus !== 'all') count++;
    if (filters.gradingService) count++;
    if (filters.minYear) count++;
    if (filters.maxYear) count++;
    if (filters.sortBy && filters.sortBy !== '-created_at') count++;
    return count;
  }, [filters]);

  // Client-side faceted filtering & sorting
  const items = useMemo(() => {
    if (!rawItems) return [];
    let list = [...rawItems];

    if (filters.category) {
      list = list.filter((i) => (i.category || '').toUpperCase() === filters.category!.toUpperCase());
    }
    if (filters.metalType) {
      list = list.filter((i) => (i.metal_type || '').toUpperCase() === filters.metalType!.toUpperCase());
    }
    if (filters.gradedStatus === 'graded') {
      list = list.filter((i) => Boolean(i.grading_service || i.cert_number || (i.grade && !i.estimated_grade)));
    } else if (filters.gradedStatus === 'raw') {
      list = list.filter((i) => !i.grading_service && !i.cert_number);
    }
    if (filters.gradingService) {
      list = list.filter((i) => (i.grading_service || '').toUpperCase() === filters.gradingService!.toUpperCase());
    }
    if (filters.minYear) {
      const min = parseInt(filters.minYear, 10);
      if (!isNaN(min)) {
        list = list.filter((i) => (i.year ? Number(i.year) >= min : true));
      }
    }
    if (filters.maxYear) {
      const max = parseInt(filters.maxYear, 10);
      if (!isNaN(max)) {
        list = list.filter((i) => (i.year ? Number(i.year) <= max : true));
      }
    }

    // Sorting
    if (filters.sortBy === '-market_value_total') {
      list.sort((a, b) => (Number(b.total_market_value || b.market_value || 0) - Number(a.total_market_value || a.market_value || 0)));
    } else if (filters.sortBy === 'market_value_total') {
      list.sort((a, b) => (Number(a.total_market_value || a.market_value || 0) - Number(b.total_market_value || b.market_value || 0)));
    } else if (filters.sortBy === 'title') {
      list.sort((a, b) => (a.title || a.name || '').localeCompare(b.title || b.name || ''));
    }

    return list;
  }, [rawItems, filters]);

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
          <Image source={{ uri: photoUrl }} style={styles.thumbnail} resizeMode="contain" />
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
            {item.grading_service && (
              <Text style={styles.slabBadge}>{item.grading_service}</Text>
            )}
            {item.estimated_grade && (
              <Text style={styles.gradeBadge}>{item.estimated_grade}</Text>
            )}
            {item.grade && !item.estimated_grade && (
              <Text style={styles.gradeBadge}>{item.grade}</Text>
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
      {/* Top Bar with Vault Switcher & Action Icons */}
      <View style={styles.topBar}>
        <TouchableOpacity
          style={styles.vaultSwitcherBtn}
          onPress={() => setVaultModalVisible(true)}
        >
          <Layers color="#F59E0B" size={16} />
          <Text style={styles.vaultSwitcherText} numberOfLines={1}>
            {currentWorkspace?.name || 'My Vault'}
          </Text>
          <ChevronDown color="#94A3B8" size={14} />
        </TouchableOpacity>

        <View style={styles.topActions}>
          <TouchableOpacity
            style={styles.actionIconBtn}
            onPress={() => navigation.navigate('ImportCsv')}
          >
            <FileSpreadsheet color="#94A3B8" size={18} />
          </TouchableOpacity>

          <TouchableOpacity
            style={[styles.actionIconBtn, activeFilterCount > 0 && styles.actionIconBtnActive]}
            onPress={() => setFilterModalVisible(true)}
          >
            <Filter
              color={activeFilterCount > 0 ? '#F59E0B' : '#94A3B8'}
              size={18}
            />
            {activeFilterCount > 0 && (
              <View style={styles.filterBadge}>
                <Text style={styles.filterBadgeText}>{activeFilterCount}</Text>
              </View>
            )}
          </TouchableOpacity>
        </View>
      </View>

      {/* Search Bar */}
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
                {search || activeFilterCount > 0
                  ? 'No items match your active search or filters.'
                  : 'Use the Scan tab below or tap the CSV icon above to catalog your collection!'}
              </Text>
            </View>
          }
        />
      )}

      {/* Modals */}
      <VaultManagementModal
        visible={vaultModalVisible}
        onClose={() => setVaultModalVisible(false)}
      />

      <FilterModal
        visible={filterModalVisible}
        filters={filters}
        onApply={(f) => setFilters(f)}
        onClose={() => setFilterModalVisible(false)}
        onReset={() =>
          setFilters({
            category: '',
            metalType: '',
            gradedStatus: 'all',
            gradingService: '',
            minYear: '',
            maxYear: '',
            sortBy: '-created_at',
          })
        }
      />
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0B0F19',
  },
  topBar: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingTop: 10,
    paddingBottom: 6,
  },
  vaultSwitcherBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#1E293B',
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 20,
    maxWidth: '65%',
  },
  vaultSwitcherText: {
    color: '#F8FAFC',
    fontSize: 13,
    fontWeight: '700',
  },
  topActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  actionIconBtn: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#1E293B',
    justifyContent: 'center',
    alignItems: 'center',
    position: 'relative',
  },
  actionIconBtnActive: {
    borderColor: '#F59E0B',
    backgroundColor: '#F59E0B15',
  },
  filterBadge: {
    position: 'absolute',
    top: -3,
    right: -3,
    backgroundColor: '#F59E0B',
    borderRadius: 9,
    minWidth: 16,
    height: 16,
    justifyContent: 'center',
    alignItems: 'center',
    paddingHorizontal: 3,
  },
  filterBadgeText: {
    color: '#0B0F19',
    fontSize: 9,
    fontWeight: '800',
  },
  searchContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#131B2E',
    marginHorizontal: 16,
    marginTop: 6,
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
    height: 40,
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
    paddingTop: 4,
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
    backgroundColor: '#050811',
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
    flexWrap: 'wrap',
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
  slabBadge: {
    backgroundColor: '#3B82F620',
    color: '#60A5FA',
    fontSize: 11,
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4,
    fontWeight: '700',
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
