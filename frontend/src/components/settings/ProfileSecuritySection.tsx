import { startRegistration } from "@simplewebauthn/browser";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Lock, LogOut, MonitorSmartphone, RefreshCw, Trash2, UserCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { ConfirmDialog } from "../ConfirmDialog";
import { useToast } from "../ToastProvider";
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

  const { data: passkeys = [], refetch: refetchPasskeys } = useQuery({
    queryKey: ["auth-passkeys"],
    queryFn: () => api.listPasskeys(),
    enabled: Boolean(resolvedUser),
  });

  async function handleAddPasskey() {
    setPasskeyBusy(true);
    try {
      const label = passkeyLabel.trim() || "Passkey";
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
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-amber-400" />
            <h3 className="text-xs font-semibold text-slate-200">Passkeys (WebAuthn)</h3>
          </div>
          <div className="flex flex-wrap gap-2">
            <input
              type="text"
              value={passkeyLabel}
              onChange={(e) => setPasskeyLabel(e.target.value)}
              placeholder="Passkey label (e.g. MacBook Touch ID)"
              aria-label="Passkey label"
              className="flex-1 min-w-[180px] px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-700 text-xs text-slate-100"
            />
            <button
              type="button"
              disabled={passkeyBusy}
              onClick={handleAddPasskey}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-50"
            >
              <KeyRound className="h-3.5 w-3.5" />
              {passkeyBusy ? "Registering…" : "Add Passkey"}
            </button>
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
