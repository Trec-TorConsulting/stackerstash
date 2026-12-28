import React, { createContext, useContext, useEffect, useState } from 'react';
import {
  AuthResponse,
  AuthUser,
  UserWorkspace,
  api,
  ApiError,
  setOnUnauthorizedHandler,
} from '../services/api';
import { queryClient } from '../services/queryClient';
import { clearPersistedQueryCache } from '../services/cachePersistence';
import { clearSpotlightIndex, clearWidgetSnapshot } from '../services/nativeSpotlightAndWidgets';
import {
  initStorage,
  getAuthToken,
  setAuthToken,
  getActiveWorkspaceId,
  setActiveWorkspaceId,
  cleanupAllTempFiles,
} from '../services/storage';

export interface AuthLoginResult {
  mfaRequired?: boolean;
  mfaToken?: string;
  detail?: string;
}

export function formatPasskeyError(err: unknown): Error {
  if (err instanceof ApiError) {
    return err;
  }
  const rawMsg = err instanceof Error ? err.message : String(err ?? '');
  const rawName =
    typeof err === 'object' && err !== null && 'name' in err
      ? String((err as { name?: unknown }).name ?? '')
      : '';
  const combined = `${rawName} ${rawMsg}`.toLowerCase();

  if (combined.includes('usercancelled') || combined.includes('cancelled') || combined.includes('canceled')) {
    return new Error('Passkey sign-in was cancelled.');
  }
  if (
    combined.includes('notconfigured') ||
    combined.includes('site association') ||
    combined.includes('associated domain')
  ) {
    return new Error(
      'Passkey sign-in is not configured for this app domain yet. Please sign in with email and password.'
    );
  }
  if (combined.includes('biometric')) {
    return new Error('Face ID or Touch ID must be enabled on this device to use passkeys.');
  }
  if (combined.includes('pendingpasskey') || combined.includes('already a pending')) {
    return new Error('A passkey request is already in progress. Please try again.');
  }
  if (
    combined.includes('passkeyrequestfailed') ||
    combined.includes('passkey request') ||
    combined.includes('authorization failed')
  ) {
    return new Error(
      'Passkey sign-in failed. Make sure you have a passkey saved for stackerstash.com on this device, or sign in with email and password.'
    );
  }
  return err instanceof Error ? err : new Error('Passkey sign-in failed.');
}

