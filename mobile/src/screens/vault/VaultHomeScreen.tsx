import React, { useState, useMemo, useEffect, useCallback, useRef } from 'react';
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
  Alert,
} from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { useInfiniteQuery, useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Image as ExpoImage } from 'expo-image';
import { api, CollectionItem, ContainerNode, resolveMediaUrl } from '../../services/api';
import { CachedMediaImage } from '../../components/CachedMediaImage';
import { pickVariant, useDataSaver } from '../../lib/responsiveImage';
import {
  type QueuedScan,
  retryQueuedScan,
  subscribeOfflineQueue,
} from '../../services/offlineQueue';
import { formatVaultWeight } from '../../utils/itemSpecs';
import { useAuth } from '../../context/AuthContext';
import { useWorkspacePermissions } from '../../hooks/useWorkspacePermissions';
import { ItemFormModal } from './ItemFormModal';
import { showVaultItemQuickActions } from '../../components/VaultItemActions';
import { indexVaultItemsInSpotlight } from '../../services/nativeSpotlightAndWidgets';
import { printBleLabel, scanBleDevices } from '../../services/nativeBluetooth';
import {
  Search,
  Plus,
  Coins,
  Tag,
  ChevronDown,
  Filter,
  FileSpreadsheet,
  Layers,
  Archive,
} from 'lucide-react-native';
import { VaultManagementModal } from './VaultManagementModal';
import { FilterModal, FilterCriteria } from './FilterModal';

