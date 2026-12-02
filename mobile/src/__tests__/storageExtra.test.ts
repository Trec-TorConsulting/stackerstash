type Storage = typeof import('../services/storage');
let SecureStore: typeof import('expo-secure-store');
const load = (): Storage => {
  let mod!: Storage;
  jest.isolateModules(() => {
    SecureStore = require('expo-secure-store');
    mod = require('../services/storage');
  });
  return mod;
};
const spyOnStore = (name: 'getItemAsync' | 'setItemAsync' | 'deleteItemAsync') => jest.spyOn(SecureStore, name);
const fs = () => jest.requireMock('expo-file-system');

jest.mock('expo-file-system', () => ({
  documentDirectory: 'file:///doc/',
  cacheDirectory: 'file:///cache/',
  getInfoAsync: jest.fn(),
  writeAsStringAsync: jest.fn().mockResolvedValue(undefined),
  deleteAsync: jest.fn().mockResolvedValue(undefined),
  readDirectoryAsync: jest.fn(),
}));

beforeEach(() => {
  jest.restoreAllMocks();
  jest.spyOn(console, 'warn').mockImplementation(() => {});
  fs().getInfoAsync.mockReset();
  fs().writeAsStringAsync.mockReset().mockResolvedValue(undefined);
  fs().deleteAsync.mockReset().mockResolvedValue(undefined);
  fs().readDirectoryAsync.mockReset();
});

describe('storage extras', () => {
  it('clears the keychain on a fresh install and writes the sentinel', async () => {
    fs().getInfoAsync.mockResolvedValue({ exists: false });
    const s = load();
    const del = spyOnStore('deleteItemAsync').mockResolvedValue(undefined);
    spyOnStore('getItemAsync').mockResolvedValueOnce('tok').mockResolvedValueOnce('ws');
    await s.initStorage();
    await s.initStorage(); // idempotent
    expect(del).toHaveBeenCalledTimes(3);
    expect(fs().writeAsStringAsync).toHaveBeenCalledWith('file:///doc/.stackerstash_installed', '1');
    expect(s.getAuthToken()).toBe('tok');
    expect(s.getActiveWorkspaceId()).toBe('ws');
  });

  it('keeps the keychain when the sentinel exists, and survives load errors', async () => {
    fs().getInfoAsync.mockResolvedValue({ exists: true });
    const s = load();
    const del = spyOnStore('deleteItemAsync').mockResolvedValue(undefined);
    spyOnStore('getItemAsync').mockRejectedValue(new Error('locked'));
    await s.initStorage();
    expect(del).not.toHaveBeenCalled();
    expect(s.getAuthToken()).toBeNull();
    expect(console.warn).toHaveBeenCalled();
  });

  it('persists, clears, and tolerates failures for token and workspace', async () => {
    const s = load();
    const set = spyOnStore('setItemAsync').mockResolvedValue(undefined);
    const del = spyOnStore('deleteItemAsync').mockResolvedValue(undefined);
    await s.setAuthToken('t');
    await s.setActiveWorkspaceId('w');
    expect(set).toHaveBeenCalledTimes(2);
    await s.setAuthToken(null);
    await s.setActiveWorkspaceId(null);
    expect(del).toHaveBeenCalledTimes(2);
    expect(s.getAuthToken()).toBeNull();
    set.mockRejectedValue(new Error('x'));
    await s.setAuthToken('t');
    await s.setActiveWorkspaceId('w');
    expect(s.getAuthToken()).toBe('t');
    expect(console.warn).toHaveBeenCalledTimes(2);
  });

  it('creates or reuses the cache key', async () => {
    const s = load();
    spyOnStore('getItemAsync').mockResolvedValueOnce('abcd');
    expect(await s.getOrCreateCacheEncryptionKey()).toBe('abcd');
    spyOnStore('getItemAsync').mockRejectedValueOnce(new Error('x'));
    spyOnStore('setItemAsync').mockRejectedValueOnce(new Error('y'));
    expect(await s.getOrCreateCacheEncryptionKey()).toMatch(/^[0-9a-f]{64}$/);
  });

  it('round-trips encryption and rejects bad payloads', () => {
    const s = load();
    for (const key of ['', 'a1b2c3', '00']) {
      const enc = s.encryptCachePayload('héllo ✓', key);
      expect(s.decryptCachePayload(enc, key)).toBe('héllo ✓');
    }
    expect(s.xorEncryptString('abc', '')).toBe('abc');
    expect(s.xorEncryptString('abc', 'ff')).toMatch(/^[0-9a-f]{6}$/);
    expect(() => s.decryptCachePayload('abc', 'aa')).toThrow('Invalid cache payload');
    expect(() => s.decryptCachePayload('zz', 'aa')).toThrow();
  });

  it('cleans up temp files and the cache directory', async () => {
    const s = load();
    s.registerTempFile(null);
    s.registerTempFile('file:///a');
    s.registerTempFile('file:///b');
    await s.cleanupTempFile(undefined);
    await s.cleanupTempFile('file:///a');
    expect(fs().deleteAsync).toHaveBeenCalledWith('file:///a', { idempotent: true });
    fs().readDirectoryAsync.mockResolvedValue(['stackerstash_x', 'keep.txt', 'y.enc']);
    await s.cleanupAllTempFiles();
    expect(fs().deleteAsync).toHaveBeenCalledWith('file:///b', { idempotent: true });
    expect(fs().deleteAsync).toHaveBeenCalledWith('file:///cache/stackerstash_x', { idempotent: true });
    expect(fs().deleteAsync).not.toHaveBeenCalledWith('file:///cache/keep.txt', expect.anything());
    fs().readDirectoryAsync.mockRejectedValue(new Error('x'));
    await s.purgeTemporaryCacheFiles();
  });

  it('handles pending invites and fixed base URL', async () => {
    const s = load();
    s.setPendingInviteToken('z');
    expect(s.getPendingInviteToken()).toBe('z');
    expect(s.getBaseApiUrl()).toBe('https://stackerstash.com');
    await s.setBaseApiUrl('http://x');
    expect(s.getBaseApiUrl()).toBe(s.PRODUCTION_API_URL);
  });
});
