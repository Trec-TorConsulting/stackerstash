import React, { useEffect, useMemo, useState } from 'react';
import {
  View,
  Text,
  Modal,
  TextInput,
  TouchableOpacity,
  ScrollView,
  StyleSheet,
  KeyboardAvoidingView,
  Platform,
  ActivityIndicator,
  Switch,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { X, Check } from 'lucide-react-native';
import type { CollectionItem, ContainerNode } from '../../services/api';
import { GradingModifiersSection } from '../../components/GradingModifiersSection';

export const ITEM_CATEGORIES = ['COIN', 'PAPER', 'BAR', 'ROUND', 'CARD', 'SLAB', 'OTHER'] as const;
export const ITEM_STATUSES = ['IN_COLLECTION', 'FOR_SALE', 'SOLD', 'WISHLIST'] as const;
export const METAL_TYPES = ['NONE', 'GOLD', 'SILVER', 'PLATINUM', 'PALLADIUM', 'COPPER'] as const;
export const WEIGHT_UNITS = ['OZ_T', 'G', 'KG', 'OZ_AVDP'] as const;
export const GRADING_SERVICE_OPTIONS = [
  'NONE', 'PCGS', 'NGC', 'ANACS', 'CACG', 'ICG', 'SEGS', 'PMG', 'PCGS_BANKNOTE',
  'PSA', 'BGS', 'CGC', 'SGC', 'TAG', 'OTHER',
] as const;

type FormState = {
  title: string;
  category: string;
  status: string;
  quantity: string;
  year: string;
  country: string;
  mint_mark: string;
  mint_or_refiner: string;
  denomination: string;
  series: string;
  metal_type: string;
  weight_value: string;
  weight_unit: string;
  purity: string;
  grading_service: string;
  grade: string;
  cert_number: string;
  serial_number: string;
  purchase_price: string;
  purchase_date: string;
  vendor: string;
  market_value_unit: string;
  notes: string;
  mintage: string;
  variety: string;
  fs_number: string;
  vam_number: string;
  overton_number: string;
  sheldon_number: string;
  coneca_number: string;
  breen_number: string;
  snow_number: string;
  error_type: string;
  attribution_status: string;
  error_classification: string;
  pmd_type: string;
  strike_designation: string;
  color_designation: string;
  cac_sticker: string;
  eye_appeal_tier: string;
  slab_generation: string;
  is_details_grade: boolean;
  details_reason: string;
  surface_problems: string[];
  composition: string;
  diameter_mm: string;
  thickness_mm: string;
  edge_type: string;
  designer: string;
  card_game: string;
  set_name: string;
  set_code: string;
  card_number: string;
  rarity: string;
  card_finish: string;
  card_edition: string;
  language: string;
  raw_condition: string;
  container_id: string;
};

const str = (v: unknown): string => (v === null || v === undefined ? '' : String(v));

export function itemToFormState(item?: Partial<CollectionItem> | null): FormState {
  return {
    title: str(item?.title ?? item?.name),
    category: str(item?.category) || 'COIN',
    status: str(item?.status) || 'IN_COLLECTION',
    quantity: str(item?.quantity ?? 1),
    year: str(item?.year),
    country: str(item?.country),
    mint_mark: str(item?.mint_mark),
    mint_or_refiner: str(item?.mint_or_refiner),
    denomination: str(item?.denomination),
    series: str(item?.series),
    metal_type: str(item?.metal_type) || 'NONE',
    weight_value: str(item?.weight_value),
    weight_unit: str(item?.weight_unit) || 'OZ_T',
    purity: str(item?.purity),
    grading_service: str(item?.grading_service) || 'NONE',
    grade: str(item?.grade),
    cert_number: str(item?.cert_number),
    serial_number: str(item?.serial_number),
    purchase_price: str(item?.purchase_price),
    purchase_date: str(item?.purchase_date),
    vendor: str(item?.vendor),
    market_value_unit: str(item?.market_value_unit),
    notes: str(item?.notes),
    mintage: str(item?.mintage),
    variety: str(item?.variety),
    fs_number: str(item?.fs_number),
    vam_number: str(item?.vam_number),
    overton_number: str(item?.overton_number),
    sheldon_number: str(item?.sheldon_number),
    coneca_number: str(item?.coneca_number),
    breen_number: str(item?.breen_number),
    snow_number: str(item?.snow_number),
    error_type: str(item?.error_type),
    attribution_status: str(item?.attribution_status) || 'UNCHECKED',
    error_classification: str(item?.error_classification) || 'NONE',
    pmd_type: str(item?.pmd_type) || 'NONE',
    strike_designation: str(item?.strike_designation) || 'NONE',
    color_designation: str(item?.color_designation) || 'NONE',
    cac_sticker: str(item?.cac_sticker) || 'NONE',
    eye_appeal_tier: str(item?.eye_appeal_tier) || 'UNRATED',
    slab_generation: str(item?.slab_generation),
    is_details_grade: Boolean(item?.is_details_grade),
    details_reason: str(item?.details_reason) || 'NONE',
    surface_problems: Array.isArray(item?.surface_problems) ? item.surface_problems : [],
    composition: str(item?.composition),
    diameter_mm: str(item?.diameter_mm),
    thickness_mm: str(item?.thickness_mm),
    edge_type: str(item?.edge_type),
    designer: str(item?.designer),
    card_game: str(item?.card_game),
    set_name: str(item?.set_name),
    set_code: str(item?.set_code),
    card_number: str(item?.card_number),
    rarity: str(item?.rarity),
    card_finish: str(item?.card_finish),
    card_edition: str(item?.card_edition),
    language: str(item?.language),
    raw_condition: str(item?.raw_condition),
    container_id: str(item?.container_id),
  };
}

const TEXT_FIELDS = [
  'title', 'year', 'country', 'mint_mark', 'mint_or_refiner', 'denomination', 'series',
  'grade', 'cert_number', 'serial_number', 'vendor', 'notes', 'variety', 'fs_number',
  'vam_number', 'overton_number', 'sheldon_number', 'coneca_number', 'breen_number',
  'snow_number', 'error_type', 'attribution_status', 'error_classification', 'pmd_type',
  'strike_designation', 'color_designation', 'cac_sticker', 'eye_appeal_tier', 'slab_generation', 'details_reason',
  'composition', 'edge_type', 'designer', 'card_game', 'set_name', 'set_code',
  'card_number', 'rarity', 'card_finish', 'card_edition', 'language', 'raw_condition',
  'category', 'status', 'metal_type', 'weight_unit', 'grading_service',
] as const;
const DECIMAL_FIELDS = ['weight_value', 'purity', 'diameter_mm', 'thickness_mm'] as const;
const NULLABLE_DECIMAL_FIELDS = ['purchase_price', 'diameter_mm', 'thickness_mm'] as const;

export interface ItemFormValidation {
  ok: boolean;
  error?: string;
}

export function validateItemForm(f: FormState): ItemFormValidation {
  if (!f.title.trim()) return { ok: false, error: 'Please enter a title.' };
  const qty = Number(f.quantity);
  if (!Number.isInteger(qty) || qty < 1) return { ok: false, error: 'Quantity must be at least 1.' };
  for (const key of [...DECIMAL_FIELDS, 'purchase_price', 'market_value_unit'] as const) {
    const v = (f as any)[key] as string;
    if (v.trim() && Number.isNaN(Number(v))) {
      return { ok: false, error: `${key.replace(/_/g, ' ')} must be a number.` };
    }
  }
  if (f.purchase_date.trim() && !/^\d{4}-\d{2}-\d{2}$/.test(f.purchase_date.trim())) {
    return { ok: false, error: 'Purchase date must be YYYY-MM-DD.' };
  }
  return { ok: true };
}

/**
 * Build the API payload. In edit mode only dirty fields are sent (PATCH semantics);
 * in create mode all non-empty fields are sent.
 */
export function buildItemPayload(
  form: FormState,
  original: FormState | null
): Partial<CollectionItem> & Record<string, unknown> {
  const payload: Record<string, unknown> = {};
  const changed = (k: keyof FormState) => {
    if (!original) return true;
    const a = form[k];
    const b = original[k];
    if (Array.isArray(a) || Array.isArray(b)) {
      return JSON.stringify(a) !== JSON.stringify(b);
    }
    if (typeof a === 'boolean' || typeof b === 'boolean') {
      return a !== b;
    }
    return String(a).trim() !== String(b).trim();
  };

  for (const k of TEXT_FIELDS) {
    if (!changed(k)) continue;
    const v = form[k].trim();
    if (!original && !v && k !== 'title') continue;
    payload[k] = v;
  }
  for (const k of DECIMAL_FIELDS) {
    if (!changed(k)) continue;
    const v = form[k].trim();
    if (v) payload[k] = v;
    else if (original && (NULLABLE_DECIMAL_FIELDS as readonly string[]).includes(k)) payload[k] = null;
  }
  if (changed('purchase_price')) {
    const v = form.purchase_price.trim();
    if (v) payload.purchase_price = v;
    else if (original) payload.purchase_price = null;
  }
  if (changed('purchase_date')) {
    const v = form.purchase_date.trim();
    if (v) payload.purchase_date = v;
    else if (original) payload.purchase_date = null;
  }
  if (changed('quantity')) payload.quantity = Number(form.quantity) || 1;
  if (changed('mintage')) {
    const v = form.mintage.trim();
    if (v) payload.mintage = Number(v);
    else if (original) payload.mintage = null;
  }
  if (changed('is_details_grade')) payload.is_details_grade = form.is_details_grade;
  if (changed('surface_problems')) payload.surface_problems = form.surface_problems;
  if (changed('market_value_unit') && form.market_value_unit.trim()) {
    payload.market_value_unit = form.market_value_unit.trim();
    payload.lock_market_value = true;
    payload.valuation_source = 'MANUAL';
  }
  if (changed('container_id')) {
    payload.container_id = form.container_id || null;
  }
  if (!original) {
    payload.intake_source = 'MANUAL';
    payload.auto_appraise = false;
  }
  if (form.category !== 'SLAB') {
    if (payload.grading_service !== undefined) payload.grading_service = 'NONE';
    if (payload.grade !== undefined) payload.grade = '';
    if (payload.cert_number !== undefined) payload.cert_number = '';
  }
  if (payload.title !== undefined) payload.title = String(payload.title).trim();
  return payload as Partial<CollectionItem>;
}

export function flattenContainers(
  nodes: ContainerNode[],
  depth = 0
): Array<{ node: ContainerNode; depth: number }> {
  return nodes.flatMap((n) => [{ node: n, depth }, ...flattenContainers(n.children || [], depth + 1)]);
}

interface ItemFormModalProps {
  visible: boolean;
  mode: 'create' | 'edit';
  item?: CollectionItem | null;
  containers?: ContainerNode[];
  submitting?: boolean;
  errorMessage?: string | null;
  onClose: () => void;
  onSubmit: (payload: Partial<CollectionItem>) => void | Promise<void>;
}

export const ItemFormModal: React.FC<ItemFormModalProps> = ({
  visible,
  mode,
  item,
  containers = [],
  submitting = false,
  errorMessage,
  onClose,
  onSubmit,
}) => {
  const insets = useSafeAreaInsets();
  const original = useMemo(() => (mode === 'edit' ? itemToFormState(item) : null), [mode, item]);
  const [form, setForm] = useState<FormState>(() => itemToFormState(mode === 'edit' ? item : null));
  const [showMore, setShowMore] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  useEffect(() => {
    if (visible) {
      setForm(itemToFormState(mode === 'edit' ? item : null));
      setLocalError(null);
      setShowMore(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [visible, mode, item?.id]);

  const set = (key: keyof FormState) => (value: string) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  const flat = useMemo(() => flattenContainers(containers), [containers]);
  const isCard = form.category === 'CARD';
  const isBullion = form.category === 'BAR' || form.category === 'ROUND' || form.metal_type !== 'NONE';

  const handleSubmit = async () => {
    const validation = validateItemForm(form);
    if (!validation.ok) {
      setLocalError(validation.error || 'Invalid form.');
      return;
    }
    setLocalError(null);
    const payload = buildItemPayload(form, original);
    if (mode === 'edit' && Object.keys(payload).length === 0) {
      onClose();
      return;
    }
    await onSubmit(payload);
  };

  const field = (
    label: string,
    key: keyof FormState,
    opts: { placeholder?: string; keyboard?: 'default' | 'numeric' | 'decimal-pad'; multiline?: boolean; autoCapitalize?: 'none' | 'sentences' } = {}
  ) => (
    <View style={styles.fieldWrap} key={key}>
      <Text style={styles.label}>{label}</Text>
      <TextInput
        testID={`item-form-${key}`}
        style={[styles.input, opts.multiline && styles.inputMultiline]}
        value={String(form[key] ?? '')}
        onChangeText={set(key)}
        placeholder={opts.placeholder}
        placeholderTextColor="#94A3B8"
        keyboardType={opts.keyboard || 'default'}
        multiline={opts.multiline}
        autoCapitalize={opts.autoCapitalize}
        accessibilityLabel={label}
      />
    </View>
  );

  const pills = (
    label: string,
    key: keyof FormState,
    options: readonly string[],
    format: (v: string) => string = (v) => v.replace(/_/g, ' ')
  ) => (
    <View style={styles.fieldWrap} key={key}>
      <Text style={styles.label}>{label}</Text>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} keyboardShouldPersistTaps="handled">
        {options.map((opt) => {
          const selected = form[key] === opt;
          return (
            <TouchableOpacity
              key={opt}
              style={[styles.pill, selected && styles.pillActive]}
              onPress={() => set(key)(opt)}
              accessibilityRole="button"
              accessibilityLabel={`${label}: ${format(opt)}`}
              accessibilityState={{ selected }}
              testID={`item-form-${key}-${opt}`}
            >
              <Text style={[styles.pillText, selected && styles.pillTextActive]}>{format(opt)}</Text>
            </TouchableOpacity>
          );
        })}
      </ScrollView>
    </View>
  );

  const error = localError || errorMessage;

  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose} testID="item-form-modal">
      <KeyboardAvoidingView
        style={[styles.container, { paddingTop: insets.top + 8 }]}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <View style={styles.header}>
          <Text style={styles.title} accessibilityRole="header">
            {mode === 'edit' ? 'Edit Item' : 'Add Item Manually'}
          </Text>
          <TouchableOpacity
            onPress={onClose}
            style={styles.iconBtn}
            hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
            accessibilityRole="button"
            accessibilityLabel="Close form"
            testID="item-form-close"
          >
            <X color="#F8FAFC" size={22} />
          </TouchableOpacity>
        </View>

        <ScrollView
          style={styles.scroll}
          contentContainerStyle={{ paddingBottom: insets.bottom + 120 }}
          keyboardShouldPersistTaps="handled"
        >
          {field('Title *', 'title', { placeholder: 'e.g. 1921 Morgan Silver Dollar' })}
          {pills('Category', 'category', ITEM_CATEGORIES)}
          {pills('Status', 'status', ITEM_STATUSES)}
          <View style={styles.row}>
            <View style={styles.half}>{field('Year', 'year', { keyboard: 'numeric', placeholder: '1921' })}</View>
            <View style={styles.half}>{field('Quantity', 'quantity', { keyboard: 'numeric' })}</View>
          </View>
          <View style={styles.row}>
            <View style={styles.half}>{field('Denomination', 'denomination', { placeholder: '$1' })}</View>
            <View style={styles.half}>{field('Mint mark', 'mint_mark', { autoCapitalize: 'none' })}</View>
          </View>
          {field('Country / issuer', 'country')}
          {field('Mint / refiner', 'mint_or_refiner')}
          {field('Series', 'series')}
          <View style={styles.row}>
            <View style={styles.half}>{field('FS #', 'fs_number', { placeholder: 'FS-101' })}</View>
            <View style={styles.half}>{field('VAM #', 'vam_number', { placeholder: 'VAM-14' })}</View>
          </View>
          <View style={styles.row}>
            <View style={styles.half}>{field('Overton #', 'overton_number', { placeholder: 'O-101' })}</View>
            <View style={styles.half}>{field('Sheldon #', 'sheldon_number', { placeholder: 'S-1' })}</View>
          </View>
          <View style={styles.row}>
            <View style={styles.half}>{field('CONECA #', 'coneca_number', { placeholder: 'DDO-001' })}</View>
            <View style={styles.half}>{field('Error Type', 'error_type', { placeholder: 'doubled_die_obverse' })}</View>
          </View>

          {form.category === 'SLAB' ? (
            <>
              {pills('Grading service', 'grading_service', GRADING_SERVICE_OPTIONS)}
              {form.grading_service !== 'NONE' ? (
                <View style={styles.row}>
                  <View style={styles.half}>{field('Grade', 'grade', { placeholder: 'MS 65' })}</View>
                  <View style={styles.half}>{field('Cert number', 'cert_number')}</View>
                </View>
              ) : null}
            </>
          ) : null}

          {form.category !== 'CARD' && form.category !== 'PAPER' ? (
            <View style={{ marginVertical: 8 }}>
              <GradingModifiersSection
                series={form.series}
                title={form.title}
                grade={form.grade}
                value={{
                  strike_designation: form.strike_designation,
                  color_designation: form.color_designation,
                  cac_sticker: form.cac_sticker,
                  eye_appeal_tier: form.eye_appeal_tier,
                  slab_generation: form.slab_generation,
                  is_details_grade: form.is_details_grade,
                  details_reason: form.details_reason,
                  surface_problems: form.surface_problems,
                }}
                onChange={(patch) => setForm((prev) => ({ ...prev, ...patch }))}
              />
            </View>
          ) : null}

          {pills('Metal', 'metal_type', METAL_TYPES)}
          {isBullion ? (
            <>
              <View style={styles.row}>
                <View style={styles.half}>{field('Weight', 'weight_value', { keyboard: 'decimal-pad' })}</View>
                <View style={styles.half}>{field('Purity (0-1)', 'purity', { keyboard: 'decimal-pad', placeholder: '0.999' })}</View>
              </View>
              {pills('Weight unit', 'weight_unit', WEIGHT_UNITS)}
            </>
          ) : null}

          {isCard ? (
            <>
              {field('Card game', 'card_game')}
              <View style={styles.row}>
                <View style={styles.half}>{field('Set name', 'set_name')}</View>
                <View style={styles.half}>{field('Set code', 'set_code')}</View>
              </View>
              <View style={styles.row}>
                <View style={styles.half}>{field('Card number', 'card_number')}</View>
                <View style={styles.half}>{field('Rarity', 'rarity')}</View>
              </View>
              <View style={styles.row}>
                <View style={styles.half}>{field('Finish', 'card_finish')}</View>
                <View style={styles.half}>{field('Edition', 'card_edition')}</View>
              </View>
              <View style={styles.row}>
                <View style={styles.half}>{field('Language', 'language')}</View>
                <View style={styles.half}>{field('Raw condition', 'raw_condition')}</View>
              </View>
            </>
          ) : null}

          <View style={styles.row}>
            <View style={styles.half}>{field('Purchase price ($)', 'purchase_price', { keyboard: 'decimal-pad' })}</View>
            <View style={styles.half}>{field('Market value / unit ($)', 'market_value_unit', { keyboard: 'decimal-pad' })}</View>
          </View>
          <View style={styles.row}>
            <View style={styles.half}>{field('Purchase date', 'purchase_date', { placeholder: 'YYYY-MM-DD', autoCapitalize: 'none' })}</View>
            <View style={styles.half}>{field('Vendor', 'vendor')}</View>
          </View>
          {field('Serial number', 'serial_number')}

          {flat.length > 0 ? (
            <View style={styles.fieldWrap}>
              <Text style={styles.label}>Storage container</Text>
              <View style={styles.containerList}>
                <TouchableOpacity
                  style={[styles.containerOption, form.container_id === '' && styles.pillActive]}
                  onPress={() => set('container_id')('')}
                  accessibilityRole="button"
                  accessibilityLabel="No container"
                  accessibilityState={{ selected: form.container_id === '' }}
                  testID="item-form-container-none"
                >
                  <Text style={[styles.pillText, form.container_id === '' && styles.pillTextActive]}>
                    Unassigned
                  </Text>
                </TouchableOpacity>
                {flat.map(({ node, depth }) => {
                  const selected = form.container_id === node.id;
                  return (
                    <TouchableOpacity
                      key={node.id}
                      style={[styles.containerOption, selected && styles.pillActive, { marginLeft: depth * 14 }]}
                      onPress={() => set('container_id')(node.id)}
                      accessibilityRole="button"
                      accessibilityLabel={`Container ${node.name}`}
                      accessibilityState={{ selected }}
                      testID={`item-form-container-${node.id}`}
                    >
                      <Text style={[styles.pillText, selected && styles.pillTextActive]}>
                        {node.name} ({node.container_type})
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </View>
            </View>
          ) : null}

          {field('Notes', 'notes', { multiline: true, placeholder: 'Condition, provenance, details…' })}

          <View style={styles.switchRow}>
            <Text style={styles.label}>More specifications</Text>
            <Switch
              value={showMore}
              onValueChange={setShowMore}
              trackColor={{ false: '#334155', true: '#F59E0B' }}
              thumbColor="#FFFFFF"
              accessibilityLabel="Show more specifications"
              testID="item-form-more-toggle"
            />
          </View>
          {showMore ? (
            <>
              <View style={styles.row}>
                <View style={styles.half}>{field('Mintage', 'mintage', { keyboard: 'numeric' })}</View>
                <View style={styles.half}>{field('Variety', 'variety')}</View>
              </View>
              {field('Composition', 'composition')}
              <View style={styles.row}>
                <View style={styles.half}>{field('Diameter (mm)', 'diameter_mm', { keyboard: 'decimal-pad' })}</View>
                <View style={styles.half}>{field('Thickness (mm)', 'thickness_mm', { keyboard: 'decimal-pad' })}</View>
              </View>
              <View style={styles.row}>
                <View style={styles.half}>{field('Edge', 'edge_type')}</View>
                <View style={styles.half}>{field('Designer', 'designer')}</View>
              </View>
            </>
          ) : null}
        </ScrollView>

        <View style={[styles.footer, { paddingBottom: insets.bottom + 12 }]}>
          {error ? (
            <Text style={styles.error} accessibilityLiveRegion="polite" accessibilityRole="alert" testID="item-form-error">
              {error}
            </Text>
          ) : null}
          <TouchableOpacity
            style={[styles.submit, submitting && styles.disabled]}
            onPress={handleSubmit}
            disabled={submitting}
            accessibilityRole="button"
            accessibilityLabel={mode === 'edit' ? 'Save changes' : 'Add item to vault'}
            accessibilityState={{ disabled: submitting, busy: submitting }}
            testID="item-form-submit"
          >
            {submitting ? (
              <ActivityIndicator color="#0B0F19" />
            ) : (
              <>
                <Check color="#0B0F19" size={18} />
                <Text style={styles.submitText}>{mode === 'edit' ? 'Save Changes' : 'Add to Vault'}</Text>
              </>
            )}
          </TouchableOpacity>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
};

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: '#0B0F19' },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: 16,
    minHeight: 52,
    borderBottomWidth: 1,
    borderColor: '#1E293B',
  },
  title: { color: '#F8FAFC', fontSize: 18, fontWeight: '700' },
  iconBtn: { minWidth: 44, minHeight: 44, alignItems: 'center', justifyContent: 'center' },
  scroll: { flex: 1, paddingHorizontal: 16, paddingTop: 12 },
  fieldWrap: { marginBottom: 12 },
  label: { color: '#94A3B8', fontSize: 12, fontWeight: '700', marginBottom: 6 },
  input: {
    backgroundColor: '#131B2E',
    borderColor: '#334155',
    borderWidth: 1,
    borderRadius: 8,
    color: '#F8FAFC',
    paddingHorizontal: 12,
    paddingVertical: 10,
    minHeight: 44,
    fontSize: 14,
  },
  inputMultiline: { minHeight: 88, textAlignVertical: 'top' },
  row: { flexDirection: 'row', gap: 10 },
  half: { flex: 1 },
  pill: {
    minHeight: 44,
    paddingHorizontal: 12,
    borderRadius: 8,
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#334155',
    marginRight: 8,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pillActive: { borderColor: '#F59E0B', backgroundColor: '#F59E0B20' },
  pillText: { color: '#94A3B8', fontSize: 12, fontWeight: '700' },
  pillTextActive: { color: '#F59E0B' },
  containerList: { gap: 6 },
  containerOption: {
    minHeight: 44,
    paddingHorizontal: 12,
    borderRadius: 8,
    backgroundColor: '#131B2E',
    borderWidth: 1,
    borderColor: '#334155',
    justifyContent: 'center',
  },
  switchRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    minHeight: 44,
    marginBottom: 8,
  },
  footer: { paddingHorizontal: 16, paddingTop: 10, borderTopWidth: 1, borderColor: '#1E293B', backgroundColor: '#0B0F19' },
  error: { color: '#FCA5A5', fontSize: 13, marginBottom: 8 },
  submit: {
    minHeight: 52,
    borderRadius: 12,
    backgroundColor: '#F59E0B',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
  },
  disabled: { opacity: 0.6 },
  submitText: { color: '#0B0F19', fontSize: 16, fontWeight: '800' },
});
