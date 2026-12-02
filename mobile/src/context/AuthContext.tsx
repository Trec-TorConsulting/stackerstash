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
  register: (email: string, password: string, displayName?: string) => Promise<void>;
  logout: () => Promise<void>;
  switchWorkspace: (workspaceId: string) => Promise<void>;
  refreshProfile: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [currentWorkspace, setCurrentWorkspace] = useState<UserWorkspace | null>(null);
  const [workspaces, setWorkspaces] = useState<UserWorkspace[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  const refreshProfile = async () => {
    try {
      const profile = await api.me();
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
      }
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
        if (token) {
          await refreshProfile();
        }
      } catch (err) {
        console.warn('Bootstrap error:', err);
      } finally {
        setIsLoading(false);
      }
    };
    bootstrap();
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

  const register = async (email: string, password: string, displayName?: string) => {
    const res = await api.register({ email, password, display_name: displayName });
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

  return (
    <AuthContext.Provider
      value={{
        user,
        currentWorkspace,
        workspaces,
        isLoading,
        login,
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
