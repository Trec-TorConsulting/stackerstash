import React from 'react';
import { render, screen, act, waitFor } from '@testing-library/react-native';
import NetInfo from '@react-native-community/netinfo';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { QueryClient, QueryClientProvider, focusManager, onlineManager } from '@tanstack/react-query';
import * as Sentry from '@sentry/react-native';
import { OfflineBanner, useOfflineBannerVisible } from '../components/OfflineBanner';
import { OfflineSyncManager } from '../components/OfflineSyncManager';
import { useNetworkStatus, isDeviceOffline } from '../hooks/useNetworkStatus';
import * as offlineQueue from '../services/offlineQueue';
import {
  shouldPersistQuery,
  bindOnlineManagerToNetInfo,
  bindFocusManagerToAppState,
  buildPersistOptions,
  clearPersistedQueryCache,
  createEncryptedPersister,
  QUERY_CACHE_KEY,
} from '../services/cachePersistence';
import { AppState, Text } from 'react-native';

let mockAuth: any = { user: null, currentWorkspace: null };
jest.mock('../context/AuthContext', () => ({ useAuth: () => mockAuth }));
jest.mock('../services/offlineQueue', () => ({
  subscribeOfflineQueue: jest.fn(() => () => undefined),
  getOfflineQueue: jest.fn(async () => []),
  processOfflineQueue: jest.fn(async () => ({ synced: 0 })),
}));

const netInfo = NetInfo as unknown as { addEventListener: jest.Mock; fetch: jest.Mock };

function emitNetwork(state: Record<string, unknown>) {
  netInfo.addEventListener.mockImplementation((cb: (s: unknown) => void) => {
    cb(state);
    return jest.fn();
  });
}

beforeEach(() => {
  jest.clearAllMocks();
  mockAuth = { user: null, currentWorkspace: null };
  emitNetwork({ isConnected: true, isInternetReachable: true });
});

