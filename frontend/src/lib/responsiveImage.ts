/** Helpers for responsive, cache-stable delivery of signed media variants. */

export interface PhotoVariant {
  url: string;
  width: number;
  height: number;
  bytes: number;
}
export type PhotoVariants = Record<string, PhotoVariant>;

const SIGNED_PREFIX = /\/media\/s\/\d+\/[0-9a-f]{32}\//;

/**
 * Stable cache identity for a signed media URL: drops the rotating `/s/<exp>/<sig>/` segment so the
 * same asset maps to the same key across URL re-signing (asset paths are uuid-versioned).
 */
export function stableMediaKey(url: string): string {
  return url.replace(SIGNED_PREFIX, "/media/");
}

interface NetworkInformationLike {
  saveData?: boolean;
  effectiveType?: string;
}

/** True when the user asked for reduced data or the connection is slow/metered. */
export function isDataSaver(nav: Navigator | undefined = typeof navigator === "undefined" ? undefined : navigator): boolean {
  const conn = (nav as (Navigator & { connection?: NetworkInformationLike }) | undefined)?.connection;
  if (!conn) return false;
  return Boolean(conn.saveData) || ["slow-2g", "2g", "3g"].includes(conn.effectiveType ?? "");
}

function sortedTiers(variants: PhotoVariants | undefined | null): [number, PhotoVariant][] {
  return Object.entries(variants ?? {})
    .map(([tier, v]) => [Number(tier), v] as [number, PhotoVariant])
    .filter(([tier, v]) => Number.isFinite(tier) && Boolean(v?.url))
    .sort((a, b) => a[0] - b[0]);
}

/** Largest width tier allowed under the current connection (720 on data saver). */
export function maxTier(dataSaver: boolean): number {
  return dataSaver ? 720 : Number.POSITIVE_INFINITY;
}

/** Build a `srcset` string from variants, honouring data-saver caps. Returns undefined if none. */
export function buildSrcSet(variants: PhotoVariants | undefined | null, dataSaver = isDataSaver()): string | undefined {
  const tiers = sortedTiers(variants).filter(([tier]) => tier <= maxTier(dataSaver));
  if (tiers.length === 0) return undefined;
  return tiers.map(([, v]) => `${v.url} ${v.width}w`).join(", ");
}

/** Smallest variant covering `cssWidth * dpr`, falling back to the largest permitted one. */
export function pickVariant(
  variants: PhotoVariants | undefined | null,
  cssWidth: number,
  dpr = typeof window === "undefined" ? 1 : window.devicePixelRatio || 1,
  dataSaver = isDataSaver(),
): PhotoVariant | undefined {
  const tiers = sortedTiers(variants).filter(([tier]) => tier <= maxTier(dataSaver));
  if (tiers.length === 0) return undefined;
  const needed = cssWidth * dpr;
  return (tiers.find(([tier]) => tier >= needed) ?? tiers[tiers.length - 1])[1];
}
