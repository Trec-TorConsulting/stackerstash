import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { CandidatePicker } from '../components/CandidatePicker';

describe('CandidatePicker (Mobile)', () => {
  it('selects an alternate candidate', async () => {
    const onSelect = jest.fn();
    await render(
      <CandidatePicker
        candidates={[
          { issue_id: 'c1', title: '1893-S Morgan Dollar' },
          { issue_id: 'c2', title: '1893-O Morgan Dollar' },
        ]}
        selectedIssueId="c1"
        onSelect={onSelect}
      />,
    );
    fireEvent.press(screen.getByText('1893-O Morgan Dollar'));
    expect(onSelect).toHaveBeenCalledWith(expect.objectContaining({ issue_id: 'c2' }));
  });

  it('shows not-in-catalog badge when empty', async () => {
    await render(<CandidatePicker candidates={[]} notInCatalog onSelect={jest.fn()} />);
    expect(screen.getByTestId('not-in-catalog-badge')).toBeTruthy();
  });
});
