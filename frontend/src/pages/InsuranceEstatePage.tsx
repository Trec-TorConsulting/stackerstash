import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Shield } from "lucide-react";
import { useEffect, useState } from "react";
import { useToast } from "../components/ToastProvider";
import { ApiError } from "../lib/api";
import { reportsApi, type EstateContacts } from "../lib/reportsApi";

const CARRIERS = [
  { value: "COLLECT_INSURE", label: "Collectibles Insurance Services" },
  { value: "HUGH_WOOD_ANA", label: "Hugh Wood / ANA Plan" },
  { value: "CHUBB", label: "Chubb Valuable Articles" },
  { value: "HOMEOWNERS_RIDER", label: "Homeowners Rider" },
];

const emptyContacts: EstateContacts = {
  spouse_name: "",
  spouse_phone: "",
  spouse_email: "",
  executor_name: "",
  executor_phone: "",
  executor_email: "",
  attorney_name: "",
  attorney_phone: "",
  attorney_email: "",
  cpa_name: "",
  cpa_phone: "",
  cpa_email: "",
  trusted_lcs_name: "",
  trusted_lcs_phone: "",
  trusted_lcs_notes: "",
  bullion_floor_pct_of_spot: "95.00",
  additional_instructions: "",
};

export function InsuranceEstatePage() {
  const toast = useToast();
  const qc = useQueryClient();
  const profileQ = useQuery({ queryKey: ["insurance-profile"], queryFn: reportsApi.getInsuranceProfile });
  const contactsQ = useQuery({ queryKey: ["estate-contacts"], queryFn: reportsApi.getEstateContacts });
  const [carrier, setCarrier] = useState("COLLECT_INSURE");
  const [contacts, setContacts] = useState<EstateContacts>(emptyContacts);
  const [stepUpDate, setStepUpDate] = useState(() => new Date().toISOString().slice(0, 10));

  useEffect(() => {
    if (profileQ.data) setCarrier(profileQ.data.carrier_preset);
  }, [profileQ.data]);
  useEffect(() => {
    if (contactsQ.data) setContacts(contactsQ.data);
  }, [contactsQ.data]);

  const saveProfile = useMutation({
    mutationFn: () =>
      reportsApi.putInsuranceProfile({ carrier_preset: carrier, apply_carrier_defaults: true }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["insurance-profile"] });
      toast.success("Insurance profile saved");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Save failed"),
  });

  const saveContacts = useMutation({
    mutationFn: () => reportsApi.putEstateContacts(contacts),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["estate-contacts"] });
      toast.success("Estate contacts saved");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Save failed"),
  });

  const profile = profileQ.data;
  const gap = profile ? Number(profile.coverage_gap) : 0;

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100 flex items-center gap-2">
          <Shield className="h-6 w-6 text-amber-400" /> Insurance & Estate
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          Carrier scheduling compliance, insurer claim packets, and executor survival kit.
        </p>
      </div>

      <section className="space-y-3">
        <h2 className="text-lg text-slate-200 font-medium">Carrier preset</h2>
        <select
          className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
          value={carrier}
          onChange={(e) => setCarrier(e.target.value)}
        >
          {CARRIERS.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </select>
        <button
          type="button"
          className="ml-2 rounded-lg bg-amber-500/90 text-slate-950 px-3 py-2 text-sm font-semibold"
          onClick={() => saveProfile.mutate()}
        >
          Save profile
        </button>
        {profile && gap > 0 && (
          <p className="text-amber-300 text-sm">
            Coverage gap warning: scheduled items exceed policy limit by ${gap.toLocaleString()}.
          </p>
        )}
        {profile && (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm text-left text-slate-300">
              <thead className="text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 pr-4">Scheduled item</th>
                  <th className="py-2 pr-4">Cert</th>
                  <th className="py-2 pr-4">Value</th>
                  <th className="py-2">Compliance</th>
                </tr>
              </thead>
              <tbody>
                {profile.scheduled_items.map((row) => (
                  <tr key={row.id} className="border-b border-slate-900">
                    <td className="py-2 pr-4">{row.title}</td>
                    <td className="py-2 pr-4">{row.cert_number || "—"}</td>
                    <td className="py-2 pr-4">${Number(row.market_value).toLocaleString()}</td>
                    <td className="py-2">
                      {!row.has_cert || !row.has_receipt_photo ? "Needs cert/receipt" : "Ready"}
                    </td>
                  </tr>
                ))}
                {!profile.scheduled_items.length && (
                  <tr>
                    <td colSpan={4} className="py-3 text-slate-500">
                      No items above the itemization threshold.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-lg text-slate-200 font-medium">Estate contact sheet</h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {(
            [
              ["spouse_name", "Spouse name"],
              ["spouse_phone", "Spouse phone"],
              ["executor_name", "Executor name"],
              ["trusted_lcs_name", "Trusted LCS"],
              ["attorney_name", "Attorney"],
              ["cpa_name", "CPA"],
            ] as const
          ).map(([key, label]) => (
            <label key={key} className="text-xs text-slate-400 space-y-1">
              <span>{label}</span>
              <input
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
                value={contacts[key]}
                onChange={(e) => setContacts((c) => ({ ...c, [key]: e.target.value }))}
              />
            </label>
          ))}
        </div>
        <textarea
          className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100 min-h-24"
          placeholder="Additional instructions"
          value={contacts.additional_instructions}
          onChange={(e) => setContacts((c) => ({ ...c, additional_instructions: e.target.value }))}
        />
        <button
          type="button"
          className="rounded-lg bg-slate-100 text-slate-950 px-3 py-2 text-sm font-semibold"
          onClick={() => saveContacts.mutate()}
        >
          Save contacts
        </button>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg text-slate-200 font-medium">Downloads (Unlimited+)</h2>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="rounded-lg border border-slate-600 px-3 py-2 text-sm text-slate-100"
            onClick={() =>
              reportsApi.downloadInsurancePacket().catch((e) =>
                toast.error(e instanceof ApiError ? e.message : "Download failed")
              )
            }
          >
            Insurance packet ZIP
          </button>
          <button
            type="button"
            className="rounded-lg border border-slate-600 px-3 py-2 text-sm text-slate-100"
            onClick={() =>
              reportsApi.downloadExecutorGuide().catch((e) =>
                toast.error(e instanceof ApiError ? e.message : "Download failed")
              )
            }
          >
            Executor guide PDF
          </button>
        </div>
        <div className="flex flex-wrap items-end gap-2">
          <label className="text-xs text-slate-400 space-y-1">
            <span>Step-up valuation date</span>
            <input
              type="date"
              className="block bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-slate-100"
              value={stepUpDate}
              onChange={(e) => setStepUpDate(e.target.value)}
            />
          </label>
          <button
            type="button"
            className="rounded-lg border border-amber-500/60 text-amber-200 px-3 py-2 text-sm"
            onClick={() =>
              reportsApi.downloadStepUp(stepUpDate).catch((e) =>
                toast.error(e instanceof ApiError ? e.message : "Download failed")
              )
            }
          >
            Step-up basis PDF+CSV
          </button>
        </div>
      </section>
    </div>
  );
}
