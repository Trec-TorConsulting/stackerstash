import React from 'react';
import { Alert, Share } from 'react-native';
import { render, screen, waitFor, fireEvent, cleanup, act } from '@testing-library/react-native';
import * as Clipboard from 'expo-clipboard';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { VaultManagementModal } from '../screens/vault/VaultManagementModal';
import { InviteAcceptScreen } from '../screens/auth/InviteAcceptScreen';
import { ApiError, api } from '../services/api';
import * as storage from '../services/storage';

let mockRole: string | undefined = 'OWNER';
let mockUser: any = { id: 'u1', email: 'o@e.com' };
const mockSwitch = jest.fn();
const mockRefresh = jest.fn();
jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: mockUser,
    currentWorkspace: { id: 'ws_1', name: 'Main', role: mockRole },
    workspaces: [
      { id: 'ws_1', name: 'Main', role: 'OWNER', item_count: 3, default_currency: 'USD' },
      { id: 'ws_2', name: 'Other', role: 'VIEWER' },
    ],
    switchWorkspace: mockSwitch,
    refreshProfile: mockRefresh,
  }),
}));
jest.mock('../services/api', () => ({
  ...jest.requireActual('../services/api'),
  api: {
    getWorkspaceMembers: jest.fn(),
    getWorkspaceInvites: jest.fn(),
    createWorkspace: jest.fn(),
    createWorkspaceInvite: jest.fn(),
    deleteWorkspaceInvite: jest.fn(),
    removeWorkspaceMember: jest.fn(),
    previewInvite: jest.fn(),
    acceptInvite: jest.fn(),
    declineInvite: jest.fn(),
  },
}));

const alertLast = () => (Alert.alert as jest.Mock).mock.calls.at(-1)!;
const wrap = async (ui: React.ReactElement) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
};
const members = [
  { id: 'm1', email: 'owner@e.com', display_name: 'Owner', role: 'OWNER', is_owner: true },
  { id: 'm2', email: 'ed@e.com', display_name: '', role: 'EDITOR', is_owner: false },
];
const invite = { id: 'inv1', email: 'new@e.com', role: 'EDITOR', status: 'PENDING', workspace_name: '', invite_path: '/invite/tok1', token: '' };

beforeEach(() => {
  mockRole = 'OWNER';
  mockUser = { id: 'u1' };
  jest.clearAllMocks();
  (Alert.alert as jest.Mock).mockReset();
  (api.getWorkspaceMembers as jest.Mock).mockResolvedValue(members);
  (api.getWorkspaceInvites as jest.Mock).mockResolvedValue([]);
  mockSwitch.mockResolvedValue(undefined);
});
afterEach(async () => { await cleanup(); });

