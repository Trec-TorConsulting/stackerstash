import type { PhotoVariants } from '../lib/responsiveImage';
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
  collection_completeness_report_enabled?: boolean;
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
  collection_completeness_report_enabled?: boolean;
  is_default?: boolean;
  item_count?: number;
  total_market_value?: string;
  role?: WorkspaceRole;
  is_shared?: boolean;
  owner_email?: string;
}

export interface UserPlanSummary {
  tier: 'FREE' | 'PLUS' | 'UNLIMITED' | 'DEALER_PRO' | string;
  name: string;
  max_vaults: number | null;
  max_items: number | null;
}

export interface BillingStatus {
  tier: string;
  plan_name: string;
  status: string;
  source: string;
  owned_vaults_used?: number;
  owned_vaults_limit?: number | null;
  active_items_used?: number;
  active_items_limit?: number | null;
  owned_vault_count?: number;
  active_item_count?: number;
  max_vaults?: number | null;
  max_items?: number | null;
  cancel_at_period_end: boolean;
  purchase_rail?: string;
  can_start_stripe_checkout?: boolean;
  can_start_native_iap?: boolean;
  manage_hint?: string;
  platform_vision_configured?: boolean;
  platform_vision_enforced?: boolean;
  platform_vision_limit?: number | null;
  platform_vision_used?: number | null;
  platform_vision_remaining?: number | null;
  platform_vision_reset_at?: string | null;
}

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  experience_mode?: 'BEGINNER' | 'ADVANCED' | 'DEALER' | string;
  email_verified?: boolean;
  mfa_enabled?: boolean;
  is_staff: boolean;
  is_superuser: boolean;
  plan?: UserPlanSummary;
  workspace: UserWorkspace;
  workspaces?: UserWorkspace[];
}

export interface AuthResponse {
  access_token?: string;
  refresh_token?: string;
  user?: AuthUser;
  mfa_required?: boolean;
  mfa_token?: string;
  verification_required?: boolean;
  detail?: string;
}

export interface ItemPhoto {
  id: string;
  url?: string;
  image_url?: string;
  thumbnail_url?: string;
  variants?: PhotoVariants;
  placeholder?: string | null;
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
  is_locked?: boolean;
  has_reversible_original?: boolean;
  original_expires_at?: string | null;
  cleanup_status?: string;
  cleaned_at?: string | null;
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
  numeric_grade?: number | string | null;
  photograde_user_grade?: string | null;
  strike_designation?: string | null;
  color_designation?: string | null;
  is_details_grade?: boolean | null;
  details_reason?: string | null;
  surface_problems?: string[] | null;
  cac_sticker?: string | null;
  eye_appeal_tier?: string | null;
  slab_generation?: string | null;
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
  container_id?: string | null;
  container_name?: string | null;
  specs_provenance?: Record<string, string> | null;
  lock_market_value?: boolean;
  is_locked?: boolean;
  status?: string | null;
  quantity?: number | null;
  serial_number?: string | null;
  vendor?: string | null;
  mintage?: number | null;
  is_key_date?: boolean;
  key_date_tier?: string | null;
  survival_estimate_total?: number | null;
  survival_estimate_ms65?: number | null;
  cert_population?: number | null;
  cert_population_higher?: number | null;
  transition_variant?: string | null;
  variety?: string | null;
  vam_number?: string | null;
  fs_number?: string | null;
  breen_number?: string | null;
  overton_number?: string | null;
  sheldon_number?: string | null;
  coneca_number?: string | null;
  snow_number?: string | null;
  attribution_status?: string | null;
  error_classification?: string | null;
  pmd_type?: string | null;
  static_ref_key?: string | null;
  error_type?: string | null;
  pick_number?: string | null;
  friedberg_number?: string | null;
  fancy_serial_tags?: string[] | null;
  frb_district?: string | null;
  series_year?: string | null;
  treasurer_signature?: string | null;
  secretary_signature?: string | null;
  seal_color?: string | null;
  is_star_note?: boolean | null;
  star_note_rarity_tier?: string | null;
  paper_quality_designation?: string | null;
  goldback_state?: string | null;
  refiner_id?: string | null;
  refiner_accreditation?: string | null;
  assay_serial?: string | null;
  is_sealed_assay?: boolean | null;
  bar_dimensions_mm?: string | null;
  variety_candidates?: Array<Record<string, unknown>> | null;
  composition?: string | null;
  gross_weight_grams?: number | string | null;
  diameter_mm?: number | string | null;
  thickness_mm?: number | string | null;
  edge_type?: string | null;
  designer?: string | null;
  physical_auth_status?: string | null;
  last_verified_at?: string | null;
  measured_weight_g?: number | string | null;
  measured_diameter_mm?: number | string | null;
  measured_thickness_mm?: number | string | null;
  measured_sg?: number | string | null;
  measured_ping_hz?: number | string | null;
  magnetic_response?: string | null;
  weight_tolerance_g?: number | string | null;
  specific_gravity_target?: number | string | null;
  ping_frequency_hz_target?: number | string | null;
  fine_troy_oz?: number | string | null;
  market_value_low?: string | number | null;
  market_value_high?: string | number | null;
  melt_value_unit?: string | number | null;
  collector_premium_total?: string | number | null;
  collector_premium_pct?: number | null;
  unrealized_gain_loss?: string | number | null;
  valuation_source?: string | null;
  valuation_confidence?: string | null;
  collectibility_tier?: string | null;
  hold_outlook?: string | null;
  valuation_drivers?: string[] | null;
  is_estimate?: boolean;
  valued_at?: string | null;
  estimated_grade_range?: string | null;
  estimated_grade_rationale?: string | null;
  grading_upside_usd?: string | number | null;
  is_card_item?: boolean;
  card_game?: string | null;
  set_name?: string | null;
  set_code?: string | null;
  card_number?: string | null;
  rarity?: string | null;
  card_finish?: string | null;
  card_edition?: string | null;
  language?: string | null;
  raw_condition?: string | null;
  tags?: string[] | null;
  photos: ItemPhoto[];
  primary_photo_url?: string | null;
  primary_thumbnail_url?: string | null;
  primary_variants?: PhotoVariants;
  primary_placeholder?: string | null;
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
  fs_number?: string;
  vam_number?: string;
  overton_number?: string;
  sheldon_number?: string;
  coneca_number?: string;
  breen_number?: string;
  snow_number?: string;
  error_type?: string;
  static_ref_key?: string;
  variety_candidates?: Array<Record<string, unknown>>;
  spot_checks?: SpotCheckItem[];
}

