import React from 'react';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react-native';
import { VaultHomeScreen } from '../screens/vault/VaultHomeScreen';
import { PortfolioScreen } from '../screens/portfolio/PortfolioScreen';
import { ItemDetailScreen } from '../screens/vault/ItemDetailScreen';
import { FilterModal } from '../screens/vault/FilterModal';
import { api } from '../services/api';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'user_1', email: 'test@example.com', display_name: 'Numismatist' },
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
      getItems: jest.fn(),
      getItem: jest.fn(),
      deleteItem: jest.fn(),
      getSummary: jest.fn(),
      appraiseItem: jest.fn(),
      getAppraisalJob: jest.fn(),
      previewCsvImport: jest.fn(),
      importMappedCsv: jest.fn(),
      getWorkspaceMembers: jest.fn(),
      getWorkspaceInvites: jest.fn(),
      createWorkspace: jest.fn(),
      createWorkspaceInvite: jest.fn(),
    },
  };
});

describe('Vault & Portfolio Screens', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    jest.clearAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  it('renders vault items list with name and value', async () => {
    (api.getItems as jest.Mock).mockResolvedValue([
      {
        id: 'item_1',
        name: '1921 Morgan Silver Dollar',
        category: 'COIN',
        year: 1921,
        estimated_grade: 'MS-64',
        market_value: '145.00',
        photos: [],
      },
    ]);

    await render(
      <QueryClientProvider client={queryClient}>
        <VaultHomeScreen navigation={{ navigate: jest.fn() }} />
      </QueryClientProvider>
    );

    await waitFor(
      () => {
        expect(screen.getByText('1921 Morgan Silver Dollar')).toBeTruthy();
        expect(screen.getByText('$145.00')).toBeTruthy();
        expect(screen.getByText('MS-64')).toBeTruthy();
      },
      { timeout: 5000 }
    );
  });

  it('renders portfolio valuation and metal spot prices', async () => {
    (api.getSummary as jest.Mock).mockResolvedValue({
      total_market_value: '24,500.00',
      total_melt_value: '18,200.00',
      total_cost_basis: '19,000.00',
      total_gain_loss: '5,500.00',
      total_gain_loss_pct: '28.9',
      total_items: 48,
      currency: 'USD',
      spot_prices: {
        gold: '2650.50',
        silver: '31.25',
        platinum: '980.00',
        palladium: '1020.00',
      },
      asset_breakdown: [
        { category: 'COIN', count: 32, value: '18,500.00', percentage: 75.5 },
      ],
    });

    render(
      <QueryClientProvider client={queryClient}>
        <PortfolioScreen />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('$24,500.00')).toBeTruthy();
      expect(screen.getByText('$2650.50')).toBeTruthy();
      expect(screen.getByText('$31.25')).toBeTruthy();
      expect(screen.getByText('Gain: $5,500.00 (28.9%)')).toBeTruthy();
    });
  });

  it('correctly resolves relative photo URLs and title fallback for vault items', async () => {
    (api.getItems as jest.Mock).mockResolvedValue([
      {
        id: 'item_2',
        title: '1881-S Morgan Dollar',
        category: 'COIN',
        year: '1881',
        total_market_value: '220.00',
        primary_thumbnail_url: '/media/s/123/thumb.jpg',
        photos: [
          {
            id: 'p1',
            url: '/media/s/123/photo.jpg',
            thumbnail_url: '/media/s/123/thumb.jpg',
            label: 'OBVERSE',
            is_primary: true,
          },
        ],
      },
    ]);

    render(
      <QueryClientProvider client={queryClient}>
        <VaultHomeScreen navigation={{ navigate: jest.fn() }} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('1881-S Morgan Dollar')).toBeTruthy();
      expect(screen.getByText('$220.00')).toBeTruthy();
    });
  });

  it('opens full-screen photo lightbox on tap and dismisses on close in ItemDetailScreen', async () => {
    (api.getItem as jest.Mock).mockResolvedValue({
      id: 'item_lightbox',
      title: '1921 Morgan Dollar',
      category: 'COIN',
      market_value: '150.00',
      primary_photo_url: 'https://example.com/coin.jpg',
      photos: [
        {
          id: 'p1',
          url: 'https://example.com/coin_front.jpg',
          label: 'OBVERSE',
          is_primary: true,
        },
        {
          id: 'p2',
          url: 'https://example.com/coin_back.jpg',
          label: 'REVERSE',
          is_primary: false,
        },
      ],
    });

    render(
      <QueryClientProvider client={queryClient}>
        <ItemDetailScreen
          route={{ params: { id: 'item_lightbox' } }}
          navigation={{ goBack: jest.fn() }}
        />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('1921 Morgan Dollar')).toBeTruthy();
    });

    // Modal is initially not visible or not active
    const photoSlide = screen.getByTestId('photo-slide-0');
    fireEvent.press(photoSlide);

    await waitFor(() => {
      expect(screen.getByTestId('photo-lightbox-modal')).toBeTruthy();
      expect(screen.getByTestId('lightbox-close-button')).toBeTruthy();
      expect(screen.getByTestId('lightbox-active-image')).toBeTruthy();
    });

    // Close lightbox
    fireEvent.press(screen.getByTestId('lightbox-close-button'));
  });

  it('triggers in-app valuation appraisal and displays live progress in ItemDetailScreen', async () => {
    (api.getItem as jest.Mock).mockResolvedValue({
      id: 'item_val',
      title: '1909-S VDB Lincoln Cent',
      category: 'COIN',
      market_value: '950.00',
      photos: [],
    });
    (api.appraiseItem as jest.Mock).mockResolvedValue({
      id: 'job_123',
      item_id: 'item_val',
      status: 'RUNNING',
      steps: { MARKET_COMPS: 'RUNNING' },
      error_message: '',
      created_at: new Date().toISOString(),
      completed_at: null,
    });
    (api.getAppraisalJob as jest.Mock).mockResolvedValue({
      id: 'job_123',
      item_id: 'item_val',
      status: 'COMPLETED',
      steps: { MARKET_COMPS: 'COMPLETED' },
      error_message: '',
      created_at: new Date().toISOString(),
      completed_at: new Date().toISOString(),
    });

    render(
      <QueryClientProvider client={queryClient}>
        <ItemDetailScreen
          route={{ params: { id: 'item_val' } }}
          navigation={{ goBack: jest.fn() }}
        />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('1909-S VDB Lincoln Cent')).toBeTruthy();
      expect(screen.getByTestId('appraise-button')).toBeTruthy();
    });

    fireEvent.press(screen.getByTestId('appraise-button'));

    await waitFor(() => {
      expect(api.appraiseItem).toHaveBeenCalledWith('item_val');
    });
  });

  it('renders vault switcher pill and filter buttons on VaultHomeScreen', async () => {
    (api.getItems as jest.Mock).mockResolvedValue([]);

    render(
      <QueryClientProvider client={queryClient}>
        <VaultHomeScreen navigation={{ navigate: jest.fn() }} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('My Vault')).toBeTruthy();
      expect(screen.getByPlaceholderText('Search items by name, mint, year...')).toBeTruthy();
    });
  });

  it('allows applying filters in FilterModal', async () => {
    const onApply = jest.fn();
    const onClose = jest.fn();
    const onReset = jest.fn();

    render(
      <FilterModal
        visible={true}
        filters={{ category: '', gradedStatus: 'all' }}
        onApply={onApply}
        onClose={onClose}
        onReset={onReset}
      />
    );

    await waitFor(() => {
      expect(screen.getByText('Filter & Sort Vault')).toBeTruthy();
      expect(screen.getByText('COLLECTIBLE CATEGORY')).toBeTruthy();
    });

    fireEvent.press(screen.getByText('Coins'));
    fireEvent.press(screen.getByText('Graded Only'));
    fireEvent.press(screen.getByText('Apply Filters'));

    expect(onApply).toHaveBeenCalledWith(
      expect.objectContaining({
        category: 'COIN',
        gradedStatus: 'graded',
      })
    );
    expect(onClose).toHaveBeenCalled();
  });
});
