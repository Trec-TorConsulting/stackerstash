import type { PhotoVariants } from "./responsiveImage";
import { newIdempotencyKey, withUploadRetry } from "./uploadRetry";

export const TOKEN_KEY = "stackerstash_token";
export const WORKSPACE_ID_KEY = "stackerstash_workspace_id";

export type AuthEventType = "unauthorized" | "workspace_revoked";
type AuthEventListener = (event: AuthEventType) => void;
const authEventListeners = new Set<AuthEventListener>();

export const authEvents = {
  subscribe(listener: AuthEventListener): () => void {
    authEventListeners.add(listener);
    return () => {
      authEventListeners.delete(listener);
    };
  },
  emit(event: AuthEventType): void {
    for (const listener of authEventListeners) {
      try {
        listener(event);
      } catch {
        // ignore listener errors
      }
    }
  },
};

export function encodePathSegment(seg: string): string {
  if (typeof seg !== "string" || !seg || seg === "." || seg === "..") {
    throw new Error("Invalid path segment");
  }
  return encodeURIComponent(seg);
}

let memoryAccessToken: string | null = null;
let refreshInFlight: Promise<string | null> | null = null;

export function getAuthToken(): string | null {
  return memoryAccessToken;
}

export function setAuthToken(token: string | null): void {
  memoryAccessToken = token;
  if (typeof localStorage !== "undefined") {
    localStorage.removeItem(TOKEN_KEY);
  }
}

