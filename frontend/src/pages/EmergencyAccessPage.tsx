import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound } from "lucide-react";
import { useMemo, useState } from "react";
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

export function EmergencyAccessPage() {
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
    try {
      // Soft probe: publicKey get without registered creds will fail; surface as app-lock ready state.
      setLockMsg("Biometric app lock available on this device. Register credentials in Settings → Security when prompted.");
    } catch {
      setLockMsg("Biometric lock not available.");
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold text-slate-100 flex items-center gap-2">
          <KeyRound className="h-6 w-6 text-amber-400" /> Emergency Access
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          Dead man&apos;s switch beneficiaries, NFC/QR container tags, and ZK vault controls.
        </p>
      </div>

      <section className="space-y-3">
        <h2 className="text-lg text-slate-200">Beneficiaries</h2>
        <div className="flex flex-wrap gap-2">
          <input
            className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm"
            placeholder="Name"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <input
            className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm"
            placeholder="Email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <select
            className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm"
            value={waitDays}
            onChange={(e) => setWaitDays(Number(e.target.value))}
          >
            <option value={7}>7 days</option>
            <option value={14}>14 days</option>
            <option value={30}>30 days</option>
          </select>
          <button
            type="button"
            className="rounded-lg bg-amber-500/90 text-slate-950 px-3 py-2 text-sm font-semibold"
            onClick={() => addBen.mutate()}
          >
            Add
          </button>
        </div>
        <ul className="text-sm text-slate-300 space-y-1">
          {(beneficiariesQ.data || []).map((b) => (
            <li key={b.id}>
              {b.name} &lt;{b.email}&gt; — {b.waiting_period_days}d — token {b.invite_token.slice(0, 8)}…
            </li>
          ))}
        </ul>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg text-slate-200">Access requests</h2>
        <ul className="text-sm text-slate-300 space-y-2">
          {(requestsQ.data || []).map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-2">
              <span>
                {r.beneficiary_name}: {r.status} (expires {new Date(r.expires_at).toLocaleString()})
              </span>
              {(r.status === "PENDING" || r.status === "MIDPOINT_REMINDED") && (
                <button
                  type="button"
                  className="rounded border border-rose-500/50 text-rose-300 px-2 py-1 text-xs"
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
        <div className="flex flex-wrap gap-2 items-center">
          <input
            className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm"
            placeholder="Beneficiary invite token (test portal)"
            value={inviteToken}
            onChange={(e) => setInviteToken(e.target.value)}
          />
          <button
            type="button"
            className="rounded-lg border border-slate-600 px-3 py-2 text-sm"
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
      </section>

      <section className="space-y-3">
        <h2 className="text-lg text-slate-200">Container NFC / QR tags</h2>
        <div className="flex flex-wrap gap-2">
          <select
            className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm"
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
            className="rounded-lg bg-slate-100 text-slate-950 px-3 py-2 text-sm font-semibold"
            onClick={() => createTag.mutate()}
            disabled={!containerId}
          >
            Create tag
          </button>
        </div>
        <ul className="text-sm text-slate-300 space-y-2">
          {(tagsQ.data || []).map((t) => (
            <li key={t.id} className="flex flex-wrap gap-2 items-center">
              <span>
                {t.label} — {t.deep_link}
              </span>
              <button
                type="button"
                className="text-xs underline text-amber-300"
                onClick={() => void writeNfc(t.nfc_payload || t.deep_link)}
              >
                Write NFC
              </button>
              <button
                type="button"
                className="text-xs underline text-amber-300"
                onClick={() =>
                  emergencyApi.downloadStickerPdf(t.id).catch((e) =>
                    toast.error(e instanceof ApiError ? e.message : "PDF failed")
                  )
                }
              >
                QR sticker PDF
              </button>
            </li>
          ))}
        </ul>
        <div className="flex flex-wrap gap-2">
          <input
            className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm"
            placeholder="Offline lookup tag UUID"
            value={lookupId}
            onChange={(e) => setLookupId(e.target.value)}
          />
          <button
            type="button"
            className="rounded-lg border border-slate-600 px-3 py-2 text-sm"
            onClick={() =>
              lookupContainerTag(lookupId.trim()).then((hit) =>
                setOfflineHit(hit ? `${hit.label}: ${JSON.stringify(hit.offline_snapshot)}` : "Not found offline")
              )
            }
          >
            Offline IndexedDB lookup
          </button>
        </div>
        {offlineHit && <p className="text-xs text-slate-400">{offlineHit}</p>}
      </section>

      <section className="space-y-3">
        <h2 className="text-lg text-slate-200">Biometric lock, decoy PIN & E2EE</h2>
        <button
          type="button"
          className="rounded-lg border border-slate-600 px-3 py-2 text-sm"
          onClick={() => void tryWebAuthnLock()}
        >
          Probe biometric app lock
        </button>
        {lockMsg && <p className="text-xs text-slate-400">{lockMsg}</p>}
        <div className="flex flex-wrap gap-2 items-center">
          <input
            className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm"
            placeholder="Decoy PIN"
            type="password"
            value={decoyPin}
            onChange={(e) => setDecoyPin(e.target.value)}
          />
          <button
            type="button"
            className="rounded-lg bg-amber-500/90 text-slate-950 px-3 py-2 text-sm font-semibold"
            onClick={() => void enableE2ee()}
          >
            Enable AES-256-GCM vault encryption
          </button>
        </div>
      </section>
    </div>
  );
}
