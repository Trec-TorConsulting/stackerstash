import { Linking, Platform } from 'react-native';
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
  if (trimmed.startsWith('https://') || trimmed.startsWith('file://') || trimmed.startsWith('data:')) {
    return trimmed;
  }
  if (trimmed.startsWith('http://')) {
    return typeof __DEV__ !== 'undefined' && __DEV__ ? trimmed : undefined;
  }
  if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(trimmed)) {
    return undefined;
  }
  const base = PRODUCTION_API_URL.replace(/\/+$/, '');
  const path = trimmed.startsWith('/') ? trimmed : `/${trimmed}`;
  return `${base}${path}`;
}

export async function openSafeExternalUrl(url?: string | null): Promise<boolean> {
  if (!url || typeof url !== 'string') return false;
  const trimmed = url.trim();
  const isHttps = trimmed.startsWith('https://');
  const isDevHttp = typeof __DEV__ !== 'undefined' && __DEV__ && trimmed.startsWith('http://');
  if (!isHttps && !isDevHttp) return false;
  try {
    const supported = await Linking.canOpenURL(trimmed);
    if (!supported) return false;
    await Linking.openURL(trimmed);
    return true;
  } catch {
    return false;
  }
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

export interface WorkspaceMember {
  id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: WorkspaceRole;
  is_owner: boolean;
  created_at: string;
}

export interface WorkspaceInvitation {
  id: string;
  workspace_id: string;
  workspace_name: string;
  email: string;
  role: 'EDITOR' | 'VIEWER';
  status: 'PENDING' | 'ACCEPTED' | 'DECLINED' | 'REVOKED';
  token: string;
  invite_path: string;
  invited_by_email: string;
  accepted_by_email?: string | null;
  expires_at: string;
  is_expired: boolean;
  created_at: string;
  responded_at?: string | null;
}

export interface WorkspaceSettings {
  id: string;
  name: string;
  slug: string;
  default_currency: string;
  auto_sort_enabled: boolean;
  description?: string;
  is_default?: boolean;
  role?: WorkspaceRole;
  is_shared?: boolean;
  owner_email?: string;
}

export interface CredentialStatus {
  provider: string;
  label: string;
  is_configured: boolean;
  masked_hint: string;
  updated_at: string | null;
  is_inherited?: boolean;
  inherited_from_workspace_name?: string | null;
}

export interface CsvImportPreview {
  detected_preset: string;
  headers: string[];
  target_fields: string[];
  suggested_mapping: Record<string, string>;
  total_rows: number;
  sample_rows: Array<Record<string, string>>;
  normalized_preview: Array<{
    title: string;
    category: string;
    metal_type: string;
    grade: string;
    quantity: number;
    purchase_price: string | null;
    market_value_unit: string;
  }>;
}

export interface MappedCsvImportResult {
  created_count: number;
  queued_appraisals?: number;
  errors: Array<{ row: number; error: string }>;
  warnings: string[];
}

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

export interface UserPlanSummary {
  tier: 'FREE' | 'PLUS' | 'UNLIMITED' | 'DEDICATED' | string;
  name: string;
  max_vaults: number | null;
  max_items: number | null;
}

export interface BillingStatus {
  tier: string;
  plan_name: string;
  status: string;
  source: string;
  owned_vaults_used: number;
  owned_vaults_limit: number | null;
  active_items_used: number;
  active_items_limit: number | null;
  cancel_at_period_end: boolean;
}

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  is_staff: boolean;
  is_superuser: boolean;
  plan?: UserPlanSummary;
  workspace: UserWorkspace;
  workspaces?: UserWorkspace[];
}

