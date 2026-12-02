import React from 'react';
import { Alert, Share, Text } from 'react-native';
import { render, screen, waitFor, fireEvent, act, cleanup } from '@testing-library/react-native';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as Clipboard from 'expo-clipboard';
import * as Sharing from 'expo-sharing';
import { VaultManagementModal } from '../screens/vault/VaultManagementModal';
import { InviteAcceptScreen } from '../screens/auth/InviteAcceptScreen';
import { SettingsScreen } from '../screens/settings/SettingsScreen';
import { ItemDetailScreen } from '../screens/vault/ItemDetailScreen';
import { VaultHomeScreen } from '../screens/vault/VaultHomeScreen';
import { ContainersScreen } from '../screens/vault/ContainersScreen';
import { ErrorBoundary } from '../components/ErrorBoundary';
import { api } from '../services/api';
import { getPendingInviteToken, setPendingInviteToken } from '../services/storage';

let mockRole: string | undefined = 'OWNER';
let mockUser: any = { id: 'user_1', email: 'collector@example.com', display_name: 'Silver Stacker' };
const mockLogout = jest.fn();
const mockRefreshProfile = jest.fn();

jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: mockUser,
    currentWorkspace: mockRole ? { id: 'ws_1', name: 'My Vault', default_currency: 'USD', role: mockRole } : null,
    workspaces: [{ id: 'ws_1', name: 'My Vault', default_currency: 'USD', role: mockRole, item_count: 1 }],
    switchWorkspace: jest.fn(),
    logout: mockLogout,
    refreshProfile: mockRefreshProfile,
  }),
}));

jest.mock('../services/api', () => {
  const actual = jest.requireActual('../services/api');
  return {
    ...actual,
    api: {
      getItems: jest.fn(),
      getItem: jest.fn(),
      deleteItem: jest.fn(),
      duplicateItem: jest.fn(),
      createItem: jest.fn(),
      updateItem: jest.fn(),
      getContainers: jest.fn(),
      createContainer: jest.fn(),
      deleteContainer: jest.fn(),
      updateContainer: jest.fn(),
      bulkUpdateItems: jest.fn(),
      getWorkspaceMembers: jest.fn(),
      getWorkspaceInvites: jest.fn(),
      createWorkspace: jest.fn(),
      createWorkspaceInvite: jest.fn(),
      deleteWorkspaceInvite: jest.fn(),
      previewInvite: jest.fn(),
      acceptInvite: jest.fn(),
      declineInvite: jest.fn(),
      getCredentials: jest.fn(),
      getWorkspaceSettings: jest.fn(),
      updateWorkspaceSettings: jest.fn(),
      getBillingStatus: jest.fn(),
      deleteAccount: jest.fn(),
      getInsuranceReport: jest.fn(),
      getItemValuations: jest.fn(),
    },
  };
});

const wrap = async (ui: React.ReactElement) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return await render(<QueryClientProvider client={queryClient}>{ui}</QueryClientProvider>);
};

beforeEach(() => {
  mockRole = 'OWNER';
  mockUser = { id: 'user_1', email: 'collector@example.com', display_name: 'Silver Stacker' };
  jest.clearAllMocks();
  (api.getWorkspaceMembers as jest.Mock).mockResolvedValue([]);
  (api.getWorkspaceInvites as jest.Mock).mockResolvedValue([]);
  (api.getContainers as jest.Mock).mockResolvedValue([]);
  (api.getItemValuations as jest.Mock).mockResolvedValue([]);
});

afterEach(() => cleanup());

const pendingInvite = {
  id: 'inv_1',
  email: 'friend@example.com',
  role: 'EDITOR',
  status: 'PENDING',
  workspace_name: 'My Vault',
  token: '',
  invite_path: '/invite/tok_abc',
};

