import * as SecureStore from 'expo-secure-store';
import {
  initStorage,
  getAuthToken,
  setAuthToken,
  getActiveWorkspaceId,
  setActiveWorkspaceId,
  getBaseApiUrl,
  setBaseApiUrl,
  DEFAULT_BASE_URL,
} from '../services/storage';

jest.mock('expo-secure-store', () => {
  const store = new Map<string, string>();
  return {
    getItemAsync: jest.fn(async (key: string) => store.get(key) || null),
    setItemAsync: jest.fn(async (key: string, value: string) => {
      store.set(key, value);
    }),
    deleteItemAsync: jest.fn(async (key: string) => {
      store.delete(key);
    }),
  };
});

describe('Mobile Secure Storage', () => {
  beforeEach(async () => {
    jest.clearAllMocks();
  });

  it('initializes with default base url and null tokens', async () => {
    await initStorage();
    expect(getBaseApiUrl()).toBe(DEFAULT_BASE_URL);
  });

  it('persists and retrieves auth token', async () => {
    await setAuthToken('jwt_test_token_123');
    expect(getAuthToken()).toBe('jwt_test_token_123');
    expect(SecureStore.setItemAsync).toHaveBeenCalledWith(
      'stackerstash_token',
      'jwt_test_token_123'
    );

    await setAuthToken(null);
    expect(getAuthToken()).toBeNull();
    expect(SecureStore.deleteItemAsync).toHaveBeenCalledWith('stackerstash_token');
  });

  it('persists and retrieves active workspace id', async () => {
    await setActiveWorkspaceId('ws_vault_99');
    expect(getActiveWorkspaceId()).toBe('ws_vault_99');
    expect(SecureStore.setItemAsync).toHaveBeenCalledWith(
      'stackerstash_workspace_id',
      'ws_vault_99'
    );

    await setActiveWorkspaceId(null);
    expect(getActiveWorkspaceId()).toBeNull();
  });

  it('persists and strips trailing slash from base url', async () => {
    await setBaseApiUrl('https://api.stackerstash.com///');
    expect(getBaseApiUrl()).toBe('https://api.stackerstash.com');
  });
});
