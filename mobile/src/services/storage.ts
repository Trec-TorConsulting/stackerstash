import * as SecureStore from 'expo-secure-store';

const TOKEN_KEY = 'stackerstash_token';
const WORKSPACE_ID_KEY = 'stackerstash_workspace_id';
const CACHE_ENC_KEY = 'stackerstash_cache_enc_key';

// Production API Server
export const PRODUCTION_API_URL = 'https://stackerstash.com';

const SECURE_STORE_OPTS: SecureStore.SecureStoreOptions = {
  keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY,
};

let cachedToken: string | null = null;
let cachedWorkspaceId: string | null = null;
let isInitialized = false;

async function ensureFreshInstallKeychainClean(): Promise<void> {
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const FileSystem = require('expo-file-system');
    const docDir: string | undefined = FileSystem?.documentDirectory;
    if (!docDir || !FileSystem.getInfoAsync || !FileSystem.writeAsStringAsync) return;
    const sentinel = `${docDir}.stackerstash_installed`;
    const info = await FileSystem.getInfoAsync(sentinel);
    if (!info?.exists) {
      await SecureStore.deleteItemAsync(TOKEN_KEY).catch(() => {});
      await SecureStore.deleteItemAsync(WORKSPACE_ID_KEY).catch(() => {});
      await SecureStore.deleteItemAsync(CACHE_ENC_KEY).catch(() => {});
      await FileSystem.writeAsStringAsync(sentinel, '1').catch(() => {});
    }
  } catch {
    // Web or test environments without native FileSystem
  }
}

export async function initStorage(): Promise<void> {
  if (isInitialized) return;
  try {
    await ensureFreshInstallKeychainClean();
    cachedToken = await SecureStore.getItemAsync(TOKEN_KEY);
    cachedWorkspaceId = await SecureStore.getItemAsync(WORKSPACE_ID_KEY);
  } catch (err) {
    console.warn('Failed to load secure storage keys:', err);
  } finally {
    isInitialized = true;
  }
}

export function getAuthToken(): string | null {
  return cachedToken;
}

export async function setAuthToken(token: string | null): Promise<void> {
  cachedToken = token;
  try {
    if (token) {
      await SecureStore.setItemAsync(TOKEN_KEY, token, SECURE_STORE_OPTS);
    } else {
      await SecureStore.deleteItemAsync(TOKEN_KEY);
    }
  } catch (err) {
    console.warn('Failed to persist auth token:', err);
  }
}

export function getActiveWorkspaceId(): string | null {
  return cachedWorkspaceId;
}

export async function setActiveWorkspaceId(workspaceId: string | null): Promise<void> {
  cachedWorkspaceId = workspaceId;
  try {
    if (workspaceId) {
      await SecureStore.setItemAsync(WORKSPACE_ID_KEY, workspaceId, SECURE_STORE_OPTS);
    } else {
      await SecureStore.deleteItemAsync(WORKSPACE_ID_KEY);
    }
  } catch (err) {
    console.warn('Failed to persist active workspace ID:', err);
  }
}

export async function getOrCreateCacheEncryptionKey(): Promise<string> {
  const existing = await SecureStore.getItemAsync(CACHE_ENC_KEY).catch(() => null);
  if (existing) return existing;
  let randomBytes: string;
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const Crypto = require('expo-crypto');
    if (typeof Crypto?.getRandomBytes === 'function') {
      const bytes: Uint8Array = Crypto.getRandomBytes(32);
      randomBytes = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
    } else {
      throw new Error('expo-crypto unavailable');
    }
  } catch {
    randomBytes = Array.from({ length: 32 }, () =>
      Math.floor(Math.random() * 256)
        .toString(16)
        .padStart(2, '0')
    ).join('');
  }
  await SecureStore.setItemAsync(CACHE_ENC_KEY, randomBytes, SECURE_STORE_OPTS).catch(() => {});
  return randomBytes;
}

function getNativeCryptoBridge(): {
  aesGcmEncrypt?: (plainText: string, hexKey: string) => string;
  aesGcmDecrypt?: (payload: string, hexKey: string) => string;
} | null {
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const mod = require('stackers-ios-native');
    return mod?.default ?? mod ?? null;
  } catch {
    return null;
  }
}

export function xorEncryptString(plainText: string, hexKey: string): string {
  if (!hexKey) return plainText;
  const out: number[] = [];
  for (let i = 0; i < plainText.length; i++) {
    const keyByte = parseInt(hexKey.slice((i * 2) % hexKey.length, ((i * 2) % hexKey.length) + 2) || '5a', 16);
    out.push(plainText.charCodeAt(i) ^ keyByte);
  }
  return out.map((b) => b.toString(16).padStart(2, '0')).join('');
}

