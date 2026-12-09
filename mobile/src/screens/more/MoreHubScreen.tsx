import React from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  TouchableOpacity,
  useWindowDimensions,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useNavigation } from '@react-navigation/native';
import { useWorkspacePermissions } from '../../hooks/useWorkspacePermissions';

type HubItem = {
  key: string;
  title: string;
  subtitle: string;
  screen: string;
  dealerOnly?: boolean;
};

const HUB_ITEMS: HubItem[] = [
  { key: 'albums', title: 'Albums', subtitle: 'Registry sets & slots', screen: 'Albums' },
  { key: 'wantlist', title: 'Want List', subtitle: 'Targets & trade list', screen: 'WantList' },
  { key: 'alerts', title: 'Alerts', subtitle: 'Spot & GSR rules', screen: 'Alerts' },
  { key: 'deals', title: 'Deal Finder', subtitle: 'Bullion liquidity deals', screen: 'DealFinder' },
  {
    key: 'dealer',
    title: 'Dealer Desk',
    subtitle: 'Buy tickets & CRM',
    screen: 'DealerDesk',
    dealerOnly: true,
  },
  { key: 'pos', title: 'POS', subtitle: 'Counter sales & labels', screen: 'Pos', dealerOnly: true },
  { key: 'reports', title: 'Reports', subtitle: 'Sell comparison and allocation', screen: 'Reports' },
  { key: 'tax', title: 'Tax Center', subtitle: 'Lots & Form 8949', screen: 'TaxCenter' },
  { key: 'grading', title: 'Grading', subtitle: 'Submission batches', screen: 'Grading' },
  {
    key: 'group',
    title: 'Group Grading',
    subtitle: 'Shared submission hubs',
    screen: 'GroupGrading',
  },
  {
    key: 'emergency',
    title: 'Emergency Access',
    subtitle: 'Beneficiaries & NFC tags',
    screen: 'Emergency',
  },
  {
    key: 'verification',
    title: 'Verification Lab',
    subtitle: 'Acoustic / hardware checks',
    screen: 'VerificationLab',
  },
  {
    key: 'syndication',
    title: 'Syndication',
    subtitle: 'Listing channels & exports',
    screen: 'Syndication',
  },
];

export function MoreHubScreen() {
  const insets = useSafeAreaInsets();
  const navigation = useNavigation<any>();
  const { canEdit, isOwner } = useWorkspacePermissions();
  const { width } = useWindowDimensions();
  const columns = width >= 720 ? 2 : 1;

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={[styles.content, { paddingBottom: insets.bottom + 32 }]}
      testID="more-hub-screen"
    >
      <Text style={styles.lead}>
        Collector and commercial tools matching the PWA. Camera capture and checkout rails stay
        platform-specific.
      </Text>
      {!canEdit && (
        <Text style={styles.viewerNote} testID="more-hub-viewer-note">
          View-only vault role: mutating actions stay disabled on these screens.
        </Text>
      )}
      <View style={[styles.grid, columns === 2 && styles.gridTwo]}>
        {HUB_ITEMS.map((item) => (
          <TouchableOpacity
            key={item.key}
            testID={`more-hub-${item.key}`}
            style={[styles.card, columns === 2 && styles.cardHalf]}
            onPress={() => navigation.navigate(item.screen)}
            accessibilityRole="button"
            accessibilityLabel={`${item.title}. ${item.subtitle}`}
          >
            <Text style={styles.cardTitle}>{item.title}</Text>
            <Text style={styles.cardSub}>{item.subtitle}</Text>
            {item.dealerOnly && !isOwner && (
              <Text style={styles.gateNote}>May require Dealer Pro</Text>
            )}
          </TouchableOpacity>
        ))}
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#0B0F19' },
  content: { padding: 16, gap: 12 },
  lead: { color: '#94A3B8', fontSize: 13, lineHeight: 18, marginBottom: 4 },
  viewerNote: {
    color: '#FCD34D',
    fontSize: 12,
    lineHeight: 17,
    backgroundColor: '#1E293B',
    borderRadius: 10,
    padding: 10,
  },
  grid: { gap: 10 },
  gridTwo: { flexDirection: 'row', flexWrap: 'wrap', justifyContent: 'space-between' },
  card: {
    backgroundColor: '#131B2E',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#1E293B',
    padding: 14,
    minHeight: 72,
  },
  cardHalf: { width: '48%' },
  cardTitle: { color: '#F8FAFC', fontSize: 16, fontWeight: '700' },
  cardSub: { color: '#94A3B8', fontSize: 12, marginTop: 4 },
  gateNote: { color: '#F59E0B', fontSize: 11, marginTop: 8, fontWeight: '600' },
});
