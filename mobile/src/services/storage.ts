import * as SecureStore from 'expo-secure-store';

const TOKEN_KEY = 'stackerstash_token';
const WORKSPACE_ID_KEY = 'stackerstash_workspace_id';
const BASE_URL_KEY = 'stackerstash_base_url';

// Production API Server
export const PRODUCTION_API_URL = 'https://stackerstash.com';

let cachedToken: string | null = null;
let cachedWorkspaceId: string | null = null;
let isInitialized = false;

export async function initStorage(): Promise<void> {
  if (isInitialized) return;
  try {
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
  return PRODUCTION_API_URL;
}

export async function setBaseApiUrl(_url: string): Promise<void> {
  // Fixed to production API
}
