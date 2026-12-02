import { PRODUCTION_API_URL } from '../services/storage';
import type { WorkspaceInvitation } from '../services/api';

export const INVITE_DEEP_LINK_SCHEME = 'stackerstash://invite/';

/** Token is the last path segment of `invite_path` (falls back to `token`). */
export function extractInviteToken(invite: Pick<WorkspaceInvitation, 'invite_path' | 'token'>): string {
  const fromPath = (invite.invite_path || '').split('?')[0].split('/').filter(Boolean).pop();
  return (fromPath || invite.token || '').trim();
}

export function buildInviteLinks(invite: Pick<WorkspaceInvitation, 'invite_path' | 'token'>) {
  const token = extractInviteToken(invite);
  const path = invite.invite_path || (token ? `/invite/${token}` : '');
  const base = PRODUCTION_API_URL.replace(/\/+$/, '');
  const webUrl = path ? (path.startsWith('http') ? path : `${base}${path.startsWith('/') ? '' : '/'}${path}`) : '';
  const deepLink = token ? `${INVITE_DEEP_LINK_SCHEME}${encodeURIComponent(token)}` : '';
  return { token, webUrl, deepLink };
}

export function buildInviteMessage(
  invite: Pick<WorkspaceInvitation, 'invite_path' | 'token' | 'workspace_name' | 'role'>
): string {
  const { webUrl, deepLink } = buildInviteLinks(invite);
  const lines = [
    `You're invited to join the "${invite.workspace_name}" vault on Stackers Stash as ${invite.role}.`,
    webUrl ? `Accept here: ${webUrl}` : '',
    deepLink ? `Open in the app: ${deepLink}` : '',
  ];
  return lines.filter(Boolean).join('\n');
}

/** Parse a `stackerstash://invite/:token` or `https://host/invite/:token` URL. */
export function parseInviteUrl(url: string): string | null {
  const m = /(?:stackerstash:\/\/|https?:\/\/[^/]+\/)invite\/([^/?#]+)/i.exec(url || '');
  return m ? decodeURIComponent(m[1]) : null;
}
