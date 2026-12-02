import { useEffect, useState } from 'react';
import NetInfo from '@react-native-community/netinfo';
import { subscribeOfflineQueue } from '../services/offlineQueue';

export function useNetworkStatus(): { isOffline: boolean } {
  const [isOffline, setIsOffline] = useState(false);
  useEffect(() => {
    const unsub = NetInfo.addEventListener((state) => {
      setIsOffline(state.isConnected === false || state.isInternetReachable === false);
    });
    return () => unsub();
  }, []);
  return { isOffline };
}

export function useOfflineQueueCount(): number {
  const [count, setCount] = useState(0);
  useEffect(() => subscribeOfflineQueue((q) => setCount(q.length)), []);
  return count;
}

/** One-shot check used by save flows. Unknown (null) connectivity is treated as online. */
export async function isDeviceOffline(): Promise<boolean> {
  try {
    const state = await NetInfo.fetch();
    return state.isConnected === false || state.isInternetReachable === false;
  } catch {
    return false;
  }
}
