import type { WorkspaceRole } from '../services/api';

export interface WorkspacePermissions {
  role: WorkspaceRole | null;
  isOwner: boolean;
  canEdit: boolean;
}

/**
 * Fail-closed RBAC. Only an explicit OWNER / EDITOR role grants privileges.
 * A missing/unknown role (or `!is_shared`) never grants owner access.
 */
export function resolveWorkspacePermissions(role?: string | null): WorkspacePermissions {
  const normalized: WorkspaceRole | null =
    role === 'OWNER' || role === 'EDITOR' || role === 'VIEWER' ? role : null;
  return {
    role: normalized,
    isOwner: normalized === 'OWNER',
    canEdit: normalized === 'OWNER' || normalized === 'EDITOR',
  };
}
