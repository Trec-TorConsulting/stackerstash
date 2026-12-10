import React from 'react';
import { Alert, Linking } from 'react-native';
import { render, screen, waitFor, fireEvent, cleanup, act } from '@testing-library/react-native';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { SettingsScreen } from '../screens/settings/SettingsScreen';
import { api } from '../services/api';
import * as insurance from '../services/insuranceReport';
import * as offlineQueue from '../services/offlineQueue';

let mockRole = 'OWNER';
const mockLogout = jest.fn();
const mockRefreshProfile = jest.fn();
jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'u1', email: 'c@e.com', display_name: '' },
    currentWorkspace: { id: 'ws_1', name: 'Master Vault', default_currency: 'USD', role: mockRole },
    logout: mockLogout,
    refreshProfile: mockRefreshProfile,
  }),
}));
jest.mock('../services/api', () => ({
  ...jest.requireActual('../services/api'),
  api: {
    getBillingStatus: jest.fn(),
    getCredentials: jest.fn(),
    getWorkspaceSettings: jest.fn(),
    updateWorkspaceSettings: jest.fn(),
    upsertCredential: jest.fn(),
    deleteCredential: jest.fn(),
    deleteAccount: jest.fn(),
  },
}));
jest.mock('../services/insuranceReport', () => ({ exportInsuranceReport: jest.fn() }));
jest.mock('../services/offlineQueue', () => ({ clearOfflineQueue: jest.fn() }));
jest.mock('../services/iap', () => ({
  IapUnavailableError: class IapUnavailableError extends Error {
    constructor(message?: string) {
      super(message);
      this.name = 'IapUnavailableError';
    }
  },
  fetchSubscriptionProducts: jest.fn(),
  purchaseSubscription: jest.fn(),
  restoreAndVerifyPurchases: jest.fn(),
}));
import * as iap from '../services/iap';
jest.mock('../screens/vault/VaultManagementModal', () => ({
  VaultManagementModal: (p: any) => {
    const { Text } = require('react-native');
    return p.visible ? require('react').createElement(Text, { testID: 'vault-modal', onPress: p.onClose }, 'vault') : null;
  },
}));

const billing = {
  tier: 'pro',
  plan_name: 'Collector Pro',
  status: 'past_due',
  cancel_at_period_end: true,
  source: 'STRIPE',
  owned_vaults_used: 2,
  owned_vaults_limit: 5,
  active_items_used: 40,
  active_items_limit: null,
  // Explicit flag so upgrade/restore path tests remain exercisable; lock UX is covered separately.
  can_start_native_iap: true,
  can_start_stripe_checkout: false,
  purchase_rail: 'STRIPE',
};
const alertCall = (n: number) => (Alert.alert as jest.Mock).mock.calls[n];

const mount = async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}><SettingsScreen /></QueryClientProvider>);
};

beforeEach(() => {
  mockRole = 'OWNER';
  jest.clearAllMocks();
  (Alert.alert as jest.Mock).mockReset();
  (api.getBillingStatus as jest.Mock).mockResolvedValue(billing);
  (api.getCredentials as jest.Mock).mockResolvedValue([
    { provider: 'gemini', is_configured: true, masked_hint: null },
    { provider: 'GROQ_API_KEY', is_configured: true, masked_hint: 'gsk-1234' },
  ]);
  (api.getWorkspaceSettings as jest.Mock).mockResolvedValue({ default_currency: 'EUR', auto_sort_enabled: false });
});
afterEach(async () => { await cleanup(); });

