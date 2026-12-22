import React from 'react';
import { render, fireEvent, waitFor } from '@testing-library/react-native';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { api } from '../services/api';
import { ReportsScreen } from '../screens/more/ReportsScreen';

const mockNavigate = jest.fn();

jest.mock('@react-navigation/native', () => ({
  useNavigation: () => ({ navigate: mockNavigate }),
}));

describe('Vault Review & Health on Mobile ReportsScreen + API', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('renders vault_review summary and navigates to flagged item', async () => {
    jest.spyOn(api, 'getVaultReports').mockResolvedValue({
      comparison_label: 'Comparison only',
      sell_comparison: [],
      vault_review: {
        last_reviewed_at: '2026-12-22T05:00:00Z',
        last_kb_synced_at: '2026-12-22T04:45:00Z',
        latest_run: {
          trigger: 'DAILY_REVIEW',
          completed_at: '2026-12-22T05:00:00Z',
          items_scanned: 5,
          items_updated: 1,
          items_skipped_locked: 1,
          photos_scanned: 2,
          photos_cleaned: 1,
          photos_flagged: 0,
        },
        actionable_flags: [
          {
            item_id: 'item-42',
            title: '1921 Morgan Dollar',
            flag_type: 'missing_reverse_photo',
            detail: 'Missing back/reverse photo',
          },
        ],
      },
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const { findByTestId, getByText } = await render(
      <QueryClientProvider client={qc}>
        <ReportsScreen />
      </QueryClientProvider>
    );

    expect(await findByTestId('vault-review-health')).toBeTruthy();
    fireEvent.press(getByText(/1921 Morgan Dollar/));
    expect(mockNavigate).toHaveBeenCalledWith('ItemDetail', { id: 'item-42' });
  });

  it('calls togglePhotoLock and revertPhoto on mobile api client', async () => {
    const fetchMock = jest.spyOn(global, 'fetch' as any).mockImplementation(() =>
      Promise.resolve({
        ok: true,
        status: 200,
        text: () => Promise.resolve(JSON.stringify({ id: 'p1', is_locked: true })),
        json: () => Promise.resolve({ id: 'p1', is_locked: true }),
      })
    );
    await api.togglePhotoLock('i1', 'p1', true);
    await api.revertPhoto('i1', 'p1');
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
  });
});
