import { startRegistration } from "@simplewebauthn/browser";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Check,
  Copy,
  KeyRound,
  Lock,
  LogOut,
  MonitorSmartphone,
  RefreshCw,
  ShieldCheck,
  Trash2,
  UserCheck,
} from "lucide-react";
import QRCode from "qrcode";
import { useEffect, useState } from "react";
import { ConfirmDialog } from "../ConfirmDialog";
import { ExperienceModeSwitcher } from "../ExperienceModeSwitcher";
import { useToast } from "../ToastProvider";
import { EXPERIENCE_MODE_META, normalizeExperienceMode, type ExperienceMode } from "../../lib/experienceMode";
import { api, authEvents, setAuthToken, type AuthUser } from "../../lib/api";
import { getStoredTheme, setThemePreference, type ThemePreference } from "../../lib/theme";

interface ProfileSecuritySectionProps {
  resolvedUser?: AuthUser;
  isLoading?: boolean;
  isError?: boolean;
  error?: Error | null;
  onRetry?: () => void;
  onNotice: (msg: string) => void;
  onUserUpdated?: (user: AuthUser) => void;
  onAccountDeleted?: () => void;
}

function inferDevicePasskeyLabel(): string {
  if (typeof navigator === "undefined") return "Passkey";
  const ua = navigator.userAgent || "";
  if (/iPhone/i.test(ua)) return "iPhone Face ID";
  if (/iPad/i.test(ua)) return "iPad Passkey";
  if (/Macintosh|Mac OS X/i.test(ua)) return "Mac Touch ID";
  if (/Android/i.test(ua)) return "Android Passkey";
  if (/Windows/i.test(ua)) return "Windows Hello";
  return "Passkey";
}