describe('SettingsScreen profile & billing', () => {
  it('shows tier, subscription details, and limits', async () => {
    await mount();
    expect(await screen.findByTestId('tier-badge')).toBeTruthy();
    expect(screen.getByText('COLLECTOR PRO')).toBeTruthy();
    expect(screen.getByTestId('subscription-status')).toHaveTextContent('Status: past due • cancels at period end • via STRIPE');
    expect(screen.getByText(/Vaults: 2\/5 • Items: 40\/Unlimited/)).toBeTruthy();
    expect(screen.getAllByText('c@e.com')).toHaveLength(2); // name falls back to email
  });

  it('falls back to tier / free labels and plain status', async () => {
    (api.getBillingStatus as jest.Mock).mockResolvedValue({ tier: 'plus', owned_vaults_used: 1, owned_vaults_limit: 1, active_items_used: 0, active_items_limit: 10 });
    await mount();
    expect(await screen.findByText('PLUS')).toBeTruthy();
    expect(screen.getByTestId('subscription-status')).toHaveTextContent('Status: active');
    await cleanup();
    (api.getBillingStatus as jest.Mock).mockResolvedValue({ source: 'NONE', owned_vaults_used: 0, active_items_used: 0 });
    await mount();
    expect(await screen.findByText('FREE')).toBeTruthy();
  });

  it('offers a retry when billing status fails', async () => {
    (api.getBillingStatus as jest.Mock).mockRejectedValueOnce(new Error('x')).mockResolvedValueOnce(billing);
    await mount();
    await fireEvent.press(await screen.findByTestId('tier-retry-btn'));
    expect(await screen.findByTestId('tier-badge')).toBeTruthy();
  });

  it('restores purchases via store then verifies', async () => {
    (iap.restoreAndVerifyPurchases as jest.Mock).mockResolvedValue({ verified: 1, storeContacted: true });
    await mount();
    await screen.findByTestId('tier-badge');
    await fireEvent.press(screen.getByTestId('restore-purchases-btn'));
    await waitFor(() => expect(iap.restoreAndVerifyPurchases).toHaveBeenCalled());
    await waitFor(() =>
      expect(Alert.alert).toHaveBeenCalledWith('Purchases Restored', expect.stringContaining('Synced 1'))
    );
    expect(mockRefreshProfile).toHaveBeenCalled();
  });

  it('surfaces restore failures from the store', async () => {
    (iap.restoreAndVerifyPurchases as jest.Mock)
      .mockRejectedValueOnce(new Error('sync down'))
      .mockRejectedValueOnce({});
    await mount();
    await screen.findByTestId('tier-badge');
    await fireEvent.press(screen.getByTestId('restore-purchases-btn'));
    await waitFor(() => expect(Alert.alert).toHaveBeenCalledWith('Restore Failed', 'sync down'));
    await fireEvent.press(screen.getByTestId('restore-purchases-btn'));
    await waitFor(() => expect(Alert.alert).toHaveBeenCalledWith('Restore Failed', 'Unable to restore purchases.'));
  });

  it('loads upgrade products or fails closed when store is empty', async () => {
    (iap.fetchSubscriptionProducts as jest.Mock).mockResolvedValueOnce([
      { id: 'com.stackerstash.plus.monthly', title: 'Plus', description: '', displayPrice: '$9.99' },
    ]);
    await mount();
    await screen.findByTestId('tier-badge');
    await fireEvent.press(screen.getByTestId('upgrade-iap-btn'));
    await waitFor(() =>
      expect(Alert.alert).toHaveBeenCalledWith(
        'Upgrade Plan',
        expect.any(String),
        expect.any(Array)
      )
    );
    (iap.fetchSubscriptionProducts as jest.Mock).mockRejectedValueOnce(
      new iap.IapUnavailableError('No subscription products returned.')
    );
    await fireEvent.press(screen.getByTestId('upgrade-iap-btn'));
    await waitFor(() =>
      expect(Alert.alert).toHaveBeenCalledWith(
        'Upgrade Unavailable',
        'No subscription products returned.'
      )
    );
  });

  it('blocks Upgrade/Restore when Stripe rail is locked', async () => {
    (api.getBillingStatus as jest.Mock).mockResolvedValue({
      ...billing,
      can_start_native_iap: false,
      manage_hint: 'Manage on web Billing Portal.',
    });
    await mount();
    expect(await screen.findByTestId('billing-rail-lock')).toHaveTextContent(/Billing Portal/);
    expect(screen.getByTestId('upgrade-iap-btn')).toBeDisabled();
    expect(screen.getByTestId('restore-purchases-btn')).toBeDisabled();
    expect(iap.fetchSubscriptionProducts).not.toHaveBeenCalled();
    expect(iap.restoreAndVerifyPurchases).not.toHaveBeenCalled();
  });
});

