import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { OfflineCorpusStatusCard } from '../components/OfflineCorpusStatusCard';

describe('OfflineCorpusStatusCard (Mobile)', () => {
  it('shows sync error, retries, and toggles optional pack', async () => {
    const onRetry = jest.fn();
    const onTogglePack = jest.fn();
    await render(
      <OfflineCorpusStatusCard
        version="2026.12.29"
        lastSyncedAt="2026-12-29"
        errorMessage="Offline"
        packs={[
          {
            pack_id: 'banknotes',
            title: 'Banknotes Pack',
            category: 'PAPER',
            version: '2026.12.29',
            bytes: 8192,
            installed: true,
          },
        ]}
        onRetry={onRetry}
        onTogglePack={onTogglePack}
      />,
    );
    expect(screen.getByTestId('corpus-sync-error')).toBeTruthy();
    fireEvent.press(screen.getByText('Sync now'));
    expect(onRetry).toHaveBeenCalledTimes(1);
    fireEvent.press(screen.getByText('Remove'));
    expect(onTogglePack).toHaveBeenCalledWith('banknotes', false);
  });
});
