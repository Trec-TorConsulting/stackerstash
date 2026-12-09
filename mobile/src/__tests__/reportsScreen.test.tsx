import React from 'react';
import { render, screen } from '@testing-library/react-native';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ReportsScreen } from '../screens/more/ReportsScreen';
import { api } from '../services/api';

jest.mock('@react-navigation/native', () => ({
  useNavigation: () => ({ navigate: jest.fn() }),
}));
jest.mock('../services/api', () => ({
  api: { getVaultReports: jest.fn() },
}));

describe('ReportsScreen', () => {
  it('renders the sell comparison label', async () => {
    (api.getVaultReports as jest.Mock).mockResolvedValue({
      comparison_label: 'This is a comparison, not a sell instruction.',
      sell_comparison: [{ id: '1', title: 'Priced Silver Round' }],
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    await render(
      <QueryClientProvider client={client}>
        <ReportsScreen />
      </QueryClientProvider>,
    );
    expect(await screen.findByTestId('comparison-label')).toHaveTextContent(/not a sell instruction/);
  });
});
