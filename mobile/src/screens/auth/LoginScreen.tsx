import React, { useEffect, useState } from 'react';
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  StyleSheet,
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  ScrollView,
} from 'react-native';
import { useAuth } from '../../context/AuthContext';
import { api } from '../../services/api';

export const LoginScreen: React.FC<{ navigation: any }> = ({ navigation }) => {
  const { login, loginWithPasskey, loginWithApple, verifyMfa } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [mfaToken, setMfaToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [providers, setProviders] = useState({
    google_client_id: '',
    apple_client_id: '',
    passkeys_enabled: true,
  });

  useEffect(() => {
    let active = true;
    api
      .getAuthProviders()
      .then((cfg) => {
        if (active && cfg) setProviders(cfg);
      })
      .catch(() => {
        /* defaults */
      });
    return () => {
      active = false;
    };
  }, []);

  const handlePasskey = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await loginWithPasskey(email.trim() || undefined);
      if (res?.mfaRequired && res.mfaToken) {
        setMfaToken(res.mfaToken);
        setMfaCode('');
      }
    } catch (err: any) {
      setError(err?.message || 'Passkey sign-in failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleAppleLogin = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await loginWithApple();
      if (res?.mfaRequired && res.mfaToken) {
        setMfaToken(res.mfaToken);
        setMfaCode('');
      }
    } catch (err: any) {
      setError(err?.message || 'Sign in with Apple failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleLogin = () => {
    setError('Google sign-in is available on the web app. Use Apple, Passkey, or email on iOS.');
  };

  const showGoogle = Boolean(providers.google_client_id);
  // App Store Guideline 4.8: whenever Google is offered, Sign in with Apple must be offered too.
  const showApple = Boolean(providers.apple_client_id) || showGoogle;

  const handleLogin = async () => {
    if (mfaToken) {
      const trimmedCode = mfaCode.trim();
      if (!trimmedCode) {
        setError('Please enter your authentication code.');
        return;
      }
      setError(null);
      setLoading(true);
      try {
        await verifyMfa(mfaToken, trimmedCode);
      } catch (err: any) {
        setError(err?.message || 'Invalid verification code.');
      } finally {
        setLoading(false);
      }
      return;
    }
    if (!email || !password) {
      setError('Please enter both email and password.');
      return;
    }
    setError(null);
    setLoading(true);
    try {
      const res = await login(email.trim(), password);
      if (res?.mfaRequired && res.mfaToken) {
        setMfaToken(res.mfaToken);
        setMfaCode('');
      }
    } catch (err: any) {
      setError(err?.message || 'Login failed. Please check your credentials.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <KeyboardAvoidingView
      style={styles.container}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
        <View style={styles.header}>
          <Text style={styles.badge}>STACKER STASH</Text>
          <Text style={styles.title} accessibilityRole="header">Welcome Back</Text>
          <Text style={styles.subtitle}>Sign in to manage your vault and scans</Text>
        </View>

        {error && (
          <View style={styles.errorBox} accessibilityRole="alert" accessibilityLiveRegion="polite" testID="auth-error">
            <Text style={styles.errorText}>{error}</Text>
          </View>
        )}

        <View style={styles.form}>
          {mfaToken ? (
            <>
              <View style={styles.mfaNotice}>
                <Text style={styles.mfaNoticeText}>
                  Enter the 6-digit code from your authenticator app (or a recovery code) to finish signing in.
                </Text>
              </View>

              <Text style={styles.label}>Two-Factor Authentication Code</Text>
              <TextInput
                style={styles.input}
                testID="mfa-code-input"
                value={mfaCode}
                onChangeText={setMfaCode}
                accessibilityLabel="Two-Factor Authentication Code"
                placeholder="123456"
                placeholderTextColor="#94A3B8"
                autoCapitalize="none"
                autoCorrect={false}
                textContentType="oneTimeCode"
              />

              <TouchableOpacity
                style={[styles.button, loading && styles.buttonDisabled]}
                onPress={handleLogin}
                disabled={loading}
                testID="mfa-verify-btn"
                accessibilityRole="button"
                accessibilityLabel="Verify authentication code"
                accessibilityState={{ disabled: loading, busy: loading }}
              >
                {loading ? (
                  <ActivityIndicator color="#0F172A" />
                ) : (
                  <Text style={styles.buttonText}>Verify Code</Text>
                )}
              </TouchableOpacity>

              <TouchableOpacity
                style={styles.mfaBackBtn}
                onPress={() => {
                  setMfaToken(null);
                  setMfaCode('');
                  setError(null);
                }}
                testID="mfa-back-btn"
                accessibilityRole="button"
                accessibilityLabel="Back to sign in"
              >
                <Text style={styles.mfaBackText}>← Back to sign in</Text>
              </TouchableOpacity>
            </>
          ) : (
            <>
              <Text style={styles.label}>Email Address</Text>
              <TextInput
                style={styles.input}
                value={email}
                onChangeText={setEmail}
                accessibilityLabel="Email address"
                autoComplete="email"
                placeholder="collector@example.com"
                placeholderTextColor="#94A3B8"
                autoCapitalize="none"
                keyboardType="email-address"
              />

              <Text style={styles.label}>Password</Text>
              <TextInput
                style={styles.input}
                value={password}
                onChangeText={setPassword}
                accessibilityLabel="Password"
                placeholder="••••••••"
                placeholderTextColor="#94A3B8"
                secureTextEntry
              />

              <TouchableOpacity
                style={[styles.button, loading && styles.buttonDisabled]}
                onPress={handleLogin}
                disabled={loading}
                accessibilityRole="button"
                accessibilityLabel="Sign in to vault"
                accessibilityState={{ disabled: loading, busy: loading }}
              >
                {loading ? (
                  <ActivityIndicator color="#0F172A" />
                ) : (
                  <Text style={styles.buttonText}>Sign In to Vault</Text>
                )}
              </TouchableOpacity>

              <TouchableOpacity
                style={[styles.secondaryBtn, loading && styles.buttonDisabled]}
                onPress={handlePasskey}
                disabled={loading}
                testID="passkey-login-btn"
                accessibilityRole="button"
                accessibilityLabel="Sign in with Passkey"
              >
                <Text style={styles.secondaryBtnText}>Sign in with Passkey</Text>
              </TouchableOpacity>

              {showGoogle && (
                <TouchableOpacity
                  style={styles.secondaryBtn}
                  onPress={handleGoogleLogin}
                  disabled={loading}
                  testID="google-login-btn"
                  accessibilityRole="button"
                  accessibilityLabel="Continue with Google"
                >
                  <Text style={styles.secondaryBtnText}>Continue with Google</Text>
                </TouchableOpacity>
              )}

              {showApple && (
                <TouchableOpacity
                  style={styles.secondaryBtn}
                  onPress={handleAppleLogin}
                  disabled={loading}
                  testID="apple-login-btn"
                  accessibilityRole="button"
                  accessibilityLabel="Sign in with Apple"
                >
                  <Text style={styles.secondaryBtnText}>Sign in with Apple</Text>
                </TouchableOpacity>
              )}

              <View style={styles.footer}>
                <Text style={styles.footerText}>Don't have an account? </Text>
                <TouchableOpacity
                  onPress={() => navigation.navigate('Register')}
                  style={styles.linkBtn}
                  accessibilityRole="link"
                  accessibilityLabel="Create account"
                >
                  <Text style={styles.linkText}>Create Account</Text>
                </TouchableOpacity>
              </View>
            </>
          )}
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0B0F19',
  },
  scroll: {
    flexGrow: 1,
    justifyContent: 'center',
    padding: 24,
  },
  header: {
    marginBottom: 32,
    alignItems: 'center',
  },
  badge: {
    color: '#F59E0B',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 2,
    marginBottom: 8,
  },
  title: {
    color: '#F8FAFC',
    fontSize: 28,
    fontWeight: '700',
    marginBottom: 6,
  },
  subtitle: {
    color: '#94A3B8',
    fontSize: 14,
  },
  secondaryBtn: {
    backgroundColor: '#1E293B',
    borderWidth: 1,
    borderColor: '#334155',
    borderRadius: 12,
    paddingVertical: 13,
    alignItems: 'center',
    marginTop: 10,
  },
  secondaryBtnText: {
    color: '#F8FAFC',
    fontSize: 14,
    fontWeight: '600',
  },
  errorBox: {
    backgroundColor: '#7F1D1D40',
    borderColor: '#EF4444',
    borderWidth: 1,
    borderRadius: 8,
    padding: 12,
    marginBottom: 20,
  },
  errorText: {
    color: '#FCA5A5',
    fontSize: 13,
  },
  mfaNotice: {
    backgroundColor: '#F59E0B1A',
    borderColor: '#F59E0B4D',
    borderWidth: 1,
    borderRadius: 10,
    padding: 12,
    marginBottom: 16,
  },
  mfaNoticeText: {
    color: '#FDE68A',
    fontSize: 13,
    lineHeight: 18,
  },
  mfaBackBtn: {
    marginTop: 14,
    minHeight: 40,
    justifyContent: 'center',
    alignItems: 'center',
  },
  mfaBackText: {
    color: '#94A3B8',
    fontSize: 13,
    fontWeight: '600',
  },
  form: {
    backgroundColor: '#131B2E',
    borderRadius: 16,
    padding: 20,
    borderWidth: 1,
    borderColor: '#1E293B',
  },
  label: {
    color: '#94A3B8',
    fontSize: 13,
    fontWeight: '600',
    marginBottom: 6,
  },
  input: {
    backgroundColor: '#0B0F19',
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#334155',
    color: '#F8FAFC',
    padding: 12,
    fontSize: 15,
    marginBottom: 16,
  },
  serverToggle: {
    marginBottom: 12,
  },
  serverToggleText: {
    color: '#38BDF8',
    fontSize: 12,
    fontWeight: '600',
  },
  serverBox: {
    marginBottom: 16,
    padding: 12,
    backgroundColor: '#0B0F19',
    borderRadius: 8,
    borderWidth: 1,
    borderColor: '#1E293B',
  },
  helpText: {
    color: '#94A3B8',
    fontSize: 11,
    marginTop: -8,
    marginBottom: 4,
  },
  button: {
    backgroundColor: '#F59E0B',
    borderRadius: 8,
    minHeight: 48,
    justifyContent: 'center',
    padding: 14,
    alignItems: 'center',
    marginTop: 8,
  },
  buttonDisabled: {
    opacity: 0.6,
  },
  buttonText: {
    color: '#0B0F19',
    fontSize: 15,
    fontWeight: '700',
  },
  linkBtn: {
    minHeight: 44,
    justifyContent: 'center',
  },
  footer: {
    alignItems: 'center',
    flexDirection: 'row',
    justifyContent: 'center',
    marginTop: 20,
  },
  footerText: {
    color: '#94A3B8',
    fontSize: 13,
  },
  linkText: {
    color: '#F59E0B',
    fontSize: 13,
    fontWeight: '600',
  },
});
