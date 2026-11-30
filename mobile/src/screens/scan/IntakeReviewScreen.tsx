import React, { useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  Image,
  TouchableOpacity,
  ScrollView,
  TextInput,
  ActivityIndicator,
  Alert,
} from 'react-native';
import { api, VisionIdentifyCandidate } from '../../services/api';
import { useQueryClient } from '@tanstack/react-query';
import { Sparkles, CheckCircle2 } from 'lucide-react-native';

export const IntakeReviewScreen: React.FC<{ route: any; navigation: any }> = ({
  route,
  navigation,
}) => {
  const { captures, shapeMode } = route.params;
  const queryClient = useQueryClient();

  const [category, setCategory] = useState<string>(
    shapeMode === 'note' ? 'CURRENCY' : shapeMode === 'card' ? 'CARD' : 'COIN'
  );
  const [name, setName] = useState('');
  const [year, setYear] = useState('');
  const [denomination, setDenomination] = useState('');
  const [metalType, setMetalType] = useState('SILVER');
  const [notes, setNotes] = useState('');

  const [isIdentifying, setIsIdentifying] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [aiSuggestions, setAiSuggestions] = useState<VisionIdentifyCandidate[]>([]);

  const handleAiIdentify = async () => {
    const uris = [captures.obverseUri, captures.reverseUri].filter(Boolean) as string[];
    if (uris.length === 0) return;

    setIsIdentifying(true);
    try {
      const response = await api.identifyImages(uris);
      const candidate =
        response.candidate || (response.candidates && response.candidates.length > 0 ? response.candidates[0] : undefined);

      if (candidate && (candidate.title || candidate.name)) {
        const itemTitle = (candidate.title || candidate.name || '').trim();
        setName(itemTitle);
        if (candidate.year) setYear(String(candidate.year));
        if (candidate.denomination) setDenomination(candidate.denomination);
        if (candidate.category) setCategory(candidate.category.toUpperCase());
        if (candidate.metal_type && candidate.metal_type !== 'NONE') {
          setMetalType(candidate.metal_type.toUpperCase());
        }

        const noteParts = [
          candidate.series ? `Series: ${candidate.series}` : '',
          candidate.grade ? `Grade: ${candidate.grade}` : '',
          candidate.mint_or_refiner ? `Mint: ${candidate.mint_or_refiner}` : '',
          candidate.country ? `Country: ${candidate.country}` : '',
          candidate.cert_number ? `Cert: ${candidate.cert_number}` : '',
          candidate.notes || '',
        ].filter(Boolean);

        if (noteParts.length > 0) {
          setNotes(noteParts.join('\n'));
        }

        if (response.warning) {
          Alert.alert('AI Identified', `${itemTitle}\n\nNote: ${response.warning}`);
        } else {
          Alert.alert('AI Match Found', `Identified as:\n${itemTitle}`);
        }
      } else {
        const warningMsg =
          response.warning ||
          (response.provider_errors && response.provider_errors.length > 0
            ? response.provider_errors.join('\n')
            : 'No confident match found. You can enter details manually.');
        Alert.alert('Notice', warningMsg);
      }
    } catch (err: any) {
      console.warn('AI identification failed:', err);
      Alert.alert(
        'Scan Error',
        err?.message || 'Could not reach identification service. Please check your network or enter details manually.'
      );
    } finally {
      setIsIdentifying(false);
    }
  };

  const handleSaveToVault = async () => {
    if (!name.trim()) {
      Alert.alert('Required', 'Please enter a name for the collectible.');
      return;
    }

    setIsSaving(true);
    try {
      // 1. Create item in backend catalog
      const createdItem = await api.createItem({
        title: name.trim(),
        name: name.trim(),
        category,
        year: year.trim() || undefined,
        denomination: denomination.trim() || undefined,
        metal_type: category === 'COIN' || category === 'BULLION' ? metalType : 'NONE',
        notes: notes.trim() || undefined,
      });

      // 2. Upload obverse photo
      if (captures.obverseUri) {
        await api.uploadPhoto(createdItem.id, captures.obverseUri, 'OBVERSE', true);
      }

      // 3. Upload reverse photo
      if (captures.reverseUri) {
        await api.uploadPhoto(createdItem.id, captures.reverseUri, 'REVERSE', false);
      }

      // Invalidate queries to refresh Vault & Portfolio
      queryClient.invalidateQueries({ queryKey: ['items'] });
      queryClient.invalidateQueries({ queryKey: ['summary'] });

      Alert.alert('Success', 'Item successfully cataloged into your vault!', [
        {
          text: 'View in Vault',
          onPress: () => navigation.navigate('VaultTab'),
        },
      ]);
    } catch (err: any) {
      Alert.alert('Error', err?.message || 'Failed to save item to vault.');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <ScrollView style={styles.container}>
      {/* Captured Photos Preview */}
      <View style={styles.photosRow}>
        <View style={styles.photoBox}>
          <Text style={styles.photoLabel}>Front (Obverse)</Text>
          {captures.obverseUri ? (
            <Image source={{ uri: captures.obverseUri }} style={styles.photo} />
          ) : (
            <View style={styles.emptyPhoto}><Text style={styles.emptyText}>No Photo</Text></View>
          )}
        </View>

        <View style={styles.photoBox}>
          <Text style={styles.photoLabel}>Back (Reverse)</Text>
          {captures.reverseUri ? (
            <Image source={{ uri: captures.reverseUri }} style={styles.photo} />
          ) : (
            <View style={styles.emptyPhoto}><Text style={styles.emptyText}>No Photo</Text></View>
          )}
        </View>
      </View>

      {/* AI Identify Action */}
      <TouchableOpacity
        testID="ai-identify-btn"
        style={styles.aiButton}
        onPress={handleAiIdentify}
        disabled={isIdentifying}
      >
        {isIdentifying ? (
          <ActivityIndicator color="#0B0F19" />
        ) : (
          <>
            <Sparkles color="#0B0F19" size={18} />
            <Text style={styles.aiButtonText}>AI Smart Identify Item</Text>
          </>
        )}
      </TouchableOpacity>

      {/* Form Details */}
      <View style={styles.formCard}>
        <Text style={styles.formTitle}>Collectible Information</Text>

        <Text style={styles.label}>Item Name *</Text>
        <TextInput
          testID="item-name-input"
          style={styles.input}
          value={name}
          onChangeText={setName}
          placeholder="e.g. 1921 Morgan Silver Dollar"
          placeholderTextColor="#64748B"
        />

        <View style={styles.row}>
          <View style={{ flex: 1, marginRight: 8 }}>
            <Text style={styles.label}>Year</Text>
            <TextInput
              style={styles.input}
              value={year}
              onChangeText={setYear}
              placeholder="1921"
              placeholderTextColor="#64748B"
              keyboardType="numeric"
            />
          </View>
          <View style={{ flex: 1 }}>
            <Text style={styles.label}>Denomination</Text>
            <TextInput
              style={styles.input}
              value={denomination}
              onChangeText={setDenomination}
              placeholder="$1"
              placeholderTextColor="#64748B"
            />
          </View>
        </View>

        <Text style={styles.label}>Category</Text>
        <View style={styles.categoryRow}>
          {['COIN', 'BULLION', 'CURRENCY', 'CARD'].map((cat) => (
            <TouchableOpacity
              key={cat}
              style={[styles.categoryPill, category === cat && styles.categoryPillActive]}
              onPress={() => setCategory(cat)}
            >
              <Text
                style={[
                  styles.categoryPillText,
                  category === cat && styles.categoryPillTextActive,
                ]}
              >
                {cat}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        <Text style={styles.label}>Notes</Text>
        <TextInput
          style={[styles.input, { height: 70 }]}
          value={notes}
          onChangeText={setNotes}
          placeholder="Condition, provenance, or luster notes..."
          placeholderTextColor="#64748B"
          multiline
        />

        <TouchableOpacity
          testID="save-to-vault-btn"
          style={[styles.saveButton, isSaving && styles.buttonDisabled]}
          onPress={handleSaveToVault}
          disabled={isSaving}
        >
          {isSaving ? (
            <ActivityIndicator color="#0B0F19" />
          ) : (
            <>
              <CheckCircle2 color="#0B0F19" size={18} />
              <Text style={styles.saveButtonText}>Add to Vault</Text>
            </>
          )}
        </TouchableOpacity>
      </View>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#0B0F19',
    padding: 16,
  },
  photosRow: {
    flexDirection: 'row',
    gap: 12,
    marginBottom: 16,
  },
  photoBox: {
    flex: 1,
    backgroundColor: '#131B2E',
    borderRadius: 12,
    padding: 10,
    borderWidth: 1,
    borderColor: '#1E293B',
    alignItems: 'center',
  },
  photoLabel: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '600',
    marginBottom: 8,
  },
  photo: {
    width: '100%',
    height: 140,
    borderRadius: 8,
    backgroundColor: '#000',
  },
  emptyPhoto: {
    width: '100%',
    height: 140,
    borderRadius: 8,
    backgroundColor: '#0B0F19',
    justifyContent: 'center',
    alignItems: 'center',
  },
  emptyText: {
    color: '#64748B',
    fontSize: 12,
  },
  aiButton: {
    backgroundColor: '#38BDF8',
    borderRadius: 8,
    padding: 14,
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: 8,
    marginBottom: 16,
  },
  aiButtonText: {
    color: '#0B0F19',
    fontWeight: '700',
    fontSize: 14,
  },
  formCard: {
    backgroundColor: '#131B2E',
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: '#1E293B',
    marginBottom: 32,
  },
  formTitle: {
    color: '#F8FAFC',
    fontSize: 16,
    fontWeight: '700',
    marginBottom: 16,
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
    fontSize: 14,
    marginBottom: 14,
  },
  row: {
    flexDirection: 'row',
  },
  categoryRow: {
    flexDirection: 'row',
    gap: 6,
    marginBottom: 14,
    flexWrap: 'wrap',
  },
  categoryPill: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 8,
    backgroundColor: '#0B0F19',
    borderWidth: 1,
    borderColor: '#334155',
  },
  categoryPillActive: {
    borderColor: '#F59E0B',
    backgroundColor: '#F59E0B20',
  },
  categoryPillText: {
    color: '#94A3B8',
    fontSize: 12,
    fontWeight: '600',
  },
  categoryPillTextActive: {
    color: '#F59E0B',
  },
  saveButton: {
    backgroundColor: '#F59E0B',
    borderRadius: 8,
    padding: 14,
    flexDirection: 'row',
    justifyContent: 'center',
    alignItems: 'center',
    gap: 8,
    marginTop: 8,
  },
  buttonDisabled: {
    opacity: 0.6,
  },
  saveButtonText: {
    color: '#0B0F19',
    fontWeight: '700',
    fontSize: 15,
  },
});
