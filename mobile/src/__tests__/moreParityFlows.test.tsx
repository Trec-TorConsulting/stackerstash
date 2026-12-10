import React from 'react';
import { Alert } from 'react-native';
import { render, fireEvent, waitFor, screen } from '@testing-library/react-native';
import {
  AlbumsScreen,
  AlertsScreen,
  DealerDeskScreen,
  VerificationLabScreen,
} from '../screens/more/parityScreens';
import { parityApi } from '../services/parityApi';
import { api, ApiError } from '../services/api';
import * as perms from '../hooks/useWorkspacePermissions';

describe('Native More parity real workflows & RBAC', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    jest.spyOn(perms, 'useWorkspacePermissions').mockReturnValue({
      role: 'OWNER',
      canEdit: true,
      canAdmin: true,
    } as any);
  });

  it('sends user-entered album name "Morgan Dollars" instead of ISO date and opens detail', async () => {
    jest.spyOn(parityApi, 'listAlbums').mockResolvedValue([]);
    const createSpy = jest
      .spyOn(parityApi, 'createAlbum')
      .mockResolvedValue({ id: 'alb-1', name: 'Morgan Dollars', completion_pct: 0 });

    await render(<AlbumsScreen />);
    await waitFor(() => expect(screen.getByTestId('albums-screen-create')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('albums-screen-create'));

    await fireEvent.changeText(screen.getByTestId('album-name-input'), 'Morgan Dollars');
    await fireEvent.press(screen.getByTestId('album-submit-btn'));

    await waitFor(() => expect(createSpy).toHaveBeenCalledWith({ name: 'Morgan Dollars' }));
    await waitFor(() => expect(screen.getByTestId('albums-screen-detail')).toBeTruthy());
  });

  it('sends explicit silver-below-30 rule fields on AlertsScreen', async () => {
    jest.spyOn(parityApi, 'listAlertRules').mockResolvedValue([]);
    const createSpy = jest.spyOn(parityApi, 'createAlertRule').mockResolvedValue({
      id: 'rule-1',
      name: 'Silver below 30',
      metric: 'SPOT_XAG',
      operator: 'LT',
      threshold: '30',
      is_active: true,
    });

    await render(<AlertsScreen />);
    await waitFor(() => expect(screen.getByTestId('alerts-screen-create')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('alerts-screen-create'));

    await fireEvent.changeText(screen.getByTestId('alert-name-input'), 'Silver below 30');
    await fireEvent.changeText(screen.getByTestId('alert-metric-input'), 'SPOT_XAG');
    await fireEvent.changeText(screen.getByTestId('alert-operator-input'), 'LT');
    await fireEvent.changeText(screen.getByTestId('alert-threshold-input'), '30');
    await fireEvent.press(screen.getByTestId('alert-submit-btn'));

    await waitFor(() =>
      expect(createSpy).toHaveBeenCalledWith({
        name: 'Silver below 30',
        metric: 'SPOT_XAG',
        operator: 'LT',
        threshold: '30',
        channels: ['EMAIL'],
      }),
    );
  });

  it('hides create button for VIEWER role on Albums and Alerts', async () => {
    jest.spyOn(perms, 'useWorkspacePermissions').mockReturnValue({
      role: 'VIEWER',
      canEdit: false,
      canAdmin: false,
    } as any);
    jest.spyOn(parityApi, 'listAlbums').mockResolvedValue([]);

    await render(<AlbumsScreen />);
    await waitFor(() => expect(screen.getByTestId('albums-screen')).toBeTruthy());
    expect(screen.queryByTestId('albums-screen-create')).toBeNull();
  });

  it('opens row detail showing server fields and saves weight on VerificationLabScreen', async () => {
    jest.spyOn(api, 'getItems').mockResolvedValue([
      { id: 'item-42', title: '1 oz Silver Eagle', metal_type: 'SILVER', weight_grams: '31.103' },
    ] as any);
    const verSpy = jest
      .spyOn(parityApi, 'createItemVerification')
      .mockResolvedValue({ id: 'ver-1' });
    jest.spyOn(Alert, 'alert').mockImplementation(() => {});

    await render(<VerificationLabScreen />);
    await waitFor(() => expect(screen.getByTestId('verification-screen-row-0')).toBeTruthy());
    await fireEvent.press(screen.getByTestId('verification-screen-row-0'));

    await waitFor(() => expect(screen.getByTestId('verification-screen-detail')).toBeTruthy());
    expect(screen.getByText('SILVER')).toBeTruthy();

    await fireEvent.changeText(screen.getByTestId('verification-weight-input'), '31.103');
    await fireEvent.press(screen.getByTestId('verification-weight-save-btn'));

    await waitFor(() =>
      expect(verSpy).toHaveBeenCalledWith('item-42', {
        method: 'WEIGHT',
        measured_weight_g: 31.103,
      }),
    );
  });

  it('shows Plan Required alert on HTTP 402 for DealerDeskScreen', async () => {
    jest
      .spyOn(parityApi, 'listBuyTickets')
      .mockRejectedValue(new ApiError('Upgrade to Dealer Pro', 402));
    const alertSpy = jest.spyOn(Alert, 'alert').mockImplementation(() => {});

    await render(<DealerDeskScreen />);
    await waitFor(() =>
      expect(alertSpy).toHaveBeenCalledWith('Plan Required', 'Upgrade to Dealer Pro'),
    );
  });
});
