import React from 'react';
import { render, screen, waitFor, fireEvent } from '@testing-library/react-native';
import { VaultManagementModal } from '../screens/vault/VaultManagementModal';
import { api } from '../services/api';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'user_1', email: 'test@example.com' },
    currentWorkspace: { id: 'ws_1', name: 'My Vault', default_currency: 'USD', role: 'OWNER' },
    workspaces: [
      { id: 'ws_1', name: 'My Vault', default_currency: 'USD', role: 'OWNER', item_count: 5 },
      { id: 'ws_2', name: 'Secondary Stash', default_currency: 'USD', role: 'OWNER', item_count: 12 },
    ],
    switchWorkspace: jest.fn(),
    logout: jest.fn(),
    refreshProfile: jest.fn(),
  }),
}));

jest.mock('../services/api', () => {
  const actual = jest.requireActual('../services/api');
  return {
    ...actual,
    api: {
      getWorkspaceMembers: jest.fn(),
      getWorkspaceInvites: jest.fn(),
      createWorkspace: jest.fn(),
      createWorkspaceInvite: jest.fn(),
    },
  };
});

describe('VaultManagementModal', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    jest.clearAllMocks();
  });

  it('renders VaultManagementModal and shows user vaults and members', async () => {
    (api.getWorkspaceMembers as jest.Mock).mockResolvedValue([
      {
        id: 'mem_1',
        user_id: 'user_1',
        email: 'test@example.com',
        display_name: 'Numismatist',
        role: 'OWNER',
        is_owner: true,
        created_at: new Date().toISOString(),
      },
    ]);
    (api.getWorkspaceInvites as jest.Mock).mockResolvedValue([]);

    render(
      <QueryClientProvider client={queryClient}>
        <VaultManagementModal visible={true} onClose={jest.fn()} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Vaults & Collaboration')).toBeTruthy();
      expect(screen.getByText('Secondary Stash')).toBeTruthy();
    });
  });
});