export interface ItemPhoto {
  id: string;
  url?: string;
  image_url?: string;
  thumbnail_url?: string;
  label:
    | 'OBVERSE'
    | 'REVERSE'
    | 'SLAB_FRONT'
    | 'SLAB_BACK'
    | 'SLAB_LABEL'
    | 'SLAB'
    | 'OTHER'
    | string;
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
  category: 'COIN' | 'PAPER' | 'BAR' | 'ROUND' | 'CARD' | 'SLAB' | 'FLIPPER' | 'OTHER' | string;
  is_graded?: boolean;
  year?: number | string | null;
  mint_mark?: string | null;
  mint_or_refiner?: string | null;
  denomination?: string | null;
  country?: string | null;
  series?: string | null;
  metal_type?: string | null;
  metal_content_oz?: number | null;
  weight_value?: number | string | null;
  weight_unit?: string | null;
  purity?: number | string | null;
  estimated_grade?: string | null;
  ai_confidence?: number | null;
  grade?: string | null;
  grading_service?: string | null;
  cert_number?: string | null;
  market_value?: string | null;
  market_value_unit?: string | number | null;
  total_market_value?: string | number | null;
  melt_value?: string | null;
  total_melt_value?: string | number | null;
  purchase_price?: string | number | null;
  purchase_date?: string | null;
  notes?: string | null;
  taxonomy_path?: string | null;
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
  unrealized_pnl?: string;
  realized_pnl?: string;
  total_gain_loss?: string;
  total_gain_loss_pct?: string;
  gold_silver_ratio?: string | null;
  total_items: number;
  unique_entries?: number;
  currency?: string;
  spot_prices: Record<string, string | undefined>;
  category_breakdown?: Array<{
    category: string;
    count: number;
    market_value: string;
    value?: string;
    percentage?: number;
  }>;
  asset_breakdown?: Array<{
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
  taxonomy_path?: string;
  taxonomy_path_grounded?: boolean;
  field_confidences?: Record<string, number>;
  ai_confidence?: number;
  card_game?: string;
  set_name?: string;
  set_code?: string;
  card_number?: string;
}

export interface VisionIdentifyResponse {
  job_id?: string;
  provider_used?: string;
  candidate?: VisionIdentifyCandidate;
  candidates?: VisionIdentifyCandidate[];
  taxonomy_path?: string;
  field_confidences?: Record<string, number>;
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

let onUnauthorizedHandler: (() => void) | null = null;

export function setOnUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorizedHandler = handler;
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
    if (onUnauthorizedHandler) {
      onUnauthorizedHandler();
    }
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

