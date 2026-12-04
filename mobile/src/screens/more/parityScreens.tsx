import React from 'react';
import { Alert } from 'react-native';
import { ParityListScreen } from './ParityListScreen';
import { parityApi } from '../../services/parityApi';

function titleOf(row: any, fallbacks: string[]): string {
  for (const key of fallbacks) {
    const v = row?.[key];
    if (v != null && String(v).trim()) return String(v);
  }
  return row?.id ? String(row.id) : 'Untitled';
}

export function AlbumsScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Albums',
        testID: 'albums-screen',
        load: () => parityApi.listAlbums() as Promise<unknown[]>,
        labelOf: (r) => titleOf(r, ['name', 'title']),
        detailOf: (r) =>
          r?.completion_pct != null ? `${r.completion_pct}% complete` : r?.template_name || '',
        emptyMessage: 'No registry albums yet.',
        createLabel: 'New Album',
        onCreate: async () => {
          await parityApi.createAlbum({ name: `Album ${new Date().toISOString().slice(0, 10)}` });
        },
      }}
    />
  );
}

export function WantListScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Want List',
        testID: 'wantlist-screen',
        load: () => parityApi.listWantItems() as Promise<unknown[]>,
        labelOf: (r) => titleOf(r, ['title', 'query', 'name']),
        detailOf: (r) => [r?.status, r?.priority].filter(Boolean).join(' · '),
        emptyMessage: 'Want list is empty.',
        createLabel: 'Add Want',
        onCreate: async () => {
          await parityApi.createWantItem({
            title: `Want ${new Date().toISOString().slice(0, 10)}`,
          });
        },
      }}
    />
  );
}

export function AlertsScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Alerts',
        testID: 'alerts-screen',
        load: () => parityApi.listAlertRules() as Promise<unknown[]>,
        labelOf: (r) => titleOf(r, ['name', 'metal', 'id']),
        detailOf: (r) =>
          [r?.enabled === false ? 'Paused' : 'Active', r?.condition_type || r?.kind]
            .filter(Boolean)
            .join(' · '),
        emptyMessage: 'No alert rules configured.',
      }}
    />
  );
}

export function DealFinderScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Deal Finder',
        testID: 'deals-screen',
        load: async () => (await parityApi.listDeals()) as unknown[],
        labelOf: (r) => titleOf(r, ['sku_label', 'sku', 'dealer_name', 'title']),
        detailOf: (r) =>
          [r?.premium_pct != null ? `${r.premium_pct}%` : null, r?.price]
            .filter(Boolean)
            .join(' · '),
        emptyMessage: 'No live deals right now.',
      }}
    />
  );
}

export function DealerDeskScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Dealer Desk',
        testID: 'dealer-screen',
        load: () => parityApi.listBuyTickets() as Promise<unknown[]>,
        labelOf: (r) => titleOf(r, ['ticket_number', 'seller_name', 'id']),
        detailOf: (r) => [r?.status, r?.payout_amount].filter(Boolean).join(' · '),
        emptyMessage: 'No buy tickets yet (Dealer Pro).',
      }}
    />
  );
}

export function PosScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'POS',
        testID: 'pos-screen',
        load: () => parityApi.listPosTransactions() as Promise<unknown[]>,
        labelOf: (r) => titleOf(r, ['receipt_number', 'id']),
        detailOf: (r) => [r?.status, r?.total].filter(Boolean).join(' · '),
        emptyMessage: 'No POS transactions yet (Dealer Pro).',
      }}
    />
  );
}

export function TaxCenterScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Tax Center',
        testID: 'tax-screen',
        load: () => parityApi.listTaxLots() as Promise<unknown[]>,
        labelOf: (r) => titleOf(r, ['description', 'item_title', 'id']),
        detailOf: (r) => [r?.acquired_on, r?.cost_basis].filter(Boolean).join(' · '),
        emptyMessage: 'No tax lots recorded.',
      }}
    />
  );
}

export function GradingScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Grading',
        testID: 'grading-screen',
        load: () => parityApi.listGradingBatches() as Promise<unknown[]>,
        labelOf: (r) => titleOf(r, ['name', 'service', 'id']),
        detailOf: (r) => [r?.status, r?.line_count != null ? `${r.line_count} lines` : null]
          .filter(Boolean)
          .join(' · '),
        emptyMessage: 'No grading batches yet.',
        createLabel: 'New Batch',
        onCreate: async () => {
          await parityApi.createGradingBatch({
            name: `Batch ${new Date().toISOString().slice(0, 10)}`,
            service: 'PCGS',
          });
        },
      }}
    />
  );
}

export function GroupGradingScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Group Grading',
        testID: 'group-grading-screen',
        load: () => parityApi.listGroupBatches() as Promise<unknown[]>,
        labelOf: (r) => titleOf(r, ['name', 'id']),
        detailOf: (r) => [r?.status, r?.entry_count != null ? `${r.entry_count} entries` : null]
          .filter(Boolean)
          .join(' · '),
        emptyMessage: 'No group grading batches.',
      }}
    />
  );
}

export function EmergencyScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Emergency Access',
        testID: 'emergency-screen',
        load: () => parityApi.listBeneficiaries() as Promise<unknown[]>,
        labelOf: (r) => titleOf(r, ['name', 'email', 'id']),
        detailOf: (r) => [r?.relationship, r?.status].filter(Boolean).join(' · '),
        emptyMessage: 'No beneficiaries configured.',
      }}
    />
  );
}

export function VerificationLabScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Verification Lab',
        testID: 'verification-screen',
        load: async () => {
          // Lab is item-scoped on the API; surface tags/empty guidance until an item is selected.
          Alert.alert(
            'Verification Lab',
            'Open an item in My Vault to run acoustic or hardware verification against that collectible.'
          );
          return [];
        },
        labelOf: (r) => titleOf(r, ['method', 'id']),
        emptyMessage: 'Open an item detail to run verification checks.',
      }}
    />
  );
}

export function SyndicationScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Syndication',
        testID: 'syndication-screen',
        load: () => parityApi.listSyndicationConnections() as Promise<unknown[]>,
        labelOf: (r) => titleOf(r, ['channel', 'channel_name', 'id']),
        detailOf: (r) => [r?.status, r?.account_label].filter(Boolean).join(' · '),
        emptyMessage: 'No listing channel connections yet.',
      }}
    />
  );
}
