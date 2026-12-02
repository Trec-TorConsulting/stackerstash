import React from 'react';
import { render, screen, waitFor, fireEvent } from '@testing-library/react-native';
import { SettingsScreen } from '../screens/settings/SettingsScreen';
import { api } from '../services/api';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'user_1', email: 'collector@example.com', display_name: 'Silver Stacker' },
    currentWorkspace: { id: 'ws_1', name: 'Master Vault', default_currency: 'USD', role: 'OWNER' },
    workspaces: [{ id: 'ws_1', name: 'Master Vault', default_currency: 'USD', role: 'OWNER' }],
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
      getCredentials: jest.fn(),
      upsertCredential: jest.fn(),
      deleteCredential: jest.fn(),
      getWorkspaceSettings: jest.fn(),
      updateWorkspaceSettings: jest.fn(),
    },
  };
});

describe('SettingsScreen & BYOK Keys', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    jest.clearAllMocks();
  });

  it('renders collector profile and BYOK providers status', async () => {
    (api.getCredentials as jest.Mock).mockResolvedValue([
      {
        provider: 'GEMINI',
        label: 'Google Gemini API',
        is_configured: true,
        masked_hint: 'sk-...4921',
        updated_at: new Date().toISOString(),
      },
    ]);
    (api.getWorkspaceSettings as jest.Mock).mockResolvedValue({
      id: 'ws_1',
      name: 'Master Vault',
      default_currency: 'USD',
      auto_sort_enabled: true,
    });

    render(
      <QueryClientProvider client={queryClient}>
        <SettingsScreen />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Silver Stacker')).toBeTruthy();
      expect(screen.getByText('collector@example.com')).toBeTruthy();
      expect(screen.getByText('AI VISION & BYOK KEYS')).toBeTruthy();
      expect(screen.getByText(/Configured \(sk-...4921\)/)).toBeTruthy();
      expect(screen.getAllByText('Using Default Server AI').length).toBeGreaterThanOrEqual(1);
    });
  });

  it('allows entering and saving a new BYOK API key', async () => {
    (api.getCredentials as jest.Mock).mockResolvedValue([]);
    (api.getWorkspaceSettings as jest.Mock).mockResolvedValue({
      id: 'ws_1',
      name: 'Master Vault',
      default_currency: 'USD',
      auto_sort_enabled: true,
    });
    (api.upsertCredential as jest.Mock).mockResolvedValue({
      provider: 'GEMINI',
      label: 'Google Gemini API',
      is_configured: true,
      masked_hint: 'sk-...test',
      updated_at: new Date().toISOString(),
    });

    render(
      <QueryClientProvider client={queryClient}>
        <SettingsScreen />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Google Gemini API')).toBeTruthy();
    });

    fireEvent.press(screen.getByTestId('edit-credential-GEMINI'));

    await waitFor(() => {
      expect(screen.getByTestId('api-key-input')).toBeTruthy();
      expect(screen.getByTestId('save-key-button')).toBeTruthy();
    });

    fireEvent.changeText(screen.getByTestId('api-key-input'), 'sk-testkey123456789');

    await waitFor(() => {
      expect(screen.getByTestId('api-key-input').props.value).toBe('sk-testkey123456789');
    });

    fireEvent.press(screen.getByTestId('save-key-button'));

    await waitFor(() => {
      expect(api.upsertCredential).toHaveBeenCalledWith('GEMINI', 'sk-testkey123456789');
    });
  });
});