describe('VaultManagementModal invites & RBAC', () => {
  it('shares and copies a pending invite link and confirms before revoking', async () => {
    (api.getWorkspaceInvites as jest.Mock).mockResolvedValue([pendingInvite]);
    const shareSpy = jest.spyOn(Share, 'share').mockResolvedValue({ action: 'sharedAction' } as any);
    const alertSpy = jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);

    await wrap(<VaultManagementModal visible onClose={jest.fn()} />);
    await fireEvent.press(await screen.findByText(/Collaborators/));

    await fireEvent.press(await screen.findByTestId('pending-invite-share-inv_1'));
    await waitFor(() => expect(shareSpy).toHaveBeenCalledTimes(1));
    const shared = shareSpy.mock.calls[0][0] as { message: string };
    expect(shared.message).toContain('/invite/tok_abc');
    expect(shared.message).toContain('stackerstash://invite/tok_abc');

    await act(async () => {
      await fireEvent.press(screen.getByTestId('pending-invite-copy-inv_1'));
    });
    await waitFor(() => expect(Clipboard.setStringAsync).toHaveBeenCalled());
    expect((Clipboard.setStringAsync as jest.Mock).mock.calls[0][0]).toContain('/invite/tok_abc');

    // Revoke must ask for confirmation first
    await fireEvent.press(screen.getByTestId('pending-invite-revoke-inv_1'));
    expect(api.deleteWorkspaceInvite).not.toHaveBeenCalled();
    expect(alertSpy).toHaveBeenCalledWith(
      'Revoke Invitation',
      expect.stringContaining('friend@example.com'),
      expect.any(Array)
    );
    const buttons = alertSpy.mock.calls.at(-1)?.[2] as Array<{ text: string; onPress?: () => void }>;
    (api.deleteWorkspaceInvite as jest.Mock).mockResolvedValue(undefined);
    await act(async () => {
      buttons.find((b) => b.text === 'Revoke')?.onPress?.();
    });
    expect(api.deleteWorkspaceInvite).toHaveBeenCalledWith('ws_1', 'inv_1');
  });

  it('surfaces the invite link right after creating an invite', async () => {
    (api.createWorkspaceInvite as jest.Mock).mockResolvedValue(pendingInvite);
    await wrap(<VaultManagementModal visible onClose={jest.fn()} />);
    await fireEvent.press(await screen.findByText(/Collaborators/));
    await fireEvent.press(await screen.findByTestId('invite-open-btn'));
    await fireEvent.changeText(screen.getByTestId('invite-email-input'), 'friend@example.com');
    await act(async () => {
      await fireEvent.press(screen.getByTestId('invite-send-btn'));
    });
    await waitFor(() => expect(screen.getByTestId('invite-created-card')).toBeTruthy());
    expect(screen.getByTestId('invite-created-link').props.children).toContain('/invite/tok_abc');
    expect(screen.getByTestId('invite-share-btn')).toBeTruthy();
    expect(screen.getByTestId('invite-copy-btn')).toBeTruthy();
  });

  it.each(['EDITOR', 'VIEWER', undefined])('hides invite management for role %p', async (role) => {
    mockRole = role as any;
    (api.getWorkspaceInvites as jest.Mock).mockResolvedValue([pendingInvite]);
    await wrap(<VaultManagementModal visible onClose={jest.fn()} />);
    await fireEvent.press(await screen.findByText(/Collaborators/));
    if (role) await screen.findByText('friend@example.com');
    expect(screen.queryByTestId('invite-open-btn')).toBeNull();
    expect(screen.queryByTestId('pending-invite-revoke-inv_1')).toBeNull();
    expect(screen.queryByTestId('pending-invite-share-inv_1')).toBeNull();
  });
});