describe('SettingsScreen vault, reports, legal', () => {
  it('opens vault management from both entry points', async () => {
    await mount();
    await fireEvent.press(await screen.findByLabelText('Manage vaults'));
    expect(screen.getByTestId('vault-modal')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('vault-modal'));
    await fireEvent.press(screen.getByLabelText('Active vault Master Vault, role OWNER'));
    expect(screen.getByTestId('vault-modal')).toBeTruthy();
    expect(screen.getByText(/Role: OWNER • EUR/)).toBeTruthy();
  });

  it('exports the insurance report with each outcome', async () => {
    (insurance.exportInsuranceReport as jest.Mock)
      .mockResolvedValueOnce({ kind: 'shared' })
      .mockResolvedValueOnce({ kind: 'empty' })
      .mockRejectedValueOnce(new Error('print failed'))
      .mockRejectedValueOnce({});
    await mount();
    await fireEvent.press(await screen.findByTestId('insurance-report-btn'));
    await waitFor(() => expect(insurance.exportInsuranceReport).toHaveBeenCalledTimes(1));
    expect(Alert.alert).not.toHaveBeenCalled();
    await fireEvent.press(screen.getByTestId('insurance-report-btn'));
    await waitFor(() => expect(Alert.alert).toHaveBeenCalledWith('No Items', expect.any(String)));
    await fireEvent.press(screen.getByTestId('insurance-report-btn'));
    await waitFor(() => expect(Alert.alert).toHaveBeenCalledWith('Report Failed', 'print failed'));
    await fireEvent.press(screen.getByTestId('insurance-report-btn'));
    await waitFor(() => expect(Alert.alert).toHaveBeenCalledWith('Report Failed', 'Unable to generate the insurance report.'));
  });

  it('opens legal links', async () => {
    const open = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined as never);
    await mount();
    await fireEvent.press(await screen.findByLabelText('Privacy Policy'));
    await fireEvent.press(screen.getByLabelText('Terms of Service'));
    expect(open).toHaveBeenCalledWith('https://stackerstash.com/privacy');
    expect(open).toHaveBeenCalledWith('https://stackerstash.com/terms');
  });

  it('signs out', async () => {
    await mount();
    await fireEvent.press(await screen.findByTestId('sign-out-btn'));
    expect(mockLogout).toHaveBeenCalled();
  });
});

describe('SettingsScreen BYOK keys', () => {
  it('shows configured and default providers', async () => {
    await mount();
    expect(await screen.findByText('Configured (••••)')).toBeTruthy(); // missing hint
    expect(screen.getByText('Configured (gsk-1234)')).toBeTruthy();
    expect(screen.getAllByText('Using Default Server AI').length).toBeGreaterThan(5);
  });

  it('validates, saves, and reports errors for a key', async () => {
    (api.upsertCredential as jest.Mock).mockRejectedValueOnce(new Error('bad key')).mockRejectedValueOnce({}).mockResolvedValueOnce({});
    await mount();
    await fireEvent.press(await screen.findByTestId('edit-credential-PCGS'));
    await fireEvent.press(screen.getByTestId('save-key-button'));
    expect(Alert.alert).toHaveBeenLastCalledWith('Validation Error', 'Please enter your API key.');
    await fireEvent.changeText(screen.getByTestId('api-key-input'), '  sk-1 ');
    await fireEvent.press(screen.getByTestId('save-key-button'));
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Error', 'bad key'));
    await fireEvent.press(screen.getByTestId('save-key-button'));
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Error', 'Failed to save credential.'));
    await fireEvent.press(screen.getByTestId('save-key-button'));
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Success', 'PCGS API Token key updated!'));
    expect(api.upsertCredential).toHaveBeenLastCalledWith('PCGS', 'sk-1');
    await fireEvent.press(screen.getByTestId('edit-credential-GEMINI'));
    await fireEvent.press(screen.getByLabelText('Cancel API key entry'));
  });

  it('lists OpenAI and Claude keys and saves them under their provider codes', async () => {
    (api.upsertCredential as jest.Mock).mockResolvedValueOnce({}).mockResolvedValueOnce({});
    await mount();
    expect(await screen.findByText('OpenAI API Key')).toBeTruthy();
    expect(screen.getByText('Anthropic Claude API Key')).toBeTruthy();

    await fireEvent.press(await screen.findByTestId('edit-credential-OPENAI_API_KEY'));
    await fireEvent.changeText(screen.getByTestId('api-key-input'), ' sk-openai-test-123 ');
    await fireEvent.press(screen.getByTestId('save-key-button'));
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Success', 'OpenAI API Key key updated!'));
    expect(api.upsertCredential).toHaveBeenLastCalledWith('OPENAI_API_KEY', 'sk-openai-test-123');

    await fireEvent.press(await screen.findByTestId('edit-credential-ANTHROPIC_API_KEY'));
    await fireEvent.changeText(screen.getByTestId('api-key-input'), 'sk-ant-test-456');
    await fireEvent.press(screen.getByTestId('save-key-button'));
    await waitFor(() =>
      expect(Alert.alert).toHaveBeenLastCalledWith('Success', 'Anthropic Claude API Key key updated!'),
    );
    expect(api.upsertCredential).toHaveBeenLastCalledWith('ANTHROPIC_API_KEY', 'sk-ant-test-456');
  });

  it('removes a configured key after confirmation and reports failures', async () => {
    (api.deleteCredential as jest.Mock).mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error('locked')).mockRejectedValueOnce({});
    await mount();
    await fireEvent.press(await screen.findByLabelText('Remove Groq API Key'));
    expect(alertCall(0)[0]).toBe('Remove API Key');
    const remove = () => (Alert.alert as jest.Mock).mock.calls[(Alert.alert as jest.Mock).mock.calls.length - 1][2].find((b: any) => b.text === 'Remove');
    await act(async () => remove().onPress());
    expect(api.deleteCredential).toHaveBeenCalledWith('GROQ_API_KEY');
    await fireEvent.press(screen.getByLabelText('Remove Groq API Key'));
    await act(async () => remove().onPress());
    expect(Alert.alert).toHaveBeenLastCalledWith('Error', 'locked');
    await fireEvent.press(screen.getByLabelText('Remove Groq API Key'));
    await act(async () => remove().onPress());
    expect(Alert.alert).toHaveBeenLastCalledWith('Error', 'Failed to remove credential.');
  });

  it('hides key management from non-owners', async () => {
    mockRole = 'EDITOR';
    await mount();
    await screen.findByText('Configured (gsk-1234)');
    expect(screen.queryByTestId('edit-credential-GEMINI')).toBeNull();
    expect(screen.getByTestId('owner-only-note')).toBeTruthy();
  });

  it('tolerates credential and settings fetch failures', async () => {
    (api.getCredentials as jest.Mock).mockRejectedValue(new Error('x'));
    (api.getWorkspaceSettings as jest.Mock).mockRejectedValue(new Error('x'));
    await mount();
    expect(await screen.findAllByText('Using Default Server AI')).toBeTruthy();
    expect(screen.getByText(/Role: OWNER • USD/)).toBeTruthy();
  });
});

