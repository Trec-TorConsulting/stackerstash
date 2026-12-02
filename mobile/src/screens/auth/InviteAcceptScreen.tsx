import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  ActivityIndicator,
  ScrollView,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useQueryClient } from '@tanstack/react-query';
import { MailCheck, ShieldAlert } from 'lucide-react-native';
import { api, ApiError, InvitePreview } from '../../services/api';
import { useAuth } from '../../context/AuthContext';
import { setActiveWorkspaceId, setPendingInviteToken } from '../../services/storage';

export const InviteAcceptScreen: React.FC<{ route: any; navigation: any }> = ({
  route,
  navigation,
}) => {
  const token: string | undefined = route?.params?.token;
  const { user, refreshProfile } = useAuth();
  const queryClient = useQueryClient();
  const insets = useSafeAreaInsets();

  const [preview, setPreview] = useState<InvitePreview | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<'accept' | 'decline' | null>(null);
  const [done, setDone] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    if (!token) {
      setError('This invitation link is missing its token.');
      setIsLoading(false);
      return undefined;
    }
    setIsLoading(true);
    setError(null);
    api
      .previewInvite(token)
      .then((p) => {
        if (!cancelled) setPreview(p);
      })
      .catch((err: any) => {
        if (cancelled) return;
        if (err instanceof ApiError && (err.status === 404 || err.status === 410)) {
          setError('This invitation is no longer active or has expired.');
        } else {
          setError(err?.message || 'Unable to load this invitation.');
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  const goHome = () => {
    navigation.reset?.({ index: 0, routes: [{ name: user ? 'Main' : 'Login' }] });
  };

  const handleSignIn = () => {
    if (token) setPendingInviteToken(token);
    navigation.navigate?.('Login');
  };

  const handleAccept = async () => {
    if (!token) return;
    setBusy('accept');
    setError(null);
    try {
      const ws = await api.acceptInvite(token);
      await setActiveWorkspaceId(ws.id);
      await refreshProfile();
      queryClient.clear();
      setDone(`You joined "${ws.name}".`);
    } catch (err: any) {
      setError(err?.message || 'Unable to accept this invitation.');
    } finally {
      setBusy(null);
    }
  };

  const handleDecline = async () => {
    if (!token) return;
    setBusy('decline');
    setError(null);
    try {
      await api.declineInvite(token);
      setDone('Invitation declined.');
    } catch (err: any) {
      setError(err?.message || 'Unable to decline this invitation.');
    } finally {
      setBusy(null);
    }
  };

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={[styles.content, { paddingBottom: insets.bottom + 24 }]}
    >
      {isLoading ? (
        <ActivityIndicator size="large" color="#F59E0B" testID="invite-loading" />
      ) : done ? (
        <View style={styles.card} testID="invite-done">
          <MailCheck color="#10B981" size={44} />
          <Text style={styles.title} accessibilityLiveRegion="polite">
            {done}
          </Text>
          <TouchableOpacity
            style={styles.primaryBtn}
            onPress={goHome}
            accessibilityRole="button"
            accessibilityLabel="Continue to the app"
            testID="invite-continue"
          >
            <Text style={styles.primaryText}>Continue</Text>
          </TouchableOpacity>
        </View>
      ) : preview ? (
        <View style={styles.card} testID="invite-preview">
          <MailCheck color="#F59E0B" size={44} />
          <Text style={styles.title} accessibilityRole="header">
            Join "{preview.workspace_name}"
          </Text>
          <Text style={styles.body}>
            {preview.invited_by_email} invited you to collaborate as{' '}
            <Text style={styles.bold}>{preview.role}</Text>.
          </Text>
          <Text style={styles.meta}>Expires {new Date(preview.expires_at).toLocaleDateString()}</Text>

          {error ? (
            <Text style={styles.error} accessibilityLiveRegion="polite" accessibilityRole="alert" testID="invite-error">
              {error}
            </Text>
          ) : null}

          {user ? (
            <>
              <TouchableOpacity
                style={[styles.primaryBtn, busy && styles.disabled]}
                onPress={handleAccept}
                disabled={Boolean(busy)}
                accessibilityRole="button"
                accessibilityLabel="Accept invitation"
                accessibilityState={{ disabled: Boolean(busy), busy: busy === 'accept' }}
                testID="invite-accept-btn"
              >
                {busy === 'accept' ? (
                  <ActivityIndicator color="#0B0F19" />
                ) : (
                  <Text style={styles.primaryText}>Accept Invitation</Text>
                )}
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.secondaryBtn, busy && styles.disabled]}
                onPress={handleDecline}
                disabled={Boolean(busy)}
                accessibilityRole="button"
                accessibilityLabel="Decline invitation"
                accessibilityState={{ disabled: Boolean(busy), busy: busy === 'decline' }}
                testID="invite-decline-btn"
              >
                <Text style={styles.secondaryText}>Decline</Text>
              </TouchableOpacity>
            </>
          ) : (
            <>
              <Text style={styles.body}>Sign in with the invited email address to accept.</Text>
              <TouchableOpacity
                style={styles.primaryBtn}
                onPress={handleSignIn}
                accessibilityRole="button"
                accessibilityLabel="Sign in to accept invitation"
                testID="invite-signin-btn"
              >
                <Text style={styles.primaryText}>Sign In to Accept</Text>
              </TouchableOpacity>
            </>
          )}
        </View>
      ) : (
        <View style={styles.card} testID="invite-unavailable">
          <ShieldAlert color="#EF4444" size={44} />
          <Text style={styles.title} accessibilityRole="header">
            Invitation unavailable
          </Text>
          <Text style={styles.error} accessibilityLiveRegion="polite" accessibilityRole="alert">
            {error || 'This invitation could not be loaded.'}
          </Text>
          <TouchableOpacity
            style={styles.secondaryBtn}
            onPress={goHome}
            accessibilityRole="button"
            accessibilityLabel="Go back"
            testID="invite-back-btn"
          >
            <Text style={styles.secondaryText}>Go Back</Text>
          </TouchableOpacity>
        </View>
      )}
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#0B0F19' },
  content: { flexGrow: 1, justifyContent: 'center', padding: 24 },
  card: {
    alignItems: 'center',
    gap: 12,
    backgroundColor: '#131B2E',
    borderRadius: 16,
    padding: 24,
    borderWidth: 1,
    borderColor: '#1E293B',
  },
  title: { color: '#F8FAFC', fontSize: 20, fontWeight: '800', textAlign: 'center' },
  body: { color: '#CBD5E1', fontSize: 14, lineHeight: 20, textAlign: 'center' },
  bold: { fontWeight: '800', color: '#F59E0B' },
  meta: { color: '#94A3B8', fontSize: 12 },
  error: { color: '#FCA5A5', fontSize: 13, textAlign: 'center' },
  primaryBtn: {
    alignSelf: 'stretch',
    minHeight: 50,
    borderRadius: 12,
    backgroundColor: '#F59E0B',
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 8,
  },
  primaryText: { color: '#0B0F19', fontWeight: '800', fontSize: 15 },
  secondaryBtn: {
    alignSelf: 'stretch',
    minHeight: 48,
    borderRadius: 12,
    backgroundColor: '#1E293B',
    alignItems: 'center',
    justifyContent: 'center',
  },
  secondaryText: { color: '#E2E8F0', fontWeight: '700', fontSize: 14 },
  disabled: { opacity: 0.6 },
});
