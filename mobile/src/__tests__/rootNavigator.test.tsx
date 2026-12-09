import React from 'react';
import { render, screen, waitFor } from '@testing-library/react-native';
import { RootNavigator, linking, navigationRef } from '../navigation/RootNavigator';
import * as storage from '../services/storage';

let mockAuth: any;
jest.mock('../context/AuthContext', () => ({ useAuth: () => mockAuth }));

function mockStub(label: string) {
  const { Text: T } = require('react-native');
  const R = require('react');
  return () => R.createElement(T, { testID: `screen-${label}` }, label);
}
jest.mock('../screens/auth/LoginScreen', () => ({ LoginScreen: mockStub('Login') }));
jest.mock('../screens/auth/RegisterScreen', () => ({ RegisterScreen: mockStub('Register') }));
jest.mock('../screens/auth/InviteAcceptScreen', () => ({ InviteAcceptScreen: mockStub('InviteAccept') }));
jest.mock('../screens/vault/ContainersScreen', () => ({ ContainersScreen: mockStub('Containers') }));
jest.mock('../screens/vault/VaultHomeScreen', () => ({ VaultHomeScreen: mockStub('VaultHome') }));
jest.mock('../screens/vault/ItemDetailScreen', () => ({ ItemDetailScreen: mockStub('ItemDetail') }));
jest.mock('../screens/vault/ImportCsvScreen', () => ({ ImportCsvScreen: mockStub('ImportCsv') }));
jest.mock('../screens/scan/CaptureScreen', () => ({ CaptureScreen: mockStub('Capture') }));
jest.mock('../screens/scan/ScanReviewScreen', () => ({ ScanReviewScreen: mockStub('ScanReview') }));
jest.mock('../screens/portfolio/PortfolioScreen', () => ({ PortfolioScreen: mockStub('Portfolio') }));
jest.mock('../screens/settings/SettingsScreen', () => ({ SettingsScreen: mockStub('Settings') }));
jest.mock('../screens/more/MoreHubScreen', () => ({ MoreHubScreen: mockStub('MoreHub') }));
jest.mock('../screens/more/ReportsScreen', () => ({ ReportsScreen: mockStub('Reports') }));
jest.mock('../screens/more/parityScreens', () => ({
  AlbumsScreen: mockStub('Albums'),
  WantListScreen: mockStub('WantList'),
  AlertsScreen: mockStub('Alerts'),
  DealFinderScreen: mockStub('DealFinder'),
  DealerDeskScreen: mockStub('DealerDesk'),
  PosScreen: mockStub('Pos'),
  TaxCenterScreen: mockStub('TaxCenter'),
  GradingScreen: mockStub('Grading'),
  GroupGradingScreen: mockStub('GroupGrading'),
  EmergencyScreen: mockStub('Emergency'),
  VerificationLabScreen: mockStub('VerificationLab'),
  SyndicationScreen: mockStub('Syndication'),
}));
jest.mock('../components/OfflineSyncManager', () => ({
  OfflineSyncManager: () => {
    const { Text: T } = require('react-native');
    return require('react').createElement(T, { testID: 'sync-manager' }, 'sync');
  },
}));
jest.mock('../components/OfflineBanner', () => ({
  OfflineBanner: () => null,
  useOfflineBannerVisible: () => false,
}));

describe('RootNavigator', () => {
  beforeEach(() => {
    mockAuth = { user: null, isLoading: false };
    jest.restoreAllMocks();
  });

  it('exposes deep link configuration for invitations', () => {
    expect(linking.prefixes).toEqual(['stackerstash://', 'https://stackerstash.com']);
    expect((linking.config as any).screens.InviteAccept).toBe('invite/:token');
    expect((linking.config as any).screens.Main.screens.ScanTab.path).toBe('scan');
    expect((linking.config as any).screens.Main.screens.ScanTab.screens.Capture).toBe('capture');
  });

  it('shows a spinner while auth state loads', async () => {
    mockAuth = { user: null, isLoading: true };
    await render(<RootNavigator />);
    expect(screen.queryByTestId('screen-Login')).toBeNull();
    expect(screen.queryByTestId('sync-manager')).toBeNull();
  });

  it('shows the login screen to signed-out users without the sync manager', async () => {
    await render(<RootNavigator />);
    expect(await screen.findByTestId('screen-Login')).toBeTruthy();
    expect(screen.queryByTestId('sync-manager')).toBeNull();
  });

  it('shows the tabbed vault and sync manager to signed-in users', async () => {
    mockAuth = { user: { id: 'u1' }, isLoading: false };
    await render(<RootNavigator />);
    expect(await screen.findByTestId('screen-VaultHome')).toBeTruthy();
    expect(screen.getByTestId('sync-manager')).toBeTruthy();
    expect(screen.getByText('Vault')).toBeTruthy();
    expect(screen.getByText('Scan')).toBeTruthy();
    expect(screen.getByText('Portfolio')).toBeTruthy();
    expect(screen.getByText('More')).toBeTruthy();
    expect(screen.getByText('Settings')).toBeTruthy();
  });

  it('resumes a pending invite after sign-in', async () => {
    mockAuth = { user: { id: 'u1' }, isLoading: false };
    jest.spyOn(storage, 'getPendingInviteToken').mockReturnValue('tok123');
    const setPending = jest.spyOn(storage, 'setPendingInviteToken').mockImplementation(() => undefined as never);
    const ready = jest.spyOn(navigationRef, 'isReady').mockReturnValue(true);
    const navigate = jest.spyOn(navigationRef, 'navigate').mockImplementation(() => undefined as never);
    await render(<RootNavigator />);
    await waitFor(() => expect(navigate).toHaveBeenCalledWith('InviteAccept', { token: 'tok123' }));
    expect(setPending).toHaveBeenCalledWith(null);
    expect(ready).toHaveBeenCalled();
  });

  it('keeps the pending invite when navigation is not ready', async () => {
    mockAuth = { user: { id: 'u1' }, isLoading: false };
    jest.spyOn(storage, 'getPendingInviteToken').mockReturnValue('tok123');
    const setPending = jest.spyOn(storage, 'setPendingInviteToken').mockImplementation(() => undefined as never);
    jest.spyOn(navigationRef, 'isReady').mockReturnValue(false);
    await render(<RootNavigator />);
    await screen.findByTestId('screen-VaultHome');
    expect(setPending).not.toHaveBeenCalled();
  });
});