export async function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight;
  refreshInFlight = (async () => {
    try {
      const resp = await fetch("/api/v1/auth/refresh", {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "X-Stacker-Client": "web",
        },
        body: "{}",
      });
      if (!resp.ok) {
        setAuthToken(null);
        return null;
      }
      const data = (await resp.json()) as { access_token?: string };
      const next = data?.access_token || null;
      setAuthToken(next);
      return next;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

export function getActiveWorkspaceId(): string | null {
  return localStorage.getItem(WORKSPACE_ID_KEY);
}

export function setActiveWorkspaceId(workspaceId: string | null): void {
  if (workspaceId) {
    localStorage.setItem(WORKSPACE_ID_KEY, workspaceId);
  } else {
    localStorage.removeItem(WORKSPACE_ID_KEY);
  }
}

export type WorkspaceRole = "OWNER" | "EDITOR" | "VIEWER";
export type PlanTierCode = "FREE" | "PLUS" | "UNLIMITED" | "DEALER_PRO";
export type BillingIntervalCode = "monthly" | "annual";

export class ApiError extends Error {
  status: number;
  code?: string;
  limit_type?: string;
  current_usage?: number;
  limit?: number | null;
  current_tier?: string;
  required_tier?: string;
  reset_at?: string;

  constructor(
    message: string,
    opts: {
      status: number;
      code?: string;
      limit_type?: string;
      current_usage?: number;
      limit?: number | null;
      current_tier?: string;
      required_tier?: string;
      reset_at?: string;
    }
  ) {
    super(message);
    this.name = "ApiError";
    this.status = opts.status;
    this.code = opts.code;
    this.limit_type = opts.limit_type;
    this.current_usage = opts.current_usage;
    this.limit = opts.limit;
    this.current_tier = opts.current_tier;
    this.required_tier = opts.required_tier;
    this.reset_at = opts.reset_at;
  }
}

export function isPlanLimitError(err: unknown): err is ApiError {
  return (
    err instanceof ApiError &&
    (err.status === 402 ||
      err.code === "PLAN_LIMIT_REACHED" ||
      err.code === "PLATFORM_VISION_QUOTA")
  );
}

export function isPlatformVisionQuotaError(err: unknown): err is ApiError {
  return err instanceof ApiError && err.code === "PLATFORM_VISION_QUOTA";
}

export interface PlanSummary {
  tier: PlanTierCode | string;
  name: string;
  max_vaults: number | null;
  max_items: number | null;
  owned_vault_count: number;
  active_item_count: number;
  enforce_tiers: boolean;
  /** True on DEALER_PRO (or when tiers are not enforced): unlocks the Dealer Desk. */
  dealer_suite?: boolean;
  billing_interval?: BillingIntervalCode | string;
}

export interface PlanInfo {
  tier: PlanTierCode | string;
  name: string;
  monthly_price_cents: number;
  annual_price_cents?: number;
  price_display: string;
  annual_price_display?: string;
  max_vaults: number | null;
  max_items: number | null;
  dealer_suite?: boolean;
  summary: string;
  checkout_enabled: boolean;
  annual_checkout_enabled?: boolean;
}

export interface BillingStatus {
  tier: PlanTierCode | string;
  plan_name: string;
  price_display: string;
  source: string;
  status: string;
  billing_interval?: BillingIntervalCode | string;
  enforce_tiers: boolean;
  max_vaults: number | null;
  max_items: number | null;
  owned_vault_count: number;
  active_item_count: number;
  cancel_at_period_end: boolean;
  current_period_end: string | null;
  has_stripe_customer: boolean;
  checkout_configured: boolean;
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

export interface WorkspaceSettings {
  id: string;
  name: string;
  slug: string;
  default_currency: string;
  auto_sort_enabled: boolean;
  collection_completeness_report_enabled?: boolean;
  buyback_spreads?: Record<string, string>;
  description?: string;
  is_default?: boolean;
  role?: WorkspaceRole;
  is_shared?: boolean;
  owner_email?: string;
}

export function getWorkspaceRole(
  ws?: { role?: WorkspaceRole; is_shared?: boolean } | null
): WorkspaceRole {
  if (ws?.role === "OWNER" || ws?.role === "EDITOR" || ws?.role === "VIEWER") {
    return ws.role;
  }
  return "VIEWER";
}

export function canEditWorkspace(
  ws?: { role?: WorkspaceRole; is_shared?: boolean } | null
): boolean {
  const role = getWorkspaceRole(ws);
  return role === "OWNER" || role === "EDITOR";
}

export function isWorkspaceOwner(
  ws?: { role?: WorkspaceRole; is_shared?: boolean } | null
): boolean {
  return getWorkspaceRole(ws) === "OWNER";
}

export interface WorkspaceInvitation {
  id: string;
  workspace_id: string;
  workspace_name: string;
  email: string;
  role: "EDITOR" | "VIEWER";
  status: "PENDING" | "ACCEPTED" | "DECLINED" | "REVOKED";
  token: string;
  invite_path: string;
  invited_by_email: string;
  accepted_by_email?: string | null;
  expires_at: string;
  is_expired: boolean;
  created_at: string;
  responded_at?: string | null;
}

export interface InvitePreview {
  id: string;
  workspace_id: string;
  workspace_name: string;
  owner_email: string;
  invited_by_email: string;
  email: string;
  role: "EDITOR" | "VIEWER";
  status: "PENDING" | "ACCEPTED" | "DECLINED" | "REVOKED";
  expires_at: string;
  is_expired: boolean;
}

export interface WorkspaceMember {
  id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: WorkspaceRole;
  is_owner: boolean;
  created_at: string;
}

export interface OnboardingSteps {
  has_items: boolean;
  has_import: boolean;
  has_vision_key: boolean;
  has_sample_items: boolean;
}

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  experience_mode?: "BEGINNER" | "ADVANCED" | "DEALER" | string;
  email_verified?: boolean;
  mfa_enabled?: boolean;
  is_staff: boolean;
  is_superuser: boolean;
  onboarding_dismissed_at?: string | null;
  pending_checkout_tier?: string;
  onboarding_steps?: OnboardingSteps | null;
  workspace: UserWorkspace;
  workspaces?: UserWorkspace[];
  plan?: PlanSummary | null;
}

export interface AdminOverview {
  total_users: number;
  active_users: number;
  admin_users: number;
  recent_signups_7d: number;
  total_workspaces: number;
  total_items: number;
  total_containers: number;
  total_market_value: string;
  total_melt_value: string;
  last_spot_sync: string | null;
  pending_appraisals?: number;
  running_appraisals?: number;
  failed_appraisals_24h?: number;
  deferred_ai_items?: number;
  recent_identifications_24h?: number;
  db_healthy?: boolean;
  redis_healthy?: boolean;
}

export interface PlatformSettingItem {
  key: string;
  label: string;
  group: "general" | "stripe" | "apple_iap" | "google_play" | string;
  input_type: "boolean" | "url" | "secret" | "text" | "json_secret" | string;
  is_secret: boolean;
  description: string;
  placeholder: string;
  default_value: string;
  is_configured: boolean;
  source: "database" | "environment" | "unset" | string;
  value: string;
  masked_hint: string;
  updated_at: string | null;
  updated_by_email: string | null;
}

export interface AdminBillingReadiness {
  stripe_live_mode: boolean | null;
  stripe_monthly_tiers_ready: string[];
  stripe_annual_tiers_ready: string[];
  stripe_checkout_ready: boolean;
  stripe_webhook_ready: boolean;
  apple_iap_ready: boolean;
  google_play_ready: boolean;
  enforce_tiers: boolean;
  app_base_url: string;
  webhook_urls: {
    stripe: string;
    apple_asn: string;
    google_rtdn: string;
    [key: string]: string;
  };
  email_ready?: boolean;
  platform_ai_ready?: boolean;
  grading_apis_ready?: string[];
  syndication_ready?: string[];
  push_ready?: boolean;
  mfa_enabled?: boolean;
}

export interface AdminBillingSettingsResponse {
  can_edit: boolean;
  readiness: AdminBillingReadiness;
  settings: PlatformSettingItem[];
}

export interface AdminUserRecord {
  id: string;
  email: string;
  display_name: string;
  is_active: boolean;
  is_staff: boolean;
  is_superuser: boolean;
  date_joined: string;
  last_login: string | null;
  workspace_count: number;
  primary_workspace: { id: string; name: string; slug: string } | null;
  item_count: number;
  container_count: number;
  total_market_value: string;
  tier?: string;
  subscription_source?: string;
  subscription_status?: string;
  owned_vault_count?: number;
  active_item_count?: number;
}

export interface AdminWorkspaceRecord {
  id: string;
  name: string;
  slug: string;
  default_currency: string;
  owner_email: string;
  member_count: number;
  item_count: number;
  container_count: number;
  total_market_value: string;
  total_melt_value: string;
  configured_providers: string[];
  created_at: string;
}

export interface ItemPhoto {
  id: string;
  url: string;
  thumbnail_url?: string | null;
  /** Responsive WebP variants keyed by width tier ("320" | "720" | "1080"). */
  variants?: PhotoVariants;
  /** Tiny WebP data URI for blur-up while loading. */
  placeholder?: string | null;
  label: string;
  is_primary: boolean;
  sort_order: number;
  width: number | null;
  height: number | null;
  is_locked?: boolean;
  has_reversible_original?: boolean;
  original_expires_at?: string | null;
  cleanup_status?: string;
  cleaned_at?: string | null;
  created_at: string;
}

export interface WantListMatch {
  want_list_id: string;
  customer_id: string;
  customer_name: string;
  customer_phone: string;
  customer_email: string;
  max_price: string | null;
  within_budget: boolean;
  item_id: string;
  item_title: string;
  notes: string;
}

export interface CollectionItem {
  id: string;
  container_id: string | null;
  container_name: string | null;
  category: string;
  status: string;
  title: string;
  country: string;
  year: string;
  mint_or_refiner: string;
  denomination: string;
  series: string;
  quantity: number;
  metal_type: string;
  weight_value: string;
  weight_unit: string;
  purity: string;
  fine_troy_oz: string;
  melt_incomplete?: boolean;
  grading_service: string;
  cert_number: string;
  grade: string;
  numeric_grade?: string | number | null;
  photograde_user_grade?: string;
  strike_designation?: string;
  color_designation?: string;
  is_details_grade?: boolean;
  details_reason?: string;
  surface_problems?: string[];
  cac_sticker?: string;
  slab_stickers?: Array<{
    service: string;
    tier?: string;
    source?: string;
    confidence?: number;
    name?: string;
    market_impact?: string;
    comp_qualifier?: string;
  }>;
  eye_appeal_tier?: string;
  slab_generation?: string;
  slab_designation?: string;
  estimated_grade: string;
  estimated_grade_range?: string;
  estimated_grade_rationale?: string;
  grading_upside_usd?: string | null;
  ai_confidence: number | null;
  serial_number: string;
  purchase_price: string | null;
  purchase_date: string | null;
  vendor: string;
  sold_price: string | null;
  sold_date: string | null;
  melt_value_unit: string;
  market_value_unit: string;
  market_value_low?: string | null;
  market_value_high?: string | null;
  total_melt_value: string;
  total_market_value: string;
  buyback_spread_pct?: string | null;
  liquidation_value_unit?: string;
  total_liquidation_value?: string;
  display_currency?: string;
  collector_premium_total: string;
  collector_premium_pct?: number | null;
  unrealized_gain_loss: string | null;
  valuation_source: string;
  valuation_confidence?: "HIGH" | "MEDIUM" | "LOW" | string;
  collectibility_tier?: "BULLION" | "SEMI_NUMISMATIC" | "KEY_DATE_COLLECTIBLE" | "NUMISMATIC" | string;
  hold_outlook?: string;
  valuation_drivers?: string[];
  is_estimate: boolean;
  valued_at: string | null;
  mint_mark?: string;
  mintage?: number | null;
  is_key_date?: boolean;
  key_date_tier?: string;
  survival_estimate_total?: number | null;
  survival_estimate_ms65?: number | null;
  cert_population?: number | null;
  cert_population_higher?: number | null;
  transition_variant?: string;
  variety?: string;
  vam_number?: string;
  fs_number?: string;
  breen_number?: string;
  overton_number?: string;
  sheldon_number?: string;
  coneca_number?: string;
  snow_number?: string;
  attribution_status?: string;
  error_classification?: string;
  pmd_type?: string;
  static_ref_key?: string;
  error_type?: string;
  pick_number?: string;
  friedberg_number?: string;
  fancy_serial_tags?: string[];
  frb_district?: string;
  series_year?: string;
  treasurer_signature?: string;
  secretary_signature?: string;
  seal_color?: string;
  is_star_note?: boolean;
  star_note_rarity_tier?: string;
  paper_quality_designation?: string;
  goldback_state?: string;
  refiner_id?: string;
  refiner_accreditation?: string;
  assay_serial?: string;
  is_sealed_assay?: boolean;
  bar_dimensions_mm?: string;
  variety_candidates?: Array<Record<string, unknown>>;
  composition?: string;
  gross_weight_grams?: string | null;
  diameter_mm?: string | null;
  thickness_mm?: string | null;
  edge_type?: string;
  designer?: string;
  catalog_numbers?: Record<string, string>;
  specs_provenance?: Record<string, string>;
  tags: string[];
  attributes: Record<string, unknown>;
  notes: string;
  /** OWNED (default), CONSIGNED_IN, or MEMO_OUT; consigned stock is excluded from equity totals. */
  ownership_type?: "OWNED" | "CONSIGNED_IN" | "MEMO_OUT" | string;
  /** Police-hold deadline; sales are blocked (HTTP 409 HOLD_PERIOD_ACTIVE) until this passes. */
  hold_until?: string | null;
  /** Dealer want-list entries matched on intake (present on create responses). */
  want_list_matches?: WantListMatch[];
  primary_photo_url: string | null;
  primary_thumbnail_url?: string | null;
  primary_variants?: PhotoVariants;
  primary_placeholder?: string | null;
  photos: ItemPhoto[];
  intake_source?: string;
  photo_verification_status?: string;
  physically_verified?: boolean;
  physical_auth_status?: "UNCHECKED" | "UNVERIFIED" | "PASSED" | "WARNING" | "FAILED" | string;
  last_verified_at?: string | null;
  measured_weight_g?: string | null;
  measured_diameter_mm?: string | null;
  measured_thickness_mm?: string | null;
  measured_sg?: string | null;
  measured_ping_hz?: string | null;
  magnetic_response?: string;
  weight_tolerance_g?: string | null;
  specific_gravity_target?: string | null;
  ping_frequency_hz_target?: string | null;
  photo_verification_notes?: string[];
  sort_category?: string;
  sort_subcategory?: string;
  sort_override?: boolean;
  sort_updated_at?: string | null;
  taxonomy_path?: string;
  taxonomy_node_id?: string | null;
  is_graded?: boolean;
  is_card_item?: boolean;
  card_game?: string;
  set_name?: string;
  set_code?: string;
  card_number?: string;
  rarity?: string;
  card_finish?: string;
  card_edition?: string;
  language?: string;
  raw_condition?: string;
  appraisal_job_id?: string | null;
  is_locked?: boolean;
  created_at: string;
  updated_at: string;
}

export interface ValuationSourceQuote {
  value: string | null;
  low?: string | null;
  high?: string | null;
  count?: number;
  is_ask?: boolean;
  is_blended?: boolean;
  sold?: { count: number; median: string | number; low?: string | number; high?: string | number } | null;
  active_ask?: { count: number; mean: string | number; low?: string | number; high?: string | number } | null;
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
    grounded_sources?: { title: string; uri: string }[];
    errors?: Record<string, string>;
  };
  recorded_at: string;
}

export interface AppraisalJob {
  id: string;
  item_id: string;
  status: "PENDING" | "RUNNING" | "COMPLETED" | "FAILED";
  steps: Record<string, string>;
  error_message: string;
  created_at: string;
  completed_at: string | null;
  item: CollectionItem | null;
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

export interface CollectionCompletenessRow {
  set_key: string;
  name: string;
  owned: number;
  total: number;
  progress: number;
  missing: Array<{ slot_key: string; label: string }>;
  status: string;
  source?: string;
  coverage_tier?: string;
  condition_cue?: string | null;
}

export interface VaultReports {
  comparison_label: string;
  sell_comparison: Array<{
    id: string;
    title: string;
    metal_type: string;
    liquidation_vs_cost: string;
    retail_vs_cost: string;
    liquidation_vs_avg_cost?: string | null;
    retail_vs_avg_cost?: string | null;
    rank_score: string;
  }>;
  metal_allocation: Array<{ metal_type: string; fine_troy_oz: string; melt_value: string }>;
  missing_weight: Array<{ id: string; title: string; metal_type: string }>;
  premium_gaps: Array<{ id: string; title: string; gap: string; kind: string }>;
  cost_basis_gaps: Array<{ id: string; title: string }>;
  containers: Array<{ container: string; count: number; market_value: string }>;
  tax_export_path: string;
  insurance_packet_path: string;
  collection_completeness?: {
    collections: CollectionCompletenessRow[];
    started_count: number;
    unknown_set_keys: string[];
  };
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
}

export interface PortfolioSummaryParams {
  currency?: string;
  valuation_mode?: "RETAIL" | "LIQUIDATION";
}

export interface FxRates {
  base: string;
  rates: Record<string, string>;
  supported_currencies: string[];
  fetched_at: string | null;
  source: string;
  stale: boolean;
}

export interface ConstitutionalSilverResponse {
  silver_spot_usd: string | null;
  factors: Record<string, string>;
  presets: Array<{
    key: string;
    label: string;
    silver_oz_per_dollar_face: string;
    purity: string;
    country: string;
    title: string;
    x_face: string | null;
  }>;
}

export type AlertMetric =
  | "SPOT_XAU"
  | "SPOT_XAG"
  | "SPOT_XPT"
  | "SPOT_XPD"
  | "SPOT_XCU"
  | "GSR"
  | "PORTFOLIO_VALUE";
export type AlertOperator = "GT" | "LT" | "CROSSES_ABOVE" | "CROSSES_BELOW";
export type AlertChannel = "PUSH" | "EMAIL" | "WEBHOOK";

export interface AlertRule {
  id: string;
  workspace_id: string;
  name: string;
  metric: AlertMetric;
  operator: AlertOperator;
  threshold: string;
  currency: string;
  channels: AlertChannel[];
  webhook_url: string;
  webhook_format: "GENERIC" | "DISCORD" | "TELEGRAM";
  cooldown_minutes: number;
  is_active: boolean;
  last_triggered_at: string | null;
  created_at: string;
}

export interface AlertRuleInput {
  name?: string;
  metric: AlertMetric;
  operator: AlertOperator;
  threshold: string | number;
  currency?: string;
  channels: AlertChannel[];
  webhook_url?: string;
  webhook_format?: "GENERIC" | "DISCORD" | "TELEGRAM";
  cooldown_minutes?: number;
  is_active?: boolean;
}

export interface AlertDelivery {
  id: string;
  channel: AlertChannel;
  status: "SENT" | "FAILED" | "SKIPPED";
  detail: string;
  observed_value: string | null;
  created_at: string;
}

export type TaxMethod = "FIFO" | "LIFO" | "SPECIFIC_ID";
export type TaxTerm = "SHORT" | "LONG" | "UNKNOWN_TERM";

export interface TaxLot {
  id: string;
  item_id: string;
  item_title: string;
  quantity_acquired: number;
  quantity_remaining: number;
  unit_cost: string;
  fees: string;
  total_basis: string;
  remaining_basis: string;
  acquired_date: string | null;
  receipt_reference: string;
  serial_note: string;
  basis_unknown: boolean;
  created_at: string;
}

export interface TaxDisposeInput {
  item_id: string;
  quantity: number;
  unit_price: number | string;
  fees?: number | string;
  method: TaxMethod;
  disposed_date?: string;
  allocations?: { lot_id: string; quantity: number }[];
  notes?: string;
  simulate?: boolean;
}

export interface TaxAllocation {
  lot_id: string | null;
  quantity: number;
  acquired_date: string | null;
  proceeds: string;
  selling_fees: string;
  cost_basis: string;
  gain_loss: string;
  holding_days: number | null;
  term: TaxTerm;
  is_collectible_28: boolean;
}

export interface TaxDisposeResult {
  simulated: boolean;
  disposition_id: string | null;
  item_id: string;
  method: TaxMethod;
  quantity: number;
  gross_proceeds: string;
  selling_fees: string;
  disposed_date: string;
  realized_gain: string;
  remaining_quantity: number;
  item_status: string;
  allocations: TaxAllocation[];
  form_1099b_notice: string | null;
  disclaimer: string;
}

export interface TaxBucket {
  proceeds: string;
  cost_basis: string;
  gain_loss: string;
  count: number;
}

export interface TaxSnapshotSummary {
  id: string;
  year: number;
  snapshot_at: string;
  item_count: number;
  total_quantity: number;
  total_cost_basis: string;
  total_market_value: string;
  total_melt_value: string;
}

export interface TaxDispositionRow {
  id: string;
  description: string;
  method: TaxMethod;
  quantity: number;
  disposed_date: string;
  gross_proceeds: string;
  selling_fees: string;
  realized_gain: string;
  allocations: TaxAllocation[];
}

export interface TaxSummary {
  year: number;
  marginal_rate: string;
  niit_enabled: boolean;
  short_term: TaxBucket;
  long_term: TaxBucket;
  unknown_term: TaxBucket;
  total_gain_loss: string;
  estimated_tax: {
    taxable_short_gain: string;
    taxable_long_gain: string;
    short_term_tax: string;
    long_term_tax: string;
    niit: string;
    total: string;
  };
  basis_unknown_rows: number;
  disclaimer: string;
  dispositions: TaxDispositionRow[];
  snapshots: TaxSnapshotSummary[];
  available_years: number[];
  export_allowed: boolean;
}

export interface RegistryTemplate {
  id: string;
  slug: string;
  name: string;
  category: "COIN" | "PAPER" | "CARD";
  subcategory?: string;
  description: string;
  is_official: boolean;
  slot_count: number;
  key_date_count?: number;
}

export interface RegistrySlotItem {
  id: string | null;
  title: string;
  year: string;
  mint_mark: string;
  grading_service: string;
  grade: string;
  is_slab: boolean;
  is_raw: boolean;
  badges: string[];
  thumbnail_url: string | null;
}

export interface RegistrySlot {
  position: number;
  label: string;
  weight: number;
  is_key_date: boolean;
  slot_tier?: string;
  status: "OWNED" | "MISSING";
  manual_override: boolean;
  item: RegistrySlotItem | null;
  grade_points: number;
  bonus: number;
  slot_score: number;
  score_label: string;
  has_grade: boolean;
  market_value: string | null;
}

export interface RegistrySummary {
  total_slots: number;
  owned_slots: number;
  missing_slots: number;
  completion_pct: number;
  average_grade: number;
  total_score: number;
  grading_services: Record<string, number>;
}

export interface RegistryAlbum {
  id: string;
  name: string;
  template_id: string | null;
  template_slug: string | null;
  category: string | null;
  is_custom: boolean;
  summary: RegistrySummary;
  created_at: string;
}

export interface RegistryAlbumDetail extends RegistryAlbum {
  slots: RegistrySlot[];
}

export interface CustomSlotInput {
  label: string;
  match_criteria?: Record<string, unknown>;
  weight?: number;
  is_key_date?: boolean;
}

export interface CreateAlbumInput {
  name?: string;
  template_id?: string;
  custom_slots?: CustomSlotInput[];
  auto_match?: boolean;
}

export interface SlotCandidate {
  item: RegistrySlotItem;
  specificity: number;
  grade_points: number;
}

export interface WhatIfInput {
  slot_position?: number | null;
  title?: string;
  year?: string;
  mint_mark?: string;
  denomination?: string;
  grading_service?: string;
  grade?: string;
  cac?: boolean;
  epq?: boolean;
  cost?: string | number;
  sell_replaced?: boolean;
}

export interface WhatIfResult {
  slot_position: number;
  slot_label: string;
  replaces_item_id: string | null;
  is_upgrade: boolean;
  is_new_slot: boolean;
  improves_set: boolean;
  current: RegistrySummary;
  projected: RegistrySummary;
  score_delta: number;
  completion_delta: number;
  average_grade_delta: number;
  grade_gain: number;
  candidate_score_label: string;
  cost: string;
  credit: string;
  net_cost_delta: string;
  persisted: boolean;
}

export interface WantListItem {
  id: string;
  title_query: string;
  max_price: string | null;
  min_grade: string;
  grading_service: string;
  auto_alert: boolean;
  source_album_id: string | null;
  source_position: number | null;
  notes: string;
  is_fulfilled: boolean;
  last_checked_at: string | null;
  last_alert_at: string | null;
  last_match_title: string;
  last_match_price: string | null;
  last_match_url: string;
  created_at: string;
}

export interface WantListInput {
  title_query: string;
  max_price?: string | number | null;
  min_grade?: string;
  grading_service?: string;
  auto_alert?: boolean;
  notes?: string;
}

export interface TradeListItem {
  id: string;
  title: string;
  year: string;
  mint_mark: string;
  grading_service: string;
  grade: string;
  status: string;
  quantity: number;
  estimated_value: string | null;
}

export interface TradeListExport {
  format: "csv" | "text";
  filename: string;
  content_type: string;
  content: string;
}

export interface PortfolioSummary {
  total_items: number;
  unique_entries: number;
  currency?: string;
  valuation_mode?: "RETAIL" | "LIQUIDATION";
  valuation_label?: string;
  fx_rate?: string;
  fx_stale?: boolean;
  fx_fetched_at?: string | null;
  total_retail_value?: string;
  total_liquidation_value?: string;
  total_market_value: string;
  total_melt_value: string;
  total_cost_basis: string;
  unrealized_pnl: string;
  realized_pnl: string;
  gold_silver_ratio: string | null;
  spot_prices: Record<string, string>;
  metal_breakdown: Array<{
    metal_type: string;
    fine_troy_oz: string;
    melt_value: string;
    market_value: string;
    avg_cost_per_troy_oz: string | null;
  }>;
  category_breakdown: Array<{
    category: string;
    count: number;
    market_value: string;
  }>;
  top_valuable_items: CollectionItem[];
}

export type HistoryRange = "1M" | "3M" | "1Y" | "ALL";

export interface PortfolioHistoryPoint {
  date: string;
  total_market_value: string | null;
  total_melt_value: string | null;
  total_cost_basis: string | null;
  numismatic_premium_value: string | null;
  gsr: string | null;
  /** True for synthetic cost-basis-only points that predate snapshot tracking. */
  is_baseline: boolean;
}

export interface WeightedAvgCostRow {
  metal_type: string;
  fine_troy_oz: string;
  costed_fine_troy_oz: string;
  cost_basis: string;
  avg_cost_per_troy_oz: string | null;
  coverage_pct: string;
  partial_coverage: boolean;
  uncosted_items: number;
}

export interface PortfolioHistory {
  range: HistoryRange;
  points: PortfolioHistoryPoint[];
  point_count: number;
  raw_point_count: number;
  tracking_started: string | null;
  has_baseline: boolean;
  weighted_avg_cost: WeightedAvgCostRow[];
}

export type AllocationBucket =
  | "GOLD"
  | "SILVER"
  | "PLATINUM"
  | "PALLADIUM"
  | "COPPER"
  | "NUMISMATIC";

export interface AllocationRow {
  bucket: AllocationBucket;
  current_value: string;
  current_pct: string;
  current_fine_troy_oz: string | null;
  target_pct: string;
  target_value: string;
  drift_pct: string;
  drift_value: string;
  drift_fine_troy_oz: string | null;
  action: "ADD" | "REDUCE" | "HOLD";
}

export interface AllocationPlan {
  total_value: string;
  has_targets: boolean;
  rows: AllocationRow[];
  targets: Record<AllocationBucket, string>;
  buckets: AllocationBucket[];
}

export interface GsrSwapInput {
  from_metal: string;
  to_metal: string;
  oz_to_swap: string;
  dealer_buy_spread_pct: string;
  dealer_sell_spread_pct: string;
}

export interface GsrSwapResult {
  from_metal: string;
  to_metal: string;
  oz_to_swap: string;
  from_spot: string;
  to_spot: string;
  current_gsr: string | null;
  proceeds_usd: string;
  ideal_to_oz: string;
  net_to_oz: string;
  spread_loss_to_oz: string;
  spread_loss_usd: string;
  breakeven_price_ratio: string;
  breakeven_gsr: string | null;
  breakeven_gsr_direction: "AT_OR_ABOVE" | "AT_OR_BELOW" | null;
  held_fine_troy_oz: string;
  exceeds_holdings: boolean;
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

export interface CredentialStatus {
  provider: string;
  label: string;
  is_configured: boolean;
  masked_hint: string;
  updated_at: string | null;
  is_inherited?: boolean;
  inherited_from_workspace_name?: string | null;
}

export interface VisionCandidate {
  category: string;
  title: string;
  country: string;
  year: string;
  mint_or_refiner: string;
  denomination: string;
  series: string;
  metal_type: string;
  weight_value: number;
  weight_unit: string;
  purity: number;
  grading_service: string;
  cert_number: string;
  grade: string;
  numeric_grade?: string | number | null;
  photograde_user_grade?: string;
  strike_designation?: string;
  color_designation?: string;
  is_details_grade?: boolean;
  details_reason?: string;
  surface_problems?: string[];
  cac_sticker?: string;
  slab_stickers?: Array<{
    service: string;
    tier?: string;
    source?: string;
    confidence?: number;
    name?: string;
    market_impact?: string;
    comp_qualifier?: string;
  }>;
  eye_appeal_tier?: string;
  slab_generation?: string;
  slab_designation?: string;
  estimated_grade: string;
  serial_number: string;
  card_game?: string;
  set_name?: string;
  set_code?: string;
  card_number?: string;
  rarity?: string;
  card_finish?: string;
  card_edition?: string;
  language?: string;
  raw_condition?: string;
  estimated_value_usd: number;
  ai_confidence: number;
  notes: string;
  taxonomy_path?: string;
  taxonomy_path_grounded?: boolean;
  field_confidences?: Record<string, number>;
  mint_mark?: string;
  mintage?: number | null;
  is_key_date?: boolean;
  composition?: string;
  diameter_mm?: number | string | null;
  thickness_mm?: number | string | null;
  edge_type?: string;
  designer?: string;
  variety?: string;
  variety_candidates?: Array<Record<string, unknown>>;
  spot_checks?: SpotCheckItem[];
  friedberg_number?: string;
  pick_number?: string;
  fancy_serial_tags?: string[];
  vam_number?: string;
  fs_number?: string;
  breen_number?: string;
  overton_number?: string;
  sheldon_number?: string;
  coneca_number?: string;
  snow_number?: string;
  attribution_status?: string;
  error_classification?: string;
  pmd_type?: string;
  error_type?: string;
  catalog_numbers?: Record<string, string>;
  specs?: Record<string, unknown>;
}
export interface SpotCheckItem {
  kind: "VARIETY" | "COMPOSITION" | "AUTHENTICITY" | "KEY_DATE" | "PMD_GUARDRAIL" | "STORAGE" | "NOTE" | string;
  title: string;
  how_to_check: string[];
  pmd_check?: string;
  priority: number;
  ref_key?: string;
  key_tier?: string;
  error_type?: string;
  catalog_code?: string;
}

export interface OfflineReferenceManifest {
  version: string;
  schema_version: string;
  source_workbook_count: number;
  total_source_rows: number;
  sqlite: { file: string; sha256: string; bytes: number };
  chunks: Record<string, { file: string; sha256: string; bytes: number; row_count: number }>;
}

export interface VisionIdentifyResponse {
  job_id: string;
  provider_used: string;
  candidate: VisionCandidate;
  taxonomy_path?: string;
  field_confidences?: Record<string, number>;
  warning: string | null;
  verification_status?: "VERIFIED" | "FLAGGED" | string;
  verification_warnings?: string[];
  quota_deferred?: boolean;
  gate_decision?: "LOCAL_PASS" | "ESCALATED_TEXT_LLM" | "ESCALATED_VISION" | "DEFERRED_OFFLINE" | string;
  local_confidence?: number;
  escalation_reasons?: string[];
  recommended_shape_hint?: "coin" | "slab" | "bar" | "note" | "rect" | string;
  required_fields?: string[];
  validation_warnings?: string[];
  duplicate_match?: {
    id: string;
    title: string;
    matched_field: "cert_number" | "serial_number" | string;
    matched_value: string;
  } | null;
}

export interface DuplicateCheckPayload {
  cert_number?: string;
  serial_number?: string;
  assay_serial?: string;
  category?: string;
  title?: string;
  exclude_item_id?: string;
}

export interface DuplicateCheckResponse {
  duplicate: boolean;
  match: {
    id: string;
    title: string;
    matched_field: "cert_number" | "serial_number" | string;
    matched_value: string;
  } | null;
}

export interface ParseCodeResponse {
  parsed: {
    grading_service: string | null;
    cert_number: string;
    barcode_format: string;
    candidate_services: string[];
    verification_url: string;
    grade?: string;
  } | null;
}

export interface ApiFetchOptions extends RequestInit {
  auth?: boolean;
  workspace?: boolean;
  timeoutMs?: number;
}

function composeFetchSignal(
  callerSignal: AbortSignal | null | undefined,
  timeoutMs: number
): AbortSignal | undefined {
  const timeoutSignal =
    typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function"
      ? AbortSignal.timeout(timeoutMs)
      : undefined;
  if (callerSignal && timeoutSignal) {
    if (typeof AbortSignal.any === "function") {
      return AbortSignal.any([callerSignal, timeoutSignal]);
    }
    return callerSignal;
  }
  return callerSignal ?? timeoutSignal;
}

async function _authorizedFetch(
  path: string,
  init: ApiFetchOptions = {},
  allowStaleWorkspaceRetry = true,
  allowRefreshRetry = true
): Promise<Response> {
  const { auth = true, workspace = true, timeoutMs, signal: callerSignal, ...fetchInit } = init;
  const effectiveTimeoutMs =
    timeoutMs ?? (fetchInit.body instanceof FormData ? 120_000 : 30_000);
  const signal = composeFetchSignal(callerSignal, effectiveTimeoutMs);

  const token = auth ? getAuthToken() : null;
  const activeWorkspaceId = workspace ? getActiveWorkspaceId() : null;
  const headers = new Headers(fetchInit.headers);
  headers.set("X-Stacker-Client", "web");
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (activeWorkspaceId && !headers.has("X-Workspace-Id")) {
    headers.set("X-Workspace-Id", activeWorkspaceId);
  }
  if (!(fetchInit.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const resp = await fetch(`/api/v1${path}`, {
    ...fetchInit,
    credentials: "include",
    headers,
    signal,
  });
  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    let code: string | undefined;
    let limit_type: string | undefined;
    let current_usage: number | undefined;
    let limit: number | null | undefined;
    let current_tier: string | undefined;
    let required_tier: string | undefined;
    let reset_at: string | undefined;
    try {
      const err = await resp.json();
      detail = err.detail || err.message || detail;
      code = err.code;
      limit_type = err.limit_type;
      current_usage = err.current_usage;
      limit = err.limit;
      current_tier = err.current_tier;
      required_tier = err.required_tier;
      reset_at = err.reset_at;
    } catch {
      // ignore non-json
    }

    if (
      resp.status === 403 &&
      activeWorkspaceId &&
      (code === "WORKSPACE_ACCESS_REVOKED" || code === "WORKSPACE_NOT_FOUND")
    ) {
      setActiveWorkspaceId(null);
      if (allowStaleWorkspaceRetry && path.startsWith("/auth/me")) {
        const retryHeaders = new Headers(fetchInit.headers);
        retryHeaders.set("X-Stacker-Client", "web");
        if (token) retryHeaders.set("Authorization", `Bearer ${token}`);
        if (!(fetchInit.body instanceof FormData) && !retryHeaders.has("Content-Type")) {
          retryHeaders.set("Content-Type", "application/json");
        }
        const retryResp = await fetch(`/api/v1${path}`, {
          ...fetchInit,
          credentials: "include",
          headers: retryHeaders,
          signal: composeFetchSignal(callerSignal, effectiveTimeoutMs),
        });
        if (retryResp.ok) {
          return retryResp;
        }
      }
      authEvents.emit("workspace_revoked");
    }

    if (resp.status === 401 && auth) {
      if (allowRefreshRetry && !path.startsWith("/auth/refresh")) {
        const nextToken = await refreshAccessToken();
        if (nextToken) {
          return _authorizedFetch(path, init, allowStaleWorkspaceRetry, false);
        }
      }
      setAuthToken(null);
      setActiveWorkspaceId(null);
      authEvents.emit("unauthorized");
    }

    throw new ApiError(detail, {
      status: resp.status,
      code,
      limit_type,
      current_usage,
      limit,
      current_tier,
      required_tier,
      reset_at,
    });
  }
  return resp;
}

export async function apiFetch<T>(path: string, init: ApiFetchOptions = {}): Promise<T> {
  const resp = await _authorizedFetch(path, init);
  if (resp.status === 204 || resp.headers?.get("content-length") === "0") {
    return undefined as T;
  }
  if (typeof resp.text === "function") {
    const text = await resp.text();
    if (!text || !text.trim()) {
      return undefined as T;
    }
    try {
      return JSON.parse(text) as T;
    } catch {
      throw new ApiError("Invalid JSON response from server", { status: resp.status });
    }
  }
  return resp.json() as Promise<T>;
}

export async function apiFetchBlob(path: string, init: ApiFetchOptions = {}): Promise<Blob> {
  const resp = await _authorizedFetch(path, init);
  return resp.blob();
}

export type ShowcaseScopeType = "VAULT" | "CONTAINER" | "TAG";

export interface Showcase {
  id: string;
  slug: string;
  public_path: string;
  title: string;
  description: string;
  scope_type: ShowcaseScopeType;
  scope_id_or_tag: string;
  scope_label: string;
  is_active: boolean;
  is_live: boolean;
  show_market_value: boolean;
  show_cost_basis: boolean;
  mask_cert_numbers: boolean;
  allow_inquiries: boolean;
  expires_at: string | null;
  view_count: number;
  inquiry_count: number;
  created_at: string;
}

export interface ShowcaseInput {
  title: string;
  description?: string;
  scope_type: ShowcaseScopeType;
  scope_id_or_tag?: string;
  slug?: string | null;
  is_active?: boolean;
  show_market_value?: boolean;
  show_cost_basis?: boolean;
  mask_cert_numbers?: boolean;
  allow_inquiries?: boolean;
  expires_at?: string | null;
}

export interface PublicShowcasePhoto {
  url: string;
  thumbnail_url?: string | null;
  variants?: PhotoVariants;
  placeholder?: string | null;
  label: string;
  is_primary: boolean;
}

/** Strict public allowlist: redacted fields are absent from the payload, not blanked. */
export interface PublicShowcaseItem {
  id: string;
  title: string;
  category: string;
  status: string;
  country: string;
  year: string;
  mint_or_refiner: string;
  denomination: string;
  series: string;
  quantity: number;
  metal_type: string;
  weight_value: string;
  weight_unit: string;
  grading_service: string;
  grade: string;
  cert_number: string;
  cert_masked: boolean;
  mint_mark: string;
  variety: string;
  photos: PublicShowcasePhoto[];
  market_value_unit?: string;
  total_market_value?: string;
  purchase_price?: string | null;
  sold_price?: string | null;
}

export interface PublicShowcase {
  slug: string;
  title: string;
  description: string;
  item_count: number;
  show_market_value: boolean;
  show_cost_basis: boolean;
  mask_cert_numbers: boolean;
  allow_inquiries: boolean;
  items: PublicShowcaseItem[];
}

export interface ShowcaseInquiryInput {
  item_id?: string | null;
  name?: string;
  email: string;
  message: string;
}

export interface SessionInfo {
  id: string;
  created_at: string;
  last_used_at: string | null;
  expires_at: string;
  user_agent: string;
  ip_address: string;
  is_current: boolean;
}

export const api = {
  register: (payload: {
    email: string;
    password: string;
    display_name?: string;
    terms_accepted: boolean;
    privacy_accepted: boolean;
    plan?: string;
  }) =>
    apiFetch<{ access_token: string; user: AuthUser }>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
      auth: false,
      workspace: false,
    }),
  login: (payload: { email: string; password: string }) =>
    apiFetch<{ access_token?: string; user?: AuthUser; mfa_required?: boolean; mfa_token?: string }>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
      auth: false,
      workspace: false,
    }),
  mfaSetup: () =>
    apiFetch<{ secret: string; otpauth_uri: string }>("/auth/mfa/setup", {
      method: "POST",
    }),
  mfaEnable: (code: string) =>
    apiFetch<{ detail: string; recovery_codes: string[]; access_token: string }>("/auth/mfa/enable", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),
  mfaVerify: (payload: { mfa_token: string; code: string }) =>
    apiFetch<{ access_token: string; user: AuthUser }>("/auth/mfa/verify", {
      method: "POST",
      body: JSON.stringify(payload),
      auth: false,
      workspace: false,
    }),
  mfaDisable: (code: string) =>
    apiFetch<{ detail: string }>("/auth/mfa/disable", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),
  refresh: () =>
    apiFetch<{ access_token: string; user: AuthUser }>("/auth/refresh", {
      method: "POST",
      body: JSON.stringify({}),
      auth: false,
      workspace: false,
    }),
  logout: () =>
    apiFetch<{ detail: string }>("/auth/logout", {
      method: "POST",
      body: JSON.stringify({}),
    }),
  logoutAll: () =>
    apiFetch<{ detail: string }>("/auth/logout-all", {
      method: "POST",
    }),
  getSessions: () => apiFetch<SessionInfo[]>("/auth/sessions"),
  revokeSession: (sessionId: string) =>
    apiFetch<{ detail: string; is_current: boolean }>(
      `/auth/sessions/${encodePathSegment(sessionId)}`,
      { method: "DELETE" }
    ),
  getAuthProviders: () =>
    apiFetch<{ google_client_id: string; apple_client_id: string; passkeys_enabled: boolean }>(
      "/auth/providers"
    ),
  oauthGoogle: (payload: {
    id_token: string;
    display_name?: string;
    terms_accepted?: boolean;
    privacy_accepted?: boolean;
  }) =>
    apiFetch<{ access_token?: string; refresh_token?: string; user?: AuthUser; mfa_required?: boolean; mfa_token?: string; detail?: string }>("/auth/oauth/google", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  oauthApple: (payload: {
    id_token: string;
    display_name?: string;
    terms_accepted?: boolean;
    privacy_accepted?: boolean;
  }) =>
    apiFetch<{ access_token?: string; refresh_token?: string; user?: AuthUser; mfa_required?: boolean; mfa_token?: string; detail?: string }>("/auth/oauth/apple", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listPasskeys: () =>
    apiFetch<
      { id: string; label: string; sign_count: number; created_at: string; last_used_at: string | null }[]
    >("/auth/passkeys"),
  passkeyRegisterOptions: (label: string) =>
    apiFetch<{ challenge_id: string; options: Record<string, unknown> }>(
      "/auth/passkeys/register/options",
      { method: "POST", body: JSON.stringify({ label }) }
    ),
  passkeyRegisterVerify: (payload: {
    challenge_id: string;
    credential: unknown;
    label: string;
  }) =>
    apiFetch<{ id: string; label: string; sign_count: number; created_at: string; last_used_at: string | null }>(
      "/auth/passkeys/register/verify",
      { method: "POST", body: JSON.stringify(payload) }
    ),
  passkeyLoginOptions: (email?: string) =>
    apiFetch<{ challenge_id: string; options: Record<string, unknown> }>(
      "/auth/passkeys/login/options",
      { method: "POST", body: JSON.stringify({ email: email || "" }) }
    ),
  passkeyLoginVerify: (payload: { challenge_id: string; credential: unknown }) =>
    apiFetch<{ access_token?: string; refresh_token?: string; user?: AuthUser; mfa_required?: boolean; mfa_token?: string; detail?: string }>("/auth/passkeys/login/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deletePasskey: (passkeyId: string) =>
    apiFetch<{ detail: string }>(`/auth/passkeys/${encodePathSegment(passkeyId)}`, {
      method: "DELETE",
    }),
  dismissOnboarding: () =>
    apiFetch<AuthUser>("/auth/onboarding/dismiss", { method: "POST" }),
  clearPendingCheckout: () =>
    apiFetch<AuthUser>("/auth/pending-checkout/clear", { method: "POST" }),
  insertSampleItems: () =>
    apiFetch<{ created_count: number; item_ids: string[] }>("/catalog/items/samples", {
      method: "POST",
    }),
  deleteSampleItems: () =>
    apiFetch<{ deleted_count: number }>("/catalog/items/samples", {
      method: "DELETE",
    }),
  submitFeedback: (payload: { message: string; route?: string; reply_email?: string }) =>
    apiFetch<{ id: string; detail: string }>("/feedback", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  forgotPassword: (payload: { email: string }) =>
    apiFetch<{ detail: string }>("/auth/forgot-password", {
      method: "POST",
      body: JSON.stringify(payload),
      auth: false,
      workspace: false,
    }),
  resetPassword: (payload: { token: string; new_password: string }) =>
    apiFetch<{ detail: string }>("/auth/reset-password", {
      method: "POST",
      body: JSON.stringify(payload),
      auth: false,
      workspace: false,
    }),
  verifyEmail: (token: string) =>
    apiFetch<{ detail: string; email_verified?: boolean }>("/auth/verify-email", {
      method: "POST",
      body: JSON.stringify({ token }),
      auth: false,
      workspace: false,
    }),
  me: () => apiFetch<AuthUser>("/auth/me"),
  getWorkspaces: () => apiFetch<UserWorkspace[]>("/auth/workspaces"),
  createWorkspace: (payload: {
    name: string;
    description?: string;
    default_currency?: string;
    auto_sort_enabled?: boolean;
  }) =>
    apiFetch<UserWorkspace>("/auth/workspaces", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateWorkspace: (
    workspaceId: string,
    payload: {
      name?: string;
      description?: string;
      default_currency?: string;
      auto_sort_enabled?: boolean;
    }
  ) =>
    apiFetch<UserWorkspace>(`/auth/workspaces/${encodePathSegment(workspaceId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  setDefaultWorkspace: (workspaceId: string) =>
    apiFetch<UserWorkspace>(`/auth/workspaces/${encodePathSegment(workspaceId)}/set-default`, {
      method: "POST",
    }),
  deleteWorkspace: (workspaceId: string) =>
    apiFetch<void>(`/auth/workspaces/${encodePathSegment(workspaceId)}`, { method: "DELETE" }),
  listWorkspaceInvites: (workspaceId: string) =>
    apiFetch<WorkspaceInvitation[]>(`/auth/workspaces/${encodePathSegment(workspaceId)}/invites`),
  createWorkspaceInvite: (
    workspaceId: string,
    payload: { email: string; role: "EDITOR" | "VIEWER" }
  ) =>
    apiFetch<WorkspaceInvitation>(`/auth/workspaces/${encodePathSegment(workspaceId)}/invites`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  revokeWorkspaceInvite: (workspaceId: string, inviteId: string) =>
    apiFetch<void>(
      `/auth/workspaces/${encodePathSegment(workspaceId)}/invites/${encodePathSegment(inviteId)}`,
      {
        method: "DELETE",
      }
    ),
  listWorkspaceMembers: (workspaceId: string) =>
    apiFetch<WorkspaceMember[]>(`/auth/workspaces/${encodePathSegment(workspaceId)}/members`),
  updateWorkspaceMember: (
    workspaceId: string,
    membershipId: string,
    role: "EDITOR" | "VIEWER"
  ) =>
    apiFetch<WorkspaceMember>(
      `/auth/workspaces/${encodePathSegment(workspaceId)}/members/${encodePathSegment(membershipId)}`,
      {
        method: "PATCH",
        body: JSON.stringify({ role }),
      }
    ),
  removeWorkspaceMember: (workspaceId: string, membershipId: string) =>
    apiFetch<void>(
      `/auth/workspaces/${encodePathSegment(workspaceId)}/members/${encodePathSegment(membershipId)}`,
      {
        method: "DELETE",
      }
    ),
  leaveWorkspace: (workspaceId: string) =>
    apiFetch<void>(`/auth/workspaces/${encodePathSegment(workspaceId)}/leave`, {
      method: "POST",
    }),
  listPendingInvites: () =>
    apiFetch<WorkspaceInvitation[]>("/auth/invites/pending"),
  previewInvite: (token: string) =>
    apiFetch<InvitePreview>(`/auth/invites/${encodePathSegment(token)}`, {
      auth: false,
      workspace: false,
    }),
  acceptInvite: (token: string) =>
    apiFetch<UserWorkspace>(`/auth/invites/${encodePathSegment(token)}/accept`, {
      method: "POST",
    }),
  declineInvite: (token: string) =>
    apiFetch<void>(`/auth/invites/${encodePathSegment(token)}/decline`, {
      method: "POST",
    }),
  updateProfile: (payload: { display_name?: string; experience_mode?: string }) =>
    apiFetch<AuthUser>("/auth/me", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  changePassword: (payload: { current_password: string; new_password: string }) =>
    apiFetch<{ detail: string; access_token?: string }>("/auth/change-password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteAccount: (password: string) =>
    apiFetch<void>("/auth/me", {
      method: "DELETE",
      body: JSON.stringify({ password }),
    }),

  getVaultReports: () => apiFetch<VaultReports>("/valuation/reports"),
  getSummary: (params?: PortfolioSummaryParams) => {
    const qs = new URLSearchParams();
    if (params?.currency && params.currency !== "USD") qs.set("currency", params.currency);
    if (params?.valuation_mode && params.valuation_mode !== "RETAIL") {
      qs.set("valuation_mode", params.valuation_mode);
    }
    const suffix = qs.toString();
    return apiFetch<PortfolioSummary>(`/analytics/summary${suffix ? `?${suffix}` : ""}`);
  },
  getValuationHistory: (range: HistoryRange = "1M") =>
    apiFetch<PortfolioHistory>(`/valuation/history?range=${encodeURIComponent(range)}`),
  getAllocationPlan: () => apiFetch<AllocationPlan>("/valuation/allocation-targets"),
  saveAllocationTargets: (targets: Record<string, string>) =>
    apiFetch<AllocationPlan>("/valuation/allocation-targets", {
      method: "PUT",
      body: JSON.stringify({ targets }),
    }),
  simulateGsrSwap: (payload: GsrSwapInput) =>
    apiFetch<GsrSwapResult>("/valuation/gsr-swap-simulate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getFxRates: () => apiFetch<FxRates>("/valuation/fx"),
  getConstitutionalSilver: () =>
    apiFetch<ConstitutionalSilverResponse>("/valuation/constitutional-silver"),
  listAlertRules: () => apiFetch<AlertRule[]>("/alerts/rules"),
  createAlertRule: (payload: AlertRuleInput) =>
    apiFetch<AlertRule>("/alerts/rules", { method: "POST", body: JSON.stringify(payload) }),
  updateAlertRule: (id: string, payload: Partial<AlertRuleInput>) =>
    apiFetch<AlertRule>(`/alerts/rules/${encodePathSegment(id)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteAlertRule: (id: string) =>
    apiFetch<void>(`/alerts/rules/${encodePathSegment(id)}`, { method: "DELETE" }),
  listAlertDeliveries: (id: string) =>
    apiFetch<AlertDelivery[]>(`/alerts/rules/${encodePathSegment(id)}/deliveries`),
  getPushPublicKey: () =>
    apiFetch<{ public_key: string; enabled: boolean }>("/alerts/push-public-key"),
  pushSubscribe: (payload: { endpoint: string; p256dh: string; auth: string; user_agent?: string }) =>
    apiFetch<{ id: string; endpoint: string }>("/alerts/push-subscribe", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  pushUnsubscribe: (endpoint: string) =>
    apiFetch<void>("/alerts/push-subscribe", {
      method: "DELETE",
      body: JSON.stringify({ endpoint }),
    }),
  listTaxLots: (params: { itemId?: string; includeEmpty?: boolean } = {}) => {
    const qs = new URLSearchParams();
    if (params.itemId) qs.set("item_id", params.itemId);
    if (params.includeEmpty) qs.set("include_empty", "true");
    const suffix = qs.toString();
    return apiFetch<TaxLot[]>(`/tax/lots${suffix ? `?${suffix}` : ""}`);
  },
  disposeTaxItem: (payload: TaxDisposeInput) =>
    apiFetch<TaxDisposeResult>("/tax/dispose", { method: "POST", body: JSON.stringify(payload) }),
  getTaxSummary: (params: { year: number; marginalRate?: number; niit?: boolean }) => {
    const qs = new URLSearchParams({ year: String(params.year) });
    if (params.marginalRate !== undefined) qs.set("marginal_rate", String(params.marginalRate));
    if (params.niit) qs.set("niit", "true");
    return apiFetch<TaxSummary>(`/tax/summary?${qs.toString()}`);
  },
  exportForm8949: (params: { year: number; format: "csv" | "pdf"; marginalRate?: number; niit?: boolean }) => {
    const qs = new URLSearchParams({ year: String(params.year), format: params.format });
    if (params.marginalRate !== undefined) qs.set("marginal_rate", String(params.marginalRate));
    if (params.niit) qs.set("niit", "true");
    return apiFetchBlob(`/tax/form-8949/export?${qs.toString()}`);
  },
  listRegistryTemplates: () => apiFetch<RegistryTemplate[]>("/registry/templates"),
  listRegistryTemplateSuggestions: () =>
    apiFetch<
      Array<{
        template_id: string;
        slug: string;
        name: string;
        category: string;
        subcategory: string;
        description: string;
        matched_count: number;
        slot_count: number;
        completion_pct: number;
        sample_titles: string[];
      }>
    >("/registry/templates/suggestions"),
  listAlbums: () => apiFetch<RegistryAlbum[]>("/registry/sets/"),
  getAlbum: (id: string) => apiFetch<RegistryAlbumDetail>(`/registry/sets/${encodePathSegment(id)}`),
  createAlbum: (payload: CreateAlbumInput) =>
    apiFetch<RegistryAlbumDetail>("/registry/sets/", { method: "POST", body: JSON.stringify(payload) }),
  deleteAlbum: (id: string) =>
    apiFetch<void>(`/registry/sets/${encodePathSegment(id)}`, { method: "DELETE" }),
  autoMatchAlbum: (id: string) =>
    apiFetch<RegistryAlbumDetail>(`/registry/sets/${encodePathSegment(id)}/auto-match`, { method: "POST" }),
  assignAlbumSlot: (id: string, position: number, itemId: string | null) =>
    apiFetch<RegistryAlbumDetail>(`/registry/sets/${encodePathSegment(id)}/slots/${position}`, {
      method: "PUT",
      body: JSON.stringify({ item_id: itemId }),
    }),
  listSlotCandidates: (id: string, position: number) =>
    apiFetch<SlotCandidate[]>(`/registry/sets/${encodePathSegment(id)}/slots/${position}/candidates`),
  whatIfAlbum: (id: string, payload: WhatIfInput) =>
    apiFetch<WhatIfResult>(`/registry/sets/${encodePathSegment(id)}/what-if`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listWantItems: (params: Record<string, string> = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== "" && v !== undefined)
    ).toString();
    return apiFetch<WantListItem[]>(`/wantlist/${qs ? `?${qs}` : ""}`);
  },
  createWantItem: (payload: WantListInput) =>
    apiFetch<WantListItem>("/wantlist/", { method: "POST", body: JSON.stringify(payload) }),
  updateWantItem: (id: string, payload: Partial<WantListInput> & { is_fulfilled?: boolean }) =>
    apiFetch<WantListItem>(`/wantlist/${encodePathSegment(id)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteWantItem: (id: string) =>
    apiFetch<void>(`/wantlist/${encodePathSegment(id)}`, { method: "DELETE" }),
  addMissingSlotsToWantList: (albumId: string) =>
    apiFetch<{ created: number; skipped: number; items: WantListItem[] }>("/wantlist/add-missing-slots", {
      method: "POST",
      body: JSON.stringify({ album_id: albumId }),
    }),
  getTradeList: () => apiFetch<TradeListItem[]>("/wantlist/trade-list"),
  exportTradeList: (format: "csv" | "text") =>
    apiFetch<TradeListExport>(`/wantlist/trade-list/export?format=${format}`),
  refreshSpots: () => apiFetch<Record<string, string>>("/valuation/spots/refresh", { method: "POST" }),

  getItems: (params: Record<string, string> = {}, signal?: AbortSignal) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== "" && v !== undefined)
    ).toString();
    return apiFetch<CollectionItem[]>(`/catalog/items${qs ? `?${qs}` : ""}`, { signal });
  },
  getItemsPage: (params: Record<string, string> = {}, signal?: AbortSignal) => {
    const qs = new URLSearchParams(
      Object.entries({ ...params, paginated: "true" }).filter(
        ([, v]) => v !== "" && v !== undefined
      )
    ).toString();
    return apiFetch<{
      items: CollectionItem[];
      total_count: number;
      limit: number;
      offset: number;
      next_offset: number | null;
      has_more: boolean;
    }>(`/catalog/items${qs ? `?${qs}` : ""}`, { signal });
  },
  getPresets: () => apiFetch<Array<Record<string, unknown>>>("/catalog/items/presets"),
  getItem: (id: string) => apiFetch<CollectionItem>(`/catalog/items/${encodePathSegment(id)}`),
  createItem: (payload: Record<string, unknown>) =>
    apiFetch<CollectionItem>("/catalog/items", { method: "POST", body: JSON.stringify(payload) }),
  updateItem: (id: string, payload: Record<string, unknown>) =>
    apiFetch<CollectionItem>(`/catalog/items/${encodePathSegment(id)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  duplicateItem: (id: string) =>
    apiFetch<CollectionItem>(`/catalog/items/${encodePathSegment(id)}/duplicate`, { method: "POST" }),
  deleteItem: (id: string) =>
    apiFetch<void>(`/catalog/items/${encodePathSegment(id)}`, { method: "DELETE" }),
  exportCsv: () => apiFetchBlob("/catalog/items/export/csv"),
  exportJson: () => apiFetchBlob("/catalog/items/export/json"),
  exportInsuranceReport: () => apiFetchBlob("/catalog/items/export/insurance-report"),
  resortCollection: () =>
    apiFetch<{ queued_count: number }>("/catalog/items/resort", { method: "POST" }),
  bulkDeleteItems: (itemIds: string[]) =>
    apiFetch<{ deleted_count: number }>("/catalog/items/bulk-delete", {
      method: "POST",
      body: JSON.stringify({ item_ids: itemIds }),
    }),
  bulkUpdateItems: (payload: {
    item_ids: string[];
    category?: string;
    status?: string;
    container_id?: string | null;
    clear_container?: boolean;
    metal_type?: string;
    grading_service?: string;
    clear_slab?: boolean;
    add_tags?: string[];
    remove_tags?: string[];
  }) =>
    apiFetch<{ updated_count: number }>("/catalog/items/bulk-update", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  uploadPhoto: (
    itemId: string,
    file: File,
    label = "OBVERSE",
    isPrimary = false,
    options: {
      autoCrop?: boolean;
      removeBackground?: boolean;
      cleanCutout?: boolean;
      shapeHint?: string;
      replacePhotoId?: string;
      idempotencyKey?: string;
    } = {}
  ) => {
    const form = new FormData();
    form.append("file", file);
    form.append("label", label);
    form.append("is_primary", String(isPrimary));
    // Server-side edge-detect crop. Disable when the client already cropped or the
    // user explicitly kept/edited the framing, so we never second-guess them.
    form.append("auto_crop", String(options.autoCrop ?? true));
    if (options.removeBackground !== undefined) {
      form.append("remove_background", String(options.removeBackground));
    }
    if (options.cleanCutout !== undefined) {
      form.append("clean_cutout", String(options.cleanCutout));
    }
    if (options.shapeHint) {
      form.append("shape_hint", options.shapeHint);
    }
    if (options.replacePhotoId) {
      form.append("replace_photo_id", options.replacePhotoId);
    }
    // One key per logical upload: retries after a dropped connection return the first result
    // instead of creating a duplicate photo.
    const idempotencyKey = options.idempotencyKey || newIdempotencyKey();
    return withUploadRetry(() =>
      apiFetch<ItemPhoto>(`/catalog/items/${encodePathSegment(itemId)}/photos`, {
        method: "POST",
        body: form,
        headers: { "Idempotency-Key": idempotencyKey },
      })
    );
  },
  checkDuplicate: (payload: DuplicateCheckPayload) =>
    apiFetch<DuplicateCheckResponse>("/catalog/items/check-duplicate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  parseCode: (rawCode: string, contextHint = "") =>
    apiFetch<ParseCodeResponse>("/vision/parse-code", {
      method: "POST",
      body: JSON.stringify({ raw_code: rawCode, context_hint: contextHint }),
    }),
  getVerificationProfiles: () =>
    apiFetch<{ schema_version: string; profiles: Array<Record<string, unknown>>; alloy_sg?: Record<string, unknown> }>(
      "/catalog/reference/verification-profiles"
    ),
  rotatePhoto: (itemId: string, photoId: string, degrees: number = 90) =>
    apiFetch<ItemPhoto>(
      `/catalog/items/${encodePathSegment(itemId)}/photos/${encodePathSegment(photoId)}/rotate`,
      {
        method: "POST",
        body: JSON.stringify({ degrees }),
      }
    ),
  togglePhotoLock: (itemId: string, photoId: string, isLocked: boolean) =>
    apiFetch<ItemPhoto>(
      `/catalog/items/${encodePathSegment(itemId)}/photos/${encodePathSegment(photoId)}`,
      {
        method: "PATCH",
        body: JSON.stringify({ is_locked: isLocked }),
      }
    ),
  revertPhoto: (itemId: string, photoId: string) =>
    apiFetch<ItemPhoto>(
      `/catalog/items/${encodePathSegment(itemId)}/photos/${encodePathSegment(photoId)}/revert`,
      { method: "POST" }
    ),
  setPrimaryPhoto: (itemId: string, photoId: string) =>
    apiFetch<ItemPhoto>(
      `/catalog/items/${encodePathSegment(itemId)}/photos/${encodePathSegment(photoId)}/primary`,
      { method: "PATCH" }
    ),
  deletePhoto: (itemId: string, photoId: string) =>
    apiFetch<void>(
      `/catalog/items/${encodePathSegment(itemId)}/photos/${encodePathSegment(photoId)}`,
      { method: "DELETE" }
    ),

  appraiseItem: (id: string) =>
    apiFetch<AppraisalJob>(`/valuation/items/${encodePathSegment(id)}/appraise`, { method: "POST" }),
  getAppraisalJob: (jobId: string) =>
    apiFetch<AppraisalJob>(`/valuation/jobs/${encodePathSegment(jobId)}`),
  getItemValuations: (itemId: string) =>
    apiFetch<ValuationHistoryEntry[]>(`/valuation/items/${encodePathSegment(itemId)}/valuations`),
  getCertUrl: (id: string) =>
    apiFetch<{ grading_service: string; cert_number: string; url: string | null }>(
      `/valuation/items/${encodePathSegment(id)}/cert-url`
    ),

  getContainers: () => apiFetch<ContainerNode[]>("/catalog/containers"),
  createContainer: (payload: {
    name: string;
    container_type: string;
    parent_id?: string | null;
    location_notes?: string;
  }) =>
    apiFetch<ContainerNode>("/catalog/containers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateContainer: (
    id: string,
    payload: {
      name: string;
      container_type: string;
      parent_id?: string | null;
      location_notes?: string;
    }
  ) =>
    apiFetch<ContainerNode>(`/catalog/containers/${encodePathSegment(id)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteContainer: (id: string) =>
    apiFetch<void>(`/catalog/containers/${encodePathSegment(id)}`, { method: "DELETE" }),

  convertImageToJpeg: async (file: File | Blob, filename = "photo.jpg"): Promise<File> => {
    const form = new FormData();
    const rawName = "name" in file && typeof file.name === "string" ? file.name : filename;
    const uploadFile =
      file instanceof File ? file : new File([file], rawName, { type: file.type || "image/heic" });
    form.append("file", uploadFile);
    const blob = await apiFetchBlob("/vision/convert-image", { method: "POST", body: form });
    const baseName = rawName.replace(/\.[^.]+$/, "") || "photo";
    return new File([blob], `${baseName}.jpg`, { type: "image/jpeg" });
  },

  identifyImages: (
    files: File[],
    barcodeHint?: string,
    intakeMode: "camera" | "upload" = "camera",
    identifyMode: "full" | "fast_local" = "full",
    options?: { forceVisionAi?: boolean; allowAiEscalation?: boolean; ocrTextHint?: string }
  ) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    if (barcodeHint) form.append("barcode_hint", barcodeHint);
    const trimmedOcr = options?.ocrTextHint?.trim();
    if (trimmedOcr) {
      form.append("ocr_text_hint", trimmedOcr.slice(0, 4000));
    }
    form.append("intake_mode", intakeMode);
    if (identifyMode !== "full") {
      form.append("identify_mode", identifyMode);
    }
    if (options?.forceVisionAi) {
      form.append("force_vision_ai", "true");
    }
    if (options?.allowAiEscalation === false) {
      form.append("allow_ai_escalation", "false");
    }
    return apiFetch<VisionIdentifyResponse>("/vision/identify", { method: "POST", body: form });
  },

  importCsv: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiFetch<{ created_count: number; errors: Array<{ row: number; error: string }> }>(
      "/catalog/items/import/csv",
      { method: "POST", body: form }
    );
  },

  previewCsvImport: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiFetch<CsvImportPreview>("/catalog/items/import/preview", {
      method: "POST",
      body: form,
    });
  },

  importMappedCsv: (
    file: File,
    mapping: Record<string, string>,
    importPhotos: boolean
  ) => {
    const form = new FormData();
    form.append("file", file);
    form.append("mapping", JSON.stringify(mapping));
    form.append("import_photos", importPhotos ? "true" : "false");
    return apiFetch<MappedCsvImportResult>("/catalog/items/import/mapped", {
      method: "POST",
      body: form,
    });
  },

  getWorkspaceSettings: () => apiFetch<WorkspaceSettings>("/settings/workspace"),
  updateWorkspaceSettings: (payload: {
    name?: string;
    description?: string;
    default_currency?: string;
    auto_sort_enabled?: boolean;
    collection_completeness_report_enabled?: boolean;
    buyback_spreads?: Record<string, string | number>;
  }) =>
    apiFetch<WorkspaceSettings>("/settings/workspace", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  getCredentials: () => apiFetch<CredentialStatus[]>("/settings/credentials"),
  upsertCredential: (provider: string, value: string) =>
    apiFetch<CredentialStatus>(`/settings/credentials/${encodePathSegment(provider)}`, {
      method: "PUT",
      body: JSON.stringify({ value }),
    }),
  deleteCredential: (provider: string) =>
    apiFetch<void>(`/settings/credentials/${encodePathSegment(provider)}`, { method: "DELETE" }),

  adminOverview: () => apiFetch<AdminOverview>("/admin/overview"),
  adminUsers: (params?: { q?: string; status?: string }) => {
    const qs = new URLSearchParams();
    if (params?.q) qs.set("q", params.q);
    if (params?.status && params.status !== "all") qs.set("status", params.status);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<AdminUserRecord[]>(`/admin/users${suffix}`);
  },
  adminUpdateUser: (
    userId: string,
    payload: { is_active?: boolean; is_staff?: boolean; display_name?: string }
  ) =>
    apiFetch<AdminUserRecord>(`/admin/users/${encodePathSegment(userId)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  adminSendPasswordReset: (userId: string) =>
    apiFetch<{ detail: string }>(`/admin/users/${encodePathSegment(userId)}/send-password-reset`, {
      method: "POST",
    }),
  adminWorkspaces: (q?: string) => {
    const suffix = q ? `?q=${encodeURIComponent(q)}` : "";
    return apiFetch<AdminWorkspaceRecord[]>(`/admin/workspaces${suffix}`);
  },
  adminBillingSettings: () =>
    apiFetch<AdminBillingSettingsResponse>("/admin/settings/billing"),
  adminUpsertBillingSetting: (settingKey: string, value: string) =>
    apiFetch<AdminBillingSettingsResponse>(
      `/admin/settings/billing/${encodePathSegment(settingKey)}`,
      {
        method: "PUT",
        body: JSON.stringify({ value }),
      }
    ),
  adminDeleteBillingSetting: (settingKey: string) =>
    apiFetch<AdminBillingSettingsResponse>(
      `/admin/settings/billing/${encodePathSegment(settingKey)}`,
      {
        method: "DELETE",
      }
    ),
  getPlans: () => apiFetch<PlanInfo[]>("/billing/plans"),
  getBillingStatus: () => apiFetch<BillingStatus>("/billing/status"),
  createCheckoutSession: (payload: {
    tier: "PLUS" | "UNLIMITED" | "DEALER_PRO";
    billing_interval?: BillingIntervalCode;
  }) =>
    apiFetch<{ url: string; session_id: string }>("/billing/checkout", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  createPortalSession: () =>
    apiFetch<{ url: string }>("/billing/portal", {
      method: "POST",
    }),
  adminUpdateUserSubscription: (
    userId: string,
    payload: {
      tier?: string;
      clear_override?: boolean;
      admin_notes?: string;
    }
  ) =>
    apiFetch<AdminUserRecord>(`/admin/users/${encodePathSegment(userId)}/subscription`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  lookupReference: (q: string, opts?: { category?: string; year?: string }) => {
    const params = new URLSearchParams({ q });
    if (opts?.category) params.set("category", opts.category);
    if (opts?.year) params.set("year", opts.year);
    return apiFetch<any>(`/catalog/reference/lookup?${params.toString()}`);
  },
  analyzeSerial: (serial_number: string) =>
    apiFetch<any>("/catalog/reference/analyze-serial", {
      method: "POST",
      body: JSON.stringify({ serial_number }),
    }),
  getReferenceStorageFit: (params?: {
    item_type?: string;
    diameter_mm?: number;
    thickness_mm?: number;
    point_thickness?: number;
  }) => {
    const sp = new URLSearchParams();
    if (params?.item_type) sp.set("item_type", params.item_type);
    if (params?.diameter_mm !== undefined) sp.set("diameter_mm", String(params.diameter_mm));
    if (params?.thickness_mm !== undefined) sp.set("thickness_mm", String(params.thickness_mm));
    if (params?.point_thickness !== undefined) sp.set("point_thickness", String(params.point_thickness));
    return apiFetch<any>(`/catalog/reference/storage-fit?${sp.toString()}`);
  },
  getGradingRoi: (params: {
    raw_value: number;
    graded_value: number;
    service?: string;
    tier?: string;
  }) => {
    const sp = new URLSearchParams({
      raw_value: String(params.raw_value),
      graded_value: String(params.graded_value),
    });
    if (params.service) sp.set("service", params.service);
    if (params.tier) sp.set("tier", params.tier);
    return apiFetch<any>(`/catalog/reference/grading-roi?${sp.toString()}`);
  },
  getGlossaryTerm: (term: string) =>
    apiFetch<any>(`/catalog/reference/glossary?term=${encodeURIComponent(term)}`),
  getMarketBaselines: (params?: { kind?: string; symbol?: string }) => {
    const sp = new URLSearchParams();
    if (params?.kind) sp.set("kind", params.kind);
    if (params?.symbol) sp.set("symbol", params.symbol);
    return apiFetch<any[]>(`/catalog/reference/market-baselines?${sp.toString()}`);
  },
  getReferenceSyncStatus: () =>
    apiFetch<any[]>("/catalog/reference/sync-status"),
  getOfflineReferenceManifest: () =>
    apiFetch<OfflineReferenceManifest>("/catalog/reference/offline-manifest"),
  getOfflineReferenceChunk: (chunkName: string) =>
    apiFetch<Array<Record<string, unknown>>>(
      `/catalog/reference/offline-chunk/${encodePathSegment(chunkName)}`
    ),
  listShowcases: () => apiFetch<Showcase[]>("/catalog/showcases/"),
  createShowcase: (payload: ShowcaseInput) =>
    apiFetch<Showcase>("/catalog/showcases/", { method: "POST", body: JSON.stringify(payload) }),
  updateShowcase: (id: string, payload: Partial<Omit<ShowcaseInput, "slug">>) =>
    apiFetch<Showcase>(`/catalog/showcases/${encodePathSegment(id)}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteShowcase: (id: string) =>
    apiFetch<void>(`/catalog/showcases/${encodePathSegment(id)}`, { method: "DELETE" }),
  getPublicShowcase: (slug: string) =>
    apiFetch<PublicShowcase>(`/public/showcases/${encodePathSegment(slug)}`, {
      auth: false,
      workspace: false,
    }),
  inquirePublicShowcase: (slug: string, payload: ShowcaseInquiryInput) =>
    apiFetch<{ detail: string }>(`/public/showcases/${encodePathSegment(slug)}/inquire`, {
      method: "POST",
      auth: false,
      workspace: false,
      body: JSON.stringify(payload),
    }),
  fetchReleases: (params?: ReleaseQueryParams) => fetchReleases(params),
  fetchReleaseProducers: () => fetchReleaseProducers(),
  fetchReleaseHighlights: () => fetchReleaseHighlights(),
  triggerReleaseSync: (sourceSlug?: string) => triggerReleaseSync(sourceSlug),
};

export interface UpcomingReleaseItem {
  id: string;
  source_slug: string;
  source_name: string;
  producer_slug: string;
  producer_name: string;
  title: string;
  summary: string;
  category: string;
  metal: string;
  tags: string[];
  release_date: string | null;
  release_date_label: string;
  status: "upcoming" | "released" | "announced" | string;
  mintage_limit: string;
  issue_price: string;
  source_url: string;
  image_url: string;
  published_at: string | null;
  discovered_at: string;
}

export interface ReleaseListResponse {
  items: UpcomingReleaseItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ReleaseProducerSummary {
  producer_slug: string;
  producer_name: string;
  total_count: number;
  upcoming_count: number;
  released_count: number;
  announced_count: number;
}

export interface ReleaseHighlightsResponse {
  upcoming: UpcomingReleaseItem[];
  announced: UpcomingReleaseItem[];
  last_synced_at: string | null;
}

export interface ReleaseSyncRunResponse {
  id: string;
  triggered_by: string;
  sources_total: number;
  sources_succeeded: number;
  sources_failed: number;
  items_created: number;
  items_updated: number;
  started_at: string;
  finished_at: string | null;
}

export interface ReleaseQueryParams {
  producer?: string;
  status?: string;
  category?: string;
  search?: string;
  page?: number;
  page_size?: number;
}

export function fetchReleases(params?: ReleaseQueryParams): Promise<ReleaseListResponse> {
  const sp = new URLSearchParams();
  if (params?.producer) sp.set("producer", params.producer);
  if (params?.status) sp.set("status", params.status);
  if (params?.category) sp.set("category", params.category);
  if (params?.search) sp.set("search", params.search);
  if (params?.page) sp.set("page", String(params.page));
  if (params?.page_size) sp.set("page_size", String(params.page_size));
  const qs = sp.toString();
  return apiFetch<ReleaseListResponse>(`/releases${qs ? `?${qs}` : ""}`);
}

export function fetchReleaseProducers(): Promise<ReleaseProducerSummary[]> {
  return apiFetch<ReleaseProducerSummary[]>("/releases/producers");
}

export function fetchReleaseHighlights(): Promise<ReleaseHighlightsResponse> {
  return apiFetch<ReleaseHighlightsResponse>("/releases/highlights");
}

export function triggerReleaseSync(sourceSlug?: string): Promise<ReleaseSyncRunResponse> {
  const qs = sourceSlug ? `?source_slug=${encodeURIComponent(sourceSlug)}` : "";
  return apiFetch<ReleaseSyncRunResponse>(`/releases/sync${qs}`, { method: "POST" });
}