describe('InviteAcceptScreen', () => {
  const preview = {
    workspace_name: 'Silver Stash',
    role: 'VIEWER',
    invited_by_email: 'owner@example.com',
    expires_at: '2030-01-01T00:00:00Z',
    is_expired: false,
  };

  it('accepts an invitation when signed in', async () => {
    (api.previewInvite as jest.Mock).mockResolvedValue(preview);
    (api.acceptInvite as jest.Mock).mockResolvedValue({ id: 'ws_new', name: 'Silver Stash' });
    await wrap(<InviteAcceptScreen route={{ params: { token: 'tok_1' } }} navigation={{ reset: jest.fn(), navigate: jest.fn() }} />);
    await screen.findByTestId('invite-preview');
    expect(api.previewInvite).toHaveBeenCalledWith('tok_1');
    await act(async () => {
      await fireEvent.press(screen.getByTestId('invite-accept-btn'));
    });
    await waitFor(() => expect(screen.getByTestId('invite-done')).toBeTruthy());
    expect(api.acceptInvite).toHaveBeenCalledWith('tok_1');
    expect(mockRefreshProfile).toHaveBeenCalled();
  });

  it('stores the pending token and routes to Login when signed out', async () => {
    mockUser = null;
    (api.previewInvite as jest.Mock).mockResolvedValue(preview);
    const navigate = jest.fn();
    await wrap(<InviteAcceptScreen route={{ params: { token: 'tok_signed_out' } }} navigation={{ reset: jest.fn(), navigate }} />);
    await screen.findByTestId('invite-preview');
    expect(screen.queryByTestId('invite-accept-btn')).toBeNull();
    await fireEvent.press(screen.getByTestId('invite-signin-btn'));
    expect(navigate).toHaveBeenCalledWith('Login');
    expect(getPendingInviteToken()).toBe('tok_signed_out');
    setPendingInviteToken(null);
  });

  it('shows an unavailable state for expired or revoked invites', async () => {
    const { ApiError } = jest.requireActual('../services/api');
    (api.previewInvite as jest.Mock).mockRejectedValue(new ApiError('gone', 410));
    await wrap(<InviteAcceptScreen route={{ params: { token: 'dead' } }} navigation={{ reset: jest.fn(), navigate: jest.fn() }} />);
    await screen.findByTestId('invite-unavailable');
  });
});

describe('SettingsScreen billing, insurance report & account deletion', () => {
  beforeEach(() => {
    (api.getCredentials as jest.Mock).mockResolvedValue([]);
    (api.getWorkspaceSettings as jest.Mock).mockResolvedValue({ default_currency: 'USD', auto_sort_enabled: true });
    (api.getBillingStatus as jest.Mock).mockResolvedValue({
      tier: 'PRO',
      plan_name: 'Stacker Pro',
      status: 'active',
      source: 'APPLE',
      owned_vaults_used: 1,
      owned_vaults_limit: 5,
      active_items_used: 12,
      active_items_limit: null,
      cancel_at_period_end: true,
    });
  });

  it('shows the real subscription tier from billing status', async () => {
    await wrap(<SettingsScreen />);
    await waitFor(() => expect(screen.getByTestId('tier-badge')).toBeTruthy());
    expect(screen.getByText('STACKER PRO')).toBeTruthy();
    expect(screen.getByTestId('subscription-status').props.children.join('')).toContain('cancels at period end');
  });

  it('offers a retry instead of a fake tier when billing fails', async () => {
    (api.getBillingStatus as jest.Mock).mockRejectedValue(new Error('boom'));
    await wrap(<SettingsScreen />);
    await waitFor(() => expect(screen.getByTestId('tier-retry-btn')).toBeTruthy());
    expect(screen.queryByTestId('tier-badge')).toBeNull();
  });

  it('exports and shares the insurance report PDF', async () => {
    (api.getInsuranceReport as jest.Mock).mockResolvedValue({
      generated_at: '2026-01-01T00:00:00Z',
      workspace_name: 'My Vault',
      item_count: 1,
      total_market_value: '100',
      total_melt_value: '50',
      items: [
        {
          title: 'Coin', category: 'COIN', quantity: 1, container: '', metal_type: 'SILVER',
          fine_troy_oz: '1', grading_service: 'NONE', cert_number: '', serial_number: '',
          replacement_value: '100', is_estimate: false,
        },
      ],
    });
    await wrap(<SettingsScreen />);
    await act(async () => {
      await fireEvent.press(await screen.findByTestId('insurance-report-btn'));
    });
    await waitFor(() => expect(Sharing.shareAsync).toHaveBeenCalled());
    expect((Sharing.shareAsync as jest.Mock).mock.calls[0][0]).toBe('file:///mock_report.pdf');
  });

  it('lets any role (even Viewer) delete their own account in-app', async () => {
    mockRole = 'VIEWER';
    (api.deleteAccount as jest.Mock).mockResolvedValue(undefined);
    await wrap(<SettingsScreen />);
    await fireEvent.press(await screen.findByTestId('open-delete-account-btn'));
    await fireEvent.changeText(screen.getByTestId('delete-account-password-input'), 'hunter2');
    await act(async () => {
      await fireEvent.press(screen.getByTestId('confirm-delete-account-btn'));
    });
    await waitFor(() => expect(api.deleteAccount).toHaveBeenCalledWith('hunter2'));
    await waitFor(() => expect(mockLogout).toHaveBeenCalled());
  });

  it('hides BYOK editing for non-owners', async () => {
    mockRole = 'EDITOR';
    await wrap(<SettingsScreen />);
    await screen.findByText('Google Gemini API');
    expect(screen.queryByTestId('edit-credential-GEMINI')).toBeNull();
    expect(screen.getByTestId('owner-only-note')).toBeTruthy();
  });
});

