import { Platform } from 'react-native';
import {
  getAuthToken,
  setAuthToken,
  getActiveWorkspaceId,
  getBaseApiUrl,
  PRODUCTION_API_URL,
} from './storage';

export function resolveMediaUrl(url?: string | null): string | undefined {
  if (!url || typeof url !== 'string') return undefined;
  const trimmed = url.trim();
  if (!trimmed) return undefined;
  if (
    trimmed.startsWith('http://') ||
    trimmed.startsWith('https://') ||
    trimmed.startsWith('file://') ||
    trimmed.startsWith('data:')
  ) {
    return trimmed;
  }
  const base = PRODUCTION_API_URL.replace(/\/+$/, '');
  const path = trimmed.startsWith('/') ? trimmed : `/${trimmed}`;
  return `${base}${path}`;
}

export async function createFormDataFilePart(
  fileUri: string,
  filename: string,
  mimeType = 'image/jpeg'
): Promise<any> {
  const filePart: any = {
    uri: fileUri,
    name: filename,
    type: mimeType,
    bytes: async () => {
      try {
        const res = await fetch(fileUri);
        const buf = await res.arrayBuffer();
        return new Uint8Array(buf);
      } catch {
        return new Uint8Array([]);
      }
    },
  };

  if (Platform.OS === 'web') {
    try {
      const res = await fetch(fileUri);
      const blob = await res.blob();
      (blob as any).bytes = filePart.bytes;
      return blob;
    } catch {
      return filePart;
    }
  }

  return filePart;
}

export type WorkspaceRole = 'OWNER' | 'EDITOR' | 'VIEWER';

export interface UserWorkspace {
  id: string;
  name: string;
  slug: string;
  description?: string;
  default_currency: string;
  auto_sort_enabled?: boolean;
  is_default?: boolean;
  item_count?: number;
  total_market_value?: string;
  role?: WorkspaceRole;
  is_shared?: boolean;
  owner_email?: string;
}

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  is_staff: boolean;
  is_superuser: boolean;
  workspace: UserWorkspace;
  workspaces?: UserWorkspace[];
}

export interface ItemPhoto {
  id: string;
  url?: string;
  image_url?: string;
  thumbnail_url?: string;
  label: 'OBVERSE' | 'REVERSE' | 'SLAB' | 'OTHER' | string;
  is_primary: boolean;
  sort_order?: number;
  width?: number | null;
  height?: number | null;
  created_at?: string;
}

export interface CollectionItem {
  id: string;
  name?: string;
  title?: string;
  category: 'COIN' | 'BULLION' | 'CURRENCY' | 'CARD' | string;
  year?: number | string | null;
  mint_mark?: string | null;
  denomination?: string | null;
  country?: string | null;
  metal_type?: string | null;
  metal_content_oz?: number | null;
  estimated_grade?: string | null;
  grade?: string | null;
  grading_service?: string | null;
  cert_number?: string | null;
  market_value?: string | null;
  total_market_value?: string | number | null;
  melt_value?: string | null;
  total_melt_value?: string | number | null;
  purchase_price?: string | number | null;
  purchase_date?: string | null;
  notes?: string | null;
  intake_source?: string | null;
  auto_appraise?: boolean;
  photos: ItemPhoto[];
  primary_photo_url?: string | null;
  primary_thumbnail_url?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface AppraisalJob {
  id: string;
  item_id: string;
  status: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED';
  steps: Record<string, string>;
  error_message: string;
  created_at: string;
  completed_at: string | null;
  item?: CollectionItem | null;
}

export interface PortfolioSummary {
  total_market_value: string;
  total_melt_value: string;
  total_cost_basis: string;
  total_gain_loss: string;
  total_gain_loss_pct: string;
  total_items: number;
  currency: string;
  spot_prices: {
    gold?: string;
    silver?: string;
    platinum?: string;
    palladium?: string;
    last_updated?: string;
  };
  asset_breakdown: Array<{
    category: string;
    count: number;
    value: string;
    percentage: number;
  }>;
}

export interface VisionIdentifyCandidate {
  title?: string;
  name?: string;
  category?: string;
  year?: number | string;
  mint_mark?: string;
  mint_or_refiner?: string;
  denomination?: string;
  confidence?: number;
  description?: string;
  country?: string;
  series?: string;
  metal_type?: string;
  weight_value?: number;
  weight_unit?: string;
  purity?: number;
  grading_service?: string;
  cert_number?: string;
  grade?: string;
  estimated_grade?: string;
  serial_number?: string;
  estimated_value_usd?: number;
  notes?: string;
  specifications?: Record<string, unknown>;
}

export interface VisionIdentifyResponse {
  job_id?: string;
  provider_used?: string;
  candidate?: VisionIdentifyCandidate;
  candidates?: VisionIdentifyCandidate[];
  warning?: string;
  provider_errors?: string[];
  verification_status?: string;
  verification_warnings?: string[];
  detected_text?: string;
  detected_shape?: string;
  confidence?: number;
}

export class ApiError extends Error {
  status: number;
  code?: string;
  details?: unknown;

