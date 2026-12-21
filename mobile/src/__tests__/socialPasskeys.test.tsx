import React from 'react';
import { render, fireEvent, waitFor, screen } from '@testing-library/react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { LoginScreen } from '../screens/auth/LoginScreen';
import { AuthProvider } from '../context/AuthContext';
import { api } from '../services/api';
import * as storage from '../services/storage';

jest.mock('react-native-passkeys', () => ({
  get: jest.fn().mockResolvedValue({ id: 'cred-mobile-1', rawId: 'cred-mobile-1', response: {} }),
}));

describe('Native Google, Apple, and Passkey sign-in', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('shows Sign in with Apple whenever Google sign-in is configured', async () => {
    jest.spyOn(api, 'getAuthProviders').mockResolvedValue({
      google_client_id: 'google-ios-client-id',
      apple_client_id: '',
      passkeys_enabled: true,
    });

    await render(
      <AuthProvider>
        <LoginScreen navigation={{ navigate: jest.fn() }} />
      </AuthProvider>,
    );

    await waitFor(() => expect(screen.getByTestId('google-login-btn')).toBeTruthy());
    expect(screen.getByTestId('apple-login-btn')).toBeTruthy();
    expect(screen.getByTestId('passkey-login-btn')).toBeTruthy();
  });

  it('stores only the Stacker Stash session in SecureStore on passkey sign-in and never in AsyncStorage', async () => {
    jest.spyOn(api, 'getAuthProviders').mockResolvedValue({
      google_client_id: '',
      apple_client_id: '',
      passkeys_enabled: true,
    });
    jest.spyOn(api, 'passkeyLoginOptions').mockResolvedValue({
      challenge_id: 'ch-mob-1',
      options: { challenge: 'abc' },
    });
    jest.spyOn(api, 'passkeyLoginVerify').mockResolvedValue({
      access_token: 'stacker-jwt-session-token',
      user: {
        id: 'u1',
        email: 'mobile@example.com',
        display_name: 'Mobile Collector',
        workspace: { id: 'ws1', name: 'Vault', role: 'OWNER' },
        workspaces: [{ id: 'ws1', name: 'Vault', role: 'OWNER' }],
      } as any,
    });
    const setTokenSpy = jest.spyOn(storage, 'setAuthToken').mockResolvedValue();
    const asyncSetSpy = jest.spyOn(AsyncStorage, 'setItem');

    await render(
      <AuthProvider>
        <LoginScreen navigation={{ navigate: jest.fn() }} />
      </AuthProvider>,
    );

    await waitFor(() => expect(screen.getByTestId('passkey-login-btn')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('passkey-login-btn'));

    await waitFor(() => expect(setTokenSpy).toHaveBeenCalledWith('stacker-jwt-session-token'));
    expect(asyncSetSpy).not.toHaveBeenCalledWith(
      expect.anything(),
      expect.stringContaining('provider'),
    );
  });

  it('prompts for MFA code instead of storing a token when passkey login requires MFA', async () => {
    jest.spyOn(api, 'getAuthProviders').mockResolvedValue({
      google_client_id: '',
      apple_client_id: '',
      passkeys_enabled: true,
    });
    jest.spyOn(api, 'passkeyLoginOptions').mockResolvedValue({
      challenge_id: 'ch-mob-mfa',
      options: { challenge: 'abc' },
    });
    jest.spyOn(api, 'passkeyLoginVerify').mockResolvedValue({
      mfa_required: true,
      mfa_token: 'pk-mfa',
      detail: 'MFA verification required.',
    });
    const setTokenSpy = jest.spyOn(storage, 'setAuthToken').mockResolvedValue();

    await render(
      <AuthProvider>
        <LoginScreen navigation={{ navigate: jest.fn() }} />
      </AuthProvider>,
    );

    await waitFor(() => expect(screen.getByTestId('passkey-login-btn')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('passkey-login-btn'));

    expect(await screen.findByTestId('mfa-code-input')).toBeTruthy();
    expect(setTokenSpy).not.toHaveBeenCalled();
  });
});
