import React, { useEffect, useMemo, useState } from 'react';
import { LogBox } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { QueryClientProvider } from '@tanstack/react-query';
import { PersistQueryClientProvider } from '@tanstack/react-query-persist-client';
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

type Persister = Awaited<ReturnType<typeof createEncryptedPersister>>;

function CacheProvider({ children }: { children: React.ReactNode }) {
  const [persister, setPersister] = useState<Persister | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    createEncryptedPersister()
      .then((p) => active && setPersister(p))
      .catch(() => active && setFailed(true));
    return () => {
      active = false;
    };
  }, []);

  const options = useMemo(() => (persister ? buildPersistOptions(persister) : null), [persister]);

  if (failed) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  }
  if (!options) return null;
  return (
    <PersistQueryClientProvider client={queryClient} persistOptions={options}>
      {children}
    </PersistQueryClientProvider>
  );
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