export interface SpotCheckItem {
  kind: string;
  title: string;
  how_to_check: string[];
  pmd_check?: string;
  priority: number;
  ref_key?: string;
  key_tier?: string;
  error_type?: string;
  catalog_code?: string;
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
  gate_decision?: 'LOCAL_PASS' | 'ESCALATED_TEXT_LLM' | 'ESCALATED_VISION' | 'DEFERRED_OFFLINE' | string;
  local_confidence?: number;
  escalation_reasons?: string[];
  quota_deferred?: boolean;
  staged_media_ids?: string[];
  recommended_shape_hint?: 'coin' | 'slab' | 'bar' | 'note' | 'rect' | string;
  required_fields?: string[];
  validation_warnings?: string[];
  duplicate_match?: {
    id: string;
    title: string;
    matched_field: 'cert_number' | 'serial_number' | string;
    matched_value: string;
  } | null;
}

export interface ContainerNode {
  id: string;
  name: string;
  container_type: string;
  parent_id: string | null;
  location_notes: string;
  direct_item_count: number;
  total_item_count: number;
  total_market_value: string;
  total_melt_value: string;
  children: ContainerNode[];
}

export interface ContainerPayload {
  name: string;
  container_type: string;
  parent_id?: string | null;
  location_notes?: string;
}

export interface ValuationSourceQuote {
  value: string | null;
  low?: string | null;
  high?: string | null;
  count?: number;
  is_ask?: boolean;
  is_blended?: boolean;
  photo_inspected?: boolean;
  verification_url?: string | null;
  status: string;
}

export interface ValuationHistoryEntry {
  id: string;
  melt_value_unit: string;
  market_value_unit: string;
  source: string;
  is_estimate: boolean;
  raw_payload: {
    sources?: Record<string, ValuationSourceQuote>;
    low_usd?: string | null;
    high_usd?: string | null;
    confidence?: string;
    collectibility_tier?: string;
    hold_outlook?: string;
    valuation_drivers?: string[];
    grounded_sources?: Array<{ title: string; uri: string }>;
    errors?: Record<string, string>;
  };
  recorded_at: string;
}

export interface InvitePreview {
  id: string;
  workspace_id: string;
  workspace_name: string;
  owner_email: string;
  invited_by_email: string;
  email: string;
  role: 'EDITOR' | 'VIEWER';
  status: 'PENDING' | 'ACCEPTED' | 'DECLINED' | 'REVOKED';
  expires_at: string;
  is_expired: boolean;
}

