import React, { useState } from 'react';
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
} from 'react-native';
import { useAuth } from '../../context/AuthContext';
import { api, CredentialStatus, WorkspaceSettings } from '../../services/api';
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
} from 'lucide-react-native';
import { VaultManagementModal } from '../vault/VaultManagementModal';

const PROVIDER_NAMES: Record<string, { name: string; desc: string }> = {
  openai: {
    name: 'OpenAI (GPT-4o / Vision)',
    desc: 'For multi-stage coin identification and slab OCR parsing.',
  },
  anthropic: {
    name: 'Anthropic (Claude 3.5 Sonnet)',
    desc: 'For fine-grained numismatic die variety and grade estimation.',
  },
  gemini: {
    name: 'Google Gemini (Flash / Pro)',
    desc: 'For high-speed visual search and catalog matching.',
  },
};

export const SettingsScreen: React.FC = () => {
  const { user, currentWorkspace, logout, refreshProfile } = useAuth();
  const queryClient = useQueryClient();

  const [vaultModalVisible, setVaultModalVisible] = useState(false);
  const [credentialModalVisible, setCredentialModalVisible] = useState(false);
  const [selectedProvider, setSelectedProvider] = useState<string>('openai');
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [isSavingKey, setIsSavingKey] = useState(false);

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

  // Build provider display list
  const providerKeys = ['openai', 'anthropic', 'gemini'];
  const credMap = new Map(credentials.map((c) => [c.provider.toLowerCase(), c]));

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      {/* 1. Collector Profile */}
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>COLLECTOR PROFILE</Text>
        <View style={styles.card}>
          <Text style={styles.userName}>{user?.display_name || user?.email}</Text>
          <Text style={styles.userEmail}>{user?.email}</Text>
          <View style={styles.tierRow}>
            <View style={styles.tierBadge}>
              <Text style={styles.tierText}>COLLECTOR PRO</Text>
            </View>
          </View>
        </View>
      </View>

      {/* 2. Active Vault */}
      <View style={styles.section}>
        <View style={styles.sectionHeaderRow}>
          <Text style={styles.sectionTitle}>ACTIVE VAULT</Text>
          <TouchableOpacity onPress={() => setVaultModalVisible(true)}>
            <Text style={styles.manageLink}>Manage Vaults</Text>
          </TouchableOpacity>
        </View>
        <TouchableOpacity style={styles.card} onPress={() => setVaultModalVisible(true)}>
          <View style={styles.row}>
            <View style={{ flex: 1 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                <Layers color="#F59E0B" size={18} />
                <Text style={styles.wsName}>{currentWorkspace?.name || 'Default Vault'}</Text>
              </View>
              <Text style={styles.wsSub}>
                Role: {currentWorkspace?.role || 'OWNER'} • {wsSettings?.default_currency || currentWorkspace?.default_currency || 'USD'}
              </Text>
            </View>
            <ChevronRight color="#64748B" size={20} />
          </View>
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
                        <CircleAlert color="#64748B" size={14} />
                        <Text style={styles.credNotConfigured}>Using Default Server AI</Text>
                      </>
                    )}
                  </View>
                </View>

                <View style={styles.credActions}>
                  <TouchableOpacity
                    style={styles.credEditBtn}
                    testID={`edit-credential-${pKey}`}
                    onPress={() => handleOpenEditKey(pKey)}
                  >
                    <Edit2 color="#94A3B8" size={16} />
                  </TouchableOpacity>
                  {isConfigured && (
                    <TouchableOpacity
                      style={styles.credDeleteBtn}
                      onPress={() => handleDeleteCredential(pKey)}
                    >
                      <Trash2 color="#EF4444" size={16} />
                    </TouchableOpacity>
                  )}
                </View>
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
          <View style={styles.currencyRow}>
            {['USD', 'EUR', 'GBP', 'CAD', 'AUD'].map((cur) => {
              const active = (wsSettings?.default_currency || currentWorkspace?.default_currency || 'USD') === cur;
              return (
                <TouchableOpacity
                  key={cur}
                  style={[styles.currencyPill, active && styles.currencyPillActive]}
                  onPress={() => handleUpdateCurrency(cur)}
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
              trackColor={{ false: '#334155', true: '#F59E0B' }}
              thumbColor="#FFFFFF"
            />
          </View>
        </View>
      </View>

      {/* 5. Sign Out */}
      <View style={styles.section}>
        <TouchableOpacity style={styles.logoutButton} onPress={logout}>
          <LogOut color="#EF4444" size={18} style={{ marginRight: 8 }} />
          <Text style={styles.logoutText}>Sign Out</Text>
        </TouchableOpacity>
      </View>

      {/* Vault Management Modal */}
      <VaultManagementModal
        visible={vaultModalVisible}
        onClose={() => setVaultModalVisible(false)}
      />

      {/* API Key Entry Modal */}
      <Modal visible={credentialModalVisible} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalSheet}>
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
              placeholderTextColor="#64748B"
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
              >
                <Text style={styles.cancelKeyText}>Cancel</Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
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
  manageLink: {
    color: '#F59E0B',
    fontSize: 12,
    fontWeight: '700',
  },
  sectionDesc: {
    color: '#64748B',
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
    color: '#64748B',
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
    color: '#64748B',
    fontSize: 12,
  },
  credActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
  },
  credEditBtn: {
    padding: 8,
    backgroundColor: '#1E293B',
    borderRadius: 8,
  },
  credDeleteBtn: {
    padding: 8,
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
    color: '#64748B',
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
    paddingVertical: 6,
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
    paddingVertical: 12,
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
    paddingVertical: 12,
    alignItems: 'center',
  },
  cancelKeyText: {
    color: '#94A3B8',
    fontWeight: '600',
    fontSize: 14,
  },
});