describe('useNetworkStatus / OfflineBanner', () => {
  const Probe = () => {
    const { isOffline } = useNetworkStatus();
    const visible = useOfflineBannerVisible();
    return <Text testID="probe">{`${isOffline}:${visible}`}</Text>;
  };

  it('is hidden while online with an empty queue', async () => {
    await render(<><Probe /><OfflineBanner /></>);
    expect(screen.getByTestId('probe')).toHaveTextContent('false:false');
    expect(screen.queryByTestId('offline-banner')).toBeNull();
  });

  it('announces offline state with a queued-scan count (singular and plural)', async () => {
    emitNetwork({ isConnected: false, isInternetReachable: null });
    (offlineQueue.subscribeOfflineQueue as jest.Mock).mockImplementation((cb: (q: unknown[]) => void) => {
      cb([{ id: 1 }]);
      return () => undefined;
    });
    await render(<><Probe /><OfflineBanner /></>);
    expect(screen.getByTestId('probe')).toHaveTextContent('true:true');
    expect(screen.getByText(/You're offline\. Showing saved data\. 1 scan waiting to sync\./)).toBeTruthy();
  });

  it('shows the syncing message once back online with several queued scans', async () => {
    (offlineQueue.subscribeOfflineQueue as jest.Mock).mockImplementation((cb: (q: unknown[]) => void) => {
      cb([{ id: 1 }, { id: 2 }]);
      return () => undefined;
    });
    await render(<OfflineBanner />);
    expect(screen.getByText('Back online. Syncing 2 scans waiting to sync.')).toBeTruthy();
  });

  it('treats an unreachable internet as offline, and unknown connectivity as online', async () => {
    emitNetwork({ isConnected: true, isInternetReachable: false });
    await render(<Probe />);
    expect(screen.getByTestId('probe')).toHaveTextContent('true:true');

    netInfo.fetch.mockResolvedValueOnce({ isConnected: false });
    await expect(isDeviceOffline()).resolves.toBe(true);
    netInfo.fetch.mockResolvedValueOnce({ isConnected: null, isInternetReachable: null });
    await expect(isDeviceOffline()).resolves.toBe(false);
    netInfo.fetch.mockRejectedValueOnce(new Error('boom'));
    await expect(isDeviceOffline()).resolves.toBe(false);
  });
});

describe('OfflineSyncManager', () => {
  const renderManager = async () => {
    const client = new QueryClient();
    const spy = jest.spyOn(client, 'invalidateQueries');
    await render(
      <QueryClientProvider client={client}>
        <OfflineSyncManager />
      </QueryClientProvider>
    );
    return spy;
  };

  it('does nothing without a signed-in user and workspace', async () => {
    await renderManager();
    expect(offlineQueue.getOfflineQueue).not.toHaveBeenCalled();
  });

  it('skips processing when no queued scan belongs to the active session', async () => {
    mockAuth = { user: { id: 'u1' }, currentWorkspace: { id: 'w1' } };
    (offlineQueue.getOfflineQueue as jest.Mock).mockResolvedValue([{ userId: 'u2', workspaceId: 'w1' }]);
    await renderManager();
    await waitFor(() => expect(offlineQueue.getOfflineQueue).toHaveBeenCalled());
    expect(offlineQueue.processOfflineQueue).not.toHaveBeenCalled();
  });

  it('replays the queue and refreshes vault data when scans were synced', async () => {
    mockAuth = { user: { id: 'u1' }, currentWorkspace: { id: 'w1' } };
    (offlineQueue.getOfflineQueue as jest.Mock).mockResolvedValue([{ userId: 'u1', workspaceId: 'w1' }]);
    (offlineQueue.processOfflineQueue as jest.Mock).mockResolvedValue({ synced: 2 });
    const invalidate = await renderManager();
    await waitFor(() => expect(invalidate).toHaveBeenCalledWith({ queryKey: ['items'] }));
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['summary'] });
  });

  it('does not invalidate when nothing synced, and ignores reconnect events while offline', async () => {
    mockAuth = { user: { id: 'u1' }, currentWorkspace: { id: 'w1' } };
    (offlineQueue.getOfflineQueue as jest.Mock).mockResolvedValue([{ userId: 'u1', workspaceId: 'w1' }]);
    (offlineQueue.processOfflineQueue as jest.Mock).mockResolvedValue({ synced: 0 });
    let listener: (s: unknown) => void = () => undefined;
    netInfo.addEventListener.mockImplementation((cb: (s: unknown) => void) => {
      listener = cb;
      return jest.fn();
    });
    const invalidate = await renderManager();
    await waitFor(() => expect(offlineQueue.processOfflineQueue).toHaveBeenCalledTimes(1));
    await act(async () => listener({ isConnected: false, isInternetReachable: false }));
    expect(offlineQueue.processOfflineQueue).toHaveBeenCalledTimes(1);
    await act(async () => listener({ isConnected: true, isInternetReachable: true }));
    await waitFor(() => expect(offlineQueue.processOfflineQueue).toHaveBeenCalledTimes(2));
    expect(invalidate).not.toHaveBeenCalled();
  });
});

