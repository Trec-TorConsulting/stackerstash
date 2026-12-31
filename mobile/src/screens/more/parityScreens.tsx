import React, { useState } from 'react';
import {
  Alert,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { ParityListScreen } from './ParityListScreen';
import { parityApi } from '../../services/parityApi';
import { api } from '../../services/api';
import { isNfcSupported, scanNfcTag, writeNfcTagUrl } from '../../services/nativeNfc';
import { printBleLabel, scanBleDevices } from '../../services/nativeBluetooth';

function titleOf(row: any, fallbacks: string[]): string {
  for (const key of fallbacks) {
    const v = row?.[key];
    if (v != null && String(v).trim()) return String(v);
  }
  return row?.id ? String(row.id) : 'Untitled';
}

function AlbumCreateForm({
  onCreated,
}: {
  onCreated: (created?: any) => Promise<void>;
}) {
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);

  const [templates, setTemplates] = useState<any[]>([]);
  const [suggestions, setSuggestions] = useState<any[]>([]);
  const [templateId, setTemplateId] = useState<string>('');

  React.useEffect(() => {
    let active = true;
    parityApi.listRegistryTemplates?.()
      .then((rows) => {
        if (active && Array.isArray(rows)) {
          setTemplates(
            [...rows].sort((a, b) =>
              String(a?.name || '').localeCompare(String(b?.name || ''), undefined, {
                sensitivity: 'base',
              }),
            ),
          );
        }
      })
      .catch(() => {});
    parityApi.listRegistryTemplateSuggestions?.()
      .then((rows) => {
        if (active && Array.isArray(rows)) setSuggestions(rows);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const quickStartSuggestion = async (s: any) => {
    setBusy(true);
    try {
      const created = await parityApi.createAlbum({
        name: String(s.name || 'Album'),
        template_id: String(s.template_id),
        auto_match: true,
      });
      setSuggestions((prev) => prev.filter((x) => x.template_id !== s.template_id));
      await onCreated(created);
    } catch (err: any) {
      Alert.alert('Create Failed', err?.message || 'Unable to create album.');
    } finally {
      setBusy(false);
    }
  };

  const submit = async () => {
    const trimmed = name.trim();
    if (!trimmed && !templateId) {
      Alert.alert('Name required', 'Enter an album name or pick an official template.');
      return;
    }
    setBusy(true);
    try {
      const payload: Record<string, unknown> = templateId
        ? { name: trimmed || templates.find((t) => String(t.id) === templateId)?.name || 'Album', template_id: templateId, auto_match: true }
        : { name: trimmed };
      const created = await parityApi.createAlbum(payload);
      setName('');
      setTemplateId('');
      await onCreated(created);
    } catch (err: any) {
      Alert.alert('Create Failed', err?.message || 'Unable to create album.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={formStyles.card}>
      {suggestions.length > 0 ? (
        <>
          <Text style={[formStyles.label, { color: '#FCD34D' }]}>Suggested for Your Vault</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 10 }}>
            {suggestions.slice(0, 4).map((s) => (
              <TouchableOpacity
                key={String(s.template_id)}
                disabled={busy}
                onPress={() => void quickStartSuggestion(s)}
                style={{
                  paddingHorizontal: 10,
                  paddingVertical: 6,
                  borderRadius: 8,
                  borderWidth: 1,
                  borderColor: '#F59E0B',
                  backgroundColor: 'rgba(245,158,11,0.14)',
                }}
                testID={`suggest-album-${s.slug}`}
              >
                <Text style={{ color: '#FDE68A', fontSize: 11, fontWeight: '700' }}>
                  {`+ ${s.name} (${s.matched_count}/${s.slot_count})`}
                </Text>
              </TouchableOpacity>
            ))}
          </View>
        </>
      ) : null}
      {templates.length > 0 ? (
        <>
          <Text style={formStyles.label}>Official Template (optional)</Text>
          <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
            {templates.slice(0, 8).map((tpl) => {
              const selected = templateId === String(tpl.id);
              return (
                <TouchableOpacity
                  key={String(tpl.id)}
                  onPress={() => {
                    setTemplateId(selected ? '' : String(tpl.id));
                    if (!name.trim() && !selected) setName(String(tpl.name || ''));
                  }}
                  style={{
                    paddingHorizontal: 8,
                    paddingVertical: 5,
                    borderRadius: 8,
                    borderWidth: 1,
                    borderColor: selected ? '#F59E0B' : '#334155',
                    backgroundColor: selected ? 'rgba(245,158,11,0.2)' : '#020617',
                  }}
                >
                  <Text style={{ color: selected ? '#FDE68A' : '#CBD5E1', fontSize: 11, fontWeight: '600' }}>
                    {String(tpl.name || tpl.slug)} ({tpl.slot_count ?? 0})
                  </Text>
                </TouchableOpacity>
              );
            })}
          </View>
        </>
      ) : null}
      <Text style={formStyles.label}>Album Name</Text>
      <TextInput
        style={formStyles.input}
        value={name}
        onChangeText={setName}
        placeholder="e.g. Morgan Dollars"
        placeholderTextColor="#64748B"
        testID="album-name-input"
      />
      <TouchableOpacity
        style={formStyles.submitBtn}
        disabled={busy}
        onPress={submit}
        testID="album-submit-btn"
      >
        <Text style={formStyles.submitText}>{busy ? 'Saving…' : 'Create Album'}</Text>
      </TouchableOpacity>
    </View>
  );
}

function AlbumDetailActions({
  row,
  canEdit,
  reload,
  close,
}: {
  row: any;
  canEdit: boolean;
  reload: () => Promise<void>;
  close: () => void;
}) {
  const [detail, setDetail] = useState<any>(row?.slots ? row : null);
  const [whatIfResult, setWhatIfResult] = useState<string>('');
  const [busy, setBusy] = useState(false);

  React.useEffect(() => {
    if (!row?.id || row?.slots) return;
    let active = true;
    parityApi.getAlbum?.(String(row.id))
      .then((res) => {
        if (active && res) setDetail(res);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [row?.id]);

  const slots: any[] = Array.isArray(detail?.slots) ? detail.slots : [];

  return (
    <View style={{ gap: 8 }}>
      {slots.length > 0 ? (
        <View style={{ gap: 4 }}>
          <Text style={formStyles.label}>Slot Grid ({slots.length} slots)</Text>
          {slots.slice(0, 12).map((slot) => {
            const owned = slot.status === 'OWNED';
            const tier = String(slot.slot_tier || (slot.is_key_date ? 'KEY_DATE' : 'COMMON')).toUpperCase();
            const badge =
              tier === 'KEY_DATE'
                ? 'Key Date'
                : tier === 'SEMI_KEY'
                  ? 'Semi-Key'
                  : tier === 'VARIETY'
                    ? 'Variety'
                    : 'Common';
            return (
              <View
                key={slot.position}
                style={{
                  flexDirection: 'row',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  paddingVertical: 4,
                  borderBottomWidth: 1,
                  borderBottomColor: '#1E293B',
                }}
              >
                <Text style={{ color: owned ? '#F8FAFC' : '#94A3B8', fontSize: 12, flex: 1 }}>
                  {slot.position}. {slot.label}
                </Text>
                <Text
                  style={{
                    color: owned ? '#34D399' : tier === 'KEY_DATE' ? '#FBBF24' : '#64748B',
                    fontSize: 10,
                    fontWeight: '700',
                  }}
                >
                  {owned ? 'Owned' : badge}
                </Text>
              </View>
            );
          })}
        </View>
      ) : null}

      {whatIfResult ? (
        <Text style={{ color: '#FDE68A', fontSize: 12 }}>{whatIfResult}</Text>
      ) : null}

      {canEdit && row?.id ? (
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          <TouchableOpacity
            style={formStyles.submitBtn}
            disabled={busy}
            onPress={async () => {
              setBusy(true);
              try {
                const updated = await parityApi.autoMatchAlbum(String(row.id));
                setDetail(updated);
                await reload();
              } catch (err: any) {
                Alert.alert('Auto-match failed', err?.message || 'Unable to match items.');
              } finally {
                setBusy(false);
              }
            }}
            testID="album-automatch-btn"
          >
            <Text style={formStyles.submitText}>Auto-Match</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={formStyles.submitBtn}
            disabled={busy}
            onPress={async () => {
              setBusy(true);
              try {
                const firstMissing = slots.find((s) => s.status !== 'OWNED');
                const sim = await parityApi.whatIfAlbum(String(row.id), {
                  position: firstMissing?.position ?? 1,
                  grade: 'MS-65',
                });
                setWhatIfResult(`What-If MS-65 score: ${sim?.projected_score ?? sim?.score ?? '—'}`);
              } catch (err: any) {
                Alert.alert('What-If failed', err?.message || 'Unable to simulate upgrade.');
              } finally {
                setBusy(false);
              }
            }}
            testID="album-whatif-btn"
          >
            <Text style={formStyles.submitText}>What-If</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={formStyles.submitBtn}
            disabled={busy}
            onPress={async () => {
              setBusy(true);
              try {
                const res = await parityApi.pushMissingToWantList(String(row.id), {});
                Alert.alert('Want List updated', `Added ${res?.created_count ?? 0} missing slots.`);
              } catch (err: any) {
                Alert.alert('Push failed', err?.message || 'Unable to push missing slots.');
              } finally {
                setBusy(false);
              }
            }}
            testID="album-push-wantlist-btn"
          >
            <Text style={formStyles.submitText}>Push Missing</Text>
          </TouchableOpacity>
        </View>
      ) : null}

      {canEdit && row?.id ? (
        <TouchableOpacity
          style={formStyles.dangerBtn}
          onPress={async () => {
            await parityApi.deleteAlbum(String(row.id));
            close();
            await reload();
          }}
          testID="album-delete-btn"
        >
          <Text style={formStyles.dangerText}>Delete Album</Text>
        </TouchableOpacity>
      ) : null}
    </View>
  );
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
        renderCreateForm: ({ onCreated }) => <AlbumCreateForm onCreated={onCreated} />,
        renderDetailActions: ({ row, canEdit, reload, close }) => (
          <AlbumDetailActions row={row} canEdit={canEdit} reload={reload} close={close} />
        ),
      }}
    />
  );
}

function WantCreateForm({
  onCreated,
}: {
  onCreated: (created?: any) => Promise<void>;
}) {
  const [title, setTitle] = useState('');
  const [targetPrice, setTargetPrice] = useState('');
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    const trimmed = title.trim();
    if (!trimmed) {
      Alert.alert('Title required', 'Enter a want-list item title.');
      return;
    }
    setBusy(true);
    try {
      const payload: Record<string, unknown> = { title: trimmed };
      if (targetPrice.trim()) payload.target_price = targetPrice.trim();
      const created = await parityApi.createWantItem(payload);
      setTitle('');
      setTargetPrice('');
      await onCreated(created);
    } catch (err: any) {
      Alert.alert('Create Failed', err?.message || 'Unable to create want item.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={formStyles.card}>
      <Text style={formStyles.label}>Item Title</Text>
      <TextInput
        style={formStyles.input}
        value={title}
        onChangeText={setTitle}
        placeholder="e.g. 1921 Peace Dollar MS63"
        placeholderTextColor="#64748B"
        testID="want-title-input"
      />
      <Text style={formStyles.label}>Target Price (optional)</Text>
      <TextInput
        style={formStyles.input}
        value={targetPrice}
        onChangeText={setTargetPrice}
        keyboardType="decimal-pad"
        placeholder="e.g. 450"
        placeholderTextColor="#64748B"
        testID="want-price-input"
      />
      <TouchableOpacity
        style={formStyles.submitBtn}
        disabled={busy}
        onPress={submit}
        testID="want-submit-btn"
      >
        <Text style={formStyles.submitText}>{busy ? 'Saving…' : 'Save Want'}</Text>
      </TouchableOpacity>
    </View>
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
        renderCreateForm: ({ onCreated }) => <WantCreateForm onCreated={onCreated} />,
        renderDetailActions: ({ row, canEdit, reload, close }) =>
          canEdit && row?.id ? (
            <TouchableOpacity
              style={formStyles.dangerBtn}
              onPress={async () => {
                await parityApi.deleteWantItem(String(row.id));
                close();
                await reload();
              }}
              testID="want-delete-btn"
            >
              <Text style={formStyles.dangerText}>Delete Want</Text>
            </TouchableOpacity>
          ) : null,
      }}
    />
  );
}

function AlertCreateForm({
  onCreated,
}: {
  onCreated: (created?: any) => Promise<void>;
}) {
  const [name, setName] = useState('');
  const [metric, setMetric] = useState('SPOT_XAG');
  const [operator, setOperator] = useState('LT');
  const [threshold, setThreshold] = useState('30');
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    const val = Number(threshold);
    if (!Number.isFinite(val) || val <= 0) {
      Alert.alert('Threshold required', 'Enter a positive numeric threshold.');
      return;
    }
    setBusy(true);
    try {
      const created = await parityApi.createAlertRule({
        name: name.trim() || `${metric} ${operator} ${threshold}`,
        metric,
        operator,
        threshold: String(val),
        channels: ['EMAIL'],
      });
      await onCreated(created);
    } catch (err: any) {
      Alert.alert('Create Failed', err?.message || 'Unable to create alert rule.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={formStyles.card}>
      <Text style={formStyles.label}>Rule Name</Text>
      <TextInput
        style={formStyles.input}
        value={name}
        onChangeText={setName}
        placeholder="e.g. Silver dip below $30"
        placeholderTextColor="#64748B"
        testID="alert-name-input"
      />
      <Text style={formStyles.label}>Metric (SPOT_XAG, SPOT_XAU, GSR)</Text>
      <TextInput
        style={formStyles.input}
        value={metric}
        onChangeText={setMetric}
        testID="alert-metric-input"
      />
      <Text style={formStyles.label}>Operator (LT or GT)</Text>
      <TextInput
        style={formStyles.input}
        value={operator}
        onChangeText={setOperator}
        testID="alert-operator-input"
      />
      <Text style={formStyles.label}>Threshold (USD)</Text>
      <TextInput
        style={formStyles.input}
        value={threshold}
        onChangeText={setThreshold}
        keyboardType="decimal-pad"
        testID="alert-threshold-input"
      />
      <TouchableOpacity
        style={formStyles.submitBtn}
        disabled={busy}
        onPress={submit}
        testID="alert-submit-btn"
      >
        <Text style={formStyles.submitText}>{busy ? 'Saving…' : 'Create Alert Rule'}</Text>
      </TouchableOpacity>
    </View>
  );
}

export function AlertsScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Alerts',
        testID: 'alerts-screen',
        load: () => parityApi.listAlertRules() as Promise<unknown[]>,
        labelOf: (r) => titleOf(r, ['name', 'metric', 'metal', 'id']),
        detailOf: (r) =>
          [
            r?.is_active === false || r?.enabled === false ? 'Paused' : 'Active',
            r?.metric,
            r?.operator,
            r?.threshold,
          ]
            .filter(Boolean)
            .join(' · '),
        emptyMessage: 'No alert rules configured.',
        createLabel: 'New Alert Rule',
        renderCreateForm: ({ onCreated }) => <AlertCreateForm onCreated={onCreated} />,
        renderDetailActions: ({ row, canEdit, reload, close }) =>
          canEdit && row?.id ? (
            <View style={{ gap: 10, marginTop: 8 }}>
              <TouchableOpacity
                style={formStyles.submitBtn}
                onPress={async () => {
                  const currentlyActive = row?.is_active !== false && row?.enabled !== false;
                  await parityApi.patchAlertRule(String(row.id), { is_active: !currentlyActive });
                  close();
                  await reload();
                }}
                testID="alert-toggle-btn"
              >
                <Text style={formStyles.submitText}>
                  {row?.is_active === false || row?.enabled === false ? 'Resume Rule' : 'Pause Rule'}
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={formStyles.dangerBtn}
                onPress={async () => {
                  await parityApi.deleteAlertRule(String(row.id));
                  close();
                  await reload();
                }}
                testID="alert-delete-btn"
              >
                <Text style={formStyles.dangerText}>Delete Rule</Text>
              </TouchableOpacity>
            </View>
          ) : null,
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
  const [bleStatus, setBleStatus] = useState<string | null>(null);

  const handlePrintSampleLabel = async (row: any) => {
    try {
      setBleStatus('Scanning for BLE thermal printer…');
      const printers = await scanBleDevices('printer', 3000);
      if (!printers.length) {
        setBleStatus('No BLE printer found nearby.');
        return;
      }
      await printBleLabel(printers[0].id, {
        title: titleOf(row, ['receipt_number', 'id']),
        subtitle: String(row?.status || 'POS'),
        barcode: String(row?.receipt_number || row?.id || '').slice(0, 18),
        price: row?.total ? `$${row.total}` : undefined,
      });
      setBleStatus(`Sent label to ${printers[0].name}.`);
    } catch (err: any) {
      setBleStatus(err?.message || 'BLE print failed.');
    }
  };

  return (
    <ParityListScreen
      config={{
        title: 'POS',
        testID: 'pos-screen',
        load: () => parityApi.listPosTransactions() as Promise<unknown[]>,
        labelOf: (r) => titleOf(r, ['receipt_number', 'id']),
        detailOf: (r) => [r?.status, r?.total].filter(Boolean).join(' · '),
        emptyMessage: 'No POS transactions yet (Dealer Pro).',
        renderDetailActions: ({ row }) => (
          <View style={formStyles.card}>
            <TouchableOpacity
              testID="pos-print-ble-btn"
              style={formStyles.submitBtn}
              onPress={() => void handlePrintSampleLabel(row)}
            >
              <Text style={formStyles.submitText}>Print Thermal Label (BLE)</Text>
            </TouchableOpacity>
            {bleStatus ? <Text style={{ color: '#94A3B8', fontSize: 12 }}>{bleStatus}</Text> : null}
          </View>
        ),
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

function GradingBatchForm({
  onCreated,
}: {
  onCreated: (created?: any) => Promise<void>;
}) {
  const [name, setName] = useState('');
  const [service, setService] = useState('PCGS');
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    const trimmed = name.trim();
    if (!trimmed) {
      Alert.alert('Batch name required', 'Enter a batch name.');
      return;
    }
    setBusy(true);
    try {
      const created = await parityApi.createGradingBatch({
        name: trimmed,
        service: service.trim() || 'PCGS',
      });
      await onCreated(created);
    } catch (err: any) {
      Alert.alert('Create Failed', err?.message || 'Unable to create grading batch.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={formStyles.card}>
      <Text style={formStyles.label}>Batch Name</Text>
      <TextInput
        style={formStyles.input}
        value={name}
        onChangeText={setName}
        placeholder="e.g. Spring PCGS Economy"
        placeholderTextColor="#64748B"
        testID="grading-name-input"
      />
      <Text style={formStyles.label}>Service</Text>
      <TextInput
        style={formStyles.input}
        value={service}
        onChangeText={setService}
        testID="grading-service-input"
      />
      <TouchableOpacity
        style={formStyles.submitBtn}
        disabled={busy}
        onPress={submit}
        testID="grading-submit-btn"
      >
        <Text style={formStyles.submitText}>{busy ? 'Saving…' : 'Create Batch'}</Text>
      </TouchableOpacity>
    </View>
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
        detailOf: (r) =>
          [r?.status, r?.line_count != null ? `${r.line_count} lines` : null]
            .filter(Boolean)
            .join(' · '),
        emptyMessage: 'No grading batches yet.',
        createLabel: 'New Batch',
        renderCreateForm: ({ onCreated }) => <GradingBatchForm onCreated={onCreated} />,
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
        detailOf: (r) =>
          [r?.status, r?.entry_count != null ? `${r.entry_count} entries` : null]
            .filter(Boolean)
            .join(' · '),
        emptyMessage: 'No group grading batches.',
      }}
    />
  );
}

export function EmergencyScreen() {
  const [nfcMsg, setNfcMsg] = useState<string | null>(null);
  const nfcSupported = isNfcSupported();

  const handleScanTag = async () => {
    try {
      const scan = await scanNfcTag('Hold your iPhone near a container or emergency NFC tag.');
      setNfcMsg(
        scan.parsedCert
          ? `Slab ${scan.parsedCert.grading_service || ''} #${scan.parsedCert.cert_number}`
          : scan.url
            ? `Read URL: ${scan.url}`
            : scan.text
              ? `Read text: ${scan.text}`
              : 'NFC tag read (empty NDEF).',
      );
    } catch (err: any) {
      setNfcMsg(err?.message || 'NFC scan cancelled or unavailable.');
    }
  };

  const handleWriteTag = async (url: string) => {
    try {
      await writeNfcTagUrl(url, 'Hold your iPhone near a writable NFC container tag.');
      setNfcMsg(`Wrote NFC tag: ${url}`);
    } catch (err: any) {
      setNfcMsg(err?.message || 'NFC write failed.');
    }
  };

  return (
    <ParityListScreen
      config={{
        title: 'Emergency Access',
        testID: 'emergency-screen',
        load: async () => {
          const [bens, tags] = await Promise.all([
            parityApi.listBeneficiaries().catch(() => []),
            parityApi.listEmergencyTags().catch(() => []),
          ]);
          return [
            ...(Array.isArray(bens) ? bens : []),
            ...(Array.isArray(tags) ? tags : []),
          ];
        },
        labelOf: (r) => titleOf(r, ['name', 'email', 'container_name', 'nfc_payload', 'id']),
        detailOf: (r) =>
          [r?.relationship, r?.status, r?.nfc_payload ? 'NFC Tag' : null].filter(Boolean).join(' · '),
        emptyMessage: 'No beneficiaries or NFC tags configured.',
        renderHeader: () => (
          <View style={formStyles.card}>
            <TouchableOpacity
              testID="emergency-nfc-scan-btn"
              style={formStyles.submitBtn}
              onPress={() => void handleScanTag()}
            >
              <Text style={formStyles.submitText}>
                {nfcSupported ? 'Scan NFC Tag' : 'Scan NFC Tag (iOS Hardware)'}
              </Text>
            </TouchableOpacity>
            {nfcMsg ? (
              <Text testID="emergency-nfc-status" style={{ color: '#94A3B8', fontSize: 12 }}>
                {nfcMsg}
              </Text>
            ) : null}
          </View>
        ),
        renderDetailActions: ({ row, canEdit }) =>
          canEdit && row?.nfc_payload ? (
            <View style={formStyles.card}>
              <TouchableOpacity
                testID="emergency-nfc-write-btn"
                style={formStyles.submitBtn}
                onPress={() => void handleWriteTag(String(row.nfc_payload))}
              >
                <Text style={formStyles.submitText}>Write NFC Tag</Text>
              </TouchableOpacity>
            </View>
          ) : null,
      }}
    />
  );
}

function VerificationWeightForm({
  itemId,
  onSaved,
}: {
  itemId: string;
  onSaved: () => Promise<void>;
}) {
  const [weight, setWeight] = useState('');
  const [busy, setBusy] = useState(false);

  const save = async () => {
    const val = Number(weight);
    if (!Number.isFinite(val) || val <= 0) {
      Alert.alert('Weight required', 'Enter a positive weight in grams.');
      return;
    }
    setBusy(true);
    try {
      await parityApi.createItemVerification(itemId, {
        method: 'WEIGHT',
        measured_weight_g: val,
      });
      setWeight('');
      Alert.alert('Saved', 'Weight verification recorded.');
      await onSaved();
    } catch (err: any) {
      Alert.alert('Save Failed', err?.message || 'Unable to record verification.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={formStyles.card}>
      <Text style={formStyles.label}>Measured Weight (g)</Text>
      <TextInput
        style={formStyles.input}
        value={weight}
        onChangeText={setWeight}
        keyboardType="decimal-pad"
        placeholder="e.g. 31.103"
        placeholderTextColor="#64748B"
        testID="verification-weight-input"
      />
      <TouchableOpacity
        style={formStyles.submitBtn}
        disabled={busy}
        onPress={save}
        testID="verification-weight-save-btn"
      >
        <Text style={formStyles.submitText}>{busy ? 'Saving…' : 'Save Weight Check'}</Text>
      </TouchableOpacity>
    </View>
  );
}

export function VerificationLabScreen() {
  return (
    <ParityListScreen
      config={{
        title: 'Verification Lab',
        testID: 'verification-screen',
        load: async () => {
          const resp: any = await api.getItems();
          return Array.isArray(resp) ? resp : resp?.items || [];
        },
        labelOf: (r) => titleOf(r, ['title', 'name', 'id']),
        detailOf: (r) => [r?.metal_type, r?.weight_grams ? `${r.weight_grams}g` : null].filter(Boolean).join(' · '),
        emptyMessage: 'Add items to your vault to run weight and hardware verification checks.',
        renderDetailActions: ({ row, canEdit, reload }) =>
          canEdit && row?.id ? (
            <VerificationWeightForm itemId={String(row.id)} onSaved={reload} />
          ) : null,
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

const formStyles = StyleSheet.create({
  card: {
    margin: 12,
    padding: 14,
    borderRadius: 12,
    backgroundColor: '#111827',
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: '#334155',
    gap: 8,
  },
  label: { color: '#CBD5E1', fontSize: 12, fontWeight: '600' },
  input: {
    backgroundColor: '#0B0F19',
    borderWidth: 1,
    borderColor: '#334155',
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
    color: '#F8FAFC',
    fontSize: 14,
  },
  submitBtn: {
    backgroundColor: '#F59E0B',
    borderRadius: 8,
    paddingVertical: 11,
    alignItems: 'center',
    marginTop: 4,
  },
  submitText: { color: '#0B0F19', fontWeight: '700', fontSize: 14 },
  dangerBtn: {
    backgroundColor: '#7F1D1D',
    borderRadius: 8,
    paddingVertical: 11,
    alignItems: 'center',
  },
  dangerText: { color: '#FEE2E2', fontWeight: '700', fontSize: 14 },
});
