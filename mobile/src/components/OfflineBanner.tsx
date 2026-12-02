import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { WifiOff, RefreshCw } from 'lucide-react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useNetworkStatus, useOfflineQueueCount } from '../hooks/useNetworkStatus';

/** Returns true when the banner would render (so callers can adjust insets). */
export function useOfflineBannerVisible(): boolean {
  const { isOffline } = useNetworkStatus();
  const queued = useOfflineQueueCount();
  return isOffline || queued > 0;
}

export const OfflineBanner: React.FC = () => {
  const { isOffline } = useNetworkStatus();
  const queued = useOfflineQueueCount();
  const insets = useSafeAreaInsets();
  if (!isOffline && queued === 0) return null;

  const queuedText =
    queued > 0 ? ` ${queued} scan${queued === 1 ? '' : 's'} waiting to sync.` : '';
  const message = isOffline
    ? `You're offline. Showing saved data.${queuedText}`
    : `Back online. Syncing${queuedText}`;

  return (
    <View
      style={[styles.banner, { paddingTop: insets.top + 6 }, !isOffline && styles.bannerSync]}
      testID="offline-banner"
      accessibilityRole="alert"
      accessibilityLiveRegion="polite"
      accessibilityLabel={message}
    >
      {isOffline ? <WifiOff color="#0B0F19" size={16} /> : <RefreshCw color="#0B0F19" size={16} />}
      <Text style={styles.text}>{message}</Text>
    </View>
  );
};

const styles = StyleSheet.create({
  banner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingHorizontal: 16,
    paddingBottom: 8,
    minHeight: 36,
    backgroundColor: '#F59E0B',
  },
  bannerSync: { backgroundColor: '#38BDF8' },
  text: { flex: 1, color: '#0B0F19', fontSize: 13, fontWeight: '700' },
});
