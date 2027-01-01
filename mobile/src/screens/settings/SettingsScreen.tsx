import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  ScrollView,
  Modal,
  TextInput,
  Alert,
  ActivityIndicator,
  Switch,
  Linking,
  Platform,
  KeyboardAvoidingView,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { ExperienceModeSwitcher } from '../../components/ExperienceModeSwitcher';
import { normalizeExperienceMode, type ExperienceMode } from '../../utils/experienceMode';
import { useAuth } from '../../context/AuthContext';
import { useWorkspacePermissions } from '../../hooks/useWorkspacePermissions';
import { exportInsuranceReport } from '../../services/insuranceReport';
import { clearOfflineQueue } from '../../services/offlineQueue';
import { getAskBeforeByokEscalation, setAskBeforeByokEscalation } from '../../services/offlineCorpus';
import {
  authenticateBiometric,
  getBiometricLockEnabled,
  isBiometricAvailable,
  setBiometricLockEnabled,
} from '../../services/biometricLock';
import { useDataSaver } from '../../lib/responsiveImage';
import {
  fetchSubscriptionProducts,
  IapUnavailableError,
  purchaseSubscription,
  restoreAndVerifyPurchases,
} from '../../services/iap';
import { ApiError, api, BillingStatus, CredentialStatus, WorkspaceSettings } from '../../services/api';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  Key,
  Shield,
  Layers,
  Sparkles,
  Trash2,
  Edit2,
  CheckCircle2,
  CircleAlert,
  LogOut,
  ChevronRight,
  Plus,
  FileText,
} from 'lucide-react-native';
import { VaultManagementModal } from '../vault/VaultManagementModal';

const PROVIDER_NAMES: Record<string, { name: string; desc: string }> = {
  GEMINI: {
    name: 'Google Gemini API',
    desc: 'High-speed visual identification, slab OCR, and appraisal grounding.',
  },
  OPENAI_API_KEY: {
    name: 'OpenAI API Key',
    desc: 'Multimodal identification & appraisal after Gemini (gpt-4o-mini).',
  },
  ANTHROPIC_API_KEY: {
    name: 'Anthropic Claude API Key',
    desc: 'Claude vision identification & appraisal after OpenAI.',
  },
  GROQ_API_KEY: {
    name: 'Groq API Key',
    desc: 'Fast vision & OCR inference fallback.',
  },
  OPENROUTER_API_KEY: {
    name: 'OpenRouter API Key',
    desc: 'Multi-model vision & valuation routing.',
  },
  PCGS: {
    name: 'PCGS API Token',
    desc: 'Official PCGS cert lookup & price guide.',
  },
  GREYSHEET_KEY: {
    name: 'Greysheet API Key',
    desc: 'Numismatic wholesale & retail pricing.',
  },
  NUMISTA_KEY: {
    name: 'Numista API Key',
    desc: 'World coin & banknote catalog reference.',
  },
  PSA_API_TOKEN: {
    name: 'PSA Cert API Token',
    desc: 'PSA graded trading card cert verification.',
  },
  PRICECHARTING_API_KEY: {
    name: 'PriceCharting API Key',
    desc: 'Graded and raw card comp pricing.',
  },
  EBAY_CLIENT_ID: {
    name: 'eBay App Client ID',
    desc: 'Live sold-listing market comps.',
  },
  EBAY_CLIENT_SECRET: {
    name: 'eBay App Client Secret',
    desc: 'Paired secret for eBay comps.',
  },
  COLLECTR_API_KEY: {
    name: 'Collectr API Key',
    desc: 'Trading card portfolio pricing.',
  },
};

