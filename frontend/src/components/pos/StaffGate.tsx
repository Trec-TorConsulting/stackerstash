import { useState, type FormEvent } from "react";
import { Lock } from "lucide-react";
import { ApiError } from "../../lib/api";
import { posApi, type PosStaff } from "../../lib/posApi";
import type { StaffSession } from "../../lib/posOffline";
import { BTN, BTN_SECONDARY, FIELD, errorMessage } from "./posUi";

interface Props {
  staff: PosStaff[];
  online: boolean;
  /** Last signed-in session, resumable while offline (the signed token is validated on sync). */
  cachedSession: StaffSession | null;
  onSignedIn: (session: Omit<StaffSession, "signedInAt">) => void;
}

/** Counter lock screen: pick a staff member and enter a 4-6 digit PIN. */
export function StaffGate({ staff, online, cachedSession, onSignedIn }: Props) {
  const [staffId, setStaffId] = useState(staff[0]?.id ?? "");
  const [pin, setPin] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    if (!/^\d{4,6}$/.test(pin)) {
      setError("PIN must be 4 to 6 digits.");
      return;
    }
    setBusy(true);
    try {
      const res = await posApi.verifyPin({ pin, staff_id: staffId || undefined });
      onSignedIn({ staffId: res.staff_id, displayName: res.display_name, role: res.role, token: res.staff_token });
      setPin("");
    } catch (err) {
      const status = err instanceof ApiError ? err.status : 0;
      setError(
        status === 423
          ? "This profile is locked after repeated wrong PINs. Try again in a few minutes."
          : status === 401
            ? "Wrong PIN."
            : errorMessage(err, "Unable to verify PIN.")
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      onSubmit={submit}
      aria-label="Staff PIN sign-in"
      className="max-w-sm mx-auto p-5 rounded-2xl bg-slate-900 border border-slate-800 space-y-3"
    >
      <div className="flex items-center gap-2 font-semibold text-slate-100 text-sm">
        <Lock className="h-4 w-4 text-amber-400" /> Staff sign-in
      </div>
      <select aria-label="Staff member" className={FIELD} value={staffId} onChange={(e) => setStaffId(e.target.value)}>
        {staff.map((s) => (
          <option key={s.id} value={s.id}>
            {s.display_name}
            {s.role === "MANAGER" ? " (Manager)" : ""}
          </option>
        ))}
      </select>
      <input
        aria-label="PIN"
        className={FIELD}
        type="password"
        inputMode="numeric"
        autoComplete="off"
        maxLength={6}
        placeholder="PIN"
        value={pin}
        onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))}
      />
      {error && (
        <p role="alert" className="text-xs text-red-400">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <button type="submit" className={BTN} disabled={busy || !online || staff.length === 0}>
          Sign in
        </button>
        {cachedSession && (
          <button type="button" className={BTN_SECONDARY} onClick={() => onSignedIn(cachedSession)}>
            Resume as {cachedSession.displayName}
          </button>
        )}
      </div>
      {!online && <p className="text-xs text-amber-300">Offline: sign in again once connected, or resume the last session.</p>}
    </form>
  );
}
