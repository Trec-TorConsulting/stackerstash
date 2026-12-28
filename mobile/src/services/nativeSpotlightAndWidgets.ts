import StackersIosNative, { type NativeSpotlightItem } from 'stackers-ios-native';
import type { CollectionItem, PortfolioSummary } from './api';

export interface WidgetPortfolioSnapshot {
  totalMarketValue: string;
  totalMeltValue: string;
  totalItems: number;
  currency: string;
  goldSpot: string;
  silverSpot: string;
  gsr: string;
  privacyHidden: boolean;
  updatedAt: string;
}

export function buildWidgetSnapshot(
  summary: PortfolioSummary,
  currency = 'USD',
  privacyHidden = false,
): WidgetPortfolioSnapshot {
  const spots = (summary?.spot_prices || {}) as Record<string, string | undefined>;
  const goldRaw = spots.GOLD ?? spots.gold ?? '';
  const silverRaw = spots.SILVER ?? spots.silver ?? '';
  const goldNum = parseFloat(goldRaw);
  const silverNum = parseFloat(silverRaw);
  const gsr =
    Number.isFinite(goldNum) && Number.isFinite(silverNum) && silverNum > 0
      ? (goldNum / silverNum).toFixed(1)
      : '--';

  return {
    totalMarketValue: String(summary?.total_market_value ?? '0.00'),
    totalMeltValue: String(summary?.total_melt_value ?? '0.00'),
    totalItems: Number(summary?.total_items ?? 0),
    currency: String(currency || 'USD').toUpperCase(),
    goldSpot: goldRaw ? `$${goldRaw}` : '--',
    silverSpot: silverRaw ? `$${silverRaw}` : '--',
    gsr,
    privacyHidden,
    updatedAt: new Date().toISOString(),
  };
}

export function syncPortfolioWidgetSnapshot(
  summary: PortfolioSummary,
  currency = 'USD',
  privacyHidden = false,
): boolean {
  try {
    if (!StackersIosNative?.syncWidgetSnapshot) return false;
    const snap = buildWidgetSnapshot(summary, currency, privacyHidden);
    return StackersIosNative.syncWidgetSnapshot(JSON.stringify(snap));
  } catch {
    return false;
  }
}

export function clearWidgetSnapshot(): void {
  try {
    StackersIosNative?.clearWidgetSnapshot?.();
  } catch {
    // ignore
  }
}

export async function indexVaultItemsInSpotlight(items: CollectionItem[]): Promise<number> {
  if (!StackersIosNative?.indexSpotlightItems || !Array.isArray(items) || !items.length) {
    return 0;
  }
  const payload: NativeSpotlightItem[] = items.slice(0, 200).map((item) => ({
    id: String(item.id),
    title: String(item.title || 'Untitled Collectible'),
    subtitle: [item.category, item.metal_type, item.grade || item.estimated_grade, item.cert_number]
      .filter(Boolean)
      .join(' · '),
    keywords: [item.series, item.year, item.mint_mark, item.grading_service, item.cert_number]
      .filter(Boolean)
      .map(String)
      .join(', '),
    deepLink: `stackerstash://item/${encodeURIComponent(String(item.id))}`,
  }));
  try {
    return await StackersIosNative.indexSpotlightItems(payload);
  } catch {
    return 0;
  }
}

export async function clearSpotlightIndex(): Promise<void> {
  try {
    await StackersIosNative?.clearSpotlightIndex?.();
  } catch {
    // ignore
  }
}
