import { apiFetch, apiFetchBlob, encodePathSegment } from "./api";

export interface GradingLine {
  id: string;
  item_id: string;
  item_title: string;
  declared_value: string;
  grading_fee: string;
  variety_fee: string;
  crossover_fee: string;
  allocated_batch_fee: string;
  returned_grade: string;
  returned_cert_number: string;
  status: string;
}

export interface GradingBatch {
  id: string;
  service: string;
  submission_number: string;
  tier_name: string;
  status: string;
  shipped_date: string | null;
  expected_return_date: string | null;
  shipping_fee: string;
  insurance_fee: string;
  handling_fee: string;
  notes: string;
  created_at: string;
  lines: GradingLine[];
}

export const gradingApi = {
  listBatches: () => apiFetch<GradingBatch[]>("/grading/batches"),
  createBatch: (body: Record<string, unknown>) =>
    apiFetch<GradingBatch>("/grading/batches", { method: "POST", body: JSON.stringify(body) }),
  setStatus: (
    id: string,
    status: string,
    extra?: { shipped_date?: string | null; expected_return_date?: string | null },
  ) =>
    apiFetch<GradingBatch>(`/grading/batches/${encodePathSegment(id)}/status`, {
      method: "POST",
      body: JSON.stringify({ status, ...extra }),
    }),
  updateBatch: (id: string, body: Record<string, unknown>) =>
    apiFetch<GradingBatch>(`/grading/batches/${encodePathSegment(id)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  deleteBatch: (id: string) =>
    apiFetch<{ deleted: boolean; id: string; had_returned_lines: boolean }>(
      `/grading/batches/${encodePathSegment(id)}`,
      { method: "DELETE" },
    ),
  addLine: (
    batchId: string,
    body: {
      item_id: string;
      declared_value?: string;
      grading_fee?: string;
      variety_fee?: string;
      crossover_fee?: string;
    },
  ) =>
    apiFetch<GradingBatch>(`/grading/batches/${encodePathSegment(batchId)}/lines`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  removeLine: (batchId: string, lineId: string) =>
    apiFetch<GradingBatch>(
      `/grading/batches/${encodePathSegment(batchId)}/lines/${encodePathSegment(lineId)}`,
      { method: "DELETE" },
    ),
  returnLine: (batchId: string, lineId: string, body: { returned_grade: string; returned_cert_number: string }) =>
    apiFetch<GradingBatch>(
      `/grading/batches/${encodePathSegment(batchId)}/lines/${encodePathSegment(lineId)}/return`,
      { method: "POST", body: JSON.stringify(body) }
    ),
  packingList: (id: string) => apiFetchBlob(`/grading/batches/${encodePathSegment(id)}/packing-list`),
  patchVariety: (itemId: string, body: Record<string, string>) =>
    apiFetch(`/grading/items/${encodePathSegment(itemId)}/variety`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  classifySerial: (serial: string) =>
    apiFetch<{ tags: string[] }>("/grading/classify-serial", {
      method: "POST",
      body: JSON.stringify({ serial }),
    }),
  resolveNfc: (uri: string) =>
    apiFetch<{ cert_number: string; matches: Array<{ id: string; title: string }> }>("/grading/nfc/resolve", {
      method: "POST",
      body: JSON.stringify({ uri }),
    }),
};

export function webNfcSupported(): boolean {
  return typeof window !== "undefined" && "NDEFReader" in window;
}
