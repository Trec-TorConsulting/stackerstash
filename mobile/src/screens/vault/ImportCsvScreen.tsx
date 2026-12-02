import React, { useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TouchableOpacity,
  ScrollView,
  ActivityIndicator,
  Switch,
  Alert,
  Modal,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useWorkspacePermissions } from '../../hooks/useWorkspacePermissions';
import { ViewOnlyNotice } from '../../components/ViewOnlyNotice';
import * as DocumentPicker from 'expo-document-picker';
import { useQueryClient } from '@tanstack/react-query';
import {
  api,
  CsvImportPreview,
  MappedCsvImportResult,
} from '../../services/api';
import {
  FileSpreadsheet,
  Upload,
  CheckCircle2,
  AlertCircle,
  ChevronDown,
  ArrowRight,
  ShieldCheck,
} from 'lucide-react-native';

const PRESET_LABELS: Record<string, string> = {
  coinsnap: 'CoinSnap Export',
  numista: 'Numista Export',
  pcgs_ngc: 'PCGS / NGC Registry',
  stackerstash: 'Stacker Stash Native',
  custom: 'Custom Spreadsheet',
};

const TARGET_FIELD_LABELS: Record<string, string> = {
  title: 'Title',
  category: 'Category',
  status: 'Status',
  country: 'Country / Issuer',
  year: 'Year',
  denomination: 'Denomination',
  mint_or_refiner: 'Mint / Refiner',
  series: 'Series / Reference',
  quantity: 'Quantity',
  metal_type: 'Metal Type',
  weight_value: 'Weight Value',
  weight_unit: 'Weight Unit',
  purity: 'Purity',
  grading_service: 'Grading Service',
  cert_number: 'Cert #',
  grade: 'Grade',
  slab_designation: 'Slab Designation / Label',
  serial_number: 'Serial #',
  container: 'Container / Set',
  tags: 'Tags',
  purchase_price: 'Purchase Price',
  market_value_unit: 'Market Value (Unit)',
  card_game: 'Card Game',
  set_name: 'Set / Series Name',
  set_code: 'Set Code',
  card_number: 'Card Number',
  rarity: 'Rarity',
  card_finish: 'Finish / Foil',
  card_edition: 'Edition',
  language: 'Language',
  raw_condition: 'Raw Condition',
  notes: 'Notes',
  obverse_image_url: 'Obverse Image URL',
  reverse_image_url: 'Reverse Image URL',
  slab_label_image_url: 'Slab Label Image URL',
  image_url: 'Image URL',
};

/** Fail-closed RBAC gate: only OWNER / EDITOR may import. */
export const ImportCsvScreen: React.FC<{ navigation: any }> = (props) => {
  const { canEdit } = useWorkspacePermissions();
  if (!canEdit) return <ViewOnlyNotice message="Your role in this vault is Viewer. Ask the vault owner for Editor access to import items." />;
  return <ImportCsvForm {...props} />;
};

