import React from 'react';
import { AppState } from 'react-native';
import { render, fireEvent, waitFor } from '@testing-library/react-native';
import * as AppleAuth from 'expo-apple-authentication';
import * as LocalAuth from 'expo-local-authentication';
import * as SecureStore from 'expo-secure-store';
import * as NativeMod from 'stackers-ios-native';
import {
  authenticateBiometric,
  getBiometricLockEnabled,
  isBiometricAvailable,
  setBiometricLockEnabled,
} from '../services/biometricLock';
import { BiometricLockOverlay } from '../components/BiometricLockOverlay';
import {
  decryptCachePayload,
  encryptCachePayload,
  getOrCreateCacheEncryptionKey,
} from '../services/storage';
import { LoginScreen } from '../screens/auth/LoginScreen';

const mockLoginWithApple = jest.fn(async () => ({ mfaRequired: false }));
const mockLoginWithPasskey = jest.fn(async () => ({ mfaRequired: false }));

jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    login: jest.fn(),
    loginWithPasskey: mockLoginWithPasskey,
    loginWithApple: mockLoginWithApple,
    verifyMfa: jest.fn(),
  }),
}));

jest.mock('../services/api', () => ({
  api: {
    getAuthProviders: jest.fn(async () => ({
      google_client_id: 'google-cid',
      apple_client_id: 'com.stackerstash.mobile',
      passkeys_enabled: true,
    })),
  },
}));

describe('iOS Native Sign in with Apple, Biometric Lock & CryptoKit AES-GCM', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (NativeMod as any).default = null;
  });

  it('wires Sign in with Apple and Google notice buttons on LoginScreen', async () => {
    const { findByTestId, findByText } = await render(<LoginScreen navigation={{ navigate: jest.fn() }} />);
    const appleBtn = await findByTestId('apple-login-btn');
    fireEvent.press(appleBtn);
    await waitFor(() => expect(mockLoginWithApple).toHaveBeenCalled());

    const googleBtn = await findByTestId('google-login-btn');
    fireEvent.press(googleBtn);
    expect(await findByText(/Google sign-in is available on the web app/i)).toBeTruthy();
    expect(AppleAuth.isAvailableAsync).toBeDefined();
  });

  it('manages biometric lock preference and authenticates safely', async () => {
    const store = new Map<string, string>();
    jest.spyOn(SecureStore, 'getItemAsync').mockImplementation(async (k) => store.get(k) ?? null);
    jest.spyOn(SecureStore, 'setItemAsync').mockImplementation(async (k, v) => {
      store.set(k, v);
    });
    jest.spyOn(SecureStore, 'deleteItemAsync').mockImplementation(async (k) => {
      store.delete(k);
    });

    expect(await isBiometricAvailable()).toBe(true);
    expect(await getBiometricLockEnabled()).toBe(false);
    await setBiometricLockEnabled(true);
    expect(await getBiometricLockEnabled()).toBe(true);
    expect(await authenticateBiometric()).toBe(true);
    await setBiometricLockEnabled(false);
    expect(await getBiometricLockEnabled()).toBe(false);
  });

  it('locks and unlocks on AppState resume via BiometricLockOverlay', async () => {
    jest.spyOn(SecureStore, 'getItemAsync').mockResolvedValue('1');
    (LocalAuth.authenticateAsync as jest.Mock).mockResolvedValueOnce({ success: false });

    const handlers: Array<(s: any) => void> = [];
    jest.spyOn(AppState, 'addEventListener').mockImplementation((_type, fn) => {
      handlers.push(fn);
      return { remove: jest.fn() } as any;
    });

    const onSignOut = jest.fn();
    const { queryByTestId, findByTestId } = await render(<BiometricLockOverlay onSignOut={onSignOut} />);
    expect(queryByTestId('biometric-lock-overlay')).toBeNull();

    handlers.forEach((fn) => {
      fn('background');
      fn('active');
    });
    const overlay = await findByTestId('biometric-lock-overlay');
    expect(overlay).toBeTruthy();

    (LocalAuth.authenticateAsync as jest.Mock).mockResolvedValueOnce({ success: true });
    fireEvent.press(await findByTestId('biometric-unlock-btn'));
    await waitFor(() => expect(queryByTestId('biometric-lock-overlay')).toBeNull());
  });

  it('generates CSPRNG key and supports CryptoKit AES-GCM with legacy XOR fallback', async () => {
    jest.spyOn(SecureStore, 'getItemAsync').mockResolvedValueOnce(null);
    jest.spyOn(SecureStore, 'setItemAsync').mockResolvedValueOnce();
    const key = await getOrCreateCacheEncryptionKey();
    expect(key).toHaveLength(64);

    // Legacy XOR path when native module is absent
    const legacy = encryptCachePayload('hello 🪙', key);
    expect(legacy.startsWith('aesgcm:v1:')).toBe(false);
    expect(decryptCachePayload(legacy, key)).toBe('hello 🪙');

    // CryptoKit AES-GCM path when native module is present
    (NativeMod as any).default = {
      aesGcmEncrypt: jest.fn((pt: string) => `aesgcm:v1:${Buffer.from(pt, 'utf8').toString('base64')}`),
      aesGcmDecrypt: jest.fn((ct: string) =>
        Buffer.from(ct.replace('aesgcm:v1:', ''), 'base64').toString('utf8'),
      ),
    };
    const sealed = encryptCachePayload('secret vault json', key);
    expect(sealed.startsWith('aesgcm:v1:')).toBe(true);
    expect(decryptCachePayload(sealed, key)).toBe('secret vault json');
    // Legacy payloads still decrypt cleanly even after upgrade
    expect(decryptCachePayload(legacy, key)).toBe('hello 🪙');
  });
});