describe('ItemDetailScreen RBAC, retry & actions', () => {
  const item = {
    id: 'item_1',
    title: '1921 Morgan Dollar',
    category: 'COIN',
    market_value: '150.00',
    photos: [{ id: 'p1', url: 'https://example.com/a.jpg', label: 'OBVERSE', is_primary: true }],
  };
  const nav = () => ({ goBack: jest.fn(), navigate: jest.fn(), push: jest.fn() });

  it('owner sees edit / duplicate / delete and photo tools', async () => {
    (api.getItem as jest.Mock).mockResolvedValue(item);
    await wrap(<ItemDetailScreen route={{ params: { id: 'item_1' } }} navigation={nav()} />);
    await screen.findByText('1921 Morgan Dollar');
    expect(screen.getByTestId('edit-item-button')).toBeTruthy();
    expect(screen.getByTestId('duplicate-item-button')).toBeTruthy();
    expect(screen.getByTestId('delete-item-button')).toBeTruthy();
    expect(screen.getByTestId('photo-tools')).toBeTruthy();
    expect(screen.queryByTestId('view-only-banner')).toBeNull();
  });

  it.each(['VIEWER', undefined])('role %p is view-only (fail-closed)', async (role) => {
    mockRole = role as any;
    (api.getItem as jest.Mock).mockResolvedValue({ ...item, is_shared: false });
    await wrap(<ItemDetailScreen route={{ params: { id: 'item_1' } }} navigation={nav()} />);
    await screen.findByText('1921 Morgan Dollar');
    expect(screen.getByTestId('view-only-banner')).toBeTruthy();
    expect(screen.queryByTestId('edit-item-button')).toBeNull();
    expect(screen.queryByTestId('duplicate-item-button')).toBeNull();
    expect(screen.queryByTestId('delete-item-button')).toBeNull();
    expect(screen.queryByTestId('photo-tools')).toBeNull();
  });

  it('duplicates the item after confirmation', async () => {
    (api.getItem as jest.Mock).mockResolvedValue(item);
    (api.duplicateItem as jest.Mock).mockResolvedValue({ ...item, id: 'item_copy' });
    const alertSpy = jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);
    const navigation = nav();
    await wrap(<ItemDetailScreen route={{ params: { id: 'item_1' } }} navigation={navigation} />);
    await fireEvent.press(await screen.findByTestId('duplicate-item-button'));
    const buttons = alertSpy.mock.calls.at(-1)?.[2] as Array<{ text: string; onPress?: () => void }>;
    await act(async () => {
      await buttons.find((b) => b.text === 'Duplicate')?.onPress?.();
    });
    expect(api.duplicateItem).toHaveBeenCalledWith('item_1');
    expect(navigation.push).toHaveBeenCalledWith('ItemDetail', { id: 'item_copy' });
  });

  it('shows an error state with Retry that refetches', async () => {
    (api.getItem as jest.Mock).mockRejectedValueOnce(new Error('server down'));
    await wrap(<ItemDetailScreen route={{ params: { id: 'item_1' } }} navigation={nav()} />);
    await screen.findByTestId('item-error');
    (api.getItem as jest.Mock).mockResolvedValue(item);
    await act(async () => {
      await fireEvent.press(screen.getByTestId('item-retry-button'));
    });
    await screen.findByText('1921 Morgan Dollar');
  });
});