  createWorkspace: (payload: { name: string; description?: string; default_currency?: string }) =>
    apiFetch<UserWorkspace>('/auth/workspaces', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Catalog / Items
  getItems: (params: Record<string, string> = {}, signal?: AbortSignal) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== '' && v !== undefined)
    ).toString();
    return apiFetch<CollectionItem[]>(`/catalog/items${qs ? `?${qs}` : ''}`, { signal });
  },

  getItemsPage: (
    params: {
      page?: number;
      page_size?: number;
      q?: string;
      category?: string;
      sort?: string;
    } = {},
    signal?: AbortSignal
  ) => {
    const qs = new URLSearchParams();
    qs.set('paginated', 'true');
    if (params.page) qs.set('page', String(params.page));
    if (params.page_size) qs.set('page_size', String(params.page_size));
    if (params.q) qs.set('q', params.q);
    if (params.category) qs.set('category', params.category);
    if (params.sort) qs.set('sort', params.sort);
    return apiFetch<{
      items: CollectionItem[];
      total: number;
      page: number;
      page_size: number;
      has_next: boolean;
    }>(`/catalog/items?${qs.toString()}`, { signal });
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
    label:
      | 'OBVERSE'
      | 'REVERSE'
      | 'SLAB_FRONT'
      | 'SLAB_BACK'
      | 'SLAB_LABEL'
      | 'SLAB'
      | 'OTHER' = 'OBVERSE',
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

  // Workspaces & Collaborators
  updateWorkspace: (workspaceId: string, payload: Partial<UserWorkspace>) =>
    apiFetch<UserWorkspace>(`/auth/workspaces/${workspaceId}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  setDefaultWorkspace: (workspaceId: string) =>
    apiFetch<UserWorkspace>(`/auth/workspaces/${workspaceId}/set-default`, {
      method: 'POST',
    }),

  deleteWorkspace: (workspaceId: string) =>
    apiFetch<void>(`/auth/workspaces/${workspaceId}`, { method: 'DELETE' }),

  getWorkspaceMembers: (workspaceId: string) =>
    apiFetch<WorkspaceMember[]>(`/auth/workspaces/${workspaceId}/members`),

  getWorkspaceInvites: (workspaceId: string) =>
    apiFetch<WorkspaceInvitation[]>(`/auth/workspaces/${workspaceId}/invites`),

  createWorkspaceInvite: (
    workspaceId: string,
    email: string,
    role: 'EDITOR' | 'VIEWER' = 'EDITOR'
  ) =>
    apiFetch<WorkspaceInvitation>(`/auth/workspaces/${workspaceId}/invites`, {
      method: 'POST',
      body: JSON.stringify({ email, role }),
    }),

  deleteWorkspaceInvite: (workspaceId: string, inviteId: string) =>
    apiFetch<void>(`/auth/workspaces/${workspaceId}/invites/${inviteId}`, {
      method: 'DELETE',
    }),

  updateWorkspaceMemberRole: (
    workspaceId: string,
    membershipId: string,
    role: WorkspaceRole
  ) =>
    apiFetch<WorkspaceMember>(
      `/auth/workspaces/${workspaceId}/members/${membershipId}`,
      {
        method: 'PATCH',
        body: JSON.stringify({ role }),
      }
    ),

  removeWorkspaceMember: (workspaceId: string, membershipId: string) =>
    apiFetch<void>(
      `/auth/workspaces/${workspaceId}/members/${membershipId}`,
      { method: 'DELETE' }
    ),

  leaveWorkspace: (workspaceId: string) =>
    apiFetch<void>(`/auth/workspaces/${workspaceId}/leave`, {
      method: 'POST',
    }),

  // CSV Import
  importCsv: async (fileUri: string, filename = 'import.csv') => {
    const form = new FormData();
    const filePart = await createFormDataFilePart(fileUri, filename, 'text/csv');
    form.append('file', filePart as unknown as Blob, filename);
    return apiFetch<{ created_count: number; errors: Array<{ row: number; error: string }> }>(
      '/catalog/items/import/csv',
      { method: 'POST', body: form }
    );
  },

  previewCsvImport: async (fileUri: string, filename = 'import.csv') => {
    const form = new FormData();
    const filePart = await createFormDataFilePart(fileUri, filename, 'text/csv');
    form.append('file', filePart as unknown as Blob, filename);
    return apiFetch<CsvImportPreview>('/catalog/items/import/preview', {
      method: 'POST',
      body: form,
    });
  },

  importMappedCsv: async (
    fileUri: string,
    mapping: Record<string, string>,
    importPhotos: boolean,
    filename = 'import.csv'
  ) => {
    const form = new FormData();
    const filePart = await createFormDataFilePart(fileUri, filename, 'text/csv');
    form.append('file', filePart as unknown as Blob, filename);
    form.append('mapping', JSON.stringify(mapping));
    form.append('import_photos', importPhotos ? 'true' : 'false');
    return apiFetch<MappedCsvImportResult>('/catalog/items/import/mapped', {
      method: 'POST',
      body: form,
    });
  },

  // Settings & Credentials (BYOK)
  getWorkspaceSettings: () => apiFetch<WorkspaceSettings>('/settings/workspace'),

  updateWorkspaceSettings: (payload: {
    name?: string;
    description?: string;
    default_currency?: string;
    auto_sort_enabled?: boolean;
  }) =>
    apiFetch<WorkspaceSettings>('/settings/workspace', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  getCredentials: () => apiFetch<CredentialStatus[]>('/settings/credentials'),

  upsertCredential: (provider: string, value: string) =>
    apiFetch<CredentialStatus>(`/settings/credentials/${encodeURIComponent(provider)}`, {
      method: 'PUT',
      body: JSON.stringify({ value }),
    }),

  deleteCredential: (provider: string) =>
    apiFetch<void>(`/settings/credentials/${encodeURIComponent(provider)}`, {
      method: 'DELETE',
    }),

  deleteAccount: (password: string) =>
    apiFetch<void>('/auth/me', {
      method: 'DELETE',
      body: JSON.stringify({ password }),
    }),

  getBillingStatus: () => apiFetch<BillingStatus>('/billing/status'),

  verifyIapPurchase: (payload: {
    platform: 'ios' | 'android';
    product_id: string;
    transaction_id: string;
    receipt_data?: string;
  }) =>
    apiFetch<BillingStatus>('/billing/iap/verify', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
