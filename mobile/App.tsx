import React, { useEffect } from 'react';
import { LogBox } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { QueryClientProvider } from '@tanstack/react-query';
import { persistQueryClient } from '@tanstack/react-query-persist-client';
import { queryClient } from './src/services/queryClient';
import {
  bindFocusManagerToAppState,
  bindOnlineManagerToNetInfo,
  buildPersistOptions,
  createEncryptedPersister,
} from './src/services/cachePersistence';
import { initSentry } from './src/services/sentry';
import { AuthProvider } from './src/context/AuthContext';
import { RootNavigator } from './src/navigation/RootNavigator';
import { ErrorBoundary } from './src/components/ErrorBoundary';

LogBox.ignoreAllLogs(true);
initSentry();
bindOnlineManagerToNetInfo();
bindFocusManagerToAppState();

/**
 * Always mount the app tree immediately. Encrypted cache restore runs in the
 * background so cold start is not blocked on SecureStore / AsyncStorage.
 */
function CacheProvider({ children }: { children: React.ReactNode }) {
  useEffect(() => {
    let unsubscribe = () => {};
    let cancelled = false;

    void (async () => {
      try {
        const persister = await createEncryptedPersister();
        if (cancelled) return;
        const [unsub] = persistQueryClient({
          queryClient,
          ...buildPersistOptions(persister),
        });
        unsubscribe = unsub;
      } catch {
        // Persistence is best-effort; the app still works without a restored cache.
      }
    })();

    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, []);

  return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
}

export default function App() {
  return (
    <GestureHandlerRootView style={{ flex: 1 }}>
      <SafeAreaProvider>
        <ErrorBoundary>
          <CacheProvider>
            <AuthProvider>
              <StatusBar style="light" />
              <RootNavigator />
            </AuthProvider>
          </CacheProvider>
        </ErrorBoundary>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}
