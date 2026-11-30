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
} from 'react-native';
import { useAuth } from '../../context/AuthContext';
import { getBaseApiUrl, setBaseApiUrl } from '../../services/storage';
import { api } from '../../services/api';
import { useQueryClient } from '@tanstack/react-query';

export const SettingsScreen: React.FC = () => {
  const { user, currentWorkspace, workspaces, switchWorkspace, logout, refreshProfile } = useAuth();
  const queryClient = useQueryClient();
  const [modalVisible, setModalVisible] = useState(false);
  const [newWsModalVisible, setNewWsModalVisible] = useState(false);
  const [newWsName, setNewWsName] = useState('');
  const [serverUrl, setServerUrl] = useState(getBaseApiUrl());
  const [isSavingUrl, setIsSavingUrl] = useState(false);

  const handleSwitch = async (wsId: string) => {
    await switchWorkspace(wsId);
    setModalVisible(false);
    queryClient.invalidateQueries({ queryKey: ['items'] });
    queryClient.invalidateQueries({ queryKey: ['summary'] });
  };

  const handleCreateWorkspace = async () => {
    if (!newWsName.trim()) return;
    try {
      await api.createWorkspace({ name: newWsName.trim() });
      setNewWsName('');
      setNewWsModalVisible(false);
      await refreshProfile();
      queryClient.invalidateQueries();
    } catch (err: any) {
      Alert.alert('Error', err?.message || 'Failed to create workspace');
    }
  };

  const handleSaveServerUrl = async () => {
    setIsSavingUrl(true);
    try {
      await setBaseApiUrl(serverUrl);
      Alert.alert('Success', 'Server URL updated successfully.');
    } catch (err: any) {
      Alert.alert('Error', 'Failed to save URL');
    } finally {
      setIsSavingUrl(false);
    }
  };

  return (
    <ScrollView style={styles.container}>
      <View style={styles.section}>
        <Text style={styles.sectionTitle}>CURRENT COLLECTOR</Text>
        <View style={styles.card}>
          <Text style={styles.userName}>{user?.display_name || user?.email}</Text>
          <Text style={styles.userEmail}>{user?.email}</Text>
        </View>
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>ACTIVE VAULT / WORKSPACE</Text>
        <View style={styles.card}>
          <View style={styles.row}>
            <View>
              <Text style={styles.wsName}>{currentWorkspace?.name || 'Default Vault'}</Text>
              <Text style={styles.wsRole}>Role: {currentWorkspace?.role || 'OWNER'}</Text>
            </View>
            <TouchableOpacity
              style={styles.switchButton}
              onPress={() => setModalVisible(true)}
            >
              <Text style={styles.switchButtonText}>Switch</Text>
            </TouchableOpacity>
          </View>
        </View>
      </View>

      <View style={styles.section}>
        <Text style={styles.sectionTitle}>BACKEND SERVER</Text>
        <View style={styles.card}>
          <Text style={styles.label}>Server Endpoint</Text>
          <TextInput
            style={styles.input}
            value={serverUrl}
            onChangeText={setServerUrl}
            autoCapitalize="none"
          />
          <TouchableOpacity
            style={styles.saveUrlButton}
            onPress={handleSaveServerUrl}
            disabled={isSavingUrl}
          >
            <Text style={styles.saveUrlText}>Update Endpoint</Text>
          </TouchableOpacity>
        </View>
      </View>

      <View style={styles.section}>
        <TouchableOpacity style={styles.logoutButton} onPress={logout}>
          <Text style={styles.logoutText}>Sign Out</Text>
        </TouchableOpacity>
      </View>

      {/* Workspace Switcher Modal */}
      <Modal visible={modalVisible} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>Select Active Vault</Text>
            <ScrollView style={styles.wsList}>
              {workspaces.map((ws) => {
                const isSelected = ws.id === currentWorkspace?.id;
                return (
                  <TouchableOpacity
                    key={ws.id}
                    style={[styles.wsItem, isSelected && styles.wsItemSelected]}
                    onPress={() => handleSwitch(ws.id)}
                  >
                    <Text style={[styles.wsItemTitle, isSelected && styles.wsItemTitleSelected]}>
                      {ws.name}
                    </Text>
                    <Text style={styles.wsItemSub}>
                      {ws.item_count ?? 0} items • {ws.default_currency || 'USD'}
                    </Text>
                  </TouchableOpacity>
                );
              })}
            </ScrollView>

            <TouchableOpacity
              style={styles.newWsButton}
              onPress={() => {
                setModalVisible(false);
                setNewWsModalVisible(true);
              }}
            >
              <Text style={styles.newWsText}>+ Create New Vault</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.closeButton}
              onPress={() => setModalVisible(false)}
            >
              <Text style={styles.closeButtonText}>Close</Text>
            </TouchableOpacity>
          </View>
        </View>
      </Modal>

      {/* Create Workspace Modal */}
      <Modal visible={newWsModalVisible} transparent animationType="slide">
        <View style={styles.modalOverlay}>
          <View style={styles.modalContent}>
            <Text style={styles.modalTitle}>New Vault</Text>
            <TextInput
              style={styles.input}
              placeholder="e.g. Rare Coins & Bullion"
              placeholderTextColor="#64748B"
              value={newWsName}
              onChangeText={setNewWsName}
            />
            <View style={styles.modalButtons}>
              <TouchableOpacity
                style={[styles.saveUrlButton, { flex: 1, marginRight: 8 }]}
                onPress={handleCreateWorkspace}
              >
                <Text style={styles.saveUrlText}>Create</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.closeButton, { flex: 1, marginTop: 0 }]}
                onPress={() => setNewWsModalVisible(false)}
              >
                <Text style={styles.closeButtonText}>Cancel</Text>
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
    padding: 16,
  },
  section: {
    marginBottom: 24,
  },
  sectionTitle: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 1,
    marginBottom: 8,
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
    fontSize: 18,
    fontWeight: '700',
    marginBottom: 4,
  },
  userEmail: {
    color: '#94A3B8',
    fontSize: 14,
  },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  wsName: {
    color: '#F8FAFC',
    fontSize: 16,
    fontWeight: '600',
    marginBottom: 2,
  },
  wsRole: {
    color: '#F59E0B',
    fontSize: 12,
    fontWeight: '600',
  },
  switchButton: {
    backgroundColor: '#334155',
    paddingHorizontal: 16,
    paddingVertical: 8,
    borderRadius: 8,
  },
  switchButtonText: {
    color: '#F8FAFC',
    fontSize: 13,
    fontWeight: '600',
  },
  label: {
    color: '#94A3B8',
    fontSize: 13,
    marginBottom: 6,
  },
  input: {
    backgroundColor: '#0B0F19',
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#334155',
    color: '#F8FAFC',
    padding: 12,
    fontSize: 14,
    marginBottom: 12,
  },
  saveUrlButton: {
    backgroundColor: '#F59E0B',
    borderRadius: 8,
    padding: 12,
    alignItems: 'center',
  },
  saveUrlText: {
    color: '#0B0F19',
    fontWeight: '700',
    fontSize: 14,
  },
  logoutButton: {
    backgroundColor: '#7F1D1D30',
    borderColor: '#EF4444',
    borderWidth: 1,
    borderRadius: 8,
    padding: 14,
    alignItems: 'center',
  },
  logoutText: {
    color: '#EF4444',
    fontWeight: '700',
    fontSize: 14,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: '#00000080',
    justifyContent: 'flex-end',
  },
  modalContent: {
    backgroundColor: '#131B2E',
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    padding: 20,
    maxHeight: '70%',
  },
  modalTitle: {
    color: '#F8FAFC',
    fontSize: 18,
    fontWeight: '700',
    marginBottom: 16,
  },
  wsList: {
    marginBottom: 16,
  },
  wsItem: {
    padding: 14,
    borderRadius: 8,
    backgroundColor: '#0B0F19',
    marginBottom: 8,
    borderWidth: 1,
    borderColor: '#1E293B',
  },
  wsItemSelected: {
    borderColor: '#F59E0B',
    backgroundColor: '#1E293B',
  },
  wsItemTitle: {
    color: '#F8FAFC',
    fontSize: 15,
    fontWeight: '600',
  },
  wsItemTitleSelected: {
    color: '#F59E0B',
  },
  wsItemSub: {
    color: '#64748B',
    fontSize: 12,
    marginTop: 4,
  },
  newWsButton: {
    padding: 14,
    borderRadius: 8,
    backgroundColor: '#1E293B',
    alignItems: 'center',
    marginBottom: 8,
  },
  newWsText: {
    color: '#38BDF8',
    fontSize: 14,
    fontWeight: '600',
  },
  closeButton: {
    padding: 14,
    alignItems: 'center',
    borderRadius: 8,
    backgroundColor: '#334155',
  },
  closeButtonText: {
    color: '#F8FAFC',
    fontWeight: '600',
  },
  modalButtons: {
    flexDirection: 'row',
    marginTop: 8,
  },
});
