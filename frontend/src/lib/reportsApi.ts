import { apiFetch, apiFetchBlob } from "./api";

export type InsuranceProfile = {
  carrier_preset: string;
  policy_limit: string;
  itemization_threshold: string;
  policy_number: string;
  carrier_name: string;
  notes: string;
  acquisition_alert_days: number;
  scheduled_items: Array<{
    id: string;
    title: string;
    cert_number: string;
    market_value: string;
    purchase_date: string | null;
    needs_schedule: boolean;
    has_cert: boolean;
    has_receipt_photo: boolean;
  }>;
  scheduled_total: string;
  coverage_gap: string;
  acquisition_flags: Array<{
    id: string;
    title: string;
    purchase_date: string;
    market_value: string;
    alert_days: number;
    scheduling_flag: boolean;
  }>;
};

export type EstateContacts = {
  spouse_name: string;
  spouse_phone: string;
  spouse_email: string;
  executor_name: string;
  executor_phone: string;
  executor_email: string;
  attorney_name: string;
  attorney_phone: string;
  attorney_email: string;
  cpa_name: string;
  cpa_phone: string;
  cpa_email: string;
  trusted_lcs_name: string;
  trusted_lcs_phone: string;
  trusted_lcs_notes: string;
  bullion_floor_pct_of_spot: string;
  additional_instructions: string;
};

function triggerDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const reportsApi = {
  getInsuranceProfile: () => apiFetch<InsuranceProfile>("/reports/insurance-profile"),
  putInsuranceProfile: (body: Record<string, unknown>) =>
    apiFetch<InsuranceProfile>("/reports/insurance-profile", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  getEstateContacts: () => apiFetch<EstateContacts>("/reports/estate-contacts"),
  putEstateContacts: (body: Record<string, unknown>) =>
    apiFetch<EstateContacts>("/reports/estate-contacts", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  downloadInsurancePacket: async () => {
    const blob = await apiFetchBlob("/reports/insurance-packet", { method: "POST" });
    triggerDownload(blob, "insurance_packet.zip");
  },
  downloadExecutorGuide: async () => {
    const blob = await apiFetchBlob("/reports/executor-guide", { method: "POST" });
    triggerDownload(blob, "Spouse_Executor_Liquidation_Guide.pdf");
  },
  downloadStepUp: async (valuation_date: string) => {
    const blob = await apiFetchBlob("/reports/step-up-basis", {
      method: "POST",
      body: JSON.stringify({ valuation_date }),
    });
    triggerDownload(blob, "step_up_basis.zip");
  },
};
