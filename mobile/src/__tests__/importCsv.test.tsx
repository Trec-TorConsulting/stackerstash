import React from 'react';
import { render, screen, waitFor, fireEvent } from '@testing-library/react-native';
import { ImportCsvScreen } from '../screens/vault/ImportCsvScreen';
import { api } from '../services/api';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'user_1', email: 'test@example.com' },
    currentWorkspace: { id: 'ws_1', name: 'My Vault', default_currency: 'USD', role: 'OWNER' },
    workspaces: [{ id: 'ws_1', name: 'My Vault', default_currency: 'USD', role: 'OWNER' }],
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
      previewCsvImport: jest.fn(),
      importMappedCsv: jest.fn(),
    },
  };
});

describe('ImportCsvScreen', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    jest.clearAllMocks();
  });

  it('handles CSV selection, preview, and import in ImportCsvScreen', async () => {
    (api.previewCsvImport as jest.Mock).mockResolvedValue({
      detected_preset: 'coinsnap',
      headers: ['Coin Name', 'Year', 'Grade', 'Image'],
      target_fields: ['title', 'year', 'grade', 'image_url'],
      suggested_mapping: {
        'Coin Name': 'title',
        'Year': 'year',
        'Grade': 'grade',
        'Image': 'obverse_image_url',
      },
      total_rows: 581,
      sample_rows: [{ 'Coin Name': '1921 Morgan Dollar', 'Year': '1921' }],
      normalized_preview: [],
    });

    (api.importMappedCsv as jest.Mock).mockResolvedValue({
      created_count: 581,
      queued_appraisals: 581,
      errors: [],
      warnings: [],
    });

    render(
      <QueryClientProvider client={queryClient}>
        <ImportCsvScreen navigation={{ navigate: jest.fn() }} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('Import Collection CSV')).toBeTruthy();
      expect(screen.getByText('Select CSV Document')).toBeTruthy();
    });

    fireEvent.press(screen.getByText('Select CSV Document'));

    await waitFor(() => {
      expect(screen.getByText('CoinSnap Export')).toBeTruthy();
      expect(screen.getByText('581 items')).toBeTruthy();
      expect(screen.getByText('Import 581 Collectibles')).toBeTruthy();
    });

    fireEvent.press(screen.getByText('Import 581 Collectibles'));

    await waitFor(() => {
      expect(screen.getByText('Import Complete!')).toBeTruthy();
      expect(screen.getByText('Successfully added 581 items into your vault.')).toBeTruthy();
    });
  });
});
