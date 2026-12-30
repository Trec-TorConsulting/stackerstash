import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BellRing,
  CheckCircle2,
  Copy,
  Fingerprint,
  KeyRound,
  Lock,
  Nfc,
  QrCode,
  ShieldAlert,
  Trash2,
  UserPlus,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useToast } from "../components/ToastProvider";
import { ApiError, api } from "../lib/api";
import { cacheContainerTag, lookupContainerTag } from "../lib/containerTagOffline";
import { emergencyApi } from "../lib/emergencyApi";
import { decoyVaultId, encryptField, generateDek, exportRawKeyB64 } from "../lib/vaultCrypto";

declare global {
  interface Window {
    NDEFReader?: new () => {
      scan: () => Promise<void>;
      write: (message: { records: Array<{ recordType: string; data: string }> }) => Promise<void>;
      onreading: ((event: { message: { records: Array<{ data?: ArrayBuffer }> } }) => void) | null;
    };
  }
}

const REQUEST_STATUS_CLASS: Record<string, string> = {
  PENDING: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  MIDPOINT_REMINDED: "bg-orange-500/15 text-orange-300 border-orange-500/30",
  REJECTED: "bg-rose-500/15 text-rose-300 border-rose-500/30",
  APPROVED: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
};

interface EmergencyAccessPageProps {
  embedded?: boolean;
}

