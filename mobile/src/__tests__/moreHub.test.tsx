import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react-native';
import { MoreHubScreen } from '../screens/more/MoreHubScreen';

jest.mock('@react-navigation/native', () => {
  const navigate = jest.fn();
  return {
    useNavigation: () => ({ navigate }),
    __navigate: navigate,
  };
});

const perms = { canEdit: true, isOwner: true, role: 'OWNER' as string };
jest.mock('../hooks/useWorkspacePermissions', () => ({
  useWorkspacePermissions: () => perms,
}));

jest.mock('react-native-safe-area-context', () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

const navMod = jest.requireMock('@react-navigation/native') as {
  __navigate: jest.Mock;
};

const PARITY_SURFACES: { testId: string; screen: string }[] = [
  { testId: 'more-hub-albums', screen: 'Albums' },
  { testId: 'more-hub-wantlist', screen: 'WantList' },
  { testId: 'more-hub-alerts', screen: 'Alerts' },
  { testId: 'more-hub-deals', screen: 'DealFinder' },
  { testId: 'more-hub-dealer', screen: 'DealerDesk' },
  { testId: 'more-hub-pos', screen: 'Pos' },
  { testId: 'more-hub-reports', screen: 'Reports' },
  { testId: 'more-hub-tax', screen: 'TaxCenter' },
  { testId: 'more-hub-grading', screen: 'Grading' },
  { testId: 'more-hub-group', screen: 'GroupGrading' },
  { testId: 'more-hub-emergency', screen: 'Emergency' },
  { testId: 'more-hub-verification', screen: 'VerificationLab' },
  { testId: 'more-hub-syndication', screen: 'Syndication' },
];

describe('MoreHubScreen', () => {
  beforeEach(() => {
    navMod.__navigate.mockReset();
    perms.canEdit = true;
    perms.isOwner = true;
    perms.role = 'OWNER';
  });

  it('lists parity surfaces and navigates', async () => {
    await render(<MoreHubScreen />);
    expect(await screen.findByTestId('more-hub-screen')).toBeTruthy();
    for (const { testId, screen: dest } of PARITY_SURFACES) {
      expect(screen.getByTestId(testId)).toBeTruthy();
      await fireEvent.press(screen.getByTestId(testId));
      expect(navMod.__navigate).toHaveBeenCalledWith(dest);
    }
  });

  it('shows a view-only note for VIEWER role', async () => {
    perms.canEdit = false;
    perms.isOwner = false;
    perms.role = 'VIEWER';
    await render(<MoreHubScreen />);
    expect(await screen.findByTestId('more-hub-viewer-note')).toBeTruthy();
  });
});
