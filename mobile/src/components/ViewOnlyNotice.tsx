import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { Lock } from 'lucide-react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

export const ViewOnlyNotice: React.FC<{ title?: string; message?: string }> = ({
  title = 'View-only access',
  message = 'Your role in this vault is Viewer. Ask the vault owner for Editor access to add or change items.',
}) => {
  const insets = useSafeAreaInsets();
  return (
    <View
      style={[styles.container, { paddingTop: insets.top + 24, paddingBottom: insets.bottom + 24 }]}
      testID="view-only-notice"
      accessible
      accessibilityRole="alert"
      accessibilityLabel={`${title}. ${message}`}
    >
      <Lock color="#94A3B8" size={36} />
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.message}>{message}</Text>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0B0F19',
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 32,
    gap: 10,
  },
  title: { color: '#F8FAFC', fontSize: 18, fontWeight: '700', textAlign: 'center' },
  message: { color: '#94A3B8', fontSize: 14, lineHeight: 20, textAlign: 'center' },
});
