import React, { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, type AppStateStatus, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { Shield } from 'lucide-react-native';
import { authenticateBiometric, getBiometricLockEnabled } from '../services/biometricLock';

interface BiometricLockOverlayProps {
  onSignOut: () => void;
}

export const BiometricLockOverlay: React.FC<BiometricLockOverlayProps> = ({ onSignOut }) => {
  const [locked, setLocked] = useState(false);
  const [checking, setChecking] = useState(false);
  const lastStateRef = useRef<AppStateStatus>(AppState.currentState as AppStateStatus);

  const attemptUnlock = useCallback(async () => {
    setChecking(true);
    try {
      const ok = await authenticateBiometric('Unlock your Stacker Stash vault');
      if (ok) setLocked(false);
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    const sub = AppState.addEventListener('change', (nextState) => {
      const prev = lastStateRef.current;
      lastStateRef.current = nextState;
      if ((prev === 'background' || prev === 'inactive') && nextState === 'active') {
        void getBiometricLockEnabled().then((enabled) => {
          if (enabled) {
            setLocked(true);
            void attemptUnlock();
          }
        });
      }
    });
    return () => sub.remove();
  }, [attemptUnlock]);

  if (!locked) return null;

  return (
    <View style={styles.overlay} testID="biometric-lock-overlay">
      <Shield color="#F59E0B" size={44} />
      <Text style={styles.title}>Vault Locked</Text>
      <Text style={styles.subtitle}>Authenticate with Face ID or Touch ID to continue.</Text>
      <TouchableOpacity
        style={styles.unlockBtn}
        onPress={() => void attemptUnlock()}
        disabled={checking}
        testID="biometric-unlock-btn"
        accessibilityRole="button"
      >
        <Text style={styles.unlockText}>{checking ? 'Verifying…' : 'Unlock Vault'}</Text>
      </TouchableOpacity>
      <TouchableOpacity
        style={styles.signOutBtn}
        onPress={onSignOut}
        testID="biometric-signout-btn"
        accessibilityRole="button"
      >
        <Text style={styles.signOutText}>Sign Out</Text>
      </TouchableOpacity>
    </View>
  );
};

const styles = StyleSheet.create({
  overlay: {
    ...StyleSheet.absoluteFill,
    backgroundColor: '#0B0F19',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 32,
    zIndex: 9999,
    gap: 12,
  },
  title: { color: '#F8FAFC', fontSize: 22, fontWeight: '700', marginTop: 8 },
  subtitle: { color: '#94A3B8', fontSize: 14, textAlign: 'center', marginBottom: 12 },
  unlockBtn: {
    backgroundColor: '#F59E0B',
    borderRadius: 12,
    paddingHorizontal: 28,
    paddingVertical: 14,
    minWidth: 200,
    alignItems: 'center',
  },
  unlockText: { color: '#0B0F19', fontSize: 15, fontWeight: '700' },
  signOutBtn: { paddingVertical: 10, paddingHorizontal: 16 },
  signOutText: { color: '#94A3B8', fontSize: 14, fontWeight: '600' },
});
