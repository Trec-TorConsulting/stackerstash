import { ActionSheetIOS, Alert, Platform, Share } from 'react-native';
import * as Haptics from 'expo-haptics';
import type { CollectionItem } from '../services/api';

export interface VaultItemQuickActionHandlers {
  onViewDetails: (item: CollectionItem) => void;
  onVerify?: (item: CollectionItem) => void;
  onPrintLabel?: (item: CollectionItem) => void;
}

export function showVaultItemQuickActions(
  item: CollectionItem,
  handlers: VaultItemQuickActionHandlers,
): void {
  void Haptics.selectionAsync?.().catch(() => {});
  const title = item.title || 'Collectible';
  const shareSummary = () => {
    const parts = [
      title,
      item.category,
      item.metal_type && item.metal_type !== 'NONE' ? item.metal_type : null,
      item.grade || item.estimated_grade || null,
      item.market_value ? `Est. $${item.market_value}` : null,
    ].filter(Boolean);
    void Share.share({ message: parts.join(' · ') }).catch(() => {});
  };

  if (Platform.OS === 'ios') {
    ActionSheetIOS.showActionSheetWithOptions(
      {
        title,
        options: ['Cancel', 'View Details', 'Verify Authenticity', 'Print BLE Label', 'Share Summary'],
        cancelButtonIndex: 0,
      },
      (idx) => {
        if (idx === 1) handlers.onViewDetails(item);
        else if (idx === 2) handlers.onVerify?.(item);
        else if (idx === 3) handlers.onPrintLabel?.(item);
        else if (idx === 4) shareSummary();
      },
    );
    return;
  }

  Alert.alert(title, 'Choose an action', [
    { text: 'View Details', onPress: () => handlers.onViewDetails(item) },
    { text: 'Verify Authenticity', onPress: () => handlers.onVerify?.(item) },
    { text: 'Share Summary', onPress: shareSummary },
    { text: 'Cancel', style: 'cancel' },
  ]);
}
