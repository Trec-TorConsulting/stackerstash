import AsyncStorage from '@react-native-async-storage/async-storage';
import { createAsyncStoragePersister } from '@tanstack/query-async-storage-persister';
import type { PersistQueryClientOptions } from '@tanstack/react-query-persist-client';
import { onlineManager, type Query } from '@tanstack/react-query';
import NetInfo from '@react-native-community/netinfo';
import {
  decryptCachePayload,
  encryptCachePayload,
  getOrCreateCacheEncryptionKey,
} from './storage';

export const QUERY_CACHE_KEY = 'stackerstash_rq_cache_v1';
export const CACHE_MAX_AGE_MS = 1000 * 60 * 60 * 24; // 24h

/** Only read-only vault data is persisted. Credentials / billing never touch disk. */
const PERSISTED_QUERY_ROOTS = new Set(['items', 'item', 'summary', 'containers', 'item-valuations']);

export function shouldPersistQuery(query: Pick<Query, 'queryKey' | 'state'>): boolean {
  return (
    query.state.status === 'success' &&
    typeof query.queryKey[0] === 'string' &&
    PERSISTED_QUERY_ROOTS.has(query.queryKey[0] as string)
  );
}

/** Wire React Query's online manager to NetInfo so paused queries resume on reconnect. */
export function bindOnlineManagerToNetInfo(): () => void {
  onlineManager.setEventListener((setOnline) =>
    NetInfo.addEventListener((state) => {
      setOnline(state.isConnected !== false && state.isInternetReachable !== false);
    })
  );
  return () => undefined;
}

export async function createEncryptedPersister() {
  const key = await getOrCreateCacheEncryptionKey();
  return createAsyncStoragePersister({
    storage: AsyncStorage,
    key: QUERY_CACHE_KEY,
    throttleTime: 1000,
    serialize: (client) => encryptCachePayload(JSON.stringify(client), key),
    deserialize: (cached) => {
      try {
        return JSON.parse(decryptCachePayload(cached, key));
      } catch {
        // Corrupt / rotated key: drop cache instead of crashing
        return undefined as never;
      }
    },
  });
}

export function buildPersistOptions(
  persister: Awaited<ReturnType<typeof createEncryptedPersister>>
): Omit<PersistQueryClientOptions, 'queryClient'> {
  return {
    persister,
    maxAge: CACHE_MAX_AGE_MS,
    buster: 'v1',
    dehydrateOptions: { shouldDehydrateQuery: shouldPersistQuery },
  };
}

/** Wipe persisted vault data (logout / account deletion / 401). */
export async function clearPersistedQueryCache(): Promise<void> {
  try {
    await AsyncStorage.removeItem(QUERY_CACHE_KEY);
  } catch {
    // ignore
  }
}
