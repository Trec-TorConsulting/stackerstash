import React, { createContext, useContext, useEffect, useState } from 'react';
import {
  AuthUser,
  UserWorkspace,
  api,
  ApiError,
  setOnUnauthorizedHandler,
} from '../services/api';
import { queryClient } from '../services/queryClient';
import { clearPersistedQueryCache } from '../services/cachePersistence';
import {
  initStorage,
  getAuthToken,
  setAuthToken,
  getActiveWorkspaceId,
  setActiveWorkspaceId,
  cleanupAllTempFiles,
} from '../services/storage';

interface AuthContextType {
  user: AuthUser | null;
  currentWorkspace: UserWorkspace | null;
  workspaces: UserWorkspace[];
  isLoading: boolean;
  login: (email: string, password: string) => Promise<void>;
  loginWithPasskey: (email?: string) => Promise<void>;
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
      setUser(profile);
      const wsList = profile.workspaces || [profile.workspace];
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

  const login = async (email: string, password: string) => {
    const res = await api.login({ email, password });
    await setAuthToken(res.access_token);
    setUser(res.user);
    const wsList = res.user.workspaces || [res.user.workspace];
    setWorkspaces(wsList);
    const initialWs = res.user.workspace;
    setCurrentWorkspace(initialWs);
    if (initialWs) {
      await setActiveWorkspaceId(initialWs.id);
    }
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
    await setAuthToken(res.access_token);
    setUser(res.user);
    const wsList = res.user.workspaces || [res.user.workspace];
    setWorkspaces(wsList);
    const initialWs = res.user.workspace;
    setCurrentWorkspace(initialWs);
    if (initialWs) {
      await setActiveWorkspaceId(initialWs.id);
    }
  };

  const logout = async () => {
    queryClient.cancelQueries();
    queryClient.clear();
    await clearPersistedQueryCache();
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
      queryClient.clear();
    }
  };

  const loginWithPasskey = async (email?: string) => {
    const { challenge_id, options } = await api.passkeyLoginOptions(email);
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const passkeysMod = require('react-native-passkeys');
    const assertion = await passkeysMod.get(options as any);
    if (!assertion) {
      throw new Error('Passkey authentication was cancelled.');
    }
    const res = await api.passkeyLoginVerify({ challenge_id, credential: assertion });
    if (res.access_token) {
      await setAuthToken(res.access_token);
    }
    if (res.user) {
      setUser(res.user);
      const wsList = res.user.workspaces || (res.user.workspace ? [res.user.workspace] : []);
      setWorkspaces(wsList);
      const primary = res.user.workspace || wsList[0] || null;
      setCurrentWorkspace(primary);
      if (primary) {
        await setActiveWorkspaceId(primary.id);
      }
    }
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