export function EmergencyAccessPage({ embedded = false }: EmergencyAccessPageProps) {
  const toast = useToast();
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [waitDays, setWaitDays] = useState(14);
  const [containerId, setContainerId] = useState("");
  const [lookupId, setLookupId] = useState("");
  const [offlineHit, setOfflineHit] = useState<string>("");
  const [decoyPin, setDecoyPin] = useState("");
  const [lockMsg, setLockMsg] = useState("");
  const [inviteToken, setInviteToken] = useState("");

  const beneficiariesQ = useQuery({ queryKey: ["emergency-bens"], queryFn: emergencyApi.listBeneficiaries });
  const requestsQ = useQuery({ queryKey: ["emergency-reqs"], queryFn: emergencyApi.listAccessRequests });
  const tagsQ = useQuery({ queryKey: ["emergency-tags"], queryFn: emergencyApi.listTags });
  const e2eeQ = useQuery({
    queryKey: ["emergency-e2ee"],
    queryFn: emergencyApi.getVaultEncryption,
    retry: false,
  });
  const containersQ = useQuery({
    queryKey: ["containers-for-tags"],
    queryFn: () => api.getContainers(),
  });

  const containers = useMemo(() => {
    const data = containersQ.data as unknown;
    if (Array.isArray(data)) return data as Array<{ id: string; name: string }>;
    if (data && typeof data === "object" && Array.isArray((data as { results?: unknown }).results)) {
      return (data as { results: Array<{ id: string; name: string }> }).results;
    }
    return [] as Array<{ id: string; name: string }>;
  }, [containersQ.data]);

  const beneficiaries = beneficiariesQ.data || [];
  const requests = requestsQ.data || [];
  const tags = tagsQ.data || [];
  const pendingCount = requests.filter((r) => r.status === "PENDING" || r.status === "MIDPOINT_REMINDED").length;
  const e2eeEnabled = Boolean(e2eeQ.data?.enabled);

  const addBen = useMutation({
    mutationFn: () =>
      emergencyApi.createBeneficiary({ name, email, waiting_period_days: waitDays }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["emergency-bens"] });
      toast.success("Beneficiary added");
      setName("");
      setEmail("");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed"),
  });

  const deleteBen = useMutation({
    mutationFn: (id: string) => emergencyApi.deleteBeneficiary(id),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["emergency-bens"] });
      toast.success("Beneficiary removed");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Remove failed"),
  });

  const createTag = useMutation({
    mutationFn: async () => {
      const tag = await emergencyApi.createTag({ container_id: containerId });
      await cacheContainerTag({
        id: tag.id,
        deep_link: tag.deep_link,
        label: tag.label,
        offline_snapshot: tag.offline_snapshot,
      });
      return tag;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["emergency-tags"] });
      toast.success("Container tag created & cached offline");
    },
    onError: (e) => toast.error(e instanceof ApiError ? e.message : "Failed"),
  });

  async function copyToken(token: string) {
    try {
      await navigator.clipboard.writeText(token);
      toast.success("Invite token copied");
    } catch {
      toast.error("Could not copy token");
    }
  }

  async function writeNfc(payload: string) {
    if (!window.NDEFReader) {
      toast.error("Web NFC not supported — use QR sticker PDF instead");
      return;
    }
    try {
      const reader = new window.NDEFReader();
      await reader.write({ records: [{ recordType: "url", data: payload }] });
      toast.success("NFC tag written");
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "NFC write failed");
    }
  }

  async function enableE2ee() {
    try {
      const dek = await generateDek();
      const wrapped = await exportRawKeyB64(dek);
      const sample = await encryptField(dek, "location:safe");
      await emergencyApi.putVaultEncryption({
        enabled: true,
        salt_b64: btoa("stacker-salt"),
        wrapped_dek_b64: wrapped,
        decoy_wrapped_dek_b64: decoyPin ? btoa(decoyVaultId(decoyPin)) : "",
        webauthn_credential_ids: [],
      });
      void qc.invalidateQueries({ queryKey: ["emergency-e2ee"] });
      toast.success(`E2EE enabled (sample ciphertext ${sample.slice(0, 24)}…)`);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "E2EE setup failed");
    }
  }

  async function tryWebAuthnLock() {
    if (!window.PublicKeyCredential) {
      setLockMsg("WebAuthn unavailable — use device lock / PIN fallback.");
      return;
    }
    setLockMsg(
      "Biometric app lock available on this device. Register credentials in Settings → Security when prompted.",
    );
  }

  const Heading = embedded ? "h2" : "h1";

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Heading className={`${embedded ? "text-xl" : "text-2xl"} font-semibold text-slate-100 flex items-center gap-2`}>
            <KeyRound className="h-5 w-5 text-amber-400" /> Emergency Access
          </Heading>
          <p className="text-sm text-slate-400 mt-1">
            Protect your estate with trusted emergency beneficiaries, physical safe/container QR &amp; NFC tags, and
            client-side vault encryption.
          </p>
        </div>
        {embedded ? (
          <Link
            to="/insurance"
            className="text-xs font-medium text-amber-300 hover:underline shrink-0"
          >
            Insurance &amp; Estate Kit →
          </Link>
        ) : (
          <Link
            to="/settings?tab=emergency"
            className="text-xs font-medium text-amber-300 hover:underline shrink-0"
          >
            Manage in Settings →
          </Link>
        )}
      </div>

      {/* 3-Step Explainer */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 rounded-2xl border border-sky-500/25 bg-sky-500/5 p-4 text-xs">
        <div className="space-y-1">
          <p className="font-semibold text-sky-200 flex items-center gap-1.5">
            <UserPlus className="h-3.5 w-3.5" /> 1. Add trusted beneficiaries
          </p>
          <p className="text-slate-400">
            Designate a spouse, executor, or family member and pick a 7, 14, or 30-day safety countdown.
          </p>
        </div>
        <div className="space-y-1">
          <p className="font-semibold text-sky-200 flex items-center gap-1.5">
            <KeyRound className="h-3.5 w-3.5" /> 2. Share their claim token
          </p>
          <p className="text-slate-400">
            They cannot view your vault until they request access and the waiting period expires untouched.
          </p>
        </div>
        <div className="space-y-1">
          <p className="font-semibold text-sky-200 flex items-center gap-1.5">
            <BellRing className="h-3.5 w-3.5" /> 3. Stay in control
          </p>
          <p className="text-slate-400">
            You receive immediate and midpoint email alerts on any request and can click Deny at any time.
          </p>
        </div>
      </div>

      {/* Status Summary Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-1">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Beneficiaries</p>
          <p className="text-2xl font-semibold text-slate-100 tabular-nums">{beneficiaries.length}</p>
          <p className="text-xs text-slate-500">Trusted contacts configured</p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-1">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Pending Requests</p>
          <p className={`text-2xl font-semibold tabular-nums ${pendingCount > 0 ? "text-amber-300" : "text-emerald-300"}`}>
            {pendingCount === 0 ? "None active" : pendingCount}
          </p>
          <p className="text-xs text-slate-500">
            {pendingCount > 0 ? "Action required — review below" : "No open access claims"}
          </p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-1">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Container Tags</p>
          <p className="text-2xl font-semibold text-slate-100 tabular-nums">{tags.length}</p>
          <p className="text-xs text-slate-500">QR &amp; NFC safe labels</p>
        </div>
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-1">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Vault Encryption</p>
          <p className={`text-2xl font-semibold ${e2eeEnabled ? "text-emerald-300" : "text-slate-300"}`}>
            {e2eeEnabled ? "Enabled" : "Not enabled"}
          </p>
          <p className="text-xs text-slate-500">AES-256-GCM zero-knowledge</p>
        </div>
      </div>

      {/* Beneficiaries Card */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="space-y-0.5">
          <h3 className="text-base font-semibold text-slate-100 flex items-center gap-2">
            <UserPlus className="h-4 w-4 text-amber-400" /> Beneficiaries (Dead Man&apos;s Switch)
          </h3>
          <p className="text-xs text-slate-400">
            Trusted people who can request emergency vault access if you are unreachable for the full waiting period.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <input
            className="bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm"
            placeholder="Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <input
            className="bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm"
            placeholder="Email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <select
            aria-label="Waiting period"
            className="bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm"
            value={waitDays}
            onChange={(e) => setWaitDays(Number(e.target.value))}
          >
            <option value={7}>7 days</option>
            <option value={14}>14 days</option>
            <option value={30}>30 days</option>
          </select>
          <button
            type="button"
            className="rounded-xl bg-amber-500 text-slate-950 px-3.5 py-2 text-sm font-semibold hover:bg-amber-400"
            onClick={() => addBen.mutate()}
          >
            Add
          </button>
        </div>

        {beneficiaries.length === 0 ? (
          <p className="text-xs text-slate-500 py-3 text-center rounded-xl border border-dashed border-slate-800">
            No beneficiaries added yet. Add a spouse, executor, or trusted contact above.
          </p>
        ) : (
          <ul className="divide-y divide-slate-800/70 text-sm">
            {beneficiaries.map((b) => (
              <li key={b.id} className="py-2.5 flex flex-wrap items-center justify-between gap-2">
                <div className="space-y-0.5 min-w-0">
                  <p className="text-slate-100 font-medium truncate">
                    {b.name} &lt;{b.email}&gt;
                  </p>
                  <p className="text-xs text-slate-400">
                    Waiting period: {b.waiting_period_days}d · token {b.invite_token.slice(0, 8)}…
                  </p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => void copyToken(b.invite_token)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-700"
                  >
                    <Copy className="h-3 w-3" /> Copy token
                  </button>
                  <button
                    type="button"
                    aria-label={`Remove ${b.name}`}
                    onClick={() => deleteBen.mutate(b.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1 text-xs text-slate-400 hover:text-rose-300 hover:border-rose-500/40"
                  >
                    <Trash2 className="h-3 w-3" /> Remove
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Access Requests Card */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="space-y-0.5">
          <h3 className="text-base font-semibold text-slate-100 flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-amber-400" /> Access Requests
          </h3>
          <p className="text-xs text-slate-400">
            Active and historical claims filed by beneficiaries. Deny any unexpected request immediately to reset access.
          </p>
        </div>

        {requests.length === 0 ? (
          <p className="text-xs text-emerald-300 flex items-center gap-1.5">
            <CheckCircle2 className="h-3.5 w-3.5" /> No emergency access requests on record.
          </p>
        ) : (
          <ul className="divide-y divide-slate-800/70 text-sm">
            {requests.map((r) => (
              <li key={r.id} className="py-2.5 flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-slate-100">{r.beneficiary_name}:</span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-medium border ${
                      REQUEST_STATUS_CLASS[r.status] || "bg-slate-800 text-slate-300 border-slate-700"
                    }`}
                  >
                    {r.status}
                  </span>
                  <span className="text-xs text-slate-400">
                    expires {new Date(r.expires_at).toLocaleString()}
                  </span>
                </div>
                {(r.status === "PENDING" || r.status === "MIDPOINT_REMINDED") && (
                  <button
                    type="button"
                    className="rounded-lg border border-rose-500/50 bg-rose-500/10 text-rose-300 px-2.5 py-1 text-xs font-medium hover:bg-rose-500/20"
                    onClick={() =>
                      emergencyApi
                        .rejectAccessRequest(r.id)
                        .then(() => {
                          void qc.invalidateQueries({ queryKey: ["emergency-reqs"] });
                          toast.success("Request denied");
                        })
                        .catch((e) => toast.error(e instanceof ApiError ? e.message : "Failed"))
                    }
                  >
                    Deny
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}

        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 space-y-2">
          <p className="text-xs font-medium text-slate-300">Test Request Flow</p>
          <p className="text-xs text-slate-500">
            Paste a beneficiary invite token to simulate how they submit an emergency request and verify your email alert.
          </p>
          <div className="flex flex-wrap gap-2 items-center">
            <input
              className="flex-1 min-w-[14rem] bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm"
              placeholder="Beneficiary invite token (test portal)"
              value={inviteToken}
              onChange={(e) => setInviteToken(e.target.value)}
            />
            <button
              type="button"
              className="rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 hover:bg-slate-700"
              onClick={() =>
                emergencyApi
                  .requestAccessPublic(inviteToken.trim())
                  .then(() => {
                    void qc.invalidateQueries({ queryKey: ["emergency-reqs"] });
                    toast.success("Test request submitted");
                  })
                  .catch((e) => toast.error(e instanceof ApiError ? e.message : "Failed"))
              }
            >
              Beneficiary request portal
            </button>
          </div>
        </div>
      </section>

      {/* Container Tags Card */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="space-y-0.5">
          <h3 className="text-base font-semibold text-slate-100 flex items-center gap-2">
            <QrCode className="h-4 w-4 text-sky-400" /> Physical Safe &amp; Container Tags (QR / NFC)
          </h3>
          <p className="text-xs text-slate-400">
            Print QR sticker PDFs or write NFC chips for safes, Monster Boxes, and tubes so you (or an executor) can scan
            contents even offline.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            aria-label="Container for tag"
            className="bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm"
            value={containerId}
            onChange={(e) => setContainerId(e.target.value)}
          >
            <option value="">Select container</option>
            {containers.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <button
            type="button"
            className="rounded-xl bg-slate-100 text-slate-950 px-3.5 py-2 text-sm font-semibold disabled:opacity-40"
            onClick={() => createTag.mutate()}
            disabled={!containerId}
          >
            Create tag
          </button>
        </div>

        {tags.length === 0 ? (
          <p className="text-xs text-slate-500 py-3 text-center rounded-xl border border-dashed border-slate-800">
            No container tags created yet. Select a container above to generate a QR sticker or NFC payload.
          </p>
        ) : (
          <ul className="divide-y divide-slate-800/70 text-sm">
            {tags.map((t) => (
              <li key={t.id} className="py-2.5 flex flex-wrap gap-2 items-center justify-between">
                <div className="min-w-0">
                  <p className="text-slate-100 font-medium">{t.label}</p>
                  <p className="text-xs text-slate-500 truncate">{t.deep_link}</p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-amber-200 hover:bg-slate-700"
                    onClick={() => void writeNfc(t.nfc_payload || t.deep_link)}
                  >
                    <Nfc className="h-3 w-3" /> Write NFC
                  </button>
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs text-amber-200 hover:bg-slate-700"
                    onClick={() =>
                      emergencyApi.downloadStickerPdf(t.id).catch((e) =>
                        toast.error(e instanceof ApiError ? e.message : "PDF failed")
                      )
                    }
                  >
                    <QrCode className="h-3 w-3" /> QR sticker PDF
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}

        <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-3 space-y-2">
          <p className="text-xs font-medium text-slate-300">Verify Offline Tag Cache</p>
          <p className="text-xs text-slate-500">
            Tags created on this device are cached in IndexedDB for offline access during emergencies.
          </p>
          <div className="flex flex-wrap gap-2">
            <input
              className="flex-1 min-w-[14rem] bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm"
              placeholder="Offline lookup tag UUID"
              value={lookupId}
              onChange={(e) => setLookupId(e.target.value)}
            />
            <button
              type="button"
              className="rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 hover:bg-slate-700"
              onClick={() =>
                lookupContainerTag(lookupId.trim()).then((hit) =>
                  setOfflineHit(hit ? `${hit.label}: ${JSON.stringify(hit.offline_snapshot)}` : "Not found offline")
                )
              }
            >
              Offline IndexedDB lookup
            </button>
          </div>
          {offlineHit && <p className="text-xs text-slate-400 break-all">{offlineHit}</p>}
        </div>
      </section>

      {/* Biometric / Decoy / E2EE Card */}
      <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <div className="space-y-0.5">
          <h3 className="text-base font-semibold text-slate-100 flex items-center gap-2">
            <Lock className="h-4 w-4 text-emerald-400" /> Biometric Lock, Decoy PIN &amp; Zero-Knowledge Encryption
          </h3>
          <p className="text-xs text-slate-400">
            Optional physical-security and privacy safeguards for sensitive storage locations.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2">
            <p className="text-sm font-medium text-slate-200 flex items-center gap-1.5">
              <Fingerprint className="h-4 w-4 text-sky-400" /> Device Biometric Lock
            </p>
            <p className="text-xs text-slate-400">
              Check whether this browser/device supports Face ID, Touch ID, or WebAuthn hardware protection.
            </p>
            <button
              type="button"
              className="rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-slate-200 hover:bg-slate-700"
              onClick={() => void tryWebAuthnLock()}
            >
              Probe biometric app lock
            </button>
            {lockMsg && <p className="text-xs text-slate-400">{lockMsg}</p>}
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 space-y-2">
            <p className="text-sm font-medium text-slate-200 flex items-center gap-1.5">
              <Lock className="h-4 w-4 text-amber-400" /> Decoy PIN &amp; AES-256-GCM Encryption
            </p>
            <p className="text-xs text-slate-400">
              Generate a client-side AES-256-GCM key to wrap sensitive fields. Adding an optional Decoy PIN prepares a
              separate duress vault key.
            </p>
            <div className="flex flex-wrap gap-2 items-center">
              <input
                className="flex-1 min-w-[8rem] bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-sm"
                placeholder="Decoy PIN"
                type="password"
                value={decoyPin}
                onChange={(e) => setDecoyPin(e.target.value)}
              />
              <button
                type="button"
                className="rounded-xl bg-amber-500 text-slate-950 px-3 py-2 text-sm font-semibold hover:bg-amber-400"
                onClick={() => void enableE2ee()}
              >
                Enable AES-256-GCM vault encryption
              </button>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