/**
 * Encrypt an arbitrary (unicode-safe) string payload for at-rest cache storage.
 * Uses native CryptoKit AES-GCM (`aesgcm:v1:...`) when available on iOS; falls
 * back to hex XOR encoding on non-iOS/web/test environments.
 */
export function encryptCachePayload(plainText: string, hexKey: string): string {
  if (hexKey) {
    const bridge = getNativeCryptoBridge();
    if (typeof bridge?.aesGcmEncrypt === 'function') {
      try {
        const sealed = bridge.aesGcmEncrypt(plainText, hexKey);
        if (typeof sealed === 'string' && sealed.startsWith('aesgcm:v1:')) {
          return sealed;
        }
      } catch {
        // Fall back to legacy encoding below
      }
    }
  }
  const utf8 = unescape(encodeURIComponent(plainText));
  if (!hexKey) return utf8.split('').map((c) => c.charCodeAt(0).toString(16).padStart(2, '0')).join('');
  const out: string[] = [];
  for (let i = 0; i < utf8.length; i++) {
    const offset = (i * 2) % hexKey.length;
    const keyByte = parseInt(hexKey.slice(offset, offset + 2) || '5a', 16) || 0x5a;
    out.push(((utf8.charCodeAt(i) ^ keyByte) & 0xff).toString(16).padStart(2, '0'));
  }
  return out.join('');
}

/** Inverse of `encryptCachePayload`. Supports both `aesgcm:v1:` and legacy hex payloads. */
export function decryptCachePayload(cipherText: string, hexKey: string): string {
  if (cipherText.startsWith('aesgcm:v1:')) {
    const bridge = getNativeCryptoBridge();
    if (typeof bridge?.aesGcmDecrypt !== 'function') {
      throw new Error('AES-GCM decrypt unavailable');
    }
    return bridge.aesGcmDecrypt(cipherText, hexKey);
  }
  const hexText = cipherText;
  if (hexText.length % 2 !== 0 || /[^0-9a-fA-F]/.test(hexText)) {
    throw new Error('Invalid cache payload');
  }
  let utf8 = '';
  for (let i = 0; i < hexText.length / 2; i++) {
    const byte = parseInt(hexText.slice(i * 2, i * 2 + 2), 16);
    let keyByte = 0;
    if (hexKey) {
      const offset = (i * 2) % hexKey.length;
      keyByte = parseInt(hexKey.slice(offset, offset + 2) || '5a', 16) || 0x5a;
    }
    utf8 += String.fromCharCode((byte ^ keyByte) & 0xff);
  }
  return decodeURIComponent(escape(utf8));
}

const registeredTempFiles = new Set<string>();

export function registerTempFile(uri?: string | null): void {
  if (uri && typeof uri === 'string') {
    registeredTempFiles.add(uri);
  }
}

export async function cleanupTempFile(uri?: string | null): Promise<void> {
  if (!uri || typeof uri !== 'string') return;
  registeredTempFiles.delete(uri);
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const FileSystem = require('expo-file-system');
    if (FileSystem?.deleteAsync) {
      await FileSystem.deleteAsync(uri, { idempotent: true }).catch(() => {});
    }
  } catch {
    // Ignore on web/test
  }
}

export async function cleanupAllTempFiles(): Promise<void> {
  const uris = Array.from(registeredTempFiles);
  registeredTempFiles.clear();
  await Promise.all(uris.map((uri) => cleanupTempFile(uri)));
  await purgeTemporaryCacheFiles();
}

export async function purgeTemporaryCacheFiles(): Promise<void> {
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const FileSystem = require('expo-file-system');
    const cacheDir: string | undefined = FileSystem?.cacheDirectory;
    if (!cacheDir || !FileSystem.readDirectoryAsync || !FileSystem.deleteAsync) return;
    const entries: string[] = await FileSystem.readDirectoryAsync(cacheDir);
    await Promise.all(
      entries
        .filter((name) => name.startsWith('stackerstash_') || name.endsWith('.enc'))
        .map((name) => FileSystem.deleteAsync(`${cacheDir}${name}`, { idempotent: true }).catch(() => {}))
    );
  } catch {
    // Ignore on web/test
  }
}

let pendingInviteToken: string | null = null;

/** Deep-link invite token captured while signed out; consumed after sign-in. */
export function setPendingInviteToken(token: string | null): void {
  pendingInviteToken = token;
}

export function getPendingInviteToken(): string | null {
  return pendingInviteToken;
}

export function getBaseApiUrl(): string {
  return PRODUCTION_API_URL;
}

export async function setBaseApiUrl(_url: string): Promise<void> {
  // Fixed to production API
}