describe('SettingsScreen preferences', () => {
  it('updates currency and auto-sort, reporting failures', async () => {
    (api.updateWorkspaceSettings as jest.Mock)
      .mockResolvedValueOnce({}).mockRejectedValueOnce(new Error('no')).mockRejectedValueOnce({})
      .mockResolvedValueOnce({}).mockRejectedValueOnce(new Error('sort no')).mockRejectedValueOnce({});
    await mount();
    await fireEvent.press(await screen.findByLabelText('Currency GBP'));
    await waitFor(() => expect(api.updateWorkspaceSettings).toHaveBeenCalledWith({ default_currency: 'GBP' }));
    await waitFor(() => expect(mockRefreshProfile).toHaveBeenCalled());
    await fireEvent.press(screen.getByLabelText('Currency CAD'));
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Error', 'no'));
    await fireEvent.press(screen.getByLabelText('Currency AUD'));
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Error', 'Failed to update currency.'));

    const toggle = screen.getByLabelText('Auto-sort collection');
    await fireEvent(toggle, 'valueChange', true);
    await waitFor(() => expect(api.updateWorkspaceSettings).toHaveBeenLastCalledWith({ auto_sort_enabled: true }));
    await fireEvent(toggle, 'valueChange', false);
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Error', 'sort no'));
    await fireEvent(toggle, 'valueChange', true);
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Error', 'Failed to update auto-sort.'));
  });
});

describe('SettingsScreen account deletion', () => {
  it('requires a password, deletes, clears the offline queue, and signs out', async () => {
    (api.deleteAccount as jest.Mock).mockResolvedValue(undefined);
    (offlineQueue.clearOfflineQueue as jest.Mock).mockRejectedValue(new Error('storage'));
    await mount();
    await fireEvent.press(await screen.findByTestId('open-delete-account-btn'));
    await fireEvent.press(screen.getByTestId('confirm-delete-account-btn'));
    expect(Alert.alert).toHaveBeenLastCalledWith('Password Required', expect.any(String));
    await fireEvent.changeText(screen.getByTestId('delete-account-password-input'), 'hunter2');
    await fireEvent.press(screen.getByTestId('confirm-delete-account-btn'));
    await waitFor(() => expect(mockLogout).toHaveBeenCalled());
    expect(api.deleteAccount).toHaveBeenCalledWith('hunter2');
    expect(offlineQueue.clearOfflineQueue).toHaveBeenCalled();
  });

  it('shows deletion failures and can be cancelled', async () => {
    (api.deleteAccount as jest.Mock).mockRejectedValueOnce(new Error('wrong password')).mockRejectedValueOnce({});
    await mount();
    await fireEvent.press(await screen.findByTestId('open-delete-account-btn'));
    await fireEvent.changeText(screen.getByTestId('delete-account-password-input'), 'x');
    await fireEvent.press(screen.getByTestId('confirm-delete-account-btn'));
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Deletion Failed', 'wrong password'));
    await fireEvent.press(screen.getByTestId('confirm-delete-account-btn'));
    await waitFor(() => expect(Alert.alert).toHaveBeenLastCalledWith('Deletion Failed', 'Unable to delete account.'));
    expect(mockLogout).not.toHaveBeenCalled();
    await fireEvent.press(screen.getByLabelText('Cancel account deletion'));
  });
});