export function ProfileSecuritySection({
  resolvedUser,
  isLoading = false,
  isError = false,
  error,
  onRetry,
  onNotice,
  onUserUpdated,
  onAccountDeleted,
}: ProfileSecuritySectionProps) {
  const qc = useQueryClient();
  const toast = useToast();

  const [displayName, setDisplayName] = useState(resolvedUser?.display_name || "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");
  const [deletePassword, setDeletePassword] = useState("");
  const [passkeyLabel, setPasskeyLabel] = useState("");
  const [passkeyBusy, setPasskeyBusy] = useState(false);
  const [mfaSetupData, setMfaSetupData] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [mfaQrDataUrl, setMfaQrDataUrl] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [mfaRecoveryCodes, setMfaRecoveryCodes] = useState<string[] | null>(null);
  const [mfaDisableOpen, setMfaDisableOpen] = useState(false);
  const [mfaDisableCode, setMfaDisableCode] = useState("");
  const [mfaBusy, setMfaBusy] = useState(false);
  const [copiedSecret, setCopiedSecret] = useState(false);

  const { data: passkeys = [], refetch: refetchPasskeys } = useQuery({
    queryKey: ["auth-passkeys"],
    queryFn: () => api.listPasskeys(),
    enabled: Boolean(resolvedUser),
  });

  async function handleStartMfaSetup() {
    setMfaBusy(true);
    setMfaRecoveryCodes(null);
    try {
      const setup = await api.mfaSetup();
      setMfaSetupData(setup);
      setMfaCode("");
      try {
        const url = await QRCode.toDataURL(setup.otpauth_uri, { width: 180, margin: 1 });
        setMfaQrDataUrl(url);
      } catch {
        setMfaQrDataUrl(null);
      }
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not start 2FA setup.");
    } finally {
      setMfaBusy(false);
    }
  }

  async function handleConfirmMfaEnable(e: React.FormEvent) {
    e.preventDefault();
    if (!mfaCode.trim()) return;
    setMfaBusy(true);
    try {
      const res = await api.mfaEnable(mfaCode.trim());
      if (res.access_token) setAuthToken(res.access_token);
      setMfaSetupData(null);
      setMfaQrDataUrl(null);
      setMfaCode("");
      setMfaRecoveryCodes(res.recovery_codes || []);
      qc.invalidateQueries({ queryKey: ["me"] });
      onNotice("Two-factor authentication (2FA) enabled.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Invalid verification code.");
    } finally {
      setMfaBusy(false);
    }
  }

  async function handleDisableMfa(e: React.FormEvent) {
    e.preventDefault();
    if (!mfaDisableCode.trim()) return;
    setMfaBusy(true);
    try {
      await api.mfaDisable(mfaDisableCode.trim());
      setMfaDisableOpen(false);
      setMfaDisableCode("");
      setMfaRecoveryCodes(null);
      qc.invalidateQueries({ queryKey: ["me"] });
      onNotice("Two-factor authentication (2FA) disabled.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Invalid verification code.");
    } finally {
      setMfaBusy(false);
    }
  }

  async function handleAddPasskey() {
    setPasskeyBusy(true);
    try {
      const label = passkeyLabel.trim() || inferDevicePasskeyLabel();
      const { challenge_id, options } = await api.passkeyRegisterOptions(label);
      const att = await startRegistration({
        optionsJSON: options as unknown as Parameters<typeof startRegistration>[0]["optionsJSON"],
      });
      await api.passkeyRegisterVerify({ challenge_id, credential: att, label });
      setPasskeyLabel("");
      await refetchPasskeys();
      onNotice("Passkey registered.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not register passkey.");
    } finally {
      setPasskeyBusy(false);
    }
  }

  const deletePasskeyMut = useMutation({
    mutationFn: (id: string) => api.deletePasskey(id),
    onSuccess: () => {
      void refetchPasskeys();
      onNotice("Passkey removed.");
    },
    onError: (err: Error) => toast.error(err.message),
  });
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);
  const [themePref, setThemePref] = useState<ThemePreference>(() => getStoredTheme());

  useEffect(() => {
    if (resolvedUser?.display_name !== undefined) {
      setDisplayName(resolvedUser.display_name);
    }
  }, [resolvedUser?.display_name]);

  const updateProfileMut = useMutation({
    mutationFn: () => api.updateProfile({ display_name: displayName }),
    onSuccess: (updated) => {
      onNotice("Profile display name updated.");
      toast.success("Profile updated.");
      onUserUpdated?.(updated);
      qc.invalidateQueries({ queryKey: ["auth-me"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to update profile.");
    },
  });

  const changePasswordMut = useMutation({
    mutationFn: () =>
      api.changePassword({ current_password: currentPassword, new_password: newPassword }),
    onSuccess: (res) => {
      if (res?.access_token) {
        setAuthToken(res.access_token);
      }
      setCurrentPassword("");
      setNewPassword("");
      setConfirmNewPassword("");
      onNotice("Password changed successfully.");
      toast.success("Password changed.");
      qc.invalidateQueries({ queryKey: ["auth-sessions"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to change password.");
    },
  });

  const sessionsQuery = useQuery({
    queryKey: ["auth-sessions"],
    queryFn: () => api.getSessions(),
    enabled: Boolean(resolvedUser),
  });

  const revokeSessionMut = useMutation({
    mutationFn: (sessionId: string) => api.revokeSession(sessionId),
    onSuccess: (res) => {
      if (res?.is_current) {
        setAuthToken(null);
        authEvents.emit("unauthorized");
        return;
      }
      onNotice("Session revoked.");
      toast.success("Session revoked.");
      qc.invalidateQueries({ queryKey: ["auth-sessions"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to revoke session.");
    },
  });

  const logoutAllMut = useMutation({
    mutationFn: () => api.logoutAll(),
    onSuccess: () => {
      toast.success("Signed out of all devices.");
      setAuthToken(null);
      authEvents.emit("unauthorized");
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to sign out all devices.");
    },
  });

  const deleteAccountMut = useMutation({
    mutationFn: () => api.deleteAccount(deletePassword),
    onSuccess: () => {
      setConfirmDeleteOpen(false);
      setDeletePassword("");
      toast.success("Account permanently deleted.");
      if (onAccountDeleted) {
        onAccountDeleted();
      } else {
        setAuthToken(null);
        qc.clear();
      }
    },
    onError: (err: Error) => {
      toast.error(err.message || "Account deletion failed.");
    },
  });

  if (isLoading) {
    return (
      <section className="p-4 rounded-2xl bg-slate-900 border border-slate-800 text-xs text-slate-400 flex items-center gap-2">
        <RefreshCw className="h-4 w-4 animate-spin text-amber-400" />
        <span>Loading profile...</span>
      </section>
    );
  }

  if (isError) {
    return (
      <section className="p-4 rounded-2xl bg-slate-900 border border-rose-500/30 text-xs text-rose-300 flex items-center justify-between gap-3">
        <span>{error?.message || "Failed to load profile."}</span>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 font-semibold shrink-0"
          >
            Retry
          </button>
        )}
      </section>
    );
  }

  return (
    <>
      <section className="p-4 rounded-2xl bg-slate-900 border border-slate-800 space-y-4">
        <div className="flex items-start gap-3">
          <UserCheck className="h-5 w-5 text-amber-400 mt-0.5 shrink-0" />
          <div>
            <h2 className="text-sm font-semibold text-slate-100">
              Profile &amp; Account Security
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              {resolvedUser?.email
                ? `Signed in as ${resolvedUser.email}`
                : "Manage your profile, password, or account deletion."}
            </p>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            updateProfileMut.mutate();
          }}
          className="flex flex-wrap items-end gap-2.5"
        >
          <div className="flex-1 min-w-[200px]">
            <label htmlFor="settings-display-name" className="block text-xs text-slate-400 mb-1">
              Display Name
            </label>
            <input
              id="settings-display-name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Collector Name"
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            />
          </div>
          <button
            type="submit"
            disabled={updateProfileMut.isPending}
            className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs disabled:opacity-50"
          >
            {updateProfileMut.isPending ? "Saving..." : "Save Profile"}
          </button>
        </form>

        <div className="rounded-xl bg-slate-950/70 border border-slate-800 p-3.5 space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-xs font-semibold text-slate-200">Collector Experience Mode</div>
              <div className="text-[11px] text-slate-400">
                Layout preference only — free on every plan (Dealer View does not change Buy Desk/POS billing).
              </div>
            </div>
            <ExperienceModeSwitcher
              compact
              value={normalizeExperienceMode(resolvedUser?.experience_mode)}
              onChange={(mode: ExperienceMode) => {
                api
                  .updateProfile({ experience_mode: mode })
                  .then(() => {
                    qc.invalidateQueries({ queryKey: ["me"] });
                    toast.success(`Switched to ${EXPERIENCE_MODE_META[mode].label}.`);
                  })
                  .catch((err) => {
                    toast.error(err instanceof Error ? err.message : "Failed to update experience mode.");
                  });
              }}
            />
          </div>
          <div className="pt-2 border-t border-slate-800/80 grid gap-2 sm:grid-cols-2">
            <label className="flex items-center justify-between gap-2 text-xs text-slate-300 cursor-pointer">
              <span>Ask before paid BYOK Vision escalation</span>
              <input
                type="checkbox"
                className="accent-amber-400 h-4 w-4"
                defaultChecked={
                  typeof window !== "undefined" &&
                  window.localStorage.getItem("stackerstash_ask_before_byok_escalation") === "true"
                }
                onChange={(e) => {
                  if (typeof window !== "undefined") {
                    window.localStorage.setItem(
                      "stackerstash_ask_before_byok_escalation",
                      e.target.checked ? "true" : "false",
                    );
                  }
                  toast.success(
                    e.target.checked
                      ? "Low-confidence scans will pause before Vision AI escalation."
                      : "Low-confidence scans will escalate automatically.",
                  );
                }}
              />
            </label>
            <label className="flex items-center justify-between gap-2 text-xs text-slate-300 cursor-pointer">
              <span>Enable offline browser OCR</span>
              <input
                type="checkbox"
                className="accent-amber-400 h-4 w-4"
                defaultChecked={
                  typeof window !== "undefined" &&
                  window.localStorage.getItem("stackerstash_enable_offline_wasm_ocr") === "true"
                }
                onChange={(e) => {
                  if (typeof window !== "undefined") {
                    window.localStorage.setItem(
                      "stackerstash_enable_offline_wasm_ocr",
                      e.target.checked ? "true" : "false",
                    );
                  }
                  toast.success(
                    e.target.checked
                      ? "Offline browser OCR enabled (lazy-loaded on scan)."
                      : "Offline browser OCR disabled.",
                  );
                }}
              />
            </label>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (newPassword !== confirmNewPassword) {
              toast.error("New passwords do not match.");
              return;
            }
            changePasswordMut.mutate();
          }}
          className="pt-3 border-t border-slate-800/80 grid grid-cols-1 sm:grid-cols-4 gap-2.5 items-end"
        >
          <div>
            <label htmlFor="settings-current-pw" className="block text-xs text-slate-400 mb-1">
              Current Password
            </label>
            <input
              id="settings-current-pw"
              type="password"
              required
              autoComplete="current-password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            />
          </div>
          <div>
            <label htmlFor="settings-new-pw" className="block text-xs text-slate-400 mb-1">
              New Password
            </label>
            <input
              id="settings-new-pw"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            />
          </div>
          <div>
            <label htmlFor="settings-confirm-pw" className="block text-xs text-slate-400 mb-1">
              Confirm Password
            </label>
            <input
              id="settings-confirm-pw"
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={confirmNewPassword}
              onChange={(e) => setConfirmNewPassword(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
            />
          </div>
          <button
            type="submit"
            disabled={changePasswordMut.isPending}
            className="inline-flex items-center justify-center gap-1.5 px-3 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-semibold disabled:opacity-50"
          >
            <Lock className="h-3.5 w-3.5" />
            {changePasswordMut.isPending ? "Updating..." : "Change Password"}
          </button>
        </form>

        <div className="pt-3 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-xs font-semibold text-slate-200">Appearance</h3>
            <p className="text-[11px] text-slate-400">
              Choose Light, Dark, or follow your operating system preference.
            </p>
          </div>
          <div className="inline-flex rounded-xl bg-slate-950 border border-slate-800 p-1 gap-1" role="group" aria-label="Theme preference">
            {(["system", "light", "dark"] as const).map((opt) => (
              <button
                key={opt}
                type="button"
                aria-pressed={themePref === opt}
                onClick={() => {
                  setThemePref(opt);
                  setThemePreference(opt);
                }}
                className={`px-3 py-1 rounded-lg text-xs font-semibold capitalize transition ${
                  themePref === opt
                    ? "bg-amber-500 text-slate-950"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                {opt}
              </button>
            ))}
          </div>
        </div>

        <div className="pt-3 border-t border-slate-800/80 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <MonitorSmartphone className="h-4 w-4 text-amber-400 shrink-0" />
              <div>
                <h3 className="text-xs font-semibold text-slate-200">Active Sessions</h3>
                <p className="text-[11px] text-slate-400">
                  Review signed-in devices and revoke individual sessions or sign out everywhere.
                </p>
              </div>
            </div>
            <button
              type="button"
              disabled={logoutAllMut.isPending}
              onClick={() => logoutAllMut.mutate()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold disabled:opacity-50"
            >
              <LogOut className="h-3.5 w-3.5" />
              {logoutAllMut.isPending ? "Signing out..." : "Sign out all devices"}
            </button>
          </div>
          {sessionsQuery.isLoading ? (
            <p className="text-xs text-slate-400">Loading active sessions...</p>
          ) : (sessionsQuery.data || []).length === 0 ? (
            <p className="text-xs text-slate-500">No active sessions found.</p>
          ) : (
            <ul className="space-y-2">
              {(sessionsQuery.data || []).map((s) => (
                <li
                  key={s.id}
                  className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-xl bg-slate-950 border border-slate-800 text-xs"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-slate-200 truncate">
                        {s.user_agent || "Unknown device"}
                      </span>
                      {s.is_current && (
                        <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-emerald-300 text-[10px] font-semibold">
                          Current
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-slate-400 mt-0.5">
                      IP {s.ip_address || "unknown"} · Created{" "}
                      {new Date(s.created_at).toLocaleDateString()}
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={revokeSessionMut.isPending}
                    onClick={() => revokeSessionMut.mutate(s.id)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-rose-500/20 text-slate-300 hover:text-rose-200 text-[11px] font-semibold disabled:opacity-50"
                  >
                    <Trash2 className="h-3 w-3" />
                    Revoke
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="pt-3 border-t border-slate-800/80 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-amber-400" />
              <h3 className="text-xs font-semibold text-slate-200">
                Two-Factor Authentication (Authenticator App)
              </h3>
              <span
                className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                  resolvedUser?.mfa_enabled
                    ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                    : "bg-slate-800 text-slate-400 border-slate-700"
                }`}
              >
                {resolvedUser?.mfa_enabled ? "Enabled" : "Not enabled"}
              </span>
            </div>
            {!resolvedUser?.mfa_enabled && !mfaSetupData && (
              <button
                type="button"
                disabled={mfaBusy}
                onClick={handleStartMfaSetup}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-50"
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                {mfaBusy ? "Starting…" : "Enable 2FA"}
              </button>
            )}
            {resolvedUser?.mfa_enabled && !mfaDisableOpen && (
              <button
                type="button"
                onClick={() => setMfaDisableOpen(true)}
                className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-rose-500/20 text-slate-300 hover:text-rose-200 text-xs font-semibold"
              >
                Disable 2FA
              </button>
            )}
          </div>
          <p className="text-[11px] text-slate-400">
            Required (alongside Passkeys) for Global Admin access. Scan with Apple Passwords, 1Password, or Google Authenticator.
          </p>

          {mfaSetupData && (
            <form
              onSubmit={handleConfirmMfaEnable}
              className="rounded-xl border border-amber-500/30 bg-slate-950 p-4 space-y-3"
            >
              <div className="flex flex-col sm:flex-row items-center gap-4">
                {mfaQrDataUrl && (
                  <img
                    src={mfaQrDataUrl}
                    alt="2FA QR Code"
                    className="h-36 w-36 rounded-xl bg-white p-2 shrink-0"
                  />
                )}
                <div className="space-y-2 flex-1 min-w-0 text-xs">
                  <p className="text-slate-300">
                    1. Scan the QR code with your authenticator app, or copy the setup key:
                  </p>
                  <div className="flex items-center gap-2">
                    <code className="flex-1 truncate rounded-lg bg-slate-900 border border-slate-800 px-2.5 py-1.5 font-mono text-[11px] text-amber-300">
                      {mfaSetupData.secret}
                    </code>
                    <button
                      type="button"
                      onClick={() => {
                        void navigator.clipboard?.writeText(mfaSetupData.secret);
                        setCopiedSecret(true);
                        window.setTimeout(() => setCopiedSecret(false), 1500);
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-[11px] text-slate-200 hover:bg-slate-800"
                    >
                      {copiedSecret ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                      {copiedSecret ? "Copied" : "Copy"}
                    </button>
                  </div>
                  <p className="text-slate-300 pt-1">
                    2. Enter the 6-digit code from your app to confirm:
                  </p>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      inputMode="numeric"
                      required
                      aria-label="2FA confirmation code"
                      value={mfaCode}
                      onChange={(e) => setMfaCode(e.target.value)}
                      placeholder="123456"
                      className="w-32 px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-700 text-xs font-mono text-slate-100"
                    />
                    <button
                      type="submit"
                      disabled={mfaBusy}
                      className="px-3.5 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-50"
                    >
                      {mfaBusy ? "Verifying…" : "Verify & Enable"}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setMfaSetupData(null);
                        setMfaQrDataUrl(null);
                        setMfaCode("");
                      }}
                      className="px-3 py-1.5 rounded-xl bg-slate-800 text-slate-300 text-xs"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              </div>
            </form>
          )}

          {mfaDisableOpen && (
            <form
              onSubmit={handleDisableMfa}
              className="rounded-xl border border-rose-500/30 bg-slate-950 p-3 flex flex-wrap items-center gap-2"
            >
              <input
                type="text"
                inputMode="numeric"
                required
                aria-label="Current 2FA code to disable"
                value={mfaDisableCode}
                onChange={(e) => setMfaDisableCode(e.target.value)}
                placeholder="6-digit code"
                className="w-36 px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-700 text-xs font-mono text-slate-100"
              />
              <button
                type="submit"
                disabled={mfaBusy}
                className="px-3 py-1.5 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-semibold disabled:opacity-50"
              >
                {mfaBusy ? "Disabling…" : "Confirm Disable"}
              </button>
              <button
                type="button"
                onClick={() => {
                  setMfaDisableOpen(false);
                  setMfaDisableCode("");
                }}
                className="px-3 py-1.5 rounded-xl bg-slate-800 text-slate-300 text-xs"
              >
                Cancel
              </button>
            </form>
          )}

          {mfaRecoveryCodes && mfaRecoveryCodes.length > 0 && (
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-3.5 space-y-2 text-xs">
              <div className="font-semibold text-emerald-300">
                Save your one-time recovery codes
              </div>
              <p className="text-[11px] text-slate-300">
                Store these somewhere safe. Each code can be used once if you lose your authenticator app.
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5 font-mono text-[11px] text-slate-100">
                {mfaRecoveryCodes.map((c) => (
                  <div key={c} className="rounded bg-slate-950 border border-slate-800 px-2 py-1 text-center">
                    {c}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        <div className="pt-3 border-t border-slate-800/80 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-amber-400" />
              <h3 className="text-xs font-semibold text-slate-200">Passkeys (WebAuthn)</h3>
            </div>
            <button
              type="button"
              disabled={passkeyBusy}
              onClick={handleAddPasskey}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-50"
            >
              <KeyRound className="h-3.5 w-3.5" />
              {passkeyBusy ? "Registering…" : "Set up Passkey"}
            </button>
          </div>
          <p className="text-[11px] text-slate-400">
            Sign in with Face ID, Touch ID, or a security key — no password or TOTP code needed.
          </p>
          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              value={passkeyLabel}
              onChange={(e) => setPasskeyLabel(e.target.value)}
              placeholder={`Optional label (defaults to "${inferDevicePasskeyLabel()}")`}
              aria-label="Passkey label"
              className="flex-1 min-w-[180px] px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-700 text-xs text-slate-100"
            />
          </div>
          {passkeys.length > 0 && (
            <ul className="space-y-2">
              {passkeys.map((pk) => (
                <li
                  key={pk.id}
                  className="flex items-center justify-between gap-3 rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-xs"
                >
                  <div>
                    <div className="font-medium text-slate-100">{pk.label}</div>
                    <div className="text-[11px] text-slate-400">
                      Added {new Date(pk.created_at).toLocaleDateString()}
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={deletePasskeyMut.isPending}
                    onClick={() => deletePasskeyMut.mutate(pk.id)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-rose-500/20 text-slate-300 hover:text-rose-200 text-[11px] font-semibold"
                  >
                    <Trash2 className="h-3 w-3" /> Remove
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="pt-3 border-t border-slate-800/80 flex flex-wrap items-end justify-between gap-3">
          <div className="flex-1 min-w-[200px]">
            <label
              htmlFor="settings-delete-pw"
              className="block text-xs text-rose-300/90 mb-1"
            >
              Confirm Password to Delete Account Permanently
            </label>
            <input
              id="settings-delete-pw"
              type="password"
              autoComplete="current-password"
              value={deletePassword}
              onChange={(e) => setDeletePassword(e.target.value)}
              placeholder="Enter current password"
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-rose-500/30 text-sm"
            />
          </div>
          <button
            type="button"
            disabled={!deletePassword || deleteAccountMut.isPending}
            onClick={() => setConfirmDeleteOpen(true)}
            className="px-4 py-2 rounded-xl bg-rose-600/20 hover:bg-rose-600/35 border border-rose-500/40 text-rose-300 text-xs font-semibold disabled:opacity-40"
          >
            Delete Account
          </button>
        </div>
      </section>

      <ConfirmDialog
        open={confirmDeleteOpen}
        title="Permanently Delete Account?"
        description="This permanently removes your account, owned vaults, catalog records, and uploaded photos. This action cannot be undone."
        confirmLabel="Delete Account"
        isPending={deleteAccountMut.isPending}
        onCancel={() => setConfirmDeleteOpen(false)}
        onConfirm={() => deleteAccountMut.mutate()}
      />
    </>
  );
}
