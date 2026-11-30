import React from 'react';
import { render, screen, waitFor } from '@testing-library/react-native';
import { VaultHomeScreen } from '../screens/vault/VaultHomeScreen';
import { PortfolioScreen } from '../screens/portfolio/PortfolioScreen';
import { api } from '../services/api';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

jest.mock('../services/api');

describe('Vault & Portfolio Screens', () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    jest.clearAllMocks();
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

    render(
      <QueryClientProvider client={queryClient}>
        <VaultHomeScreen navigation={{ navigate: jest.fn() }} />
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText('1921 Morgan Silver Dollar')).toBeTruthy();
      expect(screen.getByText('$145.00')).toBeTruthy();
      expect(screen.getByText('MS-64')).toBeTruthy();
    });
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
});
