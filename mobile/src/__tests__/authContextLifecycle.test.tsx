import React from 'react';
import { Text } from 'react-native';
import { render, screen, waitFor, act } from '@testing-library/react-native';
import { AuthProvider, formatPasskeyError, useAuth } from '../context/AuthContext';
import { ApiError, api, setOnUnauthorizedHandler } from '../services/api';
import { queryClient } from '../services/queryClient';
import * as storage from '../services/storage';
import * as cache from '../services/cachePersistence';

jest.mock('../services/api', () => ({
  ...jest.requireActual('../services/api'),
  api: {
    me: jest.fn(),
    login: jest.fn(),
    register: jest.fn(),
    mfaVerify: jest.fn(),
    passkeyLoginOptions: jest.fn(),
    passkeyLoginVerify: jest.fn(),
  },
  setOnUnauthorizedHandler: jest.fn(),
}));
jest.mock('react-native-passkeys', () => ({
  isSupported: jest.fn().mockReturnValue(true),
  get: jest.fn().mockResolvedValue({ id: 'cred-1', rawId: 'cred-1', response: {} }),
}));
jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(),
  setItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
}));

const ws = (id: string) => ({ id, name: id, slug: id, default_currency: 'USD', role: 'OWNER' as const });
const profile = (extra: Record<string, unknown> = {}) => ({
  id: 'u1', email: 'a@b.c', display_name: 'A', is_staff: false, is_superuser: false,
  workspace: ws('w1'), ...extra,
});

let ctx: ReturnType<typeof useAuth>;
const Consumer = () => {
  ctx = useAuth();
  return <Text testID="state">{`${ctx.isLoading}|${ctx.user?.email ?? 'none'}|${ctx.currentWorkspace?.id ?? 'none'}|${ctx.workspaces.length}`}</Text>;
};
const mount = () => render(<AuthProvider><Consumer /></AuthProvider>);

beforeEach(() => {
  jest.clearAllMocks();
  jest.spyOn(storage, 'initStorage').mockResolvedValue(undefined as never);
  jest.spyOn(storage, 'getAuthToken').mockReturnValue(null);
  jest.spyOn(storage, 'getActiveWorkspaceId').mockReturnValue(null);
  jest.spyOn(storage, 'setAuthToken').mockResolvedValue(undefined as never);
  jest.spyOn(storage, 'setActiveWorkspaceId').mockResolvedValue(undefined as never);
  jest.spyOn(storage, 'cleanupAllTempFiles').mockResolvedValue(undefined as never);
  jest.spyOn(cache, 'clearPersistedQueryCache').mockResolvedValue(undefined);
});

