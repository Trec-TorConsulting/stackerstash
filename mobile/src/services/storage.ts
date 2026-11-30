import * as SecureStore from 'expo-secure-store';

const TOKEN_KEY = 'stackerstash_token';
const WORKSPACE_ID_KEY = 'stackerstash_workspace_id';
const BASE_URL_KEY = 'stackerstash_base_url';

// Default local / network API server. Configurable by the user in Settings.
export const DEFAULT_BASE_URL = 'http://localhost:8000';

let cachedToken: string | null = null;
let cachedWorkspaceId: string | null = null;
let cachedBaseUrl: string = DEFAULT_BASE_URL;
let isInitialized = false;

export async function initStorage(): Promise<void> {
  if (isInitialized) return;
  try {
    cachedToken = await SecureStore.getItemAsync(TOKEN_KEY);
    cachedWorkspaceId = await SecureStore.getItemAsync(WORKSPACE_ID_KEY);
    const storedUrl = await SecureStore.getItemAsync(BASE_URL_KEY);
    if (storedUrl) {
      cachedBaseUrl = storedUrl;
    }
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
      await SecureStore.setItemAsync(TOKEN_KEY, token);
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
      await SecureStore.setItemAsync(WORKSPACE_ID_KEY, workspaceId);
    } else {
      await SecureStore.deleteItemAsync(WORKSPACE_ID_KEY);
    }
  } catch (err) {
    console.warn('Failed to persist active workspace ID:', err);
  }
}

export function getBaseApiUrl(): string {
  return cachedBaseUrl;
}

export async function setBaseApiUrl(url: string): Promise<void> {
  cachedBaseUrl = url.trim().replace(/\/+$/, '');
  try {
    await SecureStore.setItemAsync(BASE_URL_KEY, cachedBaseUrl);
  } catch (err) {
    console.warn('Failed to persist base API URL:', err);
  }
}
