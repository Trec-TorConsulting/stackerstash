import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, LogOut, MailPlus, RefreshCw, Trash2, Users } from "lucide-react";
import { useState } from "react";
import { ConfirmDialog } from "../ConfirmDialog";
import { useToast } from "../ToastProvider";
import {
  api,
  setActiveWorkspaceId,
  type UserWorkspace,
  type WorkspaceMember,
  type WorkspaceRole,
  type WorkspaceSettings,
} from "../../lib/api";

interface VaultSharingSectionProps {
  activeWorkspaceId?: string;
  activeWorkspaceObj?: WorkspaceSettings | UserWorkspace;
  activeRole: WorkspaceRole;
  isOwner: boolean;
  isSharedActive: boolean;
  onWorkspacesChanged?: () => Promise<void> | void;
}

export function VaultSharingSection({
  activeWorkspaceId,
  activeWorkspaceObj,
  activeRole,
  isOwner,
  isSharedActive,
  onWorkspacesChanged,
}: VaultSharingSectionProps) {
  const qc = useQueryClient();
  const toast = useToast();

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<"VIEWER" | "EDITOR">("VIEWER");
  const [pendingRemoveMember, setPendingRemoveMember] = useState<WorkspaceMember | null>(null);
  const [confirmLeaveOpen, setConfirmLeaveOpen] = useState(false);

  const membersQuery = useQuery({
    queryKey: ["workspace-members", activeWorkspaceId],
    queryFn: () =>
      typeof api.listWorkspaceMembers === "function" && activeWorkspaceId
        ? api.listWorkspaceMembers(activeWorkspaceId)
        : Promise.resolve([]),
    enabled: Boolean(activeWorkspaceId),
  });

  const invitesQuery = useQuery({
    queryKey: ["workspace-invites", activeWorkspaceId],
    queryFn: () =>
      typeof api.listWorkspaceInvites === "function" && activeWorkspaceId
        ? api.listWorkspaceInvites(activeWorkspaceId)
        : Promise.resolve([]),
    enabled: Boolean(activeWorkspaceId && isOwner),
  });

  const members = membersQuery.data ?? [];
  const invites = invitesQuery.data ?? [];

  const createInviteMut = useMutation({
    mutationFn: () =>
      api.createWorkspaceInvite(activeWorkspaceId!, {
        email: inviteEmail.trim(),
        role: inviteRole,
      }),
    onSuccess: (created) => {
      setInviteEmail("");
      toast.success(`Invitation sent to ${created.email} (${created.role}).`);
      qc.invalidateQueries({ queryKey: ["workspace-invites", activeWorkspaceId] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to send invitation.");
    },
  });

  const revokeInviteMut = useMutation({
    mutationFn: (inviteId: string) =>
      api.revokeWorkspaceInvite(activeWorkspaceId!, inviteId),
    onSuccess: () => {
      toast.success("Invitation revoked.");
      qc.invalidateQueries({ queryKey: ["workspace-invites", activeWorkspaceId] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to revoke invitation.");
    },
  });

  const updateMemberMut = useMutation({
    mutationFn: ({
      membershipId,
      role,
    }: {
      membershipId: string;
      role: "EDITOR" | "VIEWER";
    }) => api.updateWorkspaceMember(activeWorkspaceId!, membershipId, role),
    onSuccess: (updated) => {
      toast.success(`Updated ${updated.email} to ${updated.role}.`);
      qc.invalidateQueries({ queryKey: ["workspace-members", activeWorkspaceId] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to update member role.");
    },
  });

  const removeMemberMut = useMutation({
    mutationFn: (membershipId: string) =>
      api.removeWorkspaceMember(activeWorkspaceId!, membershipId),
    onSuccess: () => {
      setPendingRemoveMember(null);
      toast.success("Member removed from vault.");
      qc.invalidateQueries({ queryKey: ["workspace-members", activeWorkspaceId] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to remove member.");
    },
  });

  const leaveVaultMut = useMutation({
    mutationFn: () => api.leaveWorkspace(activeWorkspaceId!),
    onSuccess: async () => {
      setConfirmLeaveOpen(false);
      setActiveWorkspaceId(null);
      toast.success("Left shared vault.");
      qc.invalidateQueries({ queryKey: ["workspaces"] });
      qc.invalidateQueries({ queryKey: ["auth-me"] });
      await onWorkspacesChanged?.();
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to leave vault.");
    },
  });

  if (!activeWorkspaceId) {
    return null;
  }

  return (
    <>
      <section className="p-4 rounded-2xl bg-slate-900 border border-slate-800 space-y-4">
        {isOwner && !isSharedActive ? (
          <>
            <div className="flex items-start gap-3">
              <Users className="h-5 w-5 text-amber-400 mt-0.5 shrink-0" />
              <div>
                <h2 className="text-sm font-semibold text-slate-100">
                  Vault Sharing &amp; Members
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Invite collectors to collaborate on{" "}
                  <span className="text-slate-200 font-medium">
                    {activeWorkspaceObj?.name || "this vault"}
                  </span>{" "}
                  as Viewers (read-only) or Editors (catalog, scan &amp; appraise without accessing
                  your BYOK API keys).
                </p>
              </div>
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!inviteEmail.trim() || createInviteMut.isPending) return;
                createInviteMut.mutate();
              }}
              className="flex flex-wrap gap-2 items-center p-3 rounded-xl bg-slate-950/70 border border-slate-800/80"
            >
              <input
                type="email"
                required
                aria-label="Invite member email"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                placeholder="collaborator@example.com"
                className="flex-1 min-w-[200px] px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-sm text-slate-100"
              />
              <select
                aria-label="Invite member role"
                value={inviteRole}
                onChange={(e) =>
                  setInviteRole(e.target.value === "EDITOR" ? "EDITOR" : "VIEWER")
                }
                className="px-3 py-2 rounded-lg bg-slate-900 border border-slate-800 text-sm text-slate-200"
              >
                <option value="VIEWER">Viewer (Read-only)</option>
                <option value="EDITOR">Editor (View &amp; Catalog)</option>
              </select>
              <button
                type="submit"
                disabled={!inviteEmail.trim() || createInviteMut.isPending}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs disabled:opacity-40"
              >
                <MailPlus className="h-3.5 w-3.5" />
                {createInviteMut.isPending ? "Sending..." : "Send Invite"}
              </button>
            </form>

            {(membersQuery.isLoading || invitesQuery.isLoading) && (
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <RefreshCw className="h-3.5 w-3.5 animate-spin text-amber-400" />
                <span>Loading vault members and invitations...</span>
              </div>
            )}

            {(membersQuery.isError || invitesQuery.isError) && (
              <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center justify-between gap-2">
                <span>
                  {((membersQuery.error || invitesQuery.error) as Error | null)?.message ||
                    "Failed to load sharing details."}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    void membersQuery.refetch();
                    void invitesQuery.refetch();
                  }}
                  className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 font-semibold"
                >
                  Retry
                </button>
              </div>
            )}

            {invites.filter((inv) => inv.status === "PENDING" && !inv.is_expired).length > 0 && (
              <div className="space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Pending Invitations
                </h3>
                {invites
                  .filter((inv) => inv.status === "PENDING" && !inv.is_expired)
                  .map((inv) => {
                    const inviteUrl = `${window.location.origin}${inv.invite_path}`;
                    return (
                      <div
                        key={inv.id}
                        className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-xl bg-slate-950/70 border border-slate-800 text-xs"
                      >
                        <div className="min-w-0">
                          <span className="font-medium text-slate-100">{inv.email}</span>
                          <span className="text-slate-400">
                            {" "}
                            • {inv.role === "EDITOR" ? "Editor" : "Viewer"}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <button
                            type="button"
                            onClick={() => {
                              if (navigator.clipboard?.writeText) {
                                void navigator.clipboard.writeText(inviteUrl);
                              }
                              toast.success("Invite link copied.");
                            }}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200"
                          >
                            <Copy className="h-3 w-3" /> Copy Link
                          </button>
                          <button
                            type="button"
                            disabled={revokeInviteMut.isPending}
                            onClick={() => revokeInviteMut.mutate(inv.id)}
                            className="px-2 py-1 rounded-lg bg-slate-800 hover:bg-rose-500/20 text-rose-300 disabled:opacity-50"
                          >
                            Revoke
                          </button>
                        </div>
                      </div>
                    );
                  })}
              </div>
            )}

            {members.length > 0 && (
              <div className="space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Vault Members ({members.length})
                </h3>
                {members.map((m) => (
                  <div
                    key={m.id}
                    className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-xl bg-slate-950/70 border border-slate-800 text-xs"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-slate-100">
                        {m.display_name ? `${m.display_name} (${m.email})` : m.email}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      {m.is_owner ? (
                        <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30 font-medium">
                          Owner
                        </span>
                      ) : (
                        <>
                          <select
                            aria-label={`Role for ${m.email}`}
                            value={m.role === "EDITOR" ? "EDITOR" : "VIEWER"}
                            disabled={updateMemberMut.isPending}
                            onChange={(e) =>
                              updateMemberMut.mutate({
                                membershipId: m.id,
                                role: e.target.value === "EDITOR" ? "EDITOR" : "VIEWER",
                              })
                            }
                            className="px-2 py-1 rounded-lg bg-slate-900 border border-slate-700 text-slate-200"
                          >
                            <option value="VIEWER">Viewer</option>
                            <option value="EDITOR">Editor</option>
                          </select>
                          <button
                            type="button"
                            aria-label={`Remove ${m.email}`}
                            onClick={() => setPendingRemoveMember(m)}
                            className="p-1.5 rounded-lg bg-slate-800 hover:bg-rose-500/20 text-slate-400 hover:text-rose-300"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex items-start gap-3">
                <Users className="h-5 w-5 text-sky-400 mt-0.5 shrink-0" />
                <div>
                  <h2 className="text-sm font-semibold text-slate-100">Shared Vault Access</h2>
                  <p className="text-xs text-slate-400 mt-0.5">
                    You have{" "}
                    <span className="font-semibold text-amber-300">
                      {activeRole === "EDITOR"
                        ? "Editor (View & Catalog)"
                        : "Viewer (Read-only)"}
                    </span>{" "}
                    access to{" "}
                    <span className="text-slate-200 font-medium">{activeWorkspaceObj?.name}</span>
                    {activeWorkspaceObj?.owner_email
                      ? ` owned by ${activeWorkspaceObj.owner_email}`
                      : ""}
                    . Owner BYOK API keys and vault configuration remain hidden.
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setConfirmLeaveOpen(true)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-300 text-xs font-medium"
              >
                <LogOut className="h-3.5 w-3.5" />
                Leave Shared Vault
              </button>
            </div>

            {membersQuery.isLoading && (
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <RefreshCw className="h-3.5 w-3.5 animate-spin text-amber-400" />
                <span>Loading vault members...</span>
              </div>
            )}

            {membersQuery.isError && (
              <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center justify-between gap-2">
                <span>
                  {(membersQuery.error as Error | null)?.message ||
                    "Failed to load vault members."}
                </span>
                <button
                  type="button"
                  onClick={() => void membersQuery.refetch()}
                  className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 font-semibold"
                >
                  Retry
                </button>
              </div>
            )}

            {members.length > 0 && (
              <div className="space-y-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Vault Members ({members.length})
                </h3>
                {members.map((m) => (
                  <div
                    key={m.id}
                    className="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-slate-950/70 border border-slate-800 text-xs"
                  >
                    <span className="text-slate-200 truncate">
                      {m.display_name ? `${m.display_name} (${m.email})` : m.email}
                    </span>
                    <span className="px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 text-[10px] font-medium">
                      {m.is_owner ? "Owner" : m.role === "EDITOR" ? "Editor" : "Viewer"}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      <ConfirmDialog
        open={pendingRemoveMember !== null}
        title="Remove Vault Member?"
        description={
          pendingRemoveMember
            ? `Remove ${pendingRemoveMember.email} from this shared vault? They will immediately lose access.`
            : ""
        }
        confirmLabel="Remove Member"
        isPending={removeMemberMut.isPending}
        onCancel={() => setPendingRemoveMember(null)}
        onConfirm={() => {
          if (pendingRemoveMember) removeMemberMut.mutate(pendingRemoveMember.id);
        }}
      />

      <ConfirmDialog
        open={confirmLeaveOpen}
        title="Leave Shared Vault?"
        description={`Are you sure you want to leave "${activeWorkspaceObj?.name || "this shared vault"}"? You can only regain access through a new invitation.`}
        confirmLabel="Leave Vault"
        isPending={leaveVaultMut.isPending}
        onCancel={() => setConfirmLeaveOpen(false)}
        onConfirm={() => leaveVaultMut.mutate()}
      />
    </>
  );
}
