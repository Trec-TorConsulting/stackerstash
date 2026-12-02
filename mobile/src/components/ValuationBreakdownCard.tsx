import React, { useState } from 'react';
import { View, Text, TouchableOpacity, StyleSheet, ActivityIndicator } from 'react-native';
import { ChevronDown, ChevronUp, ShieldCheck, Sparkles, Lock, Unlock, Clock, ExternalLink } from 'lucide-react-native';
import { openSafeExternalUrl, type CollectionItem, type ValuationHistoryEntry } from '../services/api';
import { fmtMoney } from '../utils/itemSpecs';

const CONFIDENCE: Record<string, { label: string; color: string }> = {
  HIGH: { label: 'High Confidence', color: '#34D399' },
  MEDIUM: { label: 'Medium Confidence', color: '#FBBF24' },
  LOW: { label: 'Low Confidence', color: '#CBD5E1' },
};

export const SOURCE_LABELS: Record<string, string> = {
  SPOT_MELT: 'Live Spot Melt',
  PCGS: 'PCGS Price Guide',
  GREYSHEET: 'Greysheet CDN',
  NUMISMEDIA: 'NumisMedia FMV',
  NUMISTA: 'Numista Catalog',
  COMPS: 'Realized Sold Comps',
  ZERO_KEY_COMPS: 'Zero-Key Public Comps',
  SEARCH_GROUNDING: 'Search Grounding Comps',
  SEARCH_GROUNDING_COMPS: 'Search Grounding Comps',
  EBAY_ACTIVE_ASK: 'eBay Active Ask',
  BULLION_BENCHMARK: 'Dealer Bullion Benchmark',
  GOLDBACK_BENCHMARK: 'Goldback Exchange Rate',
  AI_ESTIMATE: 'Multimodal AI Appraisal',
  PSA: 'PSA Cert Lookup',
  NGC: 'NGC Cert Lookup',
  PMG: 'PMG Cert Lookup',
  PRICECHARTING: 'PriceCharting Guide',
  TCGPLAYER: 'TCGplayer Guide',
  COLLECTR: 'Collectr Guide',
  MANUAL: 'Manual Entry',
};

export function getValuationFreshness(valuedAt?: string | null, staleDays = 7) {
  if (!valuedAt) return { label: 'Unvalued', isStale: true };
  const ts = Date.parse(valuedAt);
  if (Number.isNaN(ts)) return { label: 'Unvalued', isStale: true };
  const ageDays = Math.max(0, Math.floor((Date.now() - ts) / 86400000));
  if (ageDays >= staleDays) return { label: `Stale (${ageDays}d ago)`, isStale: true };
  return { label: ageDays === 0 ? 'Valued today' : `Valued ${ageDays}d ago`, isStale: false };
}

interface Props {
  item: CollectionItem;
  history: ValuationHistoryEntry[];
  canEdit: boolean;
  onReappraise?: () => void;
  reappraising?: boolean;
  onToggleLock?: (locked: boolean) => void;
  lockBusy?: boolean;
}

