import React, { useContext, useEffect, useState } from 'react';
import { StyleProp, StyleSheet, View, ViewStyle } from 'react-native';
import { Image as ExpoImage, ImageContentFit, ImageStyle } from 'expo-image';
import NetInfo from '@react-native-community/netinfo';
import { QueryClientContext } from '@tanstack/react-query';
import { Coins } from 'lucide-react-native';
import {
  pickVariant,
  stableMediaCacheKey,
  useDataSaver,
  type PhotoVariants,
} from '../lib/responsiveImage';
import { resolveMediaUrl } from '../services/api';

const SIGNED_URL_RECOVERY_COOLDOWN_MS = 30_000;
const lastInvalidatedByKey = new Map<string, number>();

export function isSignedMediaUrl(uri?: string | null): boolean {
  return typeof uri === 'string' && uri.includes('/media/s/');
}

export function resetSignedUrlRecoveryThrottle(): void {
  lastInvalidatedByKey.clear();
}

export interface CachedMediaImageProps {
  uri?: string | null;
  placeholderUri?: string | null;
  variants?: PhotoVariants | null;
  displayWidth?: number;
  blurPlaceholder?: string | null;
  dataSaver?: boolean;
  style?: StyleProp<ImageStyle>;
  fallbackStyle?: StyleProp<ViewStyle>;
  contentFit?: ImageContentFit;
  recyclingKey?: string;
  accessibilityLabel?: string;
  testID?: string;
  fallbackIconSize?: number;
  invalidateQueryKeys?: readonly (readonly unknown[])[];
  onError?: () => void;
}

export function CachedMediaImage({
  uri,
  placeholderUri,
  variants,
  displayWidth,
  blurPlaceholder,
  dataSaver,
  style,
  fallbackStyle,
  contentFit = 'cover',
  recyclingKey,
  accessibilityLabel,
  testID,
  fallbackIconSize = 24,
  invalidateQueryKeys,
  onError,
}: CachedMediaImageProps) {
  const queryClient = useContext(QueryClientContext);
  const { enabled: hookDataSaver } = useDataSaver();
  const effectiveDataSaver = dataSaver ?? hookDataSaver;
  const pickedVariant =
    variants && displayWidth ? pickVariant(variants, displayWidth, undefined, effectiveDataSaver) : undefined;
  const effectiveUri = (pickedVariant?.url ? resolveMediaUrl(pickedVariant.url) : undefined) || uri;
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [effectiveUri]);

  const handleImageError = () => {
    setFailed(true);
    onError?.();

    if (!queryClient || !isSignedMediaUrl(effectiveUri) || !invalidateQueryKeys?.length) {
      return;
    }

    const now = Date.now();
    const keysToInvalidate = invalidateQueryKeys.filter((qk) => {
      const serialized = JSON.stringify(qk);
      const prev = lastInvalidatedByKey.get(serialized) ?? 0;
      if (now - prev < SIGNED_URL_RECOVERY_COOLDOWN_MS) {
        return false;
      }
      lastInvalidatedByKey.set(serialized, now);
      return true;
    });

    if (keysToInvalidate.length === 0) {
      return;
    }

    void NetInfo.fetch()
      .then((state) => {
        if (state.isConnected === false) {
          return;
        }
        keysToInvalidate.forEach((queryKey) => {
          void queryClient.invalidateQueries({ queryKey });
        });
      })
      .catch(() => {
        // Best-effort recovery; ignore NetInfo errors.
      });
  };

  if (!effectiveUri || failed) {
    return (
      <View
        style={[styles.fallback, style as StyleProp<ViewStyle>, fallbackStyle]}
        testID={testID ? `${testID}-fallback` : 'cached-media-fallback'}
        accessibilityLabel={accessibilityLabel}
      >
        <Coins color="#94A3B8" size={fallbackIconSize} />
      </View>
    );
  }

  const stableKey = stableMediaCacheKey(effectiveUri);
  const source = stableKey ? { uri: effectiveUri, cacheKey: stableKey } : { uri: effectiveUri };
  const resolvedPlaceholder =
    placeholderUri && placeholderUri !== effectiveUri
      ? { uri: placeholderUri }
      : blurPlaceholder
        ? { uri: blurPlaceholder }
        : undefined;

  return (
    <ExpoImage
      source={source}
      placeholder={resolvedPlaceholder}
      placeholderContentFit={contentFit}
      contentFit={contentFit}
      cachePolicy="memory-disk"
      transition={150}
      recyclingKey={recyclingKey ?? stableKey ?? effectiveUri}
      style={style}
      accessibilityLabel={accessibilityLabel}
      testID={testID}
      onError={handleImageError}
    />
  );
}

const styles = StyleSheet.create({
  fallback: {
    backgroundColor: '#0F172A',
    justifyContent: 'center',
    alignItems: 'center',
  },
});
