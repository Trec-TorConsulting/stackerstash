import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { KnowledgeBrowserPanel } from '../components/KnowledgeBrowserPanel';

describe('KnowledgeBrowserPanel (Mobile)', () => {
  it('renders offline badge and searches/selects issues', async () => {
    const onSearch = jest.fn();
    const onSelect = jest.fn();
    await render(
      <KnowledgeBrowserPanel
        items={[{ issue_id: 'i1', title: '1909-S Lincoln Cent', asset_class: 'COIN' }]}
        offline
        onSearch={onSearch}
        onSelectIssue={onSelect}
      />,
    );
    expect(screen.getByTestId('kb-offline-badge')).toBeTruthy();
    fireEvent.press(screen.getByText('1909-S Lincoln Cent'));
    expect(onSelect).toHaveBeenCalledWith('i1');
  });
});