interface AuthContextType {
  user: AuthUser | null;
  currentWorkspace: UserWorkspace | null;
  workspaces: UserWorkspace[];
  isLoading: boolean;
  login: (email: string, password: string) => Promise<AuthLoginResult>;
  loginWithPasskey: (email?: string) => Promise<AuthLoginResult>;
  loginWithApple: () => Promise<AuthLoginResult>;
  verifyMfa: (mfaToken: string, code: string) => Promise<void>;
  register: (
    email: string,
    password: string,
    displayName?: string,
    legalAccepted?: boolean
  ) => Promise<void>;
  logout: () => Promise<void>;
  switchWorkspace: (workspaceId: string) => Promise<void>;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

/** Cap session restore so a hung /auth/me cannot leave the splash up for 10–15s. */
const BOOTSTRAP_ME_TIMEOUT_MS = 4000;

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [currentWorkspace, setCurrentWorkspace] = useState<UserWorkspace | null>(null);
  const [workspaces, setWorkspaces] = useState<UserWorkspace[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  const refreshProfile = async (signal?: AbortSignal) => {
    try {
      const profile = await api.me(signal);
      if (!profile) return;
      setUser(profile);
      const wsList = profile.workspaces ?? (profile.workspace ? [profile.workspace] : []);
      setWorkspaces(wsList);

      const activeWsId = getActiveWorkspaceId();
      const matchedWs = wsList.find((w) => w.id === activeWsId) || profile.workspace;
      setCurrentWorkspace(matchedWs);
      if (matchedWs) {
        await setActiveWorkspaceId(matchedWs.id);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        await setAuthToken(null);
        setUser(null);
        setCurrentWorkspace(null);
        setWorkspaces([]);
      }
      // Network / abort: leave existing session state; bootstrap will fall through to Login.
    }
  };

  useEffect(() => {
    setOnUnauthorizedHandler(() => {
      queryClient.cancelQueries();
      queryClient.clear();
      void clearPersistedQueryCache();
      clearWidgetSnapshot();
      void clearSpotlightIndex();
      setUser(null);
      setCurrentWorkspace(null);
      setWorkspaces([]);
    });
    const bootstrap = async () => {
      try {
        await initStorage();
        const token = getAuthToken();
        if (!token) {
          return;
        }
        // Never block the splash longer than BOOTSTRAP_ME_TIMEOUT_MS. If /auth/me is
        // still in flight after that, Login can appear; a late success still signs in.
        const controller = new AbortController();
        await Promise.race([
          refreshProfile(controller.signal),
          new Promise<void>((resolve) => {
            setTimeout(() => {
              controller.abort();
              resolve();
            }, BOOTSTRAP_ME_TIMEOUT_MS);
          }),
        ]);
      } catch (err) {
        console.warn('Bootstrap error:', err);
      } finally {
        setIsLoading(false);
      }
    };
    void bootstrap();
  }, []);

  const applyAuthenticatedSession = async (res: AuthResponse) => {
    if (!res?.access_token || !res?.user) {
      throw new Error(res?.detail || 'Authentication failed. Please try again.');
    }
    await setAuthToken(res.access_token);
    setUser(res.user);
    const wsList = res.user.workspaces ?? (res.user.workspace ? [res.user.workspace] : []);
    setWorkspaces(wsList);
    const initialWs = res.user.workspace ?? null;
    setCurrentWorkspace(initialWs);
    if (initialWs) {
      await setActiveWorkspaceId(initialWs.id);
    }
  };

  const login = async (email: string, password: string): Promise<AuthLoginResult> => {
    const res = await api.login({ email, password });
    if (res?.mfa_required && res.mfa_token) {
      return {
        mfaRequired: true,
        mfaToken: res.mfa_token,
        detail: res.detail,
      };
    }
    await applyAuthenticatedSession(res);
    return { mfaRequired: false };
  };

  const verifyMfa = async (mfaToken: string, code: string) => {
    const res = await api.mfaVerify({ mfa_token: mfaToken, code });
    await applyAuthenticatedSession(res);
  };

  const register = async (
    email: string,
    password: string,
    displayName?: string,
    legalAccepted = true
  ) => {
    const res = await api.register({
      email,
      password,
      display_name: displayName,
      terms_accepted: legalAccepted,
      privacy_accepted: legalAccepted,
    });
    if (!res?.access_token || !res?.user) {
      throw new Error(
        res?.detail || 'Please check your email to verify your account before signing in.'
      );
    }
    await applyAuthenticatedSession(res);
  };

  const logout = async () => {
    queryClient.cancelQueries();
    queryClient.clear();
    await clearPersistedQueryCache();
    clearWidgetSnapshot();
    await clearSpotlightIndex();
    await cleanupAllTempFiles();
    await setAuthToken(null);
    await setActiveWorkspaceId(null);
    setUser(null);
    setCurrentWorkspace(null);
    setWorkspaces([]);
  };

  const switchWorkspace = async (workspaceId: string) => {
    const matched = workspaces.find((w) => w.id === workspaceId);
    if (matched) {
      setCurrentWorkspace(matched);
      await setActiveWorkspaceId(matched.id);
      clearWidgetSnapshot();
      await clearSpotlightIndex();
      queryClient.clear();
    }
  };

  const loginWithPasskey = async (email?: string): Promise<AuthLoginResult> => {
    const { challenge_id, options } = await api.passkeyLoginOptions(email);
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const passkeysMod = require('react-native-passkeys');
    if (typeof passkeysMod.isSupported === 'function' && !passkeysMod.isSupported()) {
      throw new Error('Passkeys are not supported on this device.');
    }
    let assertion: unknown;
    try {
      assertion = await passkeysMod.get(options as any);
    } catch (err) {
      throw formatPasskeyError(err);
    }
    if (!assertion) {
      throw new Error('Passkey authentication was cancelled.');
    }
    const res = await api.passkeyLoginVerify({ challenge_id, credential: assertion });
    if (res?.mfa_required && res.mfa_token) {
      return {
        mfaRequired: true,
        mfaToken: res.mfa_token,
        detail: res.detail,
      };
    }
    await applyAuthenticatedSession(res);
    return { mfaRequired: false };
  };

  const loginWithApple = async (): Promise<AuthLoginResult> => {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const AppleAuth = require('expo-apple-authentication');
    const available =
      typeof AppleAuth?.isAvailableAsync === 'function'
        ? await AppleAuth.isAvailableAsync()
        : false;
    if (!available) {
      throw new Error('Sign in with Apple is not available on this device.');
    }
    let credential: any;
    try {
      credential = await AppleAuth.signInAsync({
        requestedScopes: [
          AppleAuth.AppleAuthenticationScope?.FULL_NAME ?? 0,
          AppleAuth.AppleAuthenticationScope?.EMAIL ?? 1,
        ],
      });
    } catch (err: any) {
      if (err?.code === 'ERR_REQUEST_CANCELED' || err?.code === 'ERR_CANCELED') {
        return { mfaRequired: false, detail: 'cancelled' };
      }
      throw new Error(err?.message || 'Sign in with Apple failed.');
    }
    const idToken = credential?.identityToken;
    if (!idToken) {
      throw new Error('Apple did not return an identity token.');
    }
    const nameParts = [credential?.fullName?.givenName, credential?.fullName?.familyName].filter(
      Boolean,
    );
    const res = await api.oauthApple({
      id_token: idToken,
      display_name: nameParts.length ? nameParts.join(' ') : undefined,
      terms_accepted: true,
      privacy_accepted: true,
    });
    if (res?.mfa_required && res.mfa_token) {
      return {
        mfaRequired: true,
        mfaToken: res.mfa_token,
        detail: res.detail,
      };
    }
    await applyAuthenticatedSession(res);
    return { mfaRequired: false };
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        currentWorkspace,
        workspaces,
        isLoading,
        login,
        loginWithPasskey,
        loginWithApple,
        verifyMfa,
        register,
        logout,
        switchWorkspace,
        refreshProfile,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = (): AuthContextType => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