describe('VaultHomeScreen manual add & containers entry', () => {
  beforeEach(() => {
    (api.getItems as jest.Mock).mockResolvedValue([]);
  });

  it('owner/editor can add items manually and open containers', async () => {
    mockRole = 'EDITOR';
    const navigation = { navigate: jest.fn() };
    await wrap(<VaultHomeScreen navigation={navigation} />);
    await fireEvent.press(await screen.findByTestId('add-item-btn'));
    expect(screen.getAllByText(/Item|Title|Name/i).length).toBeGreaterThan(0);
    await fireEvent.press(screen.getByTestId('containers-btn'));
    expect(navigation.navigate).toHaveBeenCalledWith('Containers');
    expect(screen.getByTestId('import-csv-btn')).toBeTruthy();
  });

  it('viewer cannot add or import', async () => {
    mockRole = 'VIEWER';
    await wrap(<VaultHomeScreen navigation={{ navigate: jest.fn() }} />);
    await screen.findByTestId('containers-btn');
    expect(screen.queryByTestId('add-item-btn')).toBeNull();
    expect(screen.queryByTestId('import-csv-btn')).toBeNull();
  });
});

describe('ContainersScreen', () => {
  const tree = [
    {
      id: 'c1', name: 'Home Safe', container_type: 'SAFE', parent_id: null, item_count: 2,
      children: [{ id: 'c2', name: 'Top Shelf', container_type: 'BOX', parent_id: 'c1', item_count: 1, children: [] }],
    },
  ];

  it('renders the container tree with management actions for editors', async () => {
    (api.getContainers as jest.Mock).mockResolvedValue(tree);
    await wrap(<ContainersScreen />);
    await screen.findByText('Home Safe');
    expect(screen.getByText('Top Shelf')).toBeTruthy();
    expect(screen.getByTestId('add-root-container')).toBeTruthy();
    expect(screen.getByTestId('delete-container-c1')).toBeTruthy();
  });

  it('is read-only for viewers', async () => {
    mockRole = 'VIEWER';
    (api.getContainers as jest.Mock).mockResolvedValue(tree);
    await wrap(<ContainersScreen />);
    await screen.findByText('Home Safe');
    expect(screen.getByTestId('containers-view-only')).toBeTruthy();
    expect(screen.queryByTestId('add-root-container')).toBeNull();
    expect(screen.queryByTestId('delete-container-c1')).toBeNull();
  });
});

describe('ErrorBoundary', () => {
  it('catches render crashes and recovers via Try Again', async () => {
    let shouldThrow = true;
    const Bomb = () => {
      if (shouldThrow) throw new Error('boom');
      return <Text>recovered</Text>;
    };
    const errSpy = jest.spyOn(console, 'error').mockImplementation(() => undefined);
    await render(
      <ErrorBoundary>
        <Bomb />
      </ErrorBoundary>
    );
    expect(screen.getByTestId('error-boundary-fallback')).toBeTruthy();
    shouldThrow = false;
    await fireEvent.press(screen.getByTestId('error-boundary-retry'));
    expect(screen.getByText('recovered')).toBeTruthy();
    errSpy.mockRestore();
  });
});
