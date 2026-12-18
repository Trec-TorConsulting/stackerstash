import { useEffect, useState } from 'react';
import { PixelRatio } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import NetInfo from '@react-native-community/netinfo';

export interface PhotoVariant {
  url: string;
  width: number;
  height: number;
  bytes: number;
}
export type PhotoVariants = Record<string, PhotoVariant>;

const DATA_SAVER_KEY = 'stackerstash_data_saver_v1';
const SIGNED_MEDIA_RE = /\/media\/s\/\d+\/[^/]+\//i;

let cachedDataSaver = false;
let autoMetered = false;
const dataSaverListeners = new Set<(enabled: boolean) => void>();

function notifyDataSaver() {
  const effective = cachedDataSaver || autoMetered;
  dataSaverListeners.forEach((cb) => cb(effective));
}

void AsyncStorage.getItem(DATA_SAVER_KEY)
  .then((val) => {
    if (val === 'true') {
      cachedDataSaver = true;
      notifyDataSaver();
    }
  })
  .catch(() => {});

try {
  NetInfo.addEventListener((state) => {
    const details = state.details as { isConnectionExpensive?: boolean; cellularGeneration?: string } | null;
    const metered =
      Boolean(details?.isConnectionExpensive) ||
      details?.cellularGeneration === '2g' ||
      details?.cellularGeneration === '3g';
    if (metered !== autoMetered) {
      autoMetered = metered;
      notifyDataSaver();
    }
  });
} catch {
  // NetInfo may not be initialized in some test harnesses.
}

export function isDataSaverEnabled(): boolean {
  return cachedDataSaver || autoMetered;
}

export function getManualDataSaver(): boolean {
  return cachedDataSaver;
}

export async function setManualDataSaver(enabled: boolean): Promise<void> {
  cachedDataSaver = enabled;
  notifyDataSaver();
  await AsyncStorage.setItem(DATA_SAVER_KEY, enabled ? 'true' : 'false');
}

export function useDataSaver(): {
  enabled: boolean;
  manual: boolean;
  setManual: (v: boolean) => Promise<void>;
} {
  const [enabled, setEnabled] = useState(isDataSaverEnabled);
  const [manual, setManual] = useState(cachedDataSaver);

  useEffect(() => {
    const cb = (next: boolean) => {
      setEnabled(next);
      setManual(cachedDataSaver);
    };
    dataSaverListeners.add(cb);
    return () => {
      dataSaverListeners.delete(cb);
    };
  }, []);

  return { enabled, manual, setManual: setManualDataSaver };
}

/**
 * Derive a stable cache key for signed media URLs by stripping the rotating `/s/<exp>/<sig>/`
 * prefix so re-signed URLs reuse the cached image bytes without re-downloading.
 * Returns undefined for non-signed URLs.
 */
export function stableMediaCacheKey(uri?: string | null): string | undefined {
  if (!uri || !SIGNED_MEDIA_RE.test(uri)) return undefined;
  return uri.replace(SIGNED_MEDIA_RE, '/media/');
}

/**
 * Pick the smallest variant covering `displayWidth * dpr`. Caps at 720px when Data Saver is active.
 */
export function pickVariant(
  variants: PhotoVariants | undefined | null,
  displayWidth: number,
  dpr = PixelRatio.get() || 1,
  dataSaver = isDataSaverEnabled(),
): PhotoVariant | undefined {
  const maxTier = dataSaver ? 720 : Number.POSITIVE_INFINITY;
  const tiers = Object.entries(variants ?? {})
    .map(([tier, v]) => [Number(tier), v] as [number, PhotoVariant])
    .filter(([tier, v]) => Number.isFinite(tier) && tier <= maxTier && Boolean(v?.url))
    .sort((a, b) => a[0] - b[0]);
  if (tiers.length === 0) return undefined;
  const needed = displayWidth * dpr;
  return (tiers.find(([tier]) => tier >= needed) ?? tiers[tiers.length - 1])[1];
}
