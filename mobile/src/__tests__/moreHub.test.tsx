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

jest.mock('../hooks/useWorkspacePermissions', () => ({
  useWorkspacePermissions: () => ({ canEdit: true, isOwner: true, role: 'OWNER' }),
}));

jest.mock('react-native-safe-area-context', () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

const navMod = jest.requireMock('@react-navigation/native') as {
  __navigate: jest.Mock;
};

describe('MoreHubScreen', () => {
  beforeEach(() => navMod.__navigate.mockReset());

  it('lists parity surfaces and navigates', async () => {
    await render(<MoreHubScreen />);
    expect(await screen.findByTestId('more-hub-screen')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('more-hub-albums'));
    expect(navMod.__navigate).toHaveBeenCalledWith('Albums');
    await fireEvent.press(screen.getByTestId('more-hub-syndication'));
    expect(navMod.__navigate).toHaveBeenCalledWith('Syndication');
  });
});