const ImportCsvForm: React.FC<{ navigation: any }> = ({ navigation }) => {
  const queryClient = useQueryClient();
  const insets = useSafeAreaInsets();
  const [selectedFile, setSelectedFile] = useState<{ uri: string; name: string } | null>(null);
  const [preview, setPreview] = useState<CsvImportPreview | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [importPhotos, setImportPhotos] = useState(true);
  const [isLoadingPreview, setIsLoadingPreview] = useState(false);
  const [isImporting, setIsImporting] = useState(false);
  const [result, setResult] = useState<MappedCsvImportResult | null>(null);
  const [activeMappingHeader, setActiveMappingHeader] = useState<string | null>(null);

  const handlePickDocument = async () => {
    try {
      const pickerResult = await DocumentPicker.getDocumentAsync({
        type: ['text/csv', 'text/comma-separated-values', 'application/vnd.ms-excel', '*/*'],
        copyToCacheDirectory: true,
      });

      if (pickerResult.canceled || !pickerResult.assets || pickerResult.assets.length === 0) {
        return;
      }

      const asset = pickerResult.assets[0];
      setSelectedFile({ uri: asset.uri, name: asset.name });
      setResult(null);
      setIsLoadingPreview(true);

      const previewData = await api.previewCsvImport(asset.uri, asset.name);
      setPreview(previewData);
      setMapping(previewData.suggested_mapping || {});

      const hasImages = Object.values(previewData.suggested_mapping || {}).some((f) =>
        ['obverse_image_url', 'reverse_image_url', 'slab_label_image_url', 'image_url'].includes(f)
      );
      setImportPhotos(hasImages);
    } catch (err: any) {
      Alert.alert('Import Preview Failed', err?.message || 'Could not parse CSV file.');
    } finally {
      setIsLoadingPreview(false);
    }
  };

  const handleFieldSelect = (header: string, targetField: string) => {
    setMapping((prev) => {
      const next = { ...prev };
      if (!targetField) {
        delete next[header];
      } else {
        next[header] = targetField;
      }
      return next;
    });
    setActiveMappingHeader(null);
  };

  const handleExecuteImport = async () => {
    if (!selectedFile) return;
    setIsImporting(true);
    try {
      const res = await api.importMappedCsv(
        selectedFile.uri,
        mapping,
        importPhotos,
        selectedFile.name
      );
      setResult(res);
      queryClient.invalidateQueries({ queryKey: ['items'] });
      queryClient.invalidateQueries({ queryKey: ['summary'] });
    } catch (err: any) {
      Alert.alert('Import Failed', err?.message || 'Failed to import collection.');
    } finally {
      setIsImporting(false);
    }
  };

  return (
    <ScrollView
      style={styles.container}
      contentContainerStyle={[styles.content, { paddingBottom: insets.bottom + 40 }]}
      keyboardShouldPersistTaps="handled"
    >
      {/* Header Info */}
      <View style={styles.headerBox}>
        <FileSpreadsheet color="#F59E0B" size={32} />
        <Text style={styles.headerTitle} accessibilityRole="header">Import Collection CSV</Text>
        <Text style={styles.headerSubtitle}>
          Import from CoinSnap, Numista, PCGS/NGC, or custom spreadsheets with auto-mapping.
        </Text>
      </View>

      {/* Pick File Button */}
      {!preview && !result && (
        <View style={styles.uploadCard}>
          {isLoadingPreview ? (
            <View style={styles.loadingBox}>
              <ActivityIndicator size="large" color="#F59E0B" />
              <Text style={styles.loadingText} accessibilityLiveRegion="polite">Analyzing spreadsheet columns...</Text>
            </View>
          ) : (
            <>
              <Upload color="#94A3B8" size={40} style={{ marginBottom: 12 }} />
              <Text style={styles.uploadTitle}>Choose a CSV file to import</Text>
              <Text style={styles.uploadDesc}>
                Supports CoinSnap exports, Numista CSV, PCGS Registry, or any custom sheet.
              </Text>
              <TouchableOpacity
                style={styles.pickButton}
                onPress={handlePickDocument}
                accessibilityRole="button"
                accessibilityLabel="Select CSV document"
              >
                <Text style={styles.pickButtonText}>Select CSV Document</Text>
              </TouchableOpacity>
            </>
          )}
        </View>
      )}

      {/* Preview Section */}
      {preview && !result && (
        <View style={styles.previewContainer}>
          {/* File & Preset Badge */}
          <View style={styles.badgeRow}>
            <View style={styles.presetBadge}>
              <ShieldCheck color="#10B981" size={16} />
              <Text style={styles.presetBadgeText}>
                {PRESET_LABELS[preview.detected_preset] || 'Auto-Detected Format'}
              </Text>
            </View>
            <Text style={styles.rowCountText}>{preview.total_rows} items</Text>
          </View>
          <Text style={styles.fileName}>{selectedFile?.name}</Text>

          {/* Photo Download Toggle */}
          <View style={styles.toggleRow}>
            <View style={{ flex: 1, marginRight: 12 }}>
              <Text style={styles.toggleLabel}>Download & Archive Photos</Text>
              <Text style={styles.toggleDesc}>
                Fetch images from URLs in CSV and apply precision clean cutout formatting.
              </Text>
            </View>
            <Switch
              value={importPhotos}
              onValueChange={setImportPhotos}
              accessibilityRole="switch"
              accessibilityLabel="Download and archive photos"
              accessibilityState={{ checked: importPhotos }}
              trackColor={{ false: '#334155', true: '#F59E0B' }}
              thumbColor="#FFFFFF"
            />
          </View>

          {/* Mapping Table */}
          <View style={styles.mappingSection}>
            <Text style={styles.sectionHeading}>COLUMN MAPPINGS</Text>
            {preview.headers.map((hdr) => {
              const currentTarget = mapping[hdr];
              return (
                <TouchableOpacity
                  key={hdr}
                  style={styles.mappingRow}
                  onPress={() => setActiveMappingHeader(hdr)}
                  accessibilityRole="button"
                  accessibilityLabel={`Map column ${hdr}, currently ${
                    currentTarget ? TARGET_FIELD_LABELS[currentTarget] || currentTarget : 'skipped'
                  }`}
                >
                  <View style={styles.mappingCol}>
                    <Text style={styles.csvHeaderName}>{hdr}</Text>
                  </View>
                  <ArrowRight color="#94A3B8" size={16} />
                  <View style={styles.mappingTargetCol}>
                    <Text
                      style={[
                        styles.targetFieldName,
                        !currentTarget && styles.targetFieldNone,
                      ]}
                    >
                      {currentTarget ? TARGET_FIELD_LABELS[currentTarget] || currentTarget : 'Do Not Import (Skip)'}
                    </Text>
                    <ChevronDown color="#94A3B8" size={14} />
                  </View>
                </TouchableOpacity>
              );
            })}
          </View>

          {/* Action Buttons */}
          <View style={styles.actionRow}>
            <TouchableOpacity
              style={styles.importButton}
              onPress={handleExecuteImport}
              disabled={isImporting}
              accessibilityRole="button"
              accessibilityLabel={`Import ${preview.total_rows} collectibles`}
              accessibilityState={{ disabled: isImporting, busy: isImporting }}
            >
              {isImporting ? (
                <ActivityIndicator color="#0B0F19" />
              ) : (
                <Text style={styles.importButtonText}>
                  Import {preview.total_rows} Collectibles
                </Text>
              )}
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.cancelButton}
              onPress={() => {
                setPreview(null);
                setSelectedFile(null);
              }}
              disabled={isImporting}
              accessibilityRole="button"
              accessibilityLabel="Choose a different file"
            >
              <Text style={styles.cancelButtonText}>Choose Different File</Text>
            </TouchableOpacity>
          </View>
        </View>
      )}

      {/* Result Section */}
      {result && (
        <View style={styles.resultCard}>
          <CheckCircle2 color="#10B981" size={48} style={{ marginBottom: 12 }} />
          <Text style={styles.resultTitle} accessibilityRole="header" accessibilityLiveRegion="polite">Import Complete!</Text>
          <Text style={styles.resultSubtitle}>
            Successfully added {result.created_count} items into your vault.
          </Text>
          {result.queued_appraisals ? (
            <Text style={styles.resultAppraisals}>
              Queued {result.queued_appraisals} items for automated catalog valuation.
            </Text>
          ) : null}

          {result.errors.length > 0 && (
            <View style={styles.errorBox}>
              <View style={{ flexDirection: 'row', alignItems: 'center', marginBottom: 6 }}>
                <AlertCircle color="#EF4444" size={18} />
                <Text style={styles.errorHeader}>Skipped Rows ({result.errors.length}):</Text>
              </View>
              {result.errors.slice(0, 5).map((e, idx) => (
                <Text key={idx} style={styles.errorItem}>
                  Row {e.row}: {e.error}
                </Text>
              ))}
              {result.errors.length > 5 && (
                <Text style={styles.errorMore}>...and {result.errors.length - 5} more.</Text>
              )}
            </View>
          )}

          <TouchableOpacity
            style={styles.doneButton}
            onPress={() => navigation.navigate('VaultHome')}
            accessibilityRole="button"
            accessibilityLabel="Go to my vault"
          >
            <Text style={styles.doneButtonText}>Go to My Vault</Text>
          </TouchableOpacity>
        </View>
      )}

      {/* Field Selection Modal */}
      <Modal
        visible={!!activeMappingHeader}
        transparent
        animationType="slide"
        onRequestClose={() => setActiveMappingHeader(null)}
      >
        <View style={styles.modalOverlay}>
          <View style={[styles.modalSheet, { paddingBottom: Math.max(insets.bottom, 16) + 8 }]}>
            <Text style={styles.modalSheetTitle}>
              Map "{activeMappingHeader}" to:
            </Text>
            <ScrollView style={{ maxHeight: 350 }}>
              <TouchableOpacity
                style={styles.fieldOption}
                onPress={() => handleFieldSelect(activeMappingHeader!, '')}
                accessibilityRole="button"
                accessibilityLabel="Do not import this column"
              >
                <Text style={styles.fieldOptionSkip}>-- Do Not Import (Skip) --</Text>
              </TouchableOpacity>
              {Object.entries(TARGET_FIELD_LABELS).map(([key, label]) => (
                <TouchableOpacity
                  key={key}
                  style={styles.fieldOption}
                  onPress={() => handleFieldSelect(activeMappingHeader!, key)}
                  accessibilityRole="button"
                  accessibilityLabel={`Map to ${label}`}
                >
                  <Text style={styles.fieldOptionText}>{label}</Text>
                  <Text style={styles.fieldOptionKey}>{key}</Text>
                </TouchableOpacity>
              ))}
            </ScrollView>
            <TouchableOpacity
              style={styles.modalCloseBtn}
              onPress={() => setActiveMappingHeader(null)}
              accessibilityRole="button"
              accessibilityLabel="Cancel column mapping"
            >
              <Text style={styles.modalCloseText}>Cancel</Text>
            </TouchableOpacity>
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
  },
  content: {
    padding: 16,
    paddingBottom: 40,
  },
  headerBox: {
    alignItems: 'center',
    marginBottom: 20,
    marginTop: 8,
  },
  headerTitle: {
    color: '#F8FAFC',
    fontSize: 20,
    fontWeight: '700',
    marginTop: 8,
  },
  headerSubtitle: {
    color: '#94A3B8',
    fontSize: 13,
    textAlign: 'center',
    marginTop: 4,
    paddingHorizontal: 16,
  },
  uploadCard: {
    backgroundColor: '#131B2E',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#1E293B',
    padding: 24,
    alignItems: 'center',
  },
  loadingBox: {
    paddingVertical: 24,
    alignItems: 'center',
  },
  loadingText: {
    color: '#94A3B8',
    fontSize: 14,
    marginTop: 12,
  },
  uploadTitle: {
    color: '#F8FAFC',
    fontSize: 16,
    fontWeight: '700',
    marginBottom: 6,
  },
  uploadDesc: {
    color: '#94A3B8',
    fontSize: 13,
    textAlign: 'center',
    marginBottom: 20,
    lineHeight: 18,
  },
  pickButton: {
    backgroundColor: '#F59E0B',
    minHeight: 48,
    justifyContent: 'center',
    paddingHorizontal: 24,
    borderRadius: 8,
  },
  pickButtonText: {
    color: '#0B0F19',
    fontWeight: '700',
    fontSize: 14,
  },
  previewContainer: {
    backgroundColor: '#131B2E',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#1E293B',
    padding: 16,
  },
  badgeRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 8,
  },
  presetBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#10B98120',
    borderColor: '#10B98140',
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 12,
    gap: 6,
  },
  presetBadgeText: {
    color: '#10B981',
    fontWeight: '700',
    fontSize: 12,
  },
  rowCountText: {
    color: '#F59E0B',
    fontWeight: '700',
    fontSize: 13,
  },
  fileName: {
    color: '#F8FAFC',
    fontSize: 14,
    fontWeight: '600',
    marginBottom: 16,
  },
  toggleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#0B0F19',
    padding: 12,
    borderRadius: 10,
    marginBottom: 16,
    borderWidth: 1,
    borderColor: '#1E293B',
  },
  toggleLabel: {
    color: '#F8FAFC',
    fontSize: 13,
    fontWeight: '600',
    marginBottom: 2,
  },
  toggleDesc: {
    color: '#94A3B8',
    fontSize: 11,
    lineHeight: 15,
  },
  mappingSection: {
    marginBottom: 20,
  },
  sectionHeading: {
    color: '#94A3B8',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1,
    marginBottom: 10,
  },
  mappingRow: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#0B0F19',
    padding: 10,
    minHeight: 48,
    borderRadius: 8,
    marginBottom: 6,
    borderWidth: 1,
    borderColor: '#1E293B',
    justifyContent: 'space-between',
  },
  mappingCol: {
    flex: 1,
  },
  csvHeaderName: {
    color: '#F8FAFC',
    fontSize: 13,
    fontWeight: '600',
  },
  mappingTargetCol: {
    flex: 1.2,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'flex-end',
    gap: 4,
  },
  targetFieldName: {
    color: '#F59E0B',
    fontSize: 12,
    fontWeight: '600',
    textAlign: 'right',
  },
  targetFieldNone: {
    color: '#94A3B8',
  },
  actionRow: {
    gap: 8,
  },
  importButton: {
    backgroundColor: '#F59E0B',
    paddingVertical: 14,
    borderRadius: 8,
    alignItems: 'center',
  },
  importButtonText: {
    color: '#0B0F19',
    fontWeight: '700',
    fontSize: 15,
  },
  cancelButton: {
    backgroundColor: '#1E293B',
    paddingVertical: 12,
    borderRadius: 8,
    alignItems: 'center',
  },
  cancelButtonText: {
    color: '#94A3B8',
    fontSize: 13,
    fontWeight: '600',
  },
  resultCard: {
    backgroundColor: '#131B2E',
    borderRadius: 14,
    borderWidth: 1,
    borderColor: '#1E293B',
    padding: 24,
    alignItems: 'center',
  },
  resultTitle: {
    color: '#F8FAFC',
    fontSize: 20,
    fontWeight: '700',
    marginBottom: 6,
  },
  resultSubtitle: {
    color: '#94A3B8',
    fontSize: 14,
    textAlign: 'center',
    marginBottom: 8,
  },
  resultAppraisals: {
    color: '#10B981',
    fontSize: 13,
    textAlign: 'center',
    marginBottom: 16,
  },
  errorBox: {
    backgroundColor: '#7F1D1D20',
    borderColor: '#EF444440',
    borderWidth: 1,
    borderRadius: 8,
    padding: 12,
    width: '100%',
    marginBottom: 16,
  },
  errorHeader: {
    color: '#EF4444',
    fontSize: 13,
    fontWeight: '700',
    marginLeft: 6,
  },
  errorItem: {
    color: '#FCA5A5',
    fontSize: 12,
    marginBottom: 2,
  },
  errorMore: {
    color: '#F87171',
    fontSize: 11,
    fontStyle: 'italic',
    marginTop: 4,
  },
  doneButton: {
    backgroundColor: '#F59E0B',
    minHeight: 48,
    justifyContent: 'center',
    paddingHorizontal: 28,
    borderRadius: 8,
    width: '100%',
    alignItems: 'center',
  },
  doneButtonText: {
    color: '#0B0F19',
    fontWeight: '700',
    fontSize: 15,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(0,0,0,0.7)',
    justifyContent: 'flex-end',
  },
  modalSheet: {
    backgroundColor: '#131B2E',
    borderTopLeftRadius: 16,
    borderTopRightRadius: 16,
    padding: 16,
    borderTopWidth: 1,
    borderColor: '#1E293B',
  },
  modalSheetTitle: {
    color: '#F8FAFC',
    fontSize: 15,
    fontWeight: '700',
    marginBottom: 12,
  },
  fieldOption: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    minHeight: 48,
    alignItems: 'center',
    borderBottomWidth: 1,
    borderBottomColor: '#1E293B',
  },
  fieldOptionSkip: {
    color: '#EF4444',
    fontSize: 14,
    fontWeight: '600',
  },
  fieldOptionText: {
    color: '#F8FAFC',
    fontSize: 14,
    fontWeight: '500',
  },
  fieldOptionKey: {
    color: '#94A3B8',
    fontSize: 12,
  },
  modalCloseBtn: {
    backgroundColor: '#1E293B',
    minHeight: 48,
    justifyContent: 'center',
    borderRadius: 8,
    alignItems: 'center',
    marginTop: 12,
  },
  modalCloseText: {
    color: '#94A3B8',
    fontSize: 14,
    fontWeight: '600',
  },
});
