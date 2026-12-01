import * as SecureStore from 'expo-secure-store';
import {
  initStorage,
  getAuthToken,
  setAuthToken,
  getActiveWorkspaceId,
  setActiveWorkspaceId,
  getBaseApiUrl,
  PRODUCTION_API_URL,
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

  it('initializes with production api url and null tokens', async () => {
    await initStorage();
    expect(getBaseApiUrl()).toBe(PRODUCTION_API_URL);
    expect(getBaseApiUrl()).toBe('https://stackerstash.com');
  });

  it('persists and retrieves auth token', async () => {
    await setAuthToken('jwt_test_token_123');
    expect(getAuthToken()).toBe('jwt_test_token_123');
    expect(SecureStore.setItemAsync).toHaveBeenCalledWith(
      'stackerstash_token',
      'jwt_test_token_123',
      expect.objectContaining({ keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY })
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
      'ws_vault_99',
      expect.objectContaining({ keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY })
    );

    await setActiveWorkspaceId(null);
    expect(getActiveWorkspaceId()).toBeNull();
  });
});
