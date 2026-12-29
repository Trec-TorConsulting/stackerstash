import React from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor } from '@testing-library/react-native';
import { buildSpecCards } from '../utils/itemSpecs';
import { ReportsScreen } from '../screens/more/ReportsScreen';
import { api } from '../services/api';

jest.mock('@react-navigation/native', () => ({
  useNavigation: () => ({ navigate: jest.fn() }),
}));

describe('Mintage, Survival, Transitions & Reports Completeness (Mobile)', () => {
  it('includes survival estimates, conditional rarity ratio, cert population, and transition variant in buildSpecCards', () => {
    const cards = buildSpecCards({
      id: 'c1',
      title: '1982 Lincoln Cent',
      category: 'COIN',
      mintage: 10000000,
      is_key_date: true,
      key_date_tier: 'CONDITIONAL_RARITY',
      survival_estimate_total: 25000,
      survival_estimate_ms65: 250,
      cert_population: 120,
      cert_population_higher: 14,
      transition_variant: 'COPPER_SMALL_DATE',
    } as any);
    const idCard = cards.find((c) => c.key === 'identity');
    expect(idCard?.rows).toEqual(
      expect.arrayContaining([
        { label: 'Key Date Tier', value: 'CONDITIONAL RARITY' },
        { label: 'Survival (Estimate, Total)', value: '25,000 (Estimate)' },
        { label: 'Survival (Estimate, MS-65)', value: '250 (Estimate)' },
        { label: 'MS-65 / Mintage Ratio', value: '0.0025%' },
        { label: 'Cert Population', value: '120 (14 higher)' },
        { label: 'Transition Variant', value: 'COPPER SMALL DATE' },
      ]),
    );
  });

  it('renders collection completeness gaps with slot tier badges on ReportsScreen', async () => {
    jest.spyOn(api, 'getVaultReports').mockResolvedValue({
      comparison_label: 'Live vs Melt',
      sell_comparison: [],
      collection_completeness: {
        started_count: 1,
        collections: [
          {
            set_key: 'morgan-dollars',
            name: 'Morgan Dollars',
            owned: 10,
            total: 96,
            progress: 0.104,
            status: 'partial',
            missing: [
              { slot_key: '1893-s', label: '1893-S Morgan Dollar', slot_tier: 'KEY_DATE' },
              { slot_key: '1921-p', label: '1921 Morgan Dollar', slot_tier: 'COMMON' },
            ],
          },
        ],
      },
    } as any);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    await render(
      <QueryClientProvider client={qc}>
        <ReportsScreen />
      </QueryClientProvider>,
    );

    await waitFor(() => expect(screen.getByTestId('reports-completeness-section')).toBeTruthy());
    expect(screen.getByText('Morgan Dollars')).toBeTruthy();
    expect(screen.getByText('1893-S Morgan Dollar')).toBeTruthy();
    expect(screen.getByText('Key Date')).toBeTruthy();
    expect(screen.getByText('Common')).toBeTruthy();
  });
});