export const VaultHomeScreen: React.FC<{ navigation: any }> = ({ navigation }) => {
  const { user, currentWorkspace } = useAuth();
  const { canEdit } = useWorkspacePermissions();
  const { enabled: dataSaver } = useDataSaver();
  const queryClient = useQueryClient();
  const [queuedScans, setQueuedScans] = useState<QueuedScan[]>([]);
  const prefetchedRef = useRef<Set<string>>(new Set());
  const [createVisible, setCreateVisible] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [debouncedQ, setDebouncedQ] = useState('');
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

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQ(search.trim());
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  const activeCategory = filters.category || category;

  const {
    data: pagesData,
    isLoading,
    isError,
    error,
    refetch,
    isRefetching,
    hasNextPage,
    fetchNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: ['items', currentWorkspace?.id, activeCategory, debouncedQ],
    initialPageParam: 1,
    queryFn: async ({ pageParam, signal }) => {
      if (typeof api.getItemsPage === 'function') {
        return api.getItemsPage(
          { page: pageParam, page_size: 40, category: activeCategory, q: debouncedQ },
          signal
        );
      }
      const list = await api.getItems(
        {
          category: activeCategory,
          q: debouncedQ,
          ...(filters.fsNumber ? { fs_number: filters.fsNumber } : {}),
          ...(filters.vamNumber ? { vam_number: filters.vamNumber } : {}),
          ...(filters.overtonNumber ? { overton_number: filters.overtonNumber } : {}),
          ...(filters.sheldonNumber ? { sheldon_number: filters.sheldonNumber } : {}),
          ...(filters.conecaNumber ? { coneca_number: filters.conecaNumber } : {}),
          ...(filters.errorClassification
            ? { error_classification: filters.errorClassification }
            : {}),
          ...(filters.attributionStatus
            ? { attribution_status: filters.attributionStatus }
            : {}),
          ...(filters.hasAttribution !== undefined
            ? { has_attribution: String(filters.hasAttribution) }
            : {}),
          ...(filters.strikeDesignation ? { strike_designation: filters.strikeDesignation } : {}),
          ...(filters.colorDesignation ? { color_designation: filters.colorDesignation } : {}),
          ...(filters.isDetailsGrade !== undefined
            ? { is_details_grade: String(filters.isDetailsGrade) }
            : {}),
          ...(filters.cacSticker ? { cac_sticker: filters.cacSticker } : {}),
          ...(filters.keyDateTier ? { key_date_tier: filters.keyDateTier } : {}),
          ...(filters.sortBy ? { sort: filters.sortBy } : {}),
        },
        signal
      );
      return { items: list, total: list.length, page: 1, page_size: list.length, has_next: false };
    },
    getNextPageParam: (lastPage) => (lastPage.has_next ? lastPage.page + 1 : undefined),
  });

  // Refetch when returning to Vault (detail/scan/import). Skip the initial focus —
  // useInfiniteQuery already loads on mount.
  const skipNextFocusRefetch = useRef(true);
  useFocusEffect(
    useCallback(() => {
      if (skipNextFocusRefetch.current) {
        skipNextFocusRefetch.current = false;
        return;
      }
      void refetch();
    }, [refetch])
  );

  const { data: containers = [] } = useQuery<ContainerNode[]>({
    queryKey: ['containers', currentWorkspace?.id],
    queryFn: () => api.getContainers(),
    enabled: Boolean(currentWorkspace?.id) && createVisible,
  });

  const createMutation = useMutation({
    mutationFn: (payload: Partial<CollectionItem>) => api.createItem(payload),
    onSuccess: (created) => {
      setCreateVisible(false);
      setCreateError(null);
      queryClient.invalidateQueries({ queryKey: ['items'] });
      queryClient.invalidateQueries({ queryKey: ['summary'] });
      queryClient.invalidateQueries({ queryKey: ['containers'] });
      if (created?.id) navigation.navigate('ItemDetail', { id: created.id });
    },
    onError: (err: any) => {
      setCreateError(err?.message || 'Failed to create item.');
    },
  });

  const rawItems = useMemo(
    () => pagesData?.pages.flatMap((p) => p.items) ?? [],
    [pagesData]
  );

  useEffect(() => subscribeOfflineQueue(setQueuedScans), []);

  useEffect(() => {
    if (!rawItems.length) return;
    void indexVaultItemsInSpotlight(rawItems);
  }, [rawItems]);

  useEffect(() => {
    if (dataSaver || rawItems.length === 0) return;
    const urls: string[] = [];
    for (const item of rawItems.slice(0, 30)) {
      const v = pickVariant(item.primary_variants ?? item.photos?.[0]?.variants, 120, undefined, false);
      const u = resolveMediaUrl(v?.url || item.primary_thumbnail_url);
      if (u && !prefetchedRef.current.has(u)) {
        prefetchedRef.current.add(u);
        urls.push(u);
      }
    }
    if (urls.length > 0 && typeof ExpoImage?.prefetch === 'function') {
      void ExpoImage.prefetch(urls, 'memory-disk').catch(() => {});
    }
  }, [rawItems, dataSaver]);

  const categories = [
    { label: 'All', value: '' },
    { label: 'Coins', value: 'COIN' },
    { label: 'Paper', value: 'PAPER' },
    { label: 'Bars', value: 'BAR' },
    { label: 'Rounds', value: 'ROUND' },
    { label: 'Cards', value: 'CARD' },
    { label: 'Slabs', value: 'SLAB' },
    { label: 'Flippers', value: 'FLIPPER' },
    { label: 'Other', value: 'OTHER' },
  ];

  // Active filter count
  const activeFilterCount = useMemo(() => {
    let count = 0;
    if (filters.metalType) count++;
    if (filters.gradedStatus && filters.gradedStatus !== 'all') count++;
    if (filters.gradingService) count++;
    if (filters.minYear) count++;
    if (filters.maxYear) count++;
    if (filters.fsNumber) count++;
    if (filters.vamNumber) count++;
    if (filters.overtonNumber) count++;
    if (filters.sheldonNumber) count++;
    if (filters.conecaNumber) count++;
    if (filters.errorClassification) count++;
    if (filters.attributionStatus) count++;
    if (filters.hasAttribution !== undefined) count++;
    if (filters.strikeDesignation) count++;
    if (filters.colorDesignation) count++;
    if (filters.isDetailsGrade !== undefined) count++;
    if (filters.cacSticker) count++;
    if (filters.keyDateTier) count++;
    if (filters.sortBy && filters.sortBy !== '-created_at') count++;
    return count;
  }, [filters]);

  // Client-side faceted filtering & sorting
  const items = useMemo(() => {
    if (!rawItems) return [];
    let list = [...rawItems];

    if (activeCategory) {
      list = list.filter((i) => (i.category || '').toUpperCase() === activeCategory.toUpperCase());
    }
    if (filters.metalType) {
      list = list.filter((i) => (i.metal_type || '').toUpperCase() === filters.metalType!.toUpperCase());
    }
    const isItemGraded = (i: CollectionItem) =>
      Boolean(
        i.is_graded ||
          (i.grading_service && i.grading_service !== 'NONE') ||
          i.cert_number ||
          (i.grade && !i.estimated_grade)
      );
    if (filters.gradedStatus === 'graded') {
      list = list.filter(isItemGraded);
    } else if (filters.gradedStatus === 'raw') {
      list = list.filter((i) => !isItemGraded(i));
    }
    if (filters.gradingService) {
      list = list.filter((i) => (i.grading_service || '').toUpperCase() === filters.gradingService!.toUpperCase());
    }
    const parseItemYear = (yr: string | number | null | undefined): number | null => {
      if (yr == null) return null;
      const digits = String(yr).replace(/[^0-9]/g, '').slice(0, 4);
      if (!digits) return null;
      const parsed = parseInt(digits, 10);
      return Number.isNaN(parsed) ? null : parsed;
    };
    if (filters.minYear) {
      const min = parseInt(filters.minYear, 10);
      if (!isNaN(min)) {
        list = list.filter((i) => {
          const y = parseItemYear(i.year);
          return y == null ? true : y >= min;
        });
      }
    }
    if (filters.maxYear) {
      const max = parseInt(filters.maxYear, 10);
      if (!isNaN(max)) {
        list = list.filter((i) => {
          const y = parseItemYear(i.year);
          return y == null ? true : y <= max;
        });
      }
    }

    // Sorting
    const getMarketNum = (i: CollectionItem) =>
      Number(i.total_market_value ?? i.market_value ?? 0) || 0;
    if (filters.sortBy === '-market_value_total') {
      list.sort((a, b) => getMarketNum(b) - getMarketNum(a));
    } else if (filters.sortBy === 'market_value_total') {
      list.sort((a, b) => getMarketNum(a) - getMarketNum(b));
    } else if (filters.sortBy === 'title') {
      list.sort((a, b) => (a.title || a.name || '').localeCompare(b.title || b.name || ''));
    } else if (filters.sortBy === 'fs_number') {
      list.sort((a, b) => (a.fs_number || '').localeCompare(b.fs_number || ''));
    } else if (filters.sortBy === 'vam_number') {
      list.sort((a, b) => (a.vam_number || '').localeCompare(b.vam_number || ''));
    } else if (filters.sortBy === 'overton_number') {
      list.sort((a, b) => (a.overton_number || '').localeCompare(b.overton_number || ''));
    } else if (filters.sortBy === 'sheldon_number') {
      list.sort((a, b) => (a.sheldon_number || '').localeCompare(b.sheldon_number || ''));
    } else if (filters.sortBy === 'attribution_status') {
      list.sort((a, b) => (a.attribution_status || '').localeCompare(b.attribution_status || ''));
    }

    return list;
  }, [rawItems, filters, activeCategory]);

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
        onLongPress={() =>
          showVaultItemQuickActions(item, {
            onViewDetails: (target) => navigation.navigate('ItemDetail', { id: target.id }),
            onVerify: () => navigation.navigate('MoreTab', { screen: 'VerificationLab' }),
            onPrintLabel: (target) => {
              void (async () => {
                try {
                  const printers = await scanBleDevices('printer', 3000);
                  if (!printers.length) {
                    Alert.alert('No Printer Found', 'Power on a BLE thermal label printer and try again.');
                    return;
                  }
                  await printBleLabel(printers[0].id, {
                    title: target.title || target.name || 'Item',
                    subtitle: [target.category, target.metal_type, target.grade || target.estimated_grade]
                      .filter(Boolean)
                      .join(' · '),
                    barcode: target.cert_number || String(target.id).slice(0, 12),
                    price: target.market_value ? `$${target.market_value}` : undefined,
                  });
                  Alert.alert('Label Printed', `Sent label to ${printers[0].name}.`);
                } catch (err: any) {
                  Alert.alert('BLE Print Failed', err?.message || 'Could not print label.');
                }
              })();
            },
          })
        }
        accessibilityRole="button"
        accessibilityLabel={`${itemName}${item.year ? `, ${item.year}` : ''}${itemValue ? `, value ${itemValue}` : ''}`}
        accessibilityHint="Opens item details"
      >
        {photoUrl ? (
          <CachedMediaImage
            uri={photoUrl}
            variants={item.primary_variants ?? item.photos?.[0]?.variants}
            displayWidth={120}
            blurPlaceholder={item.primary_placeholder ?? item.photos?.[0]?.placeholder}
            style={styles.thumbnail}
            fallbackStyle={styles.thumbnailPlaceholder}
            contentFit="contain"
            recyclingKey={item.id}
            invalidateQueryKeys={[['items']]}
          />
        ) : (
          <View style={styles.thumbnailPlaceholder}>
            <Coins color="#94A3B8" size={24} />
          </View>
        )}

        <View style={styles.itemInfo}>
          <Text style={styles.itemName} numberOfLines={1}>
            {itemName}
          </Text>
          {formatVaultWeight(item) ? (
            <Text style={styles.metaBadge} testID="vault-item-weight">
              {formatVaultWeight(item)}
            </Text>
          ) : null}
          <View style={styles.metaRow}>
            {item.year && <Text style={styles.metaBadge}>{String(item.year)}</Text>}
            <Text style={styles.metaBadge}>{item.category}</Text>
            {item.grading_service && item.grading_service !== 'NONE' && (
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
          accessibilityRole="button"
          accessibilityLabel={`Switch vault, current vault ${currentWorkspace?.name || 'My Vault'}`}
          testID="vault-switcher-btn"
        >
          <Layers color="#F59E0B" size={16} />
          <Text style={styles.vaultSwitcherText} numberOfLines={1}>
            {currentWorkspace?.name || 'My Vault'}
          </Text>
          <ChevronDown color="#94A3B8" size={14} />
        </TouchableOpacity>

        <View style={styles.topActions}>
          {canEdit && (
            <TouchableOpacity
              style={styles.actionIconBtn}
              onPress={() => {
                setCreateError(null);
                setCreateVisible(true);
              }}
              accessibilityRole="button"
              accessibilityLabel="Add item manually"
              testID="add-item-btn"
            >
              <Plus color="#F59E0B" size={18} />
            </TouchableOpacity>
          )}

          <TouchableOpacity
            style={styles.actionIconBtn}
            onPress={() => navigation.navigate('Containers')}
            accessibilityRole="button"
            accessibilityLabel="Storage containers"
            testID="containers-btn"
          >
            <Archive color="#94A3B8" size={18} />
          </TouchableOpacity>

          {canEdit && (
            <TouchableOpacity
              style={styles.actionIconBtn}
              onPress={() => navigation.navigate('ImportCsv')}
              accessibilityRole="button"
              accessibilityLabel="Import items from CSV"
              testID="import-csv-btn"
            >
              <FileSpreadsheet color="#94A3B8" size={18} />
            </TouchableOpacity>
          )}

          <TouchableOpacity
            style={[styles.actionIconBtn, activeFilterCount > 0 && styles.actionIconBtnActive]}
            onPress={() => setFilterModalVisible(true)}
            accessibilityRole="button"
            accessibilityLabel={
              activeFilterCount > 0 ? `Filters, ${activeFilterCount} active` : 'Filters'
            }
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
        <Search color="#94A3B8" size={18} style={styles.searchIcon} />
        <TextInput
          style={styles.searchInput}
          placeholder="Search items by name, mint, year..."
          placeholderTextColor="#94A3B8"
          value={search}
          onChangeText={setSearch}
          accessibilityLabel="Search items"
          returnKeyType="search"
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
              accessibilityRole="button"
              accessibilityLabel={`Filter by ${c.label}`}
              accessibilityState={{ selected: category === c.value }}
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

      {/* Offline Upload Queue Banner */}
      {queuedScans.length > 0 ? (
        <View style={{ marginHorizontal: 16, marginBottom: 8, padding: 10, borderRadius: 10, backgroundColor: '#1E293B', borderWidth: 1, borderColor: '#334155' }}>
          {queuedScans.map((q) => {
            const done = q.photos.filter((p) => p.uploaded).length;
            const total = q.photos.length;
            return (
              <View key={q.id} style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingVertical: 2 }}>
                <Text style={{ color: '#E2E8F0', fontSize: 12, flex: 1 }} numberOfLines={1}>
                  {q.item.title || 'Queued scan'} ({done}/{total} photos){q.lastError ? ` • ${q.lastError}` : ''}
                </Text>
                {user?.id && currentWorkspace?.id ? (
                  <TouchableOpacity
                    onPress={() => void retryQueuedScan(q.id, { userId: user.id, workspaceId: currentWorkspace.id })}
                    style={{ marginLeft: 8, paddingHorizontal: 8, paddingVertical: 4, borderRadius: 6, backgroundColor: '#F59E0B' }}
                    testID={`retry-queued-${q.id}`}
                  >
                    <Text style={{ color: '#0B0F19', fontSize: 11, fontWeight: '600' }}>Retry</Text>
                  </TouchableOpacity>
                ) : null}
              </View>
            );
          })}
        </View>
      ) : null}

      {/* Item List */}
      {isLoading ? (
        <View style={styles.centerContainer}>
          <ActivityIndicator size="large" color="#F59E0B" />
        </View>
      ) : isError ? (
        <View style={styles.emptyContainer}>
          <Text style={styles.emptyTitle} accessibilityRole="alert" accessibilityLiveRegion="polite">
            Failed to load vault
          </Text>
          <Text style={styles.emptySubtitle}>
            {error instanceof Error ? error.message : 'Please check your connection and try again.'}
          </Text>
          <TouchableOpacity
            onPress={() => refetch()}
            style={styles.retryBtn}
            accessibilityRole="button"
            accessibilityLabel="Retry loading vault"
            testID="vault-retry-btn"
          >
            <Text style={styles.retryText}>Retry</Text>
          </TouchableOpacity>
        </View>
      ) : (
        <FlatList
          testID="vault-items-list"
          data={items}
          keyExtractor={(i) => i.id}
          renderItem={renderItem}
          contentContainerStyle={styles.listContent}
          onEndReachedThreshold={0.4}
          onEndReached={() => {
            if (hasNextPage && !isFetchingNextPage) {
              fetchNextPage();
            }
          }}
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
                  : canEdit
                    ? 'Use the Scan tab below, the + button, or the CSV icon above to catalog your collection!'
                    : 'This vault is empty. You have view-only access.'}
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

      {canEdit && (
        <ItemFormModal
          visible={createVisible}
          mode="create"
          containers={containers}
          submitting={createMutation.isPending}
          errorMessage={createError}
          onClose={() => setCreateVisible(false)}
          onSubmit={(payload) => {
            if (!canEdit) {
              Alert.alert('View Only', 'You do not have permission to add items to this vault.');
              return;
            }
            createMutation.mutate(payload);
          }}
        />
      )}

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
    minHeight: 44,
    borderRadius: 22,
    maxWidth: '50%',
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
    width: 44,
    height: 44,
    borderRadius: 22,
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
    minHeight: 44,
    color: '#F8FAFC',
    fontSize: 14,
  },
  categoryBar: {
    paddingHorizontal: 16,
    paddingBottom: 8,
  },
  categoryPill: {
    paddingHorizontal: 14,
    minHeight: 44,
    justifyContent: 'center',
    borderRadius: 22,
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
    color: '#94A3B8',
    fontSize: 13,
    textAlign: 'center',
    lineHeight: 18,
  },
  retryBtn: {
    marginTop: 12,
    paddingHorizontal: 16,
    minHeight: 44,
    justifyContent: 'center',
    borderRadius: 10,
    backgroundColor: '#F59E0B',
  },
  retryText: { color: '#0B0F19', fontWeight: '700' },
});