export const SettingsScreen: React.FC = () => {
  const { user, currentWorkspace, logout, refreshProfile } = useAuth();
  const [expMode, setExpMode] = useState<ExperienceMode>(() =>
    normalizeExperienceMode(user?.experience_mode),
  );
  useEffect(() => {
    setExpMode(normalizeExperienceMode(user?.experience_mode));
  }, [user?.experience_mode]);
  const handleExperienceModeChange = async (mode: ExperienceMode) => {
    setExpMode(mode);
    try {
      await api.updateProfile({ experience_mode: mode });
      await refreshProfile();
    } catch {
      setExpMode(normalizeExperienceMode(user?.experience_mode));
    }
  };
  const { manual: dataSaverManual, setManual: setDataSaverManual } = useDataSaver();
  const [askBeforeByok, setAskBeforeByok] = useState(false);
  const [biometricAvailable, setBiometricAvailable] = useState(false);
  const [biometricEnabled, setBiometricEnabled] = useState(false);
  useEffect(() => {
    void getAskBeforeByokEscalation().then(setAskBeforeByok);
    void isBiometricAvailable().then(setBiometricAvailable);
    void getBiometricLockEnabled().then(setBiometricEnabled);
  }, []);
  const handleToggleBiometricLock = async (next: boolean) => {
    if (next) {
      const ok = await authenticateBiometric('Enable Face ID / Touch ID vault lock');
      if (!ok) return;
    }
    setBiometricEnabled(next);
    await setBiometricLockEnabled(next);
  };
  const queryClient = useQueryClient();
  const { isOwner } = useWorkspacePermissions();
  const insets = useSafeAreaInsets();

  const [vaultModalVisible, setVaultModalVisible] = useState(false);
  const [credentialModalVisible, setCredentialModalVisible] = useState(false);
  const [selectedProvider, setSelectedProvider] = useState<string>('GEMINI');
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [isSavingKey, setIsSavingKey] = useState(false);
  const [deleteModalVisible, setDeleteModalVisible] = useState(false);
  const [deletePassword, setDeletePassword] = useState('');
  const [isDeletingAccount, setIsDeletingAccount] = useState(false);
  const [isRestoringIap, setIsRestoringIap] = useState(false);
  const [isUpgradingIap, setIsUpgradingIap] = useState(false);

  const [isExportingReport, setIsExportingReport] = useState(false);

  // Fetch live Billing / Entitlement status (real subscription tier — no fake fallbacks)
  const {
    data: billingStatus,
    isLoading: isLoadingBilling,
    isError: isBillingError,
    refetch: refetchBilling,
  } = useQuery<BillingStatus>({
    queryKey: ['billing-status', currentWorkspace?.id],
    queryFn: () => api.getBillingStatus(),
  });

  const tierLabel = billingStatus
    ? (billingStatus.plan_name || billingStatus.tier || 'Free').toUpperCase()
    : null;
  const subscriptionStatusText = billingStatus
    ? `${billingStatus.status ? billingStatus.status.replace(/_/g, ' ') : 'active'}${
        billingStatus.cancel_at_period_end ? ' • cancels at period end' : ''
      }${billingStatus.source && billingStatus.source !== 'NONE' ? ` • via ${billingStatus.source}` : ''}`
    : null;

  const refreshEntitlements = async () => {
    await refetchBilling();
    await refreshProfile();
  };

  const purchaseRail = (billingStatus?.purchase_rail || billingStatus?.source || 'DEFAULT').toUpperCase();
  const stripeLocked = purchaseRail === 'STRIPE';
  const canStartNativeIap =
    typeof billingStatus?.can_start_native_iap === 'boolean'
      ? billingStatus.can_start_native_iap
      : purchaseRail !== 'STRIPE' && purchaseRail !== 'ADMIN_OVERRIDE' && purchaseRail !== 'NONE';
  const manageBillingHint =
    billingStatus?.manage_hint ||
    (stripeLocked
      ? 'This account is billed through Stripe on the web. Manage or cancel in the Billing Portal at stackerstash.com — native IAP upgrades are disabled for this account.'
      : purchaseRail === 'ADMIN_OVERRIDE'
        ? 'A Global Admin override is active. Consumer upgrades are disabled.'
        : '');

  const handleUpgradeSubscription = async () => {
    if (!canStartNativeIap) {
      Alert.alert('Billing Locked', manageBillingHint || 'In-app purchases are unavailable for this account.');
      return;
    }
    setIsUpgradingIap(true);
    try {
      const products = await fetchSubscriptionProducts();
      const buttons = [
        ...products.map((product) => ({
          text: `${product.title}${product.displayPrice ? ` — ${product.displayPrice}` : ''}`,
          onPress: async () => {
            try {
              await purchaseSubscription(product.id);
              await refreshEntitlements();
              Alert.alert('Upgrade Complete', 'Your subscription entitlements have been updated.');
            } catch (err: any) {
              const conflict =
                (err instanceof ApiError && (err.status === 409 || err.code === 'BILLING_RAIL_CONFLICT')) ||
                /BILLING_RAIL_CONFLICT|already has an active/i.test(String(err?.message || ''));
              Alert.alert(
                conflict ? 'Billing Conflict' : 'Upgrade Failed',
                conflict
                  ? manageBillingHint || err?.message || 'Another billing source is already active on this account.'
                  : err instanceof IapUnavailableError
                    ? err.message
                    : err?.message || 'Unable to complete the in-app purchase.'
              );
            }
          },
        })),
        { text: 'Cancel', style: 'cancel' as const },
      ];
      Alert.alert('Upgrade Plan', 'Choose a subscription (App Store / Play Billing).', buttons);
    } catch (err: any) {
      Alert.alert(
        'Upgrade Unavailable',
        err instanceof IapUnavailableError
          ? err.message
          : err?.message || 'Unable to load store products.'
      );
    } finally {
      setIsUpgradingIap(false);
    }
  };

  const handleRestorePurchases = async () => {
    if (!canStartNativeIap) {
      Alert.alert('Billing Locked', manageBillingHint || 'Restore is unavailable while Stripe billing is active.');
      return;
    }
    setIsRestoringIap(true);
    try {
      const result = await restoreAndVerifyPurchases();
      await refreshEntitlements();
      Alert.alert(
        'Purchases Restored',
        result.verified > 0
          ? `Synced ${result.verified} store entitlement${result.verified === 1 ? '' : 's'}.`
          : 'Store contacted. No matching Stacker Stash subscriptions were found to verify.'
      );
    } catch (err: any) {
      const conflict =
        (err instanceof ApiError && (err.status === 409 || err.code === 'BILLING_RAIL_CONFLICT')) ||
        /BILLING_RAIL_CONFLICT|already has an active/i.test(String(err?.message || ''));
      Alert.alert(
        conflict ? 'Billing Conflict' : 'Restore Failed',
        conflict
          ? manageBillingHint || err?.message || 'Another billing source is already active on this account.'
          : err?.message || 'Unable to restore purchases.'
      );
    } finally {
      setIsRestoringIap(false);
    }
  };

  const handleExportInsuranceReport = async () => {
    setIsExportingReport(true);
    try {
      const result = await exportInsuranceReport();
      if (result.kind === 'empty') {
        Alert.alert('No Items', 'Add items to this vault before generating an insurance report.');
      }
    } catch (err: any) {
      Alert.alert('Report Failed', err?.message || 'Unable to generate the insurance report.');
    } finally {
      setIsExportingReport(false);
    }
  };

  const handleDeleteAccount = async () => {
    if (!deletePassword.trim()) {
      Alert.alert('Password Required', 'Please enter your current password.');
      return;
    }
    setIsDeletingAccount(true);
    try {
      await api.deleteAccount(deletePassword);
      setDeleteModalVisible(false);
      await clearOfflineQueue().catch(() => undefined);
      await logout();
    } catch (err: any) {
      Alert.alert('Deletion Failed', err?.message || 'Unable to delete account.');
    } finally {
      setIsDeletingAccount(false);
    }
  };

  // Fetch BYOK credentials
  const { data: credentials = [], isLoading: isLoadingCreds, refetch: refetchCreds } = useQuery<CredentialStatus[]>({
    queryKey: ['credentials', currentWorkspace?.id],
    queryFn: () => api.getCredentials().catch(() => []),
  });

  // Fetch Workspace Settings
  const { data: wsSettings, refetch: refetchSettings } = useQuery<WorkspaceSettings>({
    queryKey: ['workspace-settings', currentWorkspace?.id],
    queryFn: () => api.getWorkspaceSettings().catch(() => ({}) as WorkspaceSettings),
  });

  const handleOpenEditKey = (provider: string) => {
    setSelectedProvider(provider);
    setApiKeyInput('');
    setCredentialModalVisible(true);
  };

  const handleSaveCredential = async () => {
    if (!apiKeyInput.trim()) {
      Alert.alert('Validation Error', 'Please enter your API key.');
      return;
    }
    setIsSavingKey(true);
    try {
      await api.upsertCredential(selectedProvider, apiKeyInput.trim());
      setCredentialModalVisible(false);
      setApiKeyInput('');
      refetchCreds();
      Alert.alert('Success', `${PROVIDER_NAMES[selectedProvider]?.name || selectedProvider} key updated!`);
    } catch (err: any) {
      Alert.alert('Error', err?.message || 'Failed to save credential.');
    } finally {
      setIsSavingKey(false);
    }
  };

  const handleDeleteCredential = (provider: string) => {
    Alert.alert(
      'Remove API Key',
      `Are you sure you want to remove your ${PROVIDER_NAMES[provider]?.name || provider} API key?`,
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Remove',
          style: 'destructive',
          onPress: async () => {
            try {
              await api.deleteCredential(provider);
              refetchCreds();
            } catch (err: any) {
              Alert.alert('Error', err?.message || 'Failed to remove credential.');
            }
          },
        },
      ]
    );
  };

  const handleUpdateCurrency = async (curr: string) => {
    try {
      await api.updateWorkspaceSettings({ default_currency: curr });
      refetchSettings();
      await refreshProfile();
      queryClient.invalidateQueries({ queryKey: ['items'] });
      queryClient.invalidateQueries({ queryKey: ['summary'] });
    } catch (err: any) {
      Alert.alert('Error', err?.message || 'Failed to update currency.');
    }
  };

  const handleToggleAutoSort = async (val: boolean) => {
    try {
      await api.updateWorkspaceSettings({ auto_sort_enabled: val });
      refetchSettings();
    } catch (err: any) {
      Alert.alert('Error', err?.message || 'Failed to update auto-sort.');
    }
  };

  const handleToggleCompleteness = async (val: boolean) => {
    try {
      await api.updateWorkspaceSettings({ collection_completeness_report_enabled: val });
      refetchSettings();
    } catch (err: any) {
      Alert.alert('Error', err?.message || 'Failed to update completeness report.');
    }
  };

  // Build provider display list
  const providerKeys = Object.keys(PROVIDER_NAMES);
  const credMap = new Map(credentials.map((c) => [c.provider.toUpperCase(), c]));

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={[styles.content, { paddingBottom: insets.bottom + 40 }]}
      keyboardShouldPersistTaps="handled"
    >
      {/* 1. Collector Profile */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>COLLECTOR PROFILE</Text>
        <View style={styles.card}>
          <Text style={styles.userName}>{user?.display_name || user?.email}</Text>
          <Text style={styles.userEmail}>{user?.email}</Text>
          <View style={{ marginTop: 10, gap: 6 }}>
            <Text style={styles.wsSub}>Experience Mode (UI layout only — free on all plans)</Text>
            <ExperienceModeSwitcher value={expMode} onChange={handleExperienceModeChange} />
          </View>
          <View style={styles.tierRow}>
            {isLoadingBilling ? (
              <ActivityIndicator color="#F59E0B" size="small" testID="tier-loading" />
            ) : tierLabel ? (
              <View style={styles.tierBadge} testID="tier-badge" accessible accessibilityLabel={`Subscription tier ${tierLabel}`}>
                <Text style={styles.tierText}>{tierLabel}</Text>
              </View>
            ) : (
              <TouchableOpacity
                onPress={() => refetchBilling()}
                style={styles.inlineLinkBtn}
                accessibilityRole="button"
                accessibilityLabel="Subscription status unavailable. Retry."
                testID="tier-retry-btn"
              >
                <Text style={styles.manageLink}>
                  {isBillingError ? 'Subscription status unavailable — Retry' : 'Retry'}
                </Text>
              </TouchableOpacity>
            )}
          </View>
          {billingStatus && (
            <>
              <Text style={styles.wsSub} testID="subscription-status">
                Status: {subscriptionStatusText}
              </Text>
              <Text style={styles.wsSub}>
                Vaults: {billingStatus.owned_vault_count ?? billingStatus.owned_vaults_used ?? 0}/
                {billingStatus.max_vaults ?? billingStatus.owned_vaults_limit ?? 'Unlimited'} • Items:{' '}
                {billingStatus.active_item_count ?? billingStatus.active_items_used ?? 0}/
                {billingStatus.max_items ?? billingStatus.active_items_limit ?? 'Unlimited'}
              </Text>
              {billingStatus.platform_vision_configured &&
                billingStatus.platform_vision_enforced &&
                typeof billingStatus.platform_vision_limit === 'number' && (
                  <Text style={styles.wsSub} testID="settings-platform-vision-usage">
                    Platform AI Scans: {billingStatus.platform_vision_used ?? 0}/
                    {billingStatus.platform_vision_limit} used •{' '}
                    {billingStatus.platform_vision_remaining ?? 0} left this month
                    {billingStatus.platform_vision_reset_at
                      ? ` (resets ${new Date(billingStatus.platform_vision_reset_at).toLocaleDateString()})`
                      : ''}
                  </Text>
                )}
              {!canStartNativeIap && !!manageBillingHint && (
                <Text style={styles.wsSub} testID="billing-rail-lock">
                  {manageBillingHint}
                </Text>
              )}
            </>
          )}
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 12, marginTop: 12 }}>
            <TouchableOpacity
              testID="upgrade-iap-btn"
              onPress={handleUpgradeSubscription}
              disabled={isUpgradingIap || isRestoringIap || !canStartNativeIap}
              style={styles.inlineLinkBtn}
              accessibilityRole="button"
              accessibilityLabel="Upgrade subscription"
              accessibilityState={{
                disabled: isUpgradingIap || isRestoringIap || !canStartNativeIap,
                busy: isUpgradingIap,
              }}
            >
              <Text style={[styles.manageLink, !canStartNativeIap && { opacity: 0.45 }]}>
                {isUpgradingIap ? 'Loading plans...' : 'Upgrade'}
              </Text>
            </TouchableOpacity>
            <TouchableOpacity
              testID="restore-purchases-btn"
              onPress={handleRestorePurchases}
              disabled={isRestoringIap || isUpgradingIap || !canStartNativeIap}
              style={styles.inlineLinkBtn}
              accessibilityRole="button"
              accessibilityLabel="Restore purchases"
              accessibilityState={{
                disabled: isRestoringIap || isUpgradingIap || !canStartNativeIap,
                busy: isRestoringIap,
              }}
            >
              <Text style={[styles.manageLink, !canStartNativeIap && { opacity: 0.45 }]}>
                {isRestoringIap ? 'Restoring...' : Platform.OS === 'ios' ? 'Restore App Store Purchases' : 'Restore Play Purchases'}
              </Text>
            </TouchableOpacity>
          </View>
        </View>
      </View>

      {/* 2. Active Vault */}
      <View style={styles.section}>
        <View style={styles.sectionHeaderRow}>
          <Text style={styles.sectionTitle}>ACTIVE VAULT</Text>
          <TouchableOpacity
            onPress={() => setVaultModalVisible(true)}
            style={styles.inlineLinkBtn}
            accessibilityRole="button"
            accessibilityLabel="Manage vaults"
          >
            <Text style={styles.manageLink}>Manage Vaults</Text>
          </TouchableOpacity>
        </View>
        <TouchableOpacity
          style={styles.card}
          onPress={() => setVaultModalVisible(true)}
          accessibilityRole="button"
          accessibilityLabel={`Active vault ${currentWorkspace?.name || 'Default Vault'}, role ${currentWorkspace?.role || 'unknown'}`}
        >
          <View style={styles.row}>
            <View style={{ flex: 1 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                <Layers color="#F59E0B" size={18} />
                <Text style={styles.wsName}>{currentWorkspace?.name || 'Default Vault'}</Text>
              </View>
              <Text style={styles.wsSub}>
                Role: {currentWorkspace?.role || 'UNKNOWN'} • {wsSettings?.default_currency || currentWorkspace?.default_currency || 'USD'}
              </Text>
            </View>
            <ChevronRight color="#94A3B8" size={20} />
          </View>
        </TouchableOpacity>
      </View>

      {/* Vault Tools: insurance replacement report */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle} accessibilityRole="header">VAULT REPORTS</Text>
        <TouchableOpacity
          testID="insurance-report-btn"
          style={[styles.card, styles.row, isExportingReport && { opacity: 0.6 }]}
          onPress={handleExportInsuranceReport}
          disabled={isExportingReport}
          accessibilityRole="button"
          accessibilityLabel="Export insurance replacement report"
          accessibilityState={{ disabled: isExportingReport, busy: isExportingReport }}
        >
          <View style={{ flex: 1, marginRight: 12 }}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
              <FileText color="#F59E0B" size={18} />
              <Text style={styles.wsName}>Insurance Replacement Report</Text>
            </View>
            <Text style={styles.wsSub}>
              Generate a PDF of every item with replacement values to share with your insurer.
            </Text>
          </View>
          {isExportingReport ? (
            <ActivityIndicator color="#F59E0B" />
          ) : (
            <ChevronRight color="#94A3B8" size={20} />
          )}
        </TouchableOpacity>
      </View>

      {/* 3. Bring Your Own Key (BYOK) AI Credentials */}
      <View style={styles.section}>
        <View style={styles.sectionHeaderRow}>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
            <Sparkles color="#F59E0B" size={16} />
            <Text style={styles.sectionTitle}>AI VISION & BYOK KEYS</Text>
          </View>
        </View>
        <Text style={styles.sectionDesc}>
          Supply your own OpenAI, Anthropic, or Gemini API keys to unlock custom model inference with no rate limits.
        </Text>

        {isLoadingCreds ? (
          <ActivityIndicator color="#F59E0B" style={{ marginVertical: 12 }} />
        ) : (
          providerKeys.map((pKey) => {
            const meta = PROVIDER_NAMES[pKey];
            const cred = credMap.get(pKey);
            const isConfigured = cred?.is_configured;

            return (
              <View key={pKey} style={styles.credCard}>
                <View style={{ flex: 1 }}>
                  <Text style={styles.credTitle}>{meta.name}</Text>
                  <Text style={styles.credDesc}>{meta.desc}</Text>
                  <View style={styles.credStatusRow}>
                    {isConfigured ? (
                      <>
                        <CheckCircle2 color="#10B981" size={14} />
                        <Text style={styles.credConfigured}>
                          Configured ({cred.masked_hint || '••••'})
                        </Text>
                      </>
                    ) : (
                      <>
                        <CircleAlert color="#94A3B8" size={14} />
                        <Text style={styles.credNotConfigured}>Using Default Server AI</Text>
                      </>
                    )}
                  </View>
                </View>

                {isOwner && (
                  <View style={styles.credActions}>
                    <TouchableOpacity
                      style={styles.credEditBtn}
                      testID={`edit-credential-${pKey}`}
                      onPress={() => handleOpenEditKey(pKey)}
                      accessibilityRole="button"
                      accessibilityLabel={`Edit ${meta.name}`}
                    >
                      <Edit2 color="#94A3B8" size={16} />
                    </TouchableOpacity>
                    {isConfigured && (
                      <TouchableOpacity
                        style={styles.credDeleteBtn}
                        onPress={() => handleDeleteCredential(pKey)}
                        accessibilityRole="button"
                        accessibilityLabel={`Remove ${meta.name}`}
                      >
                        <Trash2 color="#EF4444" size={16} />
                      </TouchableOpacity>
                    )}
                  </View>
                )}
              </View>
            );
          })
        )}
      </View>

      {/* 4. Vault Preferences */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>VAULT PREFERENCES</Text>
        <View style={styles.card}>
          <Text style={styles.prefLabel}>Default Portfolio Currency</Text>
          {!isOwner && (
            <Text style={styles.prefDesc} testID="owner-only-note">
              Only the vault owner can change vault preferences and AI keys.
            </Text>
          )}
          <View style={styles.currencyRow}>
            {['USD', 'EUR', 'GBP', 'CAD', 'AUD'].map((cur) => {
              const active = (wsSettings?.default_currency || currentWorkspace?.default_currency || 'USD') === cur;
              return (
                <TouchableOpacity
                  key={cur}
                  style={[styles.currencyPill, active && styles.currencyPillActive]}
                  onPress={() => handleUpdateCurrency(cur)}
                  disabled={!isOwner}
                  accessibilityRole="button"
                  accessibilityLabel={`Currency ${cur}`}
                  accessibilityState={{ selected: active, disabled: !isOwner }}
                >
                  <Text style={[styles.currencyText, active && styles.currencyTextActive]}>
                    {cur}
                  </Text>
                </TouchableOpacity>
              );
            })}
          </View>

          <View style={styles.divider} />

          <View style={styles.switchRow}>
            <View style={{ flex: 1, marginRight: 12 }}>
              <Text style={styles.prefLabel}>Auto-Sort Collection</Text>
              <Text style={styles.prefDesc}>
                Automatically group catalog items by denomination, series, and year.
              </Text>
            </View>
            <Switch
              value={wsSettings?.auto_sort_enabled ?? true}
              onValueChange={handleToggleAutoSort}
              disabled={!isOwner}
              accessibilityRole="switch"
              accessibilityLabel="Auto-sort collection"
              accessibilityState={{ checked: wsSettings?.auto_sort_enabled ?? true, disabled: !isOwner }}
              trackColor={{ false: '#334155', true: '#F59E0B' }}
              thumbColor="#FFFFFF"
            />
          </View>
          <View style={[styles.switchRow, { marginTop: 12 }]}>
            <View style={{ flex: 1, marginRight: 12 }}>
              <Text style={styles.prefLabel}>Collection Completeness Report</Text>
              <Text style={styles.prefDesc}>
                Show started-set gaps on Reports using static packs and shared learnings.
              </Text>
            </View>
            <Switch
              value={wsSettings?.collection_completeness_report_enabled ?? true}
              onValueChange={handleToggleCompleteness}
              disabled={!isOwner}
              accessibilityRole="switch"
              accessibilityLabel="Collection completeness report"
              accessibilityState={{
                checked: wsSettings?.collection_completeness_report_enabled ?? true,
                disabled: !isOwner,
              }}
              trackColor={{ false: '#334155', true: '#F59E0B' }}
              thumbColor="#FFFFFF"
            />
          </View>
          <View style={[styles.switchRow, { marginTop: 12 }]}>
            <View style={{ flex: 1, marginRight: 12 }}>
              <Text style={styles.prefLabel}>Data Saver (Images)</Text>
              <Text style={styles.prefDesc}>
                Cap photo downloads at 720px and skip thumbnail prefetching on slow or metered links.
              </Text>
            </View>
            <Switch
              value={dataSaverManual}
              onValueChange={(val) => void setDataSaverManual(val)}
              accessibilityRole="switch"
              accessibilityLabel="Data Saver for images"
              accessibilityState={{ checked: dataSaverManual }}
              trackColor={{ false: '#334155', true: '#F59E0B' }}
              thumbColor="#FFFFFF"
            />
          </View>
          <View style={[styles.switchRow, { marginTop: 12 }]}>
            <View style={{ flex: 1, marginRight: 12 }}>
              <Text style={styles.prefLabel}>Ask before paid BYOK Vision escalation</Text>
              <Text style={styles.prefDesc}>
                Pause low-confidence scans so you can choose before spending BYOK Vision AI tokens.
              </Text>
            </View>
            <Switch
              value={askBeforeByok}
              onValueChange={(val) => {
                setAskBeforeByok(val);
                void setAskBeforeByokEscalation(val);
              }}
              accessibilityRole="switch"
              accessibilityLabel="Ask before paid BYOK Vision escalation"
              accessibilityState={{ checked: askBeforeByok }}
              trackColor={{ false: '#334155', true: '#F59E0B' }}
              thumbColor="#FFFFFF"
            />
          </View>
          {biometricAvailable && (
            <View style={[styles.switchRow, { marginTop: 12 }]}>
              <View style={{ flex: 1, marginRight: 12 }}>
                <Text style={styles.prefLabel}>Face ID / Touch ID Vault Lock</Text>
                <Text style={styles.prefDesc}>
                  Require biometric authentication when returning to Stacker Stash from the background.
                </Text>
              </View>
              <Switch
                testID="biometric-lock-switch"
                value={biometricEnabled}
                onValueChange={(val) => void handleToggleBiometricLock(val)}
                accessibilityRole="switch"
                accessibilityLabel="Face ID or Touch ID vault lock"
                accessibilityState={{ checked: biometricEnabled }}
                trackColor={{ false: '#334155', true: '#F59E0B' }}
                thumbColor="#FFFFFF"
              />
            </View>
          )}
        </View>
      </View>

      {/* 5. Legal & Compliance */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>LEGAL & PRIVACY</Text>
        <View style={styles.card}>
          <TouchableOpacity
            style={[styles.row, styles.minTarget]}
            onPress={() => Linking.openURL('https://stackerstash.com/privacy')}
            accessibilityRole="link"
            accessibilityLabel="Privacy Policy"
          >
            <Text style={styles.wsName}>Privacy Policy</Text>
            <ChevronRight color="#94A3B8" size={18} />
          </TouchableOpacity>
          <View style={styles.divider} />
          <TouchableOpacity
            style={[styles.row, styles.minTarget]}
            onPress={() => Linking.openURL('https://stackerstash.com/terms')}
            accessibilityRole="link"
            accessibilityLabel="Terms of Service"
          >
            <Text style={styles.wsName}>Terms of Service</Text>
            <ChevronRight color="#94A3B8" size={18} />
          </TouchableOpacity>
        </View>
      </View>

      {/* 6. Sign Out & Account Deletion */}
      <View style={styles.section}>
        <TouchableOpacity
          style={styles.logoutButton}
          onPress={logout}
          accessibilityRole="button"
          accessibilityLabel="Sign out"
          testID="sign-out-btn"
        >
          <LogOut color="#EF4444" size={18} style={{ marginRight: 8 }} />
          <Text style={styles.logoutText}>Sign Out</Text>
        </TouchableOpacity>

        {/* Account deletion is a per-user action available to every role. */}
        <TouchableOpacity
          testID="open-delete-account-btn"
          style={[styles.logoutButton, { marginTop: 10, borderColor: '#7F1D1D' }]}
          onPress={() => {
            setDeletePassword('');
            setDeleteModalVisible(true);
          }}
          accessibilityRole="button"
          accessibilityLabel="Delete account permanently"
        >
          <Trash2 color="#EF4444" size={18} style={{ marginRight: 8 }} />
          <Text style={styles.logoutText}>Delete Account Permanently</Text>
        </TouchableOpacity>
      </View>

      {/* Delete Account Modal */}
      <Modal
        visible={deleteModalVisible}
        transparent
        animationType="slide"
        onRequestClose={() => {
          if (!isDeletingAccount) setDeleteModalVisible(false);
        }}
      >
        <KeyboardAvoidingView
          style={styles.modalOverlay}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        >
          <View style={[styles.modalSheet, { paddingBottom: Math.max(insets.bottom, 16) + 8 }]}>
            <Text
              style={[styles.modalTitle, { color: '#EF4444', marginBottom: 8 }]}
              accessibilityRole="header"
            >
              Delete Account Permanently
            </Text>
            <Text style={styles.modalSubtitle}>
              This permanently erases your account, vaults, items, and uploaded photos. Enter your password to confirm.
            </Text>
            <TextInput
              testID="delete-account-password-input"
              style={styles.keyInput}
              placeholder="Current password"
              placeholderTextColor="#94A3B8"
              secureTextEntry
              value={deletePassword}
              onChangeText={setDeletePassword}
              accessibilityLabel="Current password"
            />
            <View style={styles.modalBtnRow}>
              <TouchableOpacity
                testID="confirm-delete-account-btn"
                style={[styles.saveKeyBtn, { backgroundColor: '#EF4444' }]}
                disabled={isDeletingAccount}
                onPress={handleDeleteAccount}
                accessibilityRole="button"
                accessibilityLabel="Confirm account deletion"
                accessibilityState={{ disabled: isDeletingAccount, busy: isDeletingAccount }}
              >
                {isDeletingAccount ? (
                  <ActivityIndicator color="#FFFFFF" />
                ) : (
                  <Text style={[styles.saveKeyText, { color: '#FFFFFF' }]}>Confirm Delete</Text>
                )}
              </TouchableOpacity>
              <TouchableOpacity
                style={styles.cancelKeyBtn}
                onPress={() => setDeleteModalVisible(false)}
                disabled={isDeletingAccount}
                accessibilityRole="button"
                accessibilityLabel="Cancel account deletion"
              >
                <Text style={styles.cancelKeyText}>Cancel</Text>
              </TouchableOpacity>
            </View>
          </View>
        </KeyboardAvoidingView>
      </Modal>

      {/* Vault Management Modal */}
      <VaultManagementModal
        visible={vaultModalVisible}
        onClose={() => setVaultModalVisible(false)}
      />

      {/* API Key Entry Modal */}
      <Modal
        visible={credentialModalVisible}
        transparent
        animationType="slide"
        onRequestClose={() => {
          if (!isSavingKey) setCredentialModalVisible(false);
        }}
      >
        <KeyboardAvoidingView
          style={styles.modalOverlay}
          behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        >
          <View style={[styles.modalSheet, { paddingBottom: Math.max(insets.bottom, 16) + 8 }]}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8, marginBottom: 8 }}>
              <Key color="#F59E0B" size={20} />
              <Text style={styles.modalTitle}>
                Set {PROVIDER_NAMES[selectedProvider]?.name || selectedProvider} Key
              </Text>
            </View>
            <Text style={styles.modalSubtitle}>
              Your API key is securely encrypted and used solely to analyze collectibles in your vault.
            </Text>

            <TextInput
              testID="api-key-input"
              style={styles.keyInput}
              placeholder="Paste API key (e.g. sk-...)"
              placeholderTextColor="#94A3B8"
              accessibilityLabel="API key"
              autoCapitalize="none"
              autoCorrect={false}
              secureTextEntry
              value={apiKeyInput}
              onChangeText={setApiKeyInput}
            />

            <View style={styles.modalBtnRow}>
              <TouchableOpacity
                testID="save-key-button"
                style={styles.saveKeyBtn}
                onPress={handleSaveCredential}
                disabled={isSavingKey}
                accessibilityRole="button"
                accessibilityLabel="Save API key"
                accessibilityState={{ disabled: isSavingKey, busy: isSavingKey }}
              >
                {isSavingKey ? (
                  <ActivityIndicator color="#0B0F19" />
                ) : (
                  <Text style={styles.saveKeyText}>Save Key</Text>
                )}
              </TouchableOpacity>
              <TouchableOpacity
                style={styles.cancelKeyBtn}
                onPress={() => setCredentialModalVisible(false)}
                disabled={isSavingKey}
                accessibilityRole="button"
                accessibilityLabel="Cancel API key entry"
              >
                <Text style={styles.cancelKeyText}>Cancel</Text>
              </TouchableOpacity>
            </View>
          </View>
        </KeyboardAvoidingView>
      </Modal>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0B0F19',
  },
  content: {
    padding: 16,
    paddingBottom: 40,
  },
  section: {
    marginBottom: 24,
  },
  sectionTitle: {
    color: '#94A3B8',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1,
    marginBottom: 8,
  },
  sectionHeaderRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 6,
  },
  inlineLinkBtn: {
    minHeight: 44,
    justifyContent: 'center',
  },
  minTarget: {
    minHeight: 44,
  },
  manageLink: {
    color: '#F59E0B',
    fontSize: 12,
    fontWeight: '700',
  },
  sectionDesc: {
    color: '#94A3B8',
    fontSize: 12,
    lineHeight: 16,
    marginBottom: 12,
  },
  card: {
    backgroundColor: '#131B2E',
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: '#1E293B',
  },
  userName: {
    color: '#F8FAFC',
    fontSize: 17,
    fontWeight: '700',
    marginBottom: 4,
  },
  userEmail: {
    color: '#94A3B8',
    fontSize: 13,
    marginBottom: 8,
  },
  tierRow: {
    flexDirection: 'row',
  },
  tierBadge: {
    backgroundColor: '#F59E0B20',
    borderColor: '#F59E0B40',
    borderWidth: 1,
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
  },
  tierText: {
    color: '#F59E0B',
    fontSize: 10,
    fontWeight: '800',
    letterSpacing: 0.5,
  },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  wsName: {
    color: '#F8FAFC',
    fontSize: 15,
    fontWeight: '600',
  },
  wsSub: {
    color: '#94A3B8',
    fontSize: 12,
    marginTop: 4,
  },
  credCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#131B2E',
    borderRadius: 12,
    padding: 14,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: '#1E293B',
    gap: 12,
  },
  credTitle: {
    color: '#F8FAFC',
    fontSize: 14,
    fontWeight: '600',
    marginBottom: 2,
  },
  credDesc: {
    color: '#94A3B8',
    fontSize: 11,
    lineHeight: 15,
    marginBottom: 6,
  },
  credStatusRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  credConfigured: {
    color: '#10B981',
    fontSize: 12,
    fontWeight: '600',
  },
  credNotConfigured: {
    color: '#94A3B8',
    fontSize: 12,
  },
  credActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  credEditBtn: {
    minWidth: 44,
    minHeight: 44,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#1E293B',
    borderRadius: 8,
  },
  credDeleteBtn: {
    minWidth: 44,
    minHeight: 44,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#7F1D1D30',
    borderRadius: 8,
  },
  prefLabel: {
    color: '#F8FAFC',
    fontSize: 13,
    fontWeight: '600',
    marginBottom: 8,
  },
  prefDesc: {
    color: '#94A3B8',
    fontSize: 11,
    lineHeight: 15,
  },
  currencyRow: {
    flexDirection: 'row',
    gap: 8,
  },
  currencyPill: {
    backgroundColor: '#0B0F19',
    paddingHorizontal: 12,
    minHeight: 44,
    justifyContent: 'center',
    borderRadius: 6,
    borderWidth: 1,
    borderColor: '#334155',
  },
  currencyPillActive: {
    borderColor: '#F59E0B',
    backgroundColor: '#F59E0B20',
  },
  currencyText: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '600',
  },
  currencyTextActive: {
    color: '#F59E0B',
  },
  divider: {
    height: 1,
    backgroundColor: '#1E293B',
    marginVertical: 14,
  },
  switchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  logoutButton: {
    flexDirection: 'row',
    backgroundColor: '#7F1D1D20',
    borderColor: '#EF444440',
    borderWidth: 1,
    borderRadius: 10,
    padding: 14,
    minHeight: 48,
    alignItems: 'center',
    justifyContent: 'center',
  },
  logoutText: {
    color: '#EF4444',
    fontWeight: '700',
    fontSize: 14,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.7)',
    justifyContent: 'flex-end',
  },
  modalSheet: {
    backgroundColor: '#131B2E',
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    padding: 20,
    borderTopWidth: 1,
    borderColor: '#1E293B',
  },
  modalTitle: {
    color: '#F8FAFC',
    fontSize: 16,
    fontWeight: '700',
  },
  modalSubtitle: {
    color: '#94A3B8',
    fontSize: 12,
    lineHeight: 16,
    marginBottom: 16,
  },
  keyInput: {
    backgroundColor: '#0B0F19',
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#334155',
    color: '#F8FAFC',
    padding: 12,
    fontSize: 14,
    marginBottom: 16,
  },
  modalBtnRow: {
    flexDirection: 'row',
    gap: 10,
  },
  saveKeyBtn: {
    flex: 1,
    backgroundColor: '#F59E0B',
    borderRadius: 8,
    minHeight: 48,
    justifyContent: 'center',
    alignItems: 'center',
  },
  saveKeyText: {
    color: '#0B0F19',
    fontWeight: '700',
    fontSize: 14,
  },
  cancelKeyBtn: {
    flex: 1,
    backgroundColor: '#1E293B',
    borderRadius: 8,
    minHeight: 48,
    justifyContent: 'center',
    alignItems: 'center',
  },
  cancelKeyText: {
    color: '#94A3B8',
    fontWeight: '600',
    fontSize: 14,
  },
});