describe('cachePersistence', () => {
  it('persists only successful read-only vault queries', async () => {
    const q = (key: unknown[], status: string) => ({ queryKey: key, state: { status } }) as never;
    expect(shouldPersistQuery(q(['items', 1], 'success'))).toBe(true);
    expect(shouldPersistQuery(q(['items'], 'error'))).toBe(false);
    expect(shouldPersistQuery(q(['billing'], 'success'))).toBe(false);
    expect(shouldPersistQuery(q([42], 'success'))).toBe(false);
  });

  it('binds react-query online state to NetInfo', async () => {
    const setEventListener = jest.spyOn(onlineManager, 'setEventListener');
    bindOnlineManagerToNetInfo()();
    const register = setEventListener.mock.calls[0][0];
    const setOnline = jest.fn();
    netInfo.addEventListener.mockImplementation((cb: (s: unknown) => void) => {
      cb({ isConnected: false, isInternetReachable: true });
      cb({ isConnected: true, isInternetReachable: true });
      return jest.fn();
    });
    register(setOnline);
    expect(setOnline.mock.calls.map((c) => c[0])).toEqual([false, true]);
  });

  it('binds react-query focus state to AppState', () => {
    const setFocused = jest.spyOn(focusManager, 'setFocused');
    const remove = jest.fn();
    const addSpy = jest.spyOn(AppState, 'addEventListener').mockReturnValue({ remove } as never);
    const unbind = bindFocusManagerToAppState();
    expect(setFocused).toHaveBeenCalledWith(AppState.currentState === 'active');
    const onChange = addSpy.mock.calls[0][1] as (status: string) => void;
    onChange('background');
    expect(setFocused).toHaveBeenCalledWith(false);
    onChange('active');
    expect(setFocused).toHaveBeenCalledWith(true);
    unbind();
    expect(remove).toHaveBeenCalled();
    addSpy.mockRestore();
    setFocused.mockRestore();
  });

  it('round-trips through the encrypted persister and drops corrupt payloads', async () => {
    const persister = await createEncryptedPersister();
    const options = buildPersistOptions(persister);
    expect(options.buster).toBe('v1');
    const client = { timestamp: 1, buster: 'v1', clientState: { queries: [], mutations: [] } };
    await persister.persistClient(client as never);
    await new Promise((r) => setTimeout(r, 1100));
    expect(await persister.restoreClient()).toEqual(client);

    await AsyncStorage.setItem(QUERY_CACHE_KEY, 'zz-not-encrypted');
    expect(await persister.restoreClient()).toBeUndefined();

    await clearPersistedQueryCache();
    expect(await AsyncStorage.getItem(QUERY_CACHE_KEY)).toBeNull();
    jest.spyOn(AsyncStorage, 'removeItem').mockRejectedValueOnce(new Error('disk'));
    await expect(clearPersistedQueryCache()).resolves.toBeUndefined();
  });
});

describe('sentry', () => {
  const OLD = process.env.EXPO_PUBLIC_SENTRY_DSN;
  afterEach(() => {
    process.env.EXPO_PUBLIC_SENTRY_DSN = OLD;
    jest.resetModules();
  });

  it('is a no-op without a DSN, initialises once with a DSN, and never throws', async () => {
    jest.isolateModules(() => {
      delete process.env.EXPO_PUBLIC_SENTRY_DSN;
      const mod = require('../services/sentry');
      expect(mod.initSentry()).toBe(false);

      process.env.EXPO_PUBLIC_SENTRY_DSN = 'https://dsn@example.com/1';
      expect(mod.initSentry()).toBe(true);
      expect(mod.initSentry()).toBe(true);
      const S = require('@sentry/react-native');
      expect(S.init).toHaveBeenCalledTimes(1);

      mod.captureException(new Error('x'));
      mod.captureException(new Error('y'), { screen: 'Vault' });
      S.captureException.mockImplementationOnce(() => {
        throw new Error('sentry down');
      });
      expect(() => mod.captureException(new Error('z'))).not.toThrow();
    });
  });

  it('reports a failing init without crashing', async () => {
    jest.isolateModules(() => {
      process.env.EXPO_PUBLIC_SENTRY_DSN = 'https://dsn@example.com/1';
      const S = require('@sentry/react-native');
      S.init.mockImplementationOnce(() => {
        throw new Error('bad dsn');
      });
      const warn = jest.spyOn(console, 'warn').mockImplementation(() => undefined);
      expect(require('../services/sentry').initSentry()).toBe(false);
      expect(warn).toHaveBeenCalled();
    });
    expect(Sentry).toBeDefined();
  });
});