  constructor(message: string, status: number, code?: string, details?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const baseUrl = getBaseApiUrl();
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  const apiPrefix = normalizedPath.startsWith('/api/') ? '' : '/api/v1';
  const url = `${baseUrl}${apiPrefix}${normalizedPath}`;
  const headers = new Headers(init.headers);

  if (!headers.has('Accept')) {
    headers.set('Accept', 'application/json');
  }

  const token = getAuthToken();
  if (token && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const workspaceId = getActiveWorkspaceId();
  if (workspaceId && !headers.has('X-Workspace-Id')) {
    headers.set('X-Workspace-Id', workspaceId);
  }

  if (
    init.body &&
    !(init.body instanceof FormData) &&
    !headers.has('Content-Type')
  ) {
    headers.set('Content-Type', 'application/json');
  }

  const resp = await fetch(url, { ...init, headers });

  if (resp.status === 401) {
    await setAuthToken(null);
    throw new ApiError('Unauthorized. Please log in again.', 401, 'UNAUTHORIZED');
  }

  if (!resp.ok) {
    let errMessage = `API error ${resp.status}`;
    let errCode: string | undefined;
    let errData: unknown;
    try {
      errData = await resp.json();
      if (typeof errData === 'object' && errData !== null) {
        const d = errData as Record<string, unknown>;
        errMessage = (d.detail || d.message || d.error || errMessage) as string;
        errCode = d.code as string | undefined;
      }
    } catch {
      // Non-JSON response
    }
    throw new ApiError(errMessage, resp.status, errCode, errData);
  }

  if (resp.status === 204) {
    return undefined as unknown as T;
  }

  return resp.json() as Promise<T>;
}

export const api = {
  // Auth
  register: (payload: { email: string; password: string; display_name?: string }) =>
    apiFetch<{ access_token: string; user: AuthUser }>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  login: (payload: { email: string; password: string }) =>
    apiFetch<{ access_token: string; user: AuthUser }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  me: () => apiFetch<AuthUser>('/auth/me'),

  getWorkspaces: () => apiFetch<UserWorkspace[]>('/auth/workspaces'),

  createWorkspace: (payload: { name: string; default_currency?: string }) =>
    apiFetch<UserWorkspace>('/auth/workspaces', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Catalog / Items
  getItems: (params: Record<string, string> = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== '' && v !== undefined)
    ).toString();
    return apiFetch<CollectionItem[]>(`/catalog/items${qs ? `?${qs}` : ''}`);
  },

  getItem: (id: string) => apiFetch<CollectionItem>(`/catalog/items/${id}`),

  createItem: (payload: Partial<CollectionItem>) => {
    const body = {
      ...payload,
      title: (payload.title || payload.name || '').trim(),
    };
    return apiFetch<CollectionItem>('/catalog/items', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  },

  updateItem: (id: string, payload: Partial<CollectionItem>) =>
    apiFetch<CollectionItem>(`/catalog/items/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  deleteItem: (id: string) =>
    apiFetch<void>(`/catalog/items/${id}`, { method: 'DELETE' }),

  uploadPhoto: async (
    itemId: string,
    fileUri: string,
    label: 'OBVERSE' | 'REVERSE' | 'SLAB' | 'OTHER' = 'OBVERSE',
    isPrimary = false,
    shapeHint?: string,
    removeBackground = true
  ) => {
    const form = new FormData();
    const filename = fileUri.split('/').pop() || 'photo.jpg';
    const filePart = await createFormDataFilePart(fileUri, filename, 'image/jpeg');
    form.append('file', filePart as unknown as Blob, filename);
    form.append('label', label);
    form.append('is_primary', String(isPrimary));
    form.append('auto_crop', 'true');
    form.append('remove_background', String(removeBackground));
    form.append('clean_cutout', String(removeBackground));
    if (shapeHint) {
      form.append('shape_hint', shapeHint);
    }

    return apiFetch<ItemPhoto>(`/catalog/items/${itemId}/photos`, {
      method: 'POST',
      body: form,
    });
  },

  deletePhoto: (itemId: string, photoId: string) =>
    apiFetch<void>(`/catalog/items/${itemId}/photos/${photoId}`, {
      method: 'DELETE',
    }),

  // Valuation & Analytics
  appraiseItem: (id: string) =>
    apiFetch<AppraisalJob>(`/valuation/items/${id}/appraise`, {
      method: 'POST',
    }),

  getAppraisalJob: (jobId: string) =>
    apiFetch<AppraisalJob>(`/valuation/jobs/${jobId}`),

  getSummary: () => apiFetch<PortfolioSummary>('/analytics/summary'),

  refreshSpots: () =>
    apiFetch<Record<string, string>>('/valuation/spots/refresh', {
      method: 'POST',
    }),

  // Vision
  identifyImages: async (fileUris: string[], intakeMode = 'camera') => {
    const form = new FormData();
    for (let idx = 0; idx < fileUris.length; idx++) {
      const uri = fileUris[idx];
      const filename = `scan_${idx}.jpg`;
      const filePart = await createFormDataFilePart(uri, filename, 'image/jpeg');
      form.append('files', filePart as unknown as Blob, filename);
    }
    form.append('intake_mode', intakeMode);
    return apiFetch<VisionIdentifyResponse>('/vision/identify', {
      method: 'POST',
      body: form,
    });
  },
};
