import { apiFetch, encodePathSegment } from "./api";

export type VerificationLog = {
  id: string;
  item_id: string;
  method: string;
  passed: boolean;
  notes: string;
  measured_weight_g: string | null;
  measured_diameter_mm: string | null;
  measured_thickness_mm: string | null;
  measured_sg: string | null;
  resonance_hz: string | null;
  sigma_reading: string;
  xrf_composition: Record<string, unknown>;
  evidence_photo_id: string | null;
  created_at: string;
};

export const verificationApi = {
  list: (itemId: string) =>
    apiFetch<VerificationLog[]>(`/catalog/items/${encodePathSegment(itemId)}/verifications`),
  create: (itemId: string, body: Record<string, unknown>) =>
    apiFetch<VerificationLog>(`/catalog/items/${encodePathSegment(itemId)}/verifications`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};
