import { apiFetch, apiFetchBlob, encodePathSegment } from "./api";

export type Beneficiary = {
  id: string;
  name: string;
  email: string;
  waiting_period_days: number;
  is_active: boolean;
  invite_token: string;
};

export type AccessRequest = {
  id: string;
  beneficiary_id: string;
  beneficiary_name: string;
  status: string;
  requested_at: string;
  expires_at: string;
  notes: string;
};

export type ContainerTag = {
  id: string;
  container_id: string;
  label: string;
  deep_link: string;
  nfc_payload: string;
  offline_snapshot: Record<string, unknown>;
};

export type VaultEncryption = {
  enabled: boolean;
  salt_b64: string;
  wrapped_dek_b64: string;
  decoy_wrapped_dek_b64: string;
  webauthn_credential_ids: string[];
};

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const emergencyApi = {
  listBeneficiaries: () => apiFetch<Beneficiary[]>("/emergency/beneficiaries"),
  createBeneficiary: (body: { name: string; email: string; waiting_period_days: number }) =>
    apiFetch<Beneficiary>("/emergency/beneficiaries", { method: "POST", body: JSON.stringify(body) }),
  deleteBeneficiary: (id: string) =>
    apiFetch<{ ok: boolean }>(`/emergency/beneficiaries/${encodePathSegment(id)}`, { method: "DELETE" }),
  listAccessRequests: () => apiFetch<AccessRequest[]>("/emergency/access-requests"),
  rejectAccessRequest: (id: string) =>
    apiFetch<{ ok: boolean }>(`/emergency/access-requests/${encodePathSegment(id)}/reject`, { method: "POST" }),
  listTags: () => apiFetch<ContainerTag[]>("/emergency/tags"),
  createTag: (body: { container_id: string; label?: string }) =>
    apiFetch<ContainerTag>("/emergency/tags", { method: "POST", body: JSON.stringify(body) }),
  getTag: (id: string) => apiFetch<ContainerTag>(`/emergency/tags/${encodePathSegment(id)}`),
  downloadStickerPdf: async (id: string) => {
    const blob = await apiFetchBlob(`/emergency/tags/${encodePathSegment(id)}/sticker.pdf`);
    triggerDownload(blob, `container_tag_${id}.pdf`);
  },
  getVaultEncryption: () => apiFetch<VaultEncryption>("/emergency/vault-encryption"),
  putVaultEncryption: (body: Record<string, unknown>) =>
    apiFetch<VaultEncryption>("/emergency/vault-encryption", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  requestAccessPublic: (inviteToken: string) =>
    apiFetch<{ id: string; status: string; expires_at: string }>(
      `/public/emergency/request/${encodePathSegment(inviteToken)}`,
      { method: "POST", auth: false, workspace: false }
    ),
};