describe('VaultManagementModal: vaults tab', () => {
  it('lists vaults, switches, and closes', async () => {
    const onClose = jest.fn();
    await wrap(<VaultManagementModal visible onClose={onClose} />);
    expect(await screen.findByText('My Vaults (2)')).toBeTruthy();
    expect(screen.getByText('ACTIVE')).toBeTruthy();
    expect(screen.getByText('3 items • USD • Role: OWNER')).toBeTruthy();
    expect(screen.getByText('0 items • USD • Role: VIEWER')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Switch to vault Other'));
    await waitFor(() => expect(mockSwitch).toHaveBeenCalledWith('ws_2'));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
    await fireEvent.press(screen.getByTestId('vault-mgmt-close'));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it('reports switch failures', async () => {
    mockSwitch.mockRejectedValueOnce(new Error('denied')).mockRejectedValueOnce({});
    await wrap(<VaultManagementModal visible onClose={jest.fn()} />);
    await fireEvent.press(await screen.findByLabelText('Switch to vault Other'));
    await waitFor(() => expect(alertLast()).toEqual(['Error', 'denied']));
    await fireEvent.press(screen.getByLabelText('Switch to vault Other'));
    await waitFor(() => expect(alertLast()).toEqual(['Error', 'Failed to switch vault']));
  });

  it('creates vaults with validation, currency choice, and error handling', async () => {
    (api.createWorkspace as jest.Mock).mockRejectedValueOnce(new Error('limit')).mockRejectedValueOnce({}).mockResolvedValueOnce({});
    await wrap(<VaultManagementModal visible onClose={jest.fn()} />);
    await fireEvent.press(await screen.findByLabelText('Create new vault'));
    await fireEvent.press(screen.getByLabelText('Create vault'));
    expect(alertLast()).toEqual(['Validation Error', 'Please enter a vault name.']);
    await fireEvent.changeText(screen.getByLabelText('Vault name'), '  Coins ');
    await fireEvent.press(screen.getByLabelText('Currency EUR'));
    await fireEvent.press(screen.getByLabelText('Create vault'));
    await waitFor(() => expect(alertLast()).toEqual(['Error', 'limit']));
    expect(api.createWorkspace).toHaveBeenCalledWith({ name: 'Coins', default_currency: 'EUR' });
    await fireEvent.press(screen.getByLabelText('Create vault'));
    await waitFor(() => expect(alertLast()).toEqual(['Error', 'Failed to create vault.']));
    await fireEvent.press(screen.getByLabelText('Create vault'));
    await waitFor(() => expect(mockRefresh).toHaveBeenCalled());
    await waitFor(() => expect(screen.queryByLabelText('Vault name')).toBeNull());
    await fireEvent.press(screen.getByLabelText('Create new vault'));
    await fireEvent.press(screen.getByLabelText('Cancel creating vault'));
    expect(screen.queryByLabelText('Vault name')).toBeNull();
  });
});

describe('VaultManagementModal: collaborators tab', () => {
  const openTab = async () => {
    await wrap(<VaultManagementModal visible onClose={jest.fn()} />);
    await fireEvent.press(await screen.findByLabelText('Collaborators, 0').catch(() => screen.findByText(/Collaborators/)));
  };

  it('lists members and removes non-owners after confirmation', async () => {
    (api.removeWorkspaceMember as jest.Mock).mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error('nope')).mockRejectedValueOnce({});
    await openTab();
    expect(await screen.findByText('Owner')).toBeTruthy();
    expect(screen.getAllByText('ed@e.com').length).toBe(2); // name falls back to email
    expect(screen.queryByLabelText('Remove Owner')).toBeNull();
    await fireEvent.press(screen.getByLabelText('Remove ed@e.com'));
    expect(alertLast()[1]).toContain('ed@e.com');
    const confirm = () => alertLast()[2].find((b: any) => b.text === 'Remove');
    await act(async () => confirm().onPress());
    expect(api.removeWorkspaceMember).toHaveBeenCalledWith('ws_1', 'm2');
    await fireEvent.press(screen.getByLabelText('Remove ed@e.com'));
    await act(async () => confirm().onPress());
    expect(alertLast()).toEqual(['Error', 'nope']);
    await fireEvent.press(screen.getByLabelText('Remove ed@e.com'));
    await act(async () => confirm().onPress());
    expect(alertLast()).toEqual(['Error', 'Failed to remove member.']);
  });

  it('survives member / invite load failures', async () => {
    (api.getWorkspaceMembers as jest.Mock).mockRejectedValue(new Error('x'));
    (api.getWorkspaceInvites as jest.Mock).mockRejectedValue(new Error('x'));
    await openTab();
    expect(await screen.findByText('Collaborators (0)')).toBeTruthy();
  });

  it('validates and sends invites, choosing a role, then offers share / copy / dismiss', async () => {
    (api.createWorkspaceInvite as jest.Mock).mockRejectedValueOnce(new Error('seat limit')).mockRejectedValueOnce({}).mockResolvedValueOnce(invite);
    const share = jest.spyOn(Share, 'share').mockResolvedValue({ action: 'sharedAction' } as never);
    await openTab();
    await fireEvent.press(await screen.findByTestId('invite-open-btn'));
    await fireEvent.press(screen.getByTestId('invite-send-btn'));
    expect(alertLast()).toEqual(['Validation Error', 'Please enter a valid email address.']);
    await fireEvent.changeText(screen.getByTestId('invite-email-input'), 'no-at-sign');
    await fireEvent.press(screen.getByTestId('invite-send-btn'));
    expect(alertLast()[0]).toBe('Validation Error');
    await fireEvent.changeText(screen.getByTestId('invite-email-input'), ' new@e.com ');
    await fireEvent.press(screen.getByLabelText('Role VIEWER'));
    await fireEvent.press(screen.getByTestId('invite-send-btn'));
    await waitFor(() => expect(alertLast()).toEqual(['Invite Error', 'seat limit']));
    expect(api.createWorkspaceInvite).toHaveBeenCalledWith('ws_1', 'new@e.com', 'VIEWER');
    await fireEvent.press(screen.getByTestId('invite-send-btn'));
    await waitFor(() => expect(alertLast()).toEqual(['Invite Error', 'Failed to send invitation.']));
    await fireEvent.press(screen.getByTestId('invite-send-btn'));
    expect(await screen.findByTestId('invite-created-card')).toBeTruthy();

    await fireEvent.press(screen.getByTestId('invite-share-btn'));
    await waitFor(() => expect(share).toHaveBeenCalled());
    expect((share.mock.calls[0][0] as any).title).toBe('Join Main on Stackers Stash');
    await fireEvent.press(screen.getByTestId('invite-copy-btn'));
    expect(await screen.findByText('Copied!')).toBeTruthy();
    expect(Clipboard.setStringAsync).toHaveBeenCalledWith(expect.stringContaining('/invite/tok1'));
    await fireEvent.press(screen.getByLabelText('Dismiss invite link'));
    expect(screen.queryByTestId('invite-created-card')).toBeNull();
  });

  it('cancels the invite form and handles a null invite response', async () => {
    (api.createWorkspaceInvite as jest.Mock).mockResolvedValue(null);
    await openTab();
    await fireEvent.press(await screen.findByTestId('invite-open-btn'));
    await fireEvent.press(screen.getByLabelText('Cancel invite'));
    expect(screen.queryByTestId('invite-send-btn')).toBeNull();
    await fireEvent.press(screen.getByTestId('invite-open-btn'));
    await fireEvent.changeText(screen.getByTestId('invite-email-input'), 'a@b.c');
    await fireEvent.press(screen.getByTestId('invite-send-btn'));
    await waitFor(() => expect(screen.queryByTestId('invite-send-btn')).toBeNull());
    expect(screen.queryByTestId('invite-created-card')).toBeNull();
  });

  it('reports share and copy failures, and missing links', async () => {
    (api.createWorkspaceInvite as jest.Mock).mockResolvedValue(invite);
    jest.spyOn(Share, 'share').mockRejectedValueOnce(new Error('no share')).mockRejectedValueOnce({});
    (Clipboard.setStringAsync as jest.Mock).mockRejectedValueOnce(new Error('no clip')).mockRejectedValueOnce({});
    await openTab();
    await fireEvent.press(await screen.findByTestId('invite-open-btn'));
    await fireEvent.changeText(screen.getByTestId('invite-email-input'), 'a@b.c');
    await fireEvent.press(screen.getByTestId('invite-send-btn'));
    await screen.findByTestId('invite-created-card');
    await fireEvent.press(screen.getByTestId('invite-share-btn'));
    await waitFor(() => expect(alertLast()).toEqual(['Share Failed', 'no share']));
    await fireEvent.press(screen.getByTestId('invite-share-btn'));
    await waitFor(() => expect(alertLast()).toEqual(['Share Failed', 'Unable to open the share sheet.']));
    await fireEvent.press(screen.getByTestId('invite-copy-btn'));
    await waitFor(() => expect(alertLast()).toEqual(['Copy Failed', 'no clip']));
    await fireEvent.press(screen.getByTestId('invite-copy-btn'));
    await waitFor(() => expect(alertLast()).toEqual(['Copy Failed', 'Unable to copy the invite link.']));
  });

  it('copies pending invite links, shows "no link" for linkless invites, and revokes with error handling', async () => {
    (api.getWorkspaceInvites as jest.Mock).mockResolvedValue([invite, { ...invite, id: 'inv2', email: 'linkless@e.com', invite_path: '', token: '' }]);
    (api.deleteWorkspaceInvite as jest.Mock).mockRejectedValueOnce(new Error('busy')).mockRejectedValueOnce({}).mockResolvedValueOnce(undefined);
    await openTab();
    await screen.findByTestId('pending-invite-inv1');
    expect(screen.queryByTestId('pending-invite-copy-inv2')).toBeNull(); // no link controls for linkless invite
    await fireEvent.press(screen.getByTestId('pending-invite-copy-inv1'));
    await waitFor(() => expect(screen.getByLabelText('Invite link copied')).toBeTruthy());

    const revoke = (id: string) => fireEvent.press(screen.getByTestId(`pending-invite-revoke-${id}`));
    const confirmRevoke = async () => act(async () => alertLast()[2].find((b: any) => b.text === 'Revoke').onPress());
    await revoke('inv1');
    await confirmRevoke();
    expect(alertLast()).toEqual(['Error', 'busy']);
    await revoke('inv2');
    await confirmRevoke();
    expect(alertLast()).toEqual(['Error', 'Failed to revoke invite.']);
    await revoke('inv1');
    await confirmRevoke();
    expect(api.deleteWorkspaceInvite).toHaveBeenLastCalledWith('ws_1', 'inv1');
  });

  it('alerts when copying an invite without any link', async () => {
    (api.createWorkspaceInvite as jest.Mock).mockResolvedValue({ ...invite, invite_path: '', token: '' });
    await openTab();
    await fireEvent.press(await screen.findByTestId('invite-open-btn'));
    await fireEvent.changeText(screen.getByTestId('invite-email-input'), 'a@b.c');
    await fireEvent.press(screen.getByTestId('invite-send-btn'));
    await screen.findByTestId('invite-created-card');
    await fireEvent.press(screen.getByTestId('invite-copy-btn'));
    expect(alertLast()).toEqual(['No Link', 'This invitation does not have a shareable link.']);
  });
});

describe('InviteAcceptScreen', () => {
  const preview = { workspace_name: 'Silver', role: 'VIEWER', invited_by_email: 'o@e.com', expires_at: '2030-01-01T00:00:00Z' };
  const nav = () => ({ reset: jest.fn(), navigate: jest.fn() });

  it('rejects links without a token', async () => {
    await wrap(<InviteAcceptScreen route={{ params: {} }} navigation={nav()} />);
    expect(await screen.findByText('This invitation link is missing its token.')).toBeTruthy();
    expect(api.previewInvite).not.toHaveBeenCalled();
  });

  it('maps 404/410 and other preview errors, and goes back via reset', async () => {
    (api.previewInvite as jest.Mock).mockRejectedValueOnce(new ApiError('x', 404)).mockRejectedValueOnce(new Error('offline')).mockRejectedValueOnce({});
    const n = nav();
    await wrap(<InviteAcceptScreen route={{ params: { token: 't1' } }} navigation={n} />);
    expect(await screen.findByText('This invitation is no longer active or has expired.')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Go back'));
    expect(n.reset).toHaveBeenCalledWith({ index: 0, routes: [{ name: 'Main' }] });
    await cleanup();
    await wrap(<InviteAcceptScreen route={{ params: { token: 't2' } }} navigation={nav()} />);
    expect(await screen.findByText('offline')).toBeTruthy();
    await cleanup();
    await wrap(<InviteAcceptScreen route={{ params: { token: 't3' } }} navigation={nav()} />);
    expect(await screen.findByText('Unable to load this invitation.')).toBeTruthy();
  });

  it('goes to login when signed out and using reset after completion', async () => {
    mockUser = null;
    (api.previewInvite as jest.Mock).mockRejectedValue({});
    const n = nav();
    await wrap(<InviteAcceptScreen route={{ params: { token: 't' } }} navigation={n} />);
    await fireEvent.press(await screen.findByLabelText('Go back'));
    expect(n.reset).toHaveBeenCalledWith({ index: 0, routes: [{ name: 'Login' }] });
  });

  it('accepts: switches vault, refreshes, and shows completion; reports failures', async () => {
    (api.previewInvite as jest.Mock).mockResolvedValue(preview);
    (api.acceptInvite as jest.Mock).mockRejectedValueOnce(new Error('wrong email')).mockRejectedValueOnce({}).mockResolvedValueOnce({ id: 'ws9', name: 'Silver' });
    const setActive = jest.spyOn(storage, 'setActiveWorkspaceId').mockResolvedValue(undefined as never);
    const n = nav();
    await wrap(<InviteAcceptScreen route={{ params: { token: 'tk' } }} navigation={n} />);
    await fireEvent.press(await screen.findByTestId('invite-accept-btn'));
    expect(await screen.findByTestId('invite-error')).toHaveTextContent('wrong email');
    await fireEvent.press(screen.getByTestId('invite-accept-btn'));
    await waitFor(() => expect(screen.getByTestId('invite-error')).toHaveTextContent('Unable to accept this invitation.'));
    await fireEvent.press(screen.getByTestId('invite-accept-btn'));
    expect(await screen.findByText('You joined "Silver".')).toBeTruthy();
    expect(setActive).toHaveBeenCalledWith('ws9');
    expect(mockRefresh).toHaveBeenCalled();
    await fireEvent.press(screen.getByTestId('invite-continue'));
    expect(n.reset).toHaveBeenCalled();
  });

  it('declines and reports failures', async () => {
    (api.previewInvite as jest.Mock).mockResolvedValue(preview);
    (api.declineInvite as jest.Mock).mockRejectedValueOnce(new Error('already used')).mockRejectedValueOnce({}).mockResolvedValueOnce(undefined);
    await wrap(<InviteAcceptScreen route={{ params: { token: 'tk' } }} navigation={nav()} />);
    await fireEvent.press(await screen.findByTestId('invite-decline-btn'));
    expect(await screen.findByText('already used')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('invite-decline-btn'));
    await waitFor(() => expect(screen.getByTestId('invite-error')).toHaveTextContent('Unable to decline this invitation.'));
    await fireEvent.press(screen.getByTestId('invite-decline-btn'));
    expect(await screen.findByText('Invitation declined.')).toBeTruthy();
  });
});