describe('AuthProvider lifecycle', () => {
  it('finishes loading signed-out when no token is stored', async () => {
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('false|none|none|0'));
    expect(api.me).not.toHaveBeenCalled();
  });

  it('restores the session and prefers the stored active workspace', async () => {
    (storage.getAuthToken as jest.Mock).mockReturnValue('tok');
    (storage.getActiveWorkspaceId as jest.Mock).mockReturnValue('w2');
    (api.me as jest.Mock).mockResolvedValue(profile({ workspaces: [ws('w1'), ws('w2')] }));
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('false|a@b.c|w2|2'));
    expect(storage.setActiveWorkspaceId).toHaveBeenCalledWith('w2');
  });

  it('falls back to the profile workspace when the stored one is unknown or workspaces are absent', async () => {
    (storage.getAuthToken as jest.Mock).mockReturnValue('tok');
    (storage.getActiveWorkspaceId as jest.Mock).mockReturnValue('gone');
    (api.me as jest.Mock).mockResolvedValue(profile());
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('false|a@b.c|w1|1'));
  });

  it('does not persist a workspace when the profile has none', async () => {
    (storage.getAuthToken as jest.Mock).mockReturnValue('tok');
    (api.me as jest.Mock).mockResolvedValue(profile({ workspace: null, workspaces: [] }));
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('false|a@b.c|none|0'));
    expect(storage.setActiveWorkspaceId).not.toHaveBeenCalled();
  });

  it('signs out when the stored token is rejected, but keeps the session on other failures', async () => {
    (storage.getAuthToken as jest.Mock).mockReturnValue('tok');
    (api.me as jest.Mock).mockRejectedValueOnce(new ApiError('nope', 401));
    await mount();
    await waitFor(() => expect(storage.setAuthToken).toHaveBeenCalledWith(null));
    expect(screen.getByTestId('state')).toHaveTextContent('false|none|none|0');

    (api.me as jest.Mock).mockRejectedValueOnce(new ApiError('boom', 500));
    await act(async () => ctx.refreshProfile());
    (api.me as jest.Mock).mockRejectedValueOnce(new Error('network'));
    await act(async () => ctx.refreshProfile());
    expect(storage.setAuthToken).toHaveBeenCalledTimes(1);
  });

  it('stops waiting for /auth/me after the bootstrap timeout so Login can appear', async () => {
    jest.useFakeTimers();
    try {
      (storage.getAuthToken as jest.Mock).mockReturnValue('tok');
      (api.me as jest.Mock).mockImplementation(
        () => new Promise(() => undefined)
      );
      await mount();
      expect(screen.getByTestId('state')).toHaveTextContent('true|none|none|0');
      await act(async () => {
        jest.advanceTimersByTime(4000);
      });
      await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('false|none|none|0'));
    } finally {
      jest.useRealTimers();
    }
  });

  it('survives storage bootstrap failures', async () => {
    const warn = jest.spyOn(console, 'warn').mockImplementation(() => undefined);
    (storage.initStorage as jest.Mock).mockRejectedValue(new Error('disk'));
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent('false|none|none|0'));
    expect(warn).toHaveBeenCalledWith('Bootstrap error:', expect.any(Error));
  });

  it('registers a user and activates their workspace (with and without a workspace list)', async () => {
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent(/^false/));
    (api.register as jest.Mock).mockResolvedValue({ access_token: 'T', user: profile() });
    await act(async () => ctx.register('a@b.c', 'pw', 'A'));
    expect(api.register).toHaveBeenCalledWith({
      email: 'a@b.c',
      password: 'pw',
      display_name: 'A',
      terms_accepted: true,
      privacy_accepted: true,
    });
    expect(storage.setAuthToken).toHaveBeenCalledWith('T');
    expect(screen.getByTestId('state')).toHaveTextContent('false|a@b.c|w1|1');

    (api.register as jest.Mock).mockResolvedValue({ access_token: 'T2', user: profile({ workspace: null, workspaces: [ws('x'), ws('y')] }) });
    (storage.setActiveWorkspaceId as jest.Mock).mockClear();
    await act(async () => ctx.register('a@b.c', 'pw'));
    expect(storage.setActiveWorkspaceId).not.toHaveBeenCalled();
    expect(screen.getByTestId('state')).toHaveTextContent('false|a@b.c|none|2');
  });

  it('login without a workspace skips activation', async () => {
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent(/^false/));
    (api.login as jest.Mock).mockResolvedValue({ access_token: 'T', user: profile({ workspace: null }) });
    await act(async () => ctx.login('a@b.c', 'pw'));
    expect(storage.setActiveWorkspaceId).not.toHaveBeenCalled();
  });

  it('handles MFA challenges on login without touching session state until verifyMfa succeeds', async () => {
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent(/^false/));
    (api.login as jest.Mock).mockResolvedValueOnce({
      mfa_required: true,
      mfa_token: 'mfa-1',
      detail: 'MFA verification required.',
    });
    let result: unknown;
    await act(async () => {
      result = await ctx.login('a@b.c', 'pw');
    });
    expect(result).toEqual({
      mfaRequired: true,
      mfaToken: 'mfa-1',
      detail: 'MFA verification required.',
    });
    expect(storage.setAuthToken).not.toHaveBeenCalled();
    expect(screen.getByTestId('state')).toHaveTextContent('false|none|none|0');

    (api.mfaVerify as jest.Mock).mockResolvedValueOnce({
      access_token: 'T-mfa',
      user: profile(),
    });
    await act(async () => {
      await ctx.verifyMfa('mfa-1', '123456');
    });
    expect(api.mfaVerify).toHaveBeenCalledWith({ mfa_token: 'mfa-1', code: '123456' });
    expect(storage.setAuthToken).toHaveBeenCalledWith('T-mfa');
    expect(screen.getByTestId('state')).toHaveTextContent('false|a@b.c|w1|1');
  });

  it('rejects cleanly when login response omits user without mfa_required', async () => {
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent(/^false/));
    (api.login as jest.Mock).mockResolvedValueOnce({ access_token: 'T' });
    await expect(ctx.login('a@b.c', 'pw')).rejects.toThrow('Authentication failed. Please try again.');
    expect(storage.setAuthToken).not.toHaveBeenCalled();
  });

  it('rejects cleanly when register returns verification_required without user', async () => {
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent(/^false/));
    (api.register as jest.Mock).mockResolvedValueOnce({
      verification_required: true,
      detail: 'Check email',
    });
    await expect(ctx.register('a@b.c', 'pw')).rejects.toThrow('Check email');
    expect(storage.setAuthToken).not.toHaveBeenCalled();
  });

  it('returns MFA challenge metadata from loginWithPasskey without setting auth state', async () => {
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent(/^false/));
    (api.passkeyLoginOptions as jest.Mock).mockResolvedValueOnce({
      challenge_id: 'ch-1',
      options: { challenge: 'abc' },
    });
    (api.passkeyLoginVerify as jest.Mock).mockResolvedValueOnce({
      mfa_required: true,
      mfa_token: 'mfa-pk',
      detail: 'MFA verification required.',
    });
    let result: unknown;
    await act(async () => {
      result = await ctx.loginWithPasskey('a@b.c');
    });
    expect(result).toEqual({
      mfaRequired: true,
      mfaToken: 'mfa-pk',
      detail: 'MFA verification required.',
    });
    expect(storage.setAuthToken).not.toHaveBeenCalled();
    expect(screen.getByTestId('state')).toHaveTextContent('false|none|none|0');
  });

  it('normalizes native passkey errors and checks device support', async () => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const passkeysMod = require('react-native-passkeys');

    expect(formatPasskeyError(new Error('The passkey request request failed')).message).toBe(
      'Passkey sign-in failed. Make sure you have a passkey saved for stackerstash.com on this device, or sign in with email and password.'
    );
    expect(
      formatPasskeyError({ name: 'UserCancelledException', message: 'User cancelled' }).message
    ).toBe('Passkey sign-in was cancelled.');
    expect(
      formatPasskeyError({
        name: 'NotConfiguredException',
        message: 'Your Apple app site association is not properly configured.',
      }).message
    ).toBe(
      'Passkey sign-in is not configured for this app domain yet. Please sign in with email and password.'
    );
    expect(formatPasskeyError({ name: 'BiometricException', message: 'Biometrics must be enabled' }).message).toBe(
      'Face ID or Touch ID must be enabled on this device to use passkeys.'
    );
    expect(
      formatPasskeyError({
        name: 'PendingPasskeyRequestException',
        message: 'There is already a pending passkey request',
      }).message
    ).toBe('A passkey request is already in progress. Please try again.');

    const apiErr = new ApiError('Unknown passkey credential.', 400, 'BAD_CRED');
    expect(formatPasskeyError(apiErr)).toBe(apiErr);

    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent(/^false/));

    (api.passkeyLoginOptions as jest.Mock).mockResolvedValueOnce({
      challenge_id: 'ch-unsupported',
      options: { challenge: 'abc' },
    });
    passkeysMod.isSupported.mockReturnValueOnce(false);
    await expect(ctx.loginWithPasskey('a@b.c')).rejects.toThrow(
      'Passkeys are not supported on this device.'
    );

    (api.passkeyLoginOptions as jest.Mock).mockResolvedValueOnce({
      challenge_id: 'ch-fail',
      options: { challenge: 'abc' },
    });
    passkeysMod.get.mockRejectedValueOnce(new Error('The passkey request request failed'));
    await expect(ctx.loginWithPasskey('a@b.c')).rejects.toThrow(
      'Passkey sign-in failed. Make sure you have a passkey saved for stackerstash.com on this device, or sign in with email and password.'
    );

    (api.passkeyLoginOptions as jest.Mock).mockResolvedValueOnce({
      challenge_id: 'ch-api-err',
      options: { challenge: 'abc' },
    });
    passkeysMod.get.mockResolvedValueOnce({ id: 'cred-1', rawId: 'cred-1', response: {} });
    (api.passkeyLoginVerify as jest.Mock).mockRejectedValueOnce(apiErr);
    await expect(ctx.loginWithPasskey('a@b.c')).rejects.toBe(apiErr);
  });

  it('logout clears caches, files, token and workspace; switching to an unknown workspace is a no-op', async () => {
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent(/^false/));
    (api.login as jest.Mock).mockResolvedValue({ access_token: 'T', user: profile({ workspaces: [ws('w1'), ws('w2')] }) });
    await act(async () => ctx.login('a@b.c', 'pw'));
    const clear = jest.spyOn(queryClient, 'clear');

    await act(async () => ctx.switchWorkspace('missing'));
    expect(clear).not.toHaveBeenCalled();
    await act(async () => ctx.switchWorkspace('w2'));
    expect(clear).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId('state')).toHaveTextContent('false|a@b.c|w2|2');

    await act(async () => ctx.logout());
    expect(cache.clearPersistedQueryCache).toHaveBeenCalled();
    expect(storage.cleanupAllTempFiles).toHaveBeenCalled();
    expect(storage.setActiveWorkspaceId).toHaveBeenLastCalledWith(null);
    expect(screen.getByTestId('state')).toHaveTextContent('false|none|none|0');
  });

  it('wipes session state when the API reports an expired session', async () => {
    await mount();
    await waitFor(() => expect(screen.getByTestId('state')).toHaveTextContent(/^false/));
    (api.login as jest.Mock).mockResolvedValue({ access_token: 'T', user: profile() });
    await act(async () => ctx.login('a@b.c', 'pw'));
    const handler = (setOnUnauthorizedHandler as jest.Mock).mock.calls[0][0] as () => void;
    const clear = jest.spyOn(queryClient, 'clear');
    await act(async () => handler());
    expect(clear).toHaveBeenCalled();
    expect(cache.clearPersistedQueryCache).toHaveBeenCalled();
    expect(screen.getByTestId('state')).toHaveTextContent('false|none|none|0');
  });

  it('useAuth requires a provider', async () => {
    const err = jest.spyOn(console, 'error').mockImplementation(() => undefined);
    await expect(render(<Consumer />)).rejects.toThrow('useAuth must be used within an AuthProvider');
    err.mockRestore();
  });
});
