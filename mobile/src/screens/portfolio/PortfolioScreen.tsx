import React, { useCallback, useEffect, useRef } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  ActivityIndicator,
  RefreshControl,
  TouchableOpacity,
} from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api, PortfolioSummary } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { syncPortfolioWidgetSnapshot } from '../../services/nativeSpotlightAndWidgets';
import { TrendingUp, RefreshCw, Layers } from 'lucide-react-native';

export const PortfolioScreen: React.FC = () => {
  const { currentWorkspace } = useAuth();
  const queryClient = useQueryClient();

  const { data: summary, isLoading, refetch, isRefetching } = useQuery<PortfolioSummary>({
    queryKey: ['summary', currentWorkspace?.id],
    queryFn: () => api.getSummary(),
  });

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

  const refreshSpotsMutation = useMutation({
    mutationFn: () => api.refreshSpots(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['summary', currentWorkspace?.id] });
    },
  });

  useEffect(() => {
    if (!summary) return;
    syncPortfolioWidgetSnapshot(summary, currentWorkspace?.default_currency || 'USD', false);
  }, [summary, currentWorkspace?.default_currency]);

  if (isLoading && !summary) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#F59E0B" />
      </View>
    );
  }

  const spots = (summary?.spot_prices || {}) as Record<string, string | undefined>;
  const goldSpot = spots.GOLD ?? spots.gold;
  const silverSpot = spots.SILVER ?? spots.silver;
  const platinumSpot = spots.PLATINUM ?? spots.platinum;
  const palladiumSpot = spots.PALLADIUM ?? spots.palladium;
  const unrealizedPnl = summary?.unrealized_pnl ?? summary?.total_gain_loss ?? '0.00';
  const costBasisNum = parseFloat(summary?.total_cost_basis || '0');
  const gainPct =
    summary?.total_gain_loss_pct ??
    (costBasisNum > 0 ? ((parseFloat(unrealizedPnl) / costBasisNum) * 100).toFixed(1) : '0.0');
  const totalMarketNum = parseFloat(summary?.total_market_value || '0');
  const breakdown = summary?.category_breakdown ?? summary?.asset_breakdown ?? [];

  return (
    <ScrollView
      style={styles.container}
      refreshControl={
        <RefreshControl
          refreshing={isRefetching}
          onRefresh={() => {
            refetch();
          }}
          tintColor="#F59E0B"
        />
      }
    >
      {/* Portfolio Value Hero */}
      <View style={styles.heroCard}>
        <Text style={styles.heroLabel}>TOTAL VAULT VALUATION</Text>
        <Text style={styles.heroValue}>${summary?.total_market_value || '0.00'}</Text>
        <View style={styles.gainRow}>
          <TrendingUp color="#10B981" size={16} />
          <Text style={styles.gainText}>
            Gain: ${unrealizedPnl} ({gainPct}%)
          </Text>
        </View>

        <View style={styles.heroSubRow}>
          <View>
            <Text style={styles.heroSubLabel}>Melt Value</Text>
            <Text style={styles.heroSubValue}>${summary?.total_melt_value || '0.00'}</Text>
          </View>
          <View>
            <Text style={styles.heroSubLabel}>Total Items</Text>
            <Text style={styles.heroSubValue}>{summary?.total_items || 0}</Text>
          </View>
        </View>
      </View>

      {/* Spot Prices */}
      <View style={styles.sectionHeaderRow}>
        <Text style={styles.sectionTitle}>LIVE PRECIOUS METAL SPOTS (USD/OZ)</Text>
        <TouchableOpacity
          style={styles.refreshButton}
          onPress={() => refreshSpotsMutation.mutate()}
          disabled={refreshSpotsMutation.isPending}
          accessibilityRole="button"
          accessibilityLabel="Refresh spot prices"
          accessibilityState={{ disabled: refreshSpotsMutation.isPending, busy: refreshSpotsMutation.isPending }}
        >
          <RefreshCw
            color="#F59E0B"
            size={16}
            style={refreshSpotsMutation.isPending ? { opacity: 0.5 } : {}}
          />
        </TouchableOpacity>
      </View>

      <View style={styles.spotsGrid}>
        <View style={styles.spotCard}>
          <Text style={styles.spotMetal}>GOLD</Text>
          <Text style={styles.spotPrice}>
            {goldSpot ? `$${parseFloat(goldSpot).toFixed(2)}` : '--'}
          </Text>
        </View>

        <View style={styles.spotCard}>
          <Text style={styles.spotMetal}>SILVER</Text>
          <Text style={styles.spotPrice}>
            {silverSpot ? `$${parseFloat(silverSpot).toFixed(2)}` : '--'}
          </Text>
        </View>

        <View style={styles.spotCard}>
          <Text style={styles.spotMetal}>PLATINUM</Text>
          <Text style={styles.spotPrice}>
            {platinumSpot ? `$${parseFloat(platinumSpot).toFixed(2)}` : '--'}
          </Text>
        </View>

        <View style={styles.spotCard}>
          <Text style={styles.spotMetal}>PALLADIUM</Text>
          <Text style={styles.spotPrice}>
            {palladiumSpot ? `$${parseFloat(palladiumSpot).toFixed(2)}` : '--'}
          </Text>
        </View>
      </View>

      {/* Asset Breakdown */}
      {breakdown.length > 0 && (
        <View style={styles.section}>
          <Text style={styles.sectionTitle}>ASSET ALLOCATION</Text>
          <View style={styles.breakdownCard}>
            {breakdown.map((item: any) => {
              const catVal = item.market_value ?? item.value ?? '0.00';
              const pct =
                item.percentage ??
                (totalMarketNum > 0
                  ? Math.round((parseFloat(catVal) / totalMarketNum) * 100)
                  : 0);
              return (
                <View key={item.category} style={styles.breakdownRow}>
                  <View style={styles.breakdownInfo}>
                    <Text style={styles.breakdownCategory}>{item.category}</Text>
                    <Text style={styles.breakdownCount}>{item.count} items</Text>
                  </View>
                  <View style={styles.breakdownValues}>
                    <Text style={styles.breakdownVal}>${catVal}</Text>
                    <Text style={styles.breakdownPct}>{pct}%</Text>
                  </View>
                </View>
              );
            })}
          </View>
        </View>
      )}
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0B0F19',
    padding: 16,
  },
  center: {
    flex: 1,
    backgroundColor: '#0B0F19',
    justifyContent: 'center',
    alignItems: 'center',
  },
  heroCard: {
    backgroundColor: '#131B2E',
    borderRadius: 16,
    padding: 20,
    borderWidth: 1,
    borderColor: '#1E293B',
    marginBottom: 24,
  },
  heroLabel: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 1,
    marginBottom: 6,
  },
  heroValue: {
    color: '#F8FAFC',
    fontSize: 32,
    fontWeight: '800',
    marginBottom: 8,
  },
  gainRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginBottom: 16,
  },
  gainText: {
    color: '#10B981',
    fontSize: 13,
    fontWeight: '700',
  },
  heroSubRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingTop: 14,
    borderTopWidth: 1,
    borderTopColor: '#1E293B',
  },
  heroSubLabel: {
    color: '#94A3B8',
    fontSize: 12,
    marginBottom: 2,
  },
  heroSubValue: {
    color: '#F59E0B',
    fontSize: 16,
    fontWeight: '700',
  },
  sectionHeaderRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  sectionTitle: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 1,
  },
  refreshButton: {
    minWidth: 44,
    minHeight: 44,
    alignItems: 'center',
    justifyContent: 'center',
  },
  spotsGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 10,
    marginBottom: 24,
  },
  spotCard: {
    flex: 1,
    minWidth: '45%',
    backgroundColor: '#131B2E',
    borderRadius: 12,
    padding: 14,
    borderWidth: 1,
    borderColor: '#1E293B',
  },
  spotMetal: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '700',
    marginBottom: 4,
  },
  spotPrice: {
    color: '#F8FAFC',
    fontSize: 18,
    fontWeight: '800',
  },
  section: {
    marginBottom: 24,
  },
  breakdownCard: {
    backgroundColor: '#131B2E',
    borderRadius: 14,
    padding: 16,
    borderWidth: 1,
    borderColor: '#1E293B',
    marginTop: 8,
  },
  breakdownRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 10,
    borderBottomWidth: 1,
    borderBottomColor: '#1E293B',
  },
  breakdownInfo: {
    flex: 1,
  },
  breakdownCategory: {
    color: '#F8FAFC',
    fontSize: 15,
    fontWeight: '600',
    marginBottom: 2,
  },
  breakdownCount: {
    color: '#94A3B8',
    fontSize: 12,
  },
  breakdownValues: {
    alignItems: 'flex-end',
  },
  breakdownVal: {
    color: '#F8FAFC',
    fontSize: 15,
    fontWeight: '700',
  },
  breakdownPct: {
    color: '#F59E0B',
    fontSize: 12,
    fontWeight: '600',
  },
});