export const ValuationBreakdownCard: React.FC<Props> = ({
  item,
  history,
  canEdit,
  onReappraise,
  reappraising = false,
  onToggleLock,
  lockBusy = false,
}) => {
  const [showSources, setShowSources] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const latest = history[0];
  const freshness = getValuationFreshness(item.valued_at);
  const isLocked = item.specs_provenance?.market_value_unit === 'USER';

  const marketUnit = Number(item.market_value_unit || 0);
  const meltUnit = Number(item.melt_value_unit || 0);
  const low = item.market_value_low != null ? Number(item.market_value_low) : null;
  const high = item.market_value_high != null ? Number(item.market_value_high) : null;
  const meltPct = marketUnit > 0 && meltUnit > 0 ? Math.min(100, Math.round((meltUnit / marketUnit) * 100)) : 0;
  const premiumPct = marketUnit > 0 ? Math.max(0, 100 - meltPct) : 0;

  const conf = CONFIDENCE[item.valuation_confidence || ''] || {
    label: item.is_estimate ? 'Estimate' : 'Recorded',
    color: '#CBD5E1',
  };
  const drivers = item.valuation_drivers || latest?.raw_payload?.valuation_drivers || [];
  const grounded = latest?.raw_payload?.grounded_sources || [];
  const sources = Object.entries(latest?.raw_payload?.sources || {});

  return (
    <View style={styles.card} testID="valuation-breakdown-card">
      <View style={styles.headerRow}>
        <View style={styles.titleWrap}>
          <Sparkles color="#F59E0B" size={16} />
          <Text style={styles.title} accessibilityRole="header">
            WHY IT'S VALUED HERE
          </Text>
        </View>
        <View style={styles.badgeRow}>
          <View style={[styles.badge, freshness.isStale && styles.badgeWarn]}>
            <Clock color={freshness.isStale ? '#FBBF24' : '#CBD5E1'} size={11} />
            <Text style={[styles.badgeText, freshness.isStale && { color: '#FBBF24' }]}>{freshness.label}</Text>
          </View>
          <View style={styles.badge}>
            <ShieldCheck color={conf.color} size={11} />
            <Text style={[styles.badgeText, { color: conf.color }]}>{conf.label}</Text>
          </View>
        </View>
      </View>

      {marketUnit > 0 ? (
        <>
          <Text style={styles.sectionLabel}>Melt vs Collector Premium</Text>
          <View
            style={styles.bar}
            accessible
            accessibilityRole="progressbar"
            accessibilityLabel={`Melt value ${meltPct} percent, collector premium ${premiumPct} percent`}
          >
            <View style={[styles.barMelt, { flex: Math.max(meltPct, 0.0001) }]} />
            <View style={[styles.barPremium, { flex: Math.max(premiumPct, 0.0001) }]} />
          </View>
          <View style={styles.legendRow}>
            <Text style={styles.legendMelt}>Melt {fmtMoney(meltUnit) || '$0.00'}</Text>
            <Text style={styles.legendPremium}>
              Premium {fmtMoney(Math.max(0, marketUnit - meltUnit)) || '$0.00'}
            </Text>
          </View>
        </>
      ) : null}

      {low != null && high != null && high > low ? (
        <Text style={styles.rangeText} testID="valuation-range">
          Range {fmtMoney(low)} – {fmtMoney(high)}
        </Text>
      ) : null}

      {item.collector_premium_pct != null ? (
        <Text style={styles.rangeText}>Collector premium {Number(item.collector_premium_pct).toFixed(1)}%</Text>
      ) : null}
      {item.unrealized_gain_loss != null && fmtMoney(item.unrealized_gain_loss) ? (
        <Text style={styles.rangeText}>Unrealized P/L {fmtMoney(item.unrealized_gain_loss)}</Text>
      ) : null}

      {item.collectibility_tier || item.hold_outlook ? (
        <Text style={styles.rangeText}>
          {[item.collectibility_tier && `Tier: ${item.collectibility_tier}`, item.hold_outlook && `Outlook: ${item.hold_outlook}`]
            .filter(Boolean)
            .join('  •  ')}
        </Text>
      ) : null}

      {drivers.length > 0 ? (
        <View style={{ marginTop: 8 }}>
          <Text style={styles.sectionLabel}>Valuation Drivers</Text>
          {drivers.map((d, i) => (
            <Text key={i} style={styles.driver}>
              • {d}
            </Text>
          ))}
        </View>
      ) : null}

      <View style={styles.actionRow}>
        {canEdit && onReappraise ? (
          <TouchableOpacity
            style={styles.smallBtn}
            onPress={onReappraise}
            disabled={reappraising}
            accessibilityRole="button"
            accessibilityLabel="Re-appraise item"
            accessibilityState={{ disabled: reappraising, busy: reappraising }}
            testID="reappraise-button"
          >
            {reappraising ? <ActivityIndicator size="small" color="#F59E0B" /> : <Sparkles color="#F59E0B" size={14} />}
            <Text style={styles.smallBtnText}>Re-appraise</Text>
          </TouchableOpacity>
        ) : null}
        {canEdit && onToggleLock ? (
          <TouchableOpacity
            style={styles.smallBtn}
            onPress={() => onToggleLock(!isLocked)}
            disabled={lockBusy}
            accessibilityRole="button"
            accessibilityLabel={isLocked ? 'Unlock market value' : 'Lock market value'}
            accessibilityState={{ disabled: lockBusy, checked: isLocked }}
            testID="lock-value-button"
          >
            {isLocked ? <Lock color="#38BDF8" size={14} /> : <Unlock color="#94A3B8" size={14} />}
            <Text style={[styles.smallBtnText, { color: isLocked ? '#38BDF8' : '#94A3B8' }]}>
              {isLocked ? 'Value Locked' : 'Lock Value'}
            </Text>
          </TouchableOpacity>
        ) : null}
      </View>

      {sources.length > 0 || grounded.length > 0 ? (
        <>
          <TouchableOpacity
            style={styles.toggle}
            onPress={() => setShowSources((s) => !s)}
            accessibilityRole="button"
            accessibilityLabel={showSources ? 'Hide valuation sources' : 'Show valuation sources'}
            accessibilityState={{ expanded: showSources }}
            testID="toggle-sources"
          >
            <Text style={styles.toggleText}>Sources ({sources.length})</Text>
            {showSources ? <ChevronUp color="#94A3B8" size={16} /> : <ChevronDown color="#94A3B8" size={16} />}
          </TouchableOpacity>
          {showSources ? (
            <View testID="valuation-sources">
              {sources.map(([key, q]) => (
                <View key={key} style={styles.sourceRow}>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.sourceName}>{SOURCE_LABELS[key] || key}</Text>
                    <Text style={styles.sourceStatus}>{String(q.status || '').replace(/_/g, ' ')}</Text>
                  </View>
                  <Text style={styles.sourceValue}>{q.value ? fmtMoney(q.value) : '—'}</Text>
                  {q.verification_url ? (
                    <TouchableOpacity
                      style={styles.linkBtn}
                      onPress={() => void openSafeExternalUrl(q.verification_url)}
                      accessibilityRole="link"
                      accessibilityLabel={`Open ${SOURCE_LABELS[key] || key} source`}
                    >
                      <ExternalLink color="#38BDF8" size={16} />
                    </TouchableOpacity>
                  ) : null}
                </View>
              ))}
              {grounded.map((g, i) => (
                <TouchableOpacity
                  key={`g_${i}`}
                  style={styles.groundedRow}
                  onPress={() => void openSafeExternalUrl(g.uri)}
                  accessibilityRole="link"
                  accessibilityLabel={`Open source ${g.title}`}
                >
                  <ExternalLink color="#38BDF8" size={14} />
                  <Text style={styles.groundedText} numberOfLines={1}>
                    {g.title || g.uri}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>
          ) : null}
        </>
      ) : null}

      <TouchableOpacity
        style={styles.toggle}
        onPress={() => setShowHistory((s) => !s)}
        accessibilityRole="button"
        accessibilityLabel={showHistory ? 'Hide valuation history' : 'Show valuation history'}
        accessibilityState={{ expanded: showHistory }}
        testID="toggle-history"
      >
        <Text style={styles.toggleText}>Valuation History ({history.length})</Text>
        {showHistory ? <ChevronUp color="#94A3B8" size={16} /> : <ChevronDown color="#94A3B8" size={16} />}
      </TouchableOpacity>
      {showHistory ? (
        <View testID="valuation-history">
          {history.length === 0 ? <Text style={styles.empty}>No valuations recorded yet.</Text> : null}
          {history.map((h) => (
            <View key={h.id} style={styles.historyRow}>
              <View style={{ flex: 1 }}>
                <Text style={styles.sourceName}>{SOURCE_LABELS[h.source] || h.source}</Text>
                <Text style={styles.sourceStatus}>{new Date(h.recorded_at).toLocaleDateString()}</Text>
              </View>
              <View style={{ alignItems: 'flex-end' }}>
                <Text style={styles.sourceValue}>{fmtMoney(h.market_value_unit) || '—'}</Text>
                <Text style={styles.sourceStatus}>Melt {fmtMoney(h.melt_value_unit) || '—'}</Text>
              </View>
            </View>
          ))}
        </View>
      ) : null}
    </View>
  );
};

const styles = StyleSheet.create({
  card: {
    backgroundColor: '#131B2E',
    borderRadius: 14,
    padding: 16,
    borderWidth: 1,
    borderColor: '#1E293B',
    marginBottom: 20,
  },
  headerRow: { gap: 8, marginBottom: 12 },
  titleWrap: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  title: { color: '#F8FAFC', fontSize: 12, fontWeight: '800', letterSpacing: 1 },
  badgeRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 },
  badge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#334155',
    backgroundColor: '#0B0F19',
  },
  badgeWarn: { borderColor: '#F59E0B66' },
  badgeText: { color: '#CBD5E1', fontSize: 11, fontWeight: '600' },
  sectionLabel: { color: '#94A3B8', fontSize: 11, fontWeight: '700', letterSpacing: 0.8, marginBottom: 6 },
  bar: { flexDirection: 'row', minHeight: 10, borderRadius: 5, overflow: 'hidden', backgroundColor: '#0B0F19' },
  barMelt: { backgroundColor: '#F59E0B' },
  barPremium: { backgroundColor: '#34D399' },
  legendRow: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 6, marginBottom: 6 },
  legendMelt: { color: '#FBBF24', fontSize: 12, fontWeight: '600' },
  legendPremium: { color: '#34D399', fontSize: 12, fontWeight: '600' },
  rangeText: { color: '#CBD5E1', fontSize: 13, marginTop: 4 },
  driver: { color: '#CBD5E1', fontSize: 13, lineHeight: 19 },
  actionRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 12 },
  smallBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    minHeight: 44,
    paddingHorizontal: 12,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: '#334155',
    backgroundColor: '#0B0F19',
  },
  smallBtnText: { color: '#F59E0B', fontSize: 13, fontWeight: '700' },
  toggle: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    minHeight: 44,
    marginTop: 8,
    borderTopWidth: 1,
    borderTopColor: '#1E293B',
  },
  toggleText: { color: '#E2E8F0', fontSize: 13, fontWeight: '700' },
  sourceRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 8, gap: 8, borderBottomWidth: 1, borderBottomColor: '#1E293B' },
  historyRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 8, gap: 8, borderBottomWidth: 1, borderBottomColor: '#1E293B' },
  sourceName: { color: '#F8FAFC', fontSize: 13, fontWeight: '600' },
  sourceStatus: { color: '#94A3B8', fontSize: 11, marginTop: 2 },
  sourceValue: { color: '#34D399', fontSize: 14, fontWeight: '700' },
  linkBtn: { minWidth: 44, minHeight: 44, alignItems: 'center', justifyContent: 'center' },
  groundedRow: { flexDirection: 'row', alignItems: 'center', gap: 6, minHeight: 44 },
  groundedText: { color: '#38BDF8', fontSize: 12, flex: 1 },
  empty: { color: '#94A3B8', fontSize: 13, paddingVertical: 8 },
});