export interface InsuranceReportItem {
  title: string;
  category: string;
  quantity: number;
  container: string;
  metal_type: string;
  fine_troy_oz: string;
  grading_service: string;
  cert_number: string;
  serial_number: string;
  replacement_value: string;
  is_estimate: boolean;
}

export interface InsuranceReport {
  generated_at: string;
  workspace_name: string;
  item_count: number;
  total_market_value: string;
  total_melt_value: string;
  items: InsuranceReportItem[];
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
    let errMessage = 'Unauthorized. Please log in again.';
    let errData: unknown;
    try {
      errData = await resp.json();
      if (typeof errData === 'object' && errData !== null) {
        const d = errData as Record<string, unknown>;
        errMessage = (d.detail || d.message || errMessage) as string;
      }
    } catch {
      // Non-JSON response
    }
    await setAuthToken(null);
    if (onUnauthorizedHandler) {
      onUnauthorizedHandler();
    }
    throw new ApiError(errMessage, 401, 'UNAUTHORIZED', errData);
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
  register: (payload: {
    email: string;
    password: string;
    display_name?: string;
    terms_accepted?: boolean;
    privacy_accepted?: boolean;
  }) =>
    apiFetch<AuthResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  login: (payload: { email: string; password: string }) =>
    apiFetch<AuthResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  mfaVerify: (payload: { mfa_token: string; code: string }) =>
    apiFetch<AuthResponse>('/auth/mfa/verify', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  getAuthProviders: () =>
    apiFetch<{ google_client_id: string; apple_client_id: string; passkeys_enabled: boolean }>(
      '/auth/providers'
    ),
  oauthGoogle: (payload: {
    id_token: string;
    display_name?: string;
    terms_accepted?: boolean;
    privacy_accepted?: boolean;
  }) =>
    apiFetch<AuthResponse>('/auth/oauth/google', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  oauthApple: (payload: {
    id_token: string;
    display_name?: string;
    terms_accepted?: boolean;
    privacy_accepted?: boolean;
  }) =>
    apiFetch<AuthResponse>('/auth/oauth/apple', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  passkeyLoginOptions: (email?: string) =>
    apiFetch<{ challenge_id: string; options: Record<string, unknown> }>(
      '/auth/passkeys/login/options',
      { method: 'POST', body: JSON.stringify({ email: email || '' }) }
    ),
  passkeyLoginVerify: (payload: { challenge_id: string; credential: unknown }) =>
    apiFetch<AuthResponse>('/auth/passkeys/login/verify', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  registerDevicePushToken: (payload: { token: string; platform: string }) =>
    apiFetch<{ id: string; detail: string }>('/alerts/push-devices', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  unregisterDevicePushToken: (token: string) =>
    apiFetch<{ detail: string }>('/alerts/push-devices', {
      method: 'DELETE',
      body: JSON.stringify({ token }),
    }),

  me: (signal?: AbortSignal) => apiFetch<AuthUser>('/auth/me', signal ? { signal } : {}),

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
      fs_number?: string;
      vam_number?: string;
      overton_number?: string;
      sheldon_number?: string;
      coneca_number?: string;
      error_classification?: string;
      attribution_status?: string;
      has_attribution?: boolean;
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
    if (params.fs_number) qs.set('fs_number', params.fs_number);
    if (params.vam_number) qs.set('vam_number', params.vam_number);
    if (params.overton_number) qs.set('overton_number', params.overton_number);
    if (params.sheldon_number) qs.set('sheldon_number', params.sheldon_number);
    if (params.coneca_number) qs.set('coneca_number', params.coneca_number);
    if (params.error_classification) qs.set('error_classification', params.error_classification);
    if (params.attribution_status) qs.set('attribution_status', params.attribution_status);
    if (params.has_attribution !== undefined) qs.set('has_attribution', String(params.has_attribution));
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

  attachStagedPhotos: (
    itemId: string,
    photos: Array<{
      staged_id: string;
      label: 'OBVERSE' | 'REVERSE' | 'SLAB_FRONT' | 'SLAB_BACK' | 'SLAB_LABEL' | 'SLAB' | 'OTHER';
      is_primary: boolean;
      auto_crop?: boolean;
      clean_cutout?: boolean;
      shape_hint?: string;
    }>
  ) =>
    apiFetch<ItemPhoto[]>(`/catalog/items/${itemId}/attach-staged-photos`, {
      method: 'POST',
      body: JSON.stringify({ photos }),
    }),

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
    removeBackground = true,
    options: { autoCrop?: boolean; idempotencyKey?: string; replacePhotoId?: string } = {}
  ) => {
    const form = new FormData();
    const filename = fileUri.split('/').pop() || 'photo.jpg';
    const filePart = await createFormDataFilePart(fileUri, filename, 'image/jpeg');
    form.append('file', filePart as unknown as Blob, filename);
    form.append('label', label);
    form.append('is_primary', String(isPrimary));
    form.append('auto_crop', String(options.autoCrop ?? true));
    form.append('remove_background', String(removeBackground));
    form.append('clean_cutout', String(removeBackground));
    if (shapeHint) {
      form.append('shape_hint', shapeHint);
    }
    if (options.replacePhotoId) {
      form.append('replace_photo_id', options.replacePhotoId);
    }

    const key =
      options.idempotencyKey ||
      `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
    const maxRetries = 3;
    let lastErr: unknown;
    for (let attempt = 0; attempt <= maxRetries; attempt += 1) {
      try {
        return await apiFetch<ItemPhoto>(`/catalog/items/${itemId}/photos`, {
          method: 'POST',
          body: form,
          headers: { 'Idempotency-Key': key },
        });
      } catch (err) {
        lastErr = err;
        const status = err instanceof ApiError ? err.status : undefined;
        const retryable =
          status === undefined || status === 408 || status === 425 || status === 429 || status >= 500;
        if (attempt === maxRetries || !retryable) throw err;
        const delayMs = Math.min(8000, 800 * 2 ** attempt);
        await new Promise((r) => setTimeout(r, delayMs));
      }
    }
    throw lastErr;
  },

  deletePhoto: (itemId: string, photoId: string) =>
    apiFetch<void>(`/catalog/items/${itemId}/photos/${photoId}`, {
      method: 'DELETE',
    }),

  checkDuplicate: (payload: {
    cert_number?: string;
    serial_number?: string;
    assay_serial?: string;
    category?: string;
    title?: string;
    exclude_item_id?: string;
  }) =>
    apiFetch<{
      duplicate: boolean;
      match: {
        id: string;
        title: string;
        matched_field: 'cert_number' | 'serial_number' | string;
        matched_value: string;
      } | null;
    }>('/catalog/items/check-duplicate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  parseCode: (rawCode: string, contextHint = '') =>
    apiFetch<{
      parsed: {
        grading_service: string | null;
        cert_number: string;
        barcode_format: string;
        candidate_services: string[];
        verification_url: string;
        grade?: string;
      } | null;
    }>('/vision/parse-code', {
      method: 'POST',
      body: JSON.stringify({ raw_code: rawCode, context_hint: contextHint }),
    }),

  getVerificationProfiles: () =>
    apiFetch<{
      schema_version: string;
      profiles: Array<Record<string, unknown>>;
      alloy_sg?: Record<string, unknown>;
    }>('/catalog/reference/verification-profiles'),

  duplicateItem: (id: string) =>
    apiFetch<CollectionItem>(`/catalog/items/${id}/duplicate`, { method: 'POST' }),

  rotatePhoto: (itemId: string, photoId: string, degrees = 90) =>
    apiFetch<ItemPhoto>(`/catalog/items/${itemId}/photos/${photoId}/rotate`, {
      method: 'POST',
      body: JSON.stringify({ degrees }),
    }),

  togglePhotoLock: (itemId: string, photoId: string, isLocked: boolean) =>
    apiFetch<ItemPhoto>(`/catalog/items/${itemId}/photos/${photoId}`, {
      method: 'PATCH',
      body: JSON.stringify({ is_locked: isLocked }),
    }),

  revertPhoto: (itemId: string, photoId: string) =>
    apiFetch<ItemPhoto>(`/catalog/items/${itemId}/photos/${photoId}/revert`, {
      method: 'POST',
    }),

  setPrimaryPhoto: (itemId: string, photoId: string) =>
    apiFetch<ItemPhoto>(`/catalog/items/${itemId}/photos/${photoId}/primary`, {
      method: 'PATCH',
    }),

  bulkUpdateItems: (payload: {
    item_ids: string[];
    container_id?: string | null;
    clear_container?: boolean;
  }) =>
    apiFetch<{ updated_count: number }>('/catalog/items/bulk-update', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Containers (Safe -> Box -> Tube)
  getContainers: () => apiFetch<ContainerNode[]>('/catalog/containers'),

  createContainer: (payload: ContainerPayload) =>
    apiFetch<ContainerNode>('/catalog/containers', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateContainer: (id: string, payload: ContainerPayload) =>
    apiFetch<ContainerNode>(`/catalog/containers/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  deleteContainer: (id: string) =>
    apiFetch<void>(`/catalog/containers/${id}`, { method: 'DELETE' }),

  // Insurance Replacement Report (JSON from backend; rendered to PDF client-side)
  getInsuranceReport: () =>
    apiFetch<InsuranceReport>('/catalog/items/export/insurance-report'),

  // Valuation & Analytics
  getItemValuations: (itemId: string) =>
    apiFetch<ValuationHistoryEntry[]>(`/valuation/items/${itemId}/valuations`),

  getCertUrl: (itemId: string) =>
    apiFetch<{ grading_service: string; cert_number: string; url: string | null }>(
      `/valuation/items/${itemId}/cert-url`
    ),

  appraiseItem: (id: string) =>
    apiFetch<AppraisalJob>(`/valuation/items/${id}/appraise`, {
      method: 'POST',
    }),

  getAppraisalJob: (jobId: string) =>
    apiFetch<AppraisalJob>(`/valuation/jobs/${jobId}`),

  getSummary: () => apiFetch<PortfolioSummary>('/analytics/summary'),

  getVaultReports: () =>
    apiFetch<{
      comparison_label: string;
      sell_comparison: Array<{ id: string; title: string }>;
      vault_review?: {
        last_reviewed_at: string | null;
        last_kb_synced_at: string | null;
        latest_run: {
          trigger: string;
          completed_at: string | null;
          items_scanned: number;
          items_updated: number;
          items_skipped_locked: number;
          photos_scanned: number;
          photos_cleaned: number;
          photos_flagged: number;
        } | null;
        actionable_flags: Array<{
          item_id: string;
          title: string;
          flag_type: string;
          detail: string;
        }>;
      };
      collection_completeness?: {
        started_count: number;
        collections: Array<{
          set_key: string;
          name: string;
          owned: number;
          total: number;
          progress: number;
          status: string;
          missing: Array<{ slot_key: string; label: string; slot_tier?: string }>;
        }>;
      };
    }>('/valuation/reports'),

  refreshSpots: () =>
    apiFetch<Record<string, string>>('/valuation/spots/refresh', {
      method: 'POST',
    }),

  // Vision
  identifyImages: async (
    fileUris: string[],
    intakeMode = 'camera',
    options?: {
      forceVisionAi?: boolean;
      allowAiEscalation?: boolean;
      barcodeHint?: string;
      ocrTextHint?: string;
    },
  ) => {
    const form = new FormData();
    for (let idx = 0; idx < fileUris.length; idx++) {
      const uri = fileUris[idx];
      const filename = `scan_${idx}.jpg`;
      const filePart = await createFormDataFilePart(uri, filename, 'image/jpeg');
      form.append('files', filePart as unknown as Blob, filename);
    }
    form.append('intake_mode', intakeMode);
    const trimmedBarcode = options?.barcodeHint?.trim();
    if (trimmedBarcode && /^[A-Za-z0-9._/-]{1,32}$/.test(trimmedBarcode)) {
      form.append('barcode_hint', trimmedBarcode);
    }
    const trimmedOcr = options?.ocrTextHint?.trim();
    if (trimmedOcr) {
      form.append('ocr_text_hint', trimmedOcr.slice(0, 4000));
    }
    if (options?.forceVisionAi) {
      form.append('force_vision_ai', 'true');
    }
    if (options?.allowAiEscalation === false) {
      form.append('allow_ai_escalation', 'false');
    }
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

  previewInvite: (token: string) =>
    apiFetch<InvitePreview>(`/auth/invites/${encodeURIComponent(token)}`),

  acceptInvite: (token: string) =>
    apiFetch<UserWorkspace>(`/auth/invites/${encodeURIComponent(token)}/accept`, {
      method: 'POST',
    }),

  declineInvite: (token: string) =>
    apiFetch<void>(`/auth/invites/${encodeURIComponent(token)}/decline`, {
      method: 'POST',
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
    collection_completeness_report_enabled?: boolean;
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

  updateProfile: (payload: { display_name?: string; experience_mode?: string }) =>
    apiFetch<AuthUser>('/auth/me', {
      method: 'PATCH',
      body: JSON.stringify(payload),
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
