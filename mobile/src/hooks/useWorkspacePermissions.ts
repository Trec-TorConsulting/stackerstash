import { useAuth } from '../context/AuthContext';
import { resolveWorkspacePermissions, type WorkspacePermissions } from '../utils/rbac';

export function useWorkspacePermissions(): WorkspacePermissions {
  const { currentWorkspace } = useAuth();
  return resolveWorkspacePermissions(currentWorkspace?.role);
}
