import { apiFetch, encodePathSegment } from "./api";

export interface GroupBatch {
  id: string;
  title: string;
  grading_service: string;
  status: string;
  split_mode: string;
  shared_shipping_fee: string;
  shared_insurance_fee: string;
  invite_token: string;
  entry_count: number;
  shared_total: string;
}

export interface GroupEntry {
  id: string;
  title_snapshot: string;
  declared_value: string;
  grading_fee: string;
  allocated_shared_fee: string;
  is_paid: boolean;
  result_grade: string;
  result_cert_number: string;
  is_mine: boolean;
}

export const groupGradingApi = {
  listBatches: () => apiFetch<GroupBatch[]>("/group-grading/batches"),
  createBatch: (body: Record<string, unknown>) =>
    apiFetch<GroupBatch>("/group-grading/batches", { method: "POST", body: JSON.stringify(body) }),
  join: (token: string, body: { item_id: string; declared_value?: string; grading_fee?: string }) =>
    apiFetch<GroupEntry>(`/group-grading/join/${encodePathSegment(token)}`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  listEntries: (batchId: string) =>
    apiFetch<GroupEntry[]>(`/group-grading/batches/${encodePathSegment(batchId)}/entries`),
};
