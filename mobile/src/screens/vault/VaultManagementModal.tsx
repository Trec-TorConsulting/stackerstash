import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  Modal,
  ScrollView,
  TextInput,
  ActivityIndicator,
  Alert,
} from 'react-native';
import { useAuth } from '../../context/AuthContext';
import {
  api,
  UserWorkspace,
  WorkspaceMember,
  WorkspaceInvitation,
  WorkspaceRole,
} from '../../services/api';
import { useQueryClient } from '@tanstack/react-query';
import {
  Shield,
  Plus,
  Users,
  Check,
  UserPlus,
  Trash2,
  X,
  Mail,
  ShieldAlert,
} from 'lucide-react-native';

interface VaultManagementModalProps {
  visible: boolean;
  onClose: () => void;
}

export const VaultManagementModal: React.FC<VaultManagementModalProps> = ({
  visible,
  onClose,
}) => {
  const { currentWorkspace, workspaces, switchWorkspace, refreshProfile } = useAuth();
  const queryClient = useQueryClient();

  const [activeTab, setActiveTab] = useState<'vaults' | 'collaborators'>('vaults');
  const [isCreating, setIsCreating] = useState(false);
  const [newVaultName, setNewVaultName] = useState('');
  const [newVaultCurrency, setNewVaultCurrency] = useState('USD');
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Collaborators state
  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [invites, setInvites] = useState<WorkspaceInvitation[]>([]);
  const [isLoadingMembers, setIsLoadingMembers] = useState(false);
  const [isInviting, setIsInviting] = useState(false);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviteRole, setInviteRole] = useState<'EDITOR' | 'VIEWER'>('EDITOR');

  const isOwner = currentWorkspace?.role === 'OWNER' || !currentWorkspace?.is_shared;

  useEffect(() => {
    if (visible && currentWorkspace?.id) {
      loadCollaborators();
    }
  }, [visible, currentWorkspace?.id]);

  const loadCollaborators = async () => {
    if (!currentWorkspace?.id) return;
    setIsLoadingMembers(true);
    try {
      const [membersData, invitesData] = await Promise.all([
        api.getWorkspaceMembers(currentWorkspace.id).catch(() => []),
        api.getWorkspaceInvites(currentWorkspace.id).catch(() => []),
      ]);
      setMembers(membersData);
      setInvites(invitesData);
    } catch {
      // Ignored
    } finally {
      setIsLoadingMembers(false);
    }
  };

  const handleSwitchVault = async (wsId: string) => {
    try {
      await switchWorkspace(wsId);
      queryClient.invalidateQueries({ queryKey: ['items'] });
      queryClient.invalidateQueries({ queryKey: ['summary'] });
      onClose();
    } catch (err: any) {
      Alert.alert('Error', err?.message || 'Failed to switch vault');
    }
  };

  const handleCreateVault = async () => {
    if (!newVaultName.trim()) {
      Alert.alert('Validation Error', 'Please enter a vault name.');
      return;
    }
    setIsSubmitting(true);
    try {
      await api.createWorkspace({
        name: newVaultName.trim(),
        default_currency: newVaultCurrency,
      });
      setNewVaultName('');
      setIsCreating(false);
      await refreshProfile();
      queryClient.invalidateQueries();
    } catch (err: any) {
      Alert.alert('Error', err?.message || 'Failed to create vault.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleSendInvite = async () => {
    if (!inviteEmail.trim() || !inviteEmail.includes('@')) {
      Alert.alert('Validation Error', 'Please enter a valid email address.');
      return;
    }
    if (!currentWorkspace?.id) return;
    setIsSubmitting(true);
    try {
      await api.createWorkspaceInvite(currentWorkspace.id, inviteEmail.trim(), inviteRole);
      setInviteEmail('');
      setIsInviting(false);
      Alert.alert('Success', `Invitation sent to ${inviteEmail.trim()}`);
      loadCollaborators();
    } catch (err: any) {
      Alert.alert('Invite Error', err?.message || 'Failed to send invitation.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleRevokeInvite = async (inviteId: string) => {
    if (!currentWorkspace?.id) return;
    try {
      await api.deleteWorkspaceInvite(currentWorkspace.id, inviteId);
      loadCollaborators();
    } catch (err: any) {
      Alert.alert('Error', err?.message || 'Failed to revoke invite.');
    }
  };

  const handleRemoveMember = (membershipId: string, name: string) => {
    if (!currentWorkspace?.id) return;
    Alert.alert(
      'Remove Member',
      `Are you sure you want to remove ${name} from this vault?`,
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Remove',
          style: 'destructive',
          onPress: async () => {
            try {
              await api.removeWorkspaceMember(currentWorkspace.id, membershipId);
              loadCollaborators();
            } catch (err: any) {
              Alert.alert('Error', err?.message || 'Failed to remove member.');
            }
          },
        },
      ]
    );
  };

  return (
    <Modal visible={visible} animationType="slide" transparent>
      <View style={styles.modalOverlay}>
        <View style={styles.modalContainer}>
          {/* Header */}
          <View style={styles.header}>
            <View style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
              <Shield color="#F59E0B" size={20} />
              <Text style={styles.title}>Vaults & Collaboration</Text>
            </View>
            <TouchableOpacity onPress={onClose} style={styles.closeBtn}>
              <X color="#94A3B8" size={20} />
            </TouchableOpacity>
          </View>

          {/* Tabs */}
          <View style={styles.tabBar}>
            <TouchableOpacity
              style={[styles.tab, activeTab === 'vaults' && styles.tabActive]}
              onPress={() => setActiveTab('vaults')}
            >
              <Text style={[styles.tabText, activeTab === 'vaults' && styles.tabTextActive]}>
                My Vaults ({workspaces.length})
              </Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={[styles.tab, activeTab === 'collaborators' && styles.tabActive]}
              onPress={() => setActiveTab('collaborators')}
            >
              <Text style={[styles.tabText, activeTab === 'collaborators' && styles.tabTextActive]}>
                Collaborators ({members.length})
              </Text>
            </TouchableOpacity>
          </View>

          {/* TAB 1: VAULTS */}
          {activeTab === 'vaults' && (
            <ScrollView style={styles.content}>
              <View style={styles.sectionHeader}>
                <Text style={styles.sectionLabel}>SWITCH ACTIVE VAULT</Text>
                <TouchableOpacity
                  style={styles.newVaultPill}
                  onPress={() => setIsCreating(true)}
                >
                  <Plus color="#F59E0B" size={14} />
                  <Text style={styles.newVaultPillText}>New Vault</Text>
                </TouchableOpacity>
              </View>

              {workspaces.map((ws) => {
                const isActive = ws.id === currentWorkspace?.id;
                return (
                  <TouchableOpacity
                    key={ws.id}
                    style={[styles.vaultCard, isActive && styles.vaultCardActive]}
                    onPress={() => handleSwitchVault(ws.id)}
                  >
                    <View style={{ flex: 1 }}>
                      <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
                        <Text style={[styles.vaultName, isActive && styles.vaultNameActive]}>
                          {ws.name}
                        </Text>
                        {isActive && (
                          <View style={styles.activeBadge}>
                            <Text style={styles.activeBadgeText}>ACTIVE</Text>
                          </View>
                        )}
                      </View>
                      <Text style={styles.vaultMeta}>
                        {ws.item_count ?? 0} items • {ws.default_currency || 'USD'} • Role:{' '}
                        {ws.role || 'OWNER'}
                      </Text>
                    </View>
                    {isActive && <Check color="#F59E0B" size={20} />}
                  </TouchableOpacity>
                );
              })}

              {/* Create Vault Form */}
              {isCreating && (
                <View style={styles.createCard}>
                  <Text style={styles.createTitle}>Create New Vault</Text>
                  <TextInput
                    style={styles.input}
                    placeholder="Vault Name (e.g. Silver Stash)"
                    placeholderTextColor="#64748B"
                    value={newVaultName}
                    onChangeText={setNewVaultName}
                  />
                  <View style={styles.currencyRow}>
                    {['USD', 'EUR', 'GBP', 'CAD', 'AUD'].map((cur) => (
                      <TouchableOpacity
                        key={cur}
                        style={[
                          styles.currencyPill,
                          newVaultCurrency === cur && styles.currencyPillActive,
                        ]}
                        onPress={() => setNewVaultCurrency(cur)}
                      >
                        <Text
                          style={[
                            styles.currencyText,
                            newVaultCurrency === cur && styles.currencyTextActive,
                          ]}
                        >
                          {cur}
                        </Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                  <View style={styles.formBtnRow}>
                    <TouchableOpacity
                      style={styles.submitBtn}
                      onPress={handleCreateVault}
                      disabled={isSubmitting}
                    >
                      {isSubmitting ? (
                        <ActivityIndicator color="#0B0F19" />
                      ) : (
                        <Text style={styles.submitBtnText}>Create Vault</Text>
                      )}
                    </TouchableOpacity>
                    <TouchableOpacity
                      style={styles.cancelBtn}
                      onPress={() => setIsCreating(false)}
                    >
                      <Text style={styles.cancelBtnText}>Cancel</Text>
                    </TouchableOpacity>
                  </View>
                </View>
              )}
            </ScrollView>
          )}

          {/* TAB 2: COLLABORATORS */}
          {activeTab === 'collaborators' && (
            <ScrollView style={styles.content}>
              <View style={styles.sectionHeader}>
                <Text style={styles.sectionLabel}>
                  {currentWorkspace?.name?.toUpperCase()} MEMBERS
                </Text>
                {isOwner && (
                  <TouchableOpacity
                    style={styles.newVaultPill}
                    onPress={() => setIsInviting(true)}
                  >
                    <UserPlus color="#F59E0B" size={14} />
                    <Text style={styles.newVaultPillText}>Invite</Text>
                  </TouchableOpacity>
                )}
              </View>

              {/* Invite Form */}
              {isInviting && (
                <View style={styles.createCard}>
                  <Text style={styles.createTitle}>Invite Collaborator</Text>
                  <TextInput
                    style={styles.input}
                    placeholder="collaborator@example.com"
                    placeholderTextColor="#64748B"
                    keyboardType="email-address"
                    autoCapitalize="none"
                    value={inviteEmail}
                    onChangeText={setInviteEmail}
                  />
                  <View style={{ flexDirection: 'row', gap: 8, marginBottom: 12 }}>
                    {(['EDITOR', 'VIEWER'] as const).map((r) => (
                      <TouchableOpacity
                        key={r}
                        style={[
                          styles.rolePill,
                          inviteRole === r && styles.rolePillActive,
                        ]}
                        onPress={() => setInviteRole(r)}
                      >
                        <Text
                          style={[
                            styles.rolePillText,
                            inviteRole === r && styles.rolePillTextActive,
                          ]}
                        >
                          {r}
                        </Text>
                      </TouchableOpacity>
                    ))}
                  </View>
                  <View style={styles.formBtnRow}>
                    <TouchableOpacity
                      style={styles.submitBtn}
                      onPress={handleSendInvite}
                      disabled={isSubmitting}
                    >
                      {isSubmitting ? (
                        <ActivityIndicator color="#0B0F19" />
                      ) : (
                        <Text style={styles.submitBtnText}>Send Invite</Text>
                      )}
                    </TouchableOpacity>
                    <TouchableOpacity
                      style={styles.cancelBtn}
                      onPress={() => setIsInviting(false)}
                    >
                      <Text style={styles.cancelBtnText}>Cancel</Text>
                    </TouchableOpacity>
                  </View>
                </View>
              )}

              {/* Members List */}
              {isLoadingMembers ? (
                <ActivityIndicator color="#F59E0B" style={{ marginVertical: 20 }} />
              ) : (
                members.map((member) => (
                  <View key={member.id} style={styles.memberCard}>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.memberName}>{member.display_name || member.email}</Text>
                      <Text style={styles.memberEmail}>{member.email}</Text>
                    </View>
                    <View style={styles.roleBadge}>
                      <Text style={styles.roleBadgeText}>{member.role}</Text>
                    </View>
                    {isOwner && !member.is_owner && (
                      <TouchableOpacity
                        style={styles.removeBtn}
                        onPress={() => handleRemoveMember(member.id, member.display_name || member.email)}
                      >
                        <Trash2 color="#EF4444" size={16} />
                      </TouchableOpacity>
                    )}
                  </View>
                ))
              )}

              {/* Pending Invites */}
              {invites.length > 0 && (
                <View style={{ marginTop: 16 }}>
                  <Text style={styles.sectionLabel}>PENDING INVITATIONS</Text>
                  {invites.map((inv) => (
                    <View key={inv.id} style={styles.memberCard}>
                      <View style={{ flex: 1 }}>
                        <Text style={styles.memberName}>{inv.email}</Text>
                        <Text style={styles.memberEmail}>Role: {inv.role} • Status: {inv.status}</Text>
                      </View>
                      {isOwner && (
                        <TouchableOpacity
                          style={styles.removeBtn}
                          onPress={() => handleRevokeInvite(inv.id)}
                        >
                          <Trash2 color="#94A3B8" size={16} />
                        </TouchableOpacity>
                      )}
                    </View>
                  ))}
                </View>
              )}
            </ScrollView>
          )}
        </View>
      </View>
    </Modal>
  );
};

const styles = StyleSheet.create({
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.7)',
    justifyContent: 'flex-end',
  },
  modalContainer: {
    backgroundColor: '#0B0F19',
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    maxHeight: '85%',
    paddingBottom: 32,
    borderTopWidth: 1,
    borderColor: '#1E293B',
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 16,
    borderBottomWidth: 1,
    borderColor: '#1E293B',
  },
  title: {
    color: '#F8FAFC',
    fontSize: 16,
    fontWeight: '700',
  },
  closeBtn: {
    padding: 4,
  },
  tabBar: {
    flexDirection: 'row',
    borderBottomWidth: 1,
    borderColor: '#1E293B',
  },
  tab: {
    flex: 1,
    paddingVertical: 12,
    alignItems: 'center',
    borderBottomWidth: 2,
    borderBottomColor: 'transparent',
  },
  tabActive: {
    borderBottomColor: '#F59E0B',
  },
  tabText: {
    color: '#64748B',
    fontSize: 13,
    fontWeight: '600',
  },
  tabTextActive: {
    color: '#F59E0B',
  },
  content: {
    padding: 16,
  },
  sectionHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 12,
  },
  sectionLabel: {
    color: '#94A3B8',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1,
  },
  newVaultPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    backgroundColor: '#F59E0B20',
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: 12,
  },
  newVaultPillText: {
    color: '#F59E0B',
    fontSize: 11,
    fontWeight: '700',
  },
  vaultCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#131B2E',
    borderRadius: 12,
    padding: 14,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: '#1E293B',
  },
  vaultCardActive: {
    borderColor: '#F59E0B',
    backgroundColor: '#17233B',
  },
  vaultName: {
    color: '#F8FAFC',
    fontSize: 15,
    fontWeight: '600',
  },
  vaultNameActive: {
    color: '#F59E0B',
  },
  activeBadge: {
    backgroundColor: '#F59E0B20',
    paddingHorizontal: 6,
    paddingVertical: 2,
    borderRadius: 4,
  },
  activeBadgeText: {
    color: '#F59E0B',
    fontSize: 9,
    fontWeight: '700',
  },
  vaultMeta: {
    color: '#94A3B8',
    fontSize: 12,
    marginTop: 4,
  },
  createCard: {
    backgroundColor: '#131B2E',
    borderRadius: 12,
    padding: 14,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#F59E0B40',
  },
  createTitle: {
    color: '#F8FAFC',
    fontSize: 14,
    fontWeight: '700',
    marginBottom: 10,
  },
  input: {
    backgroundColor: '#0B0F19',
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#334155',
    color: '#F8FAFC',
    padding: 10,
    fontSize: 13,
    marginBottom: 10,
  },
  currencyRow: {
    flexDirection: 'row',
    gap: 6,
    marginBottom: 12,
  },
  currencyPill: {
    backgroundColor: '#0B0F19',
    paddingHorizontal: 10,
    paddingVertical: 5,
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
  formBtnRow: {
    flexDirection: 'row',
    gap: 8,
  },
  submitBtn: {
    flex: 1,
    backgroundColor: '#F59E0B',
    borderRadius: 8,
    paddingVertical: 10,
    alignItems: 'center',
  },
  submitBtnText: {
    color: '#0B0F19',
    fontSize: 13,
    fontWeight: '700',
  },
  cancelBtn: {
    flex: 1,
    backgroundColor: '#1E293B',
    borderRadius: 8,
    paddingVertical: 10,
    alignItems: 'center',
  },
  cancelBtnText: {
    color: '#94A3B8',
    fontSize: 13,
    fontWeight: '600',
  },
  memberCard: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#131B2E',
    borderRadius: 10,
    padding: 12,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: '#1E293B',
    gap: 10,
  },
  memberName: {
    color: '#F8FAFC',
    fontSize: 13,
    fontWeight: '600',
  },
  memberEmail: {
    color: '#94A3B8',
    fontSize: 11,
    marginTop: 2,
  },
  roleBadge: {
    backgroundColor: '#334155',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 6,
  },
  roleBadgeText: {
    color: '#F8FAFC',
    fontSize: 10,
    fontWeight: '700',
  },
  rolePill: {
    flex: 1,
    backgroundColor: '#0B0F19',
    paddingVertical: 8,
    borderRadius: 6,
    borderWidth: 1,
    borderColor: '#334155',
    alignItems: 'center',
  },
  rolePillActive: {
    borderColor: '#F59E0B',
    backgroundColor: '#F59E0B20',
  },
  rolePillText: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '600',
  },
  rolePillTextActive: {
    color: '#F59E0B',
  },
  removeBtn: {
    padding: 6,
  },
});
