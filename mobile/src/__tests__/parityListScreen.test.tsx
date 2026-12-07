import React from 'react';
import { Alert } from 'react-native';
import { render, screen, fireEvent, waitFor } from '@testing-library/react-native';
import { ParityListScreen } from '../screens/more/ParityListScreen';
import { ApiError } from '../services/api';

jest.mock('@react-navigation/native', () => ({
  useFocusEffect: (cb: () => void | (() => void)) => {
    const ReactMod = require('react');
    ReactMod.useEffect(() => {
      const cleanup = cb();
      return typeof cleanup === 'function' ? cleanup : undefined;
    }, [cb]);
  },
}));

jest.mock('react-native-safe-area-context', () => ({
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

const permsState = {
  canEdit: true,
  isOwner: true,
  role: 'OWNER',
};

jest.mock('../hooks/useWorkspacePermissions', () => ({
  useWorkspacePermissions: () => permsState,
}));

describe('ParityListScreen', () => {
  beforeEach(() => {
    permsState.canEdit = true;
    permsState.isOwner = true;
    permsState.role = 'OWNER';
    jest.spyOn(Alert, 'alert').mockImplementation(() => undefined);
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  it('loads rows and creates when EDITOR can edit', async () => {
    const load = jest.fn().mockResolvedValue([{ id: '1', name: 'Silver Dollar Set' }]);
    const onCreate = jest.fn().mockResolvedValue(undefined);
    await render(
      <ParityListScreen
        config={{
          title: 'Albums',
          testID: 'albums-screen',
          load,
          labelOf: (r) => r.name,
          onCreate,
          createLabel: 'New Album',
        }}
      />
    );
    expect(await screen.findByText('Silver Dollar Set')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('albums-screen-create'));
    await waitFor(() => expect(onCreate).toHaveBeenCalled());
  });

  it('hides create for VIEWER and surfaces 402 plan gates', async () => {
    permsState.canEdit = false;
    permsState.isOwner = false;
    permsState.role = 'VIEWER';
    const load = jest.fn().mockRejectedValue(new ApiError('Dealer Pro required', 402, 'PLAN_LIMIT_REACHED'));
    await render(
      <ParityListScreen
        config={{
          title: 'Dealer',
          testID: 'dealer-screen',
          load,
          labelOf: (r) => r.name,
          onCreate: jest.fn(),
        }}
      />
    );
    expect(await screen.findByText(/Dealer Pro required/)).toBeTruthy();
    expect(screen.queryByTestId('dealer-screen-create')).toBeNull();
    await waitFor(() =>
      expect(Alert.alert).toHaveBeenCalledWith('Plan Required', expect.stringContaining('Dealer Pro'))
    );
  });
});
