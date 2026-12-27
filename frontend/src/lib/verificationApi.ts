import { apiFetch, encodePathSegment } from "./api";

export type VerificationLog = {
  id: string;
  item_id: string;
  method: string;
  passed: boolean;
  overall_status?: "PASSED" | "WARNING" | "FAILED" | string;
  notes: string;
  measured_weight_g: string | null;
  measured_diameter_mm: string | null;
  measured_thickness_mm: string | null;
  measured_sg: string | null;
  dry_weight_g?: string | null;
  wet_weight_g?: string | null;
  sg_method?: "TARED_WATER_CUP" | "SUSPENDED_WEIGHT" | string;
  magnetic_response?: string;
  resonance_hz: string | null;
  f1_hz?: string | null;
  f2_hz?: string | null;
  f3_hz?: string | null;
  reed_count_measured?: number | null;
  evaluated_tolerance_details?: Record<string, unknown>;
  sigma_reading: string;
  xrf_composition: Record<string, unknown>;
  evidence_photo_id: string | null;
  created_at: string;
};

export const verificationApi = {
  specs: (itemId: string) =>
    apiFetch<Record<string, unknown>>(`/catalog/items/${encodePathSegment(itemId)}/verification-specs`),
  list: (itemId: string) =>
    apiFetch<VerificationLog[]>(`/catalog/items/${encodePathSegment(itemId)}/verifications`),
  create: (itemId: string, body: Record<string, unknown>) =>
    apiFetch<VerificationLog>(`/catalog/items/${encodePathSegment(itemId)}/verifications`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
