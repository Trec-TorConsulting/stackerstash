import React, { useState } from 'react';
import { Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

export interface MobileKnowledgeItem {
  issue_id: string;
  title: string;
  asset_class: string;
}

interface Props {
  items: MobileKnowledgeItem[];
  offline?: boolean;
  onSearch: (query: string) => void;
  onSelectIssue: (issueId: string) => void;
}

export function KnowledgeBrowserPanel({ items, offline, onSearch, onSelectIssue }: Props) {
  const [query, setQuery] = useState('');
  return (
    <View testID="knowledge-browser-panel" style={styles.card}>
      <View style={styles.row}>
        <Text style={styles.title}>Knowledge Base</Text>
        {offline ? (
          <Text testID="kb-offline-badge" style={styles.badge}>
            Offline
          </Text>
        ) : null}
      </View>
      <View style={styles.row}>
        <TextInput
          accessibilityLabel="Search knowledge base"
          value={query}
          onChangeText={setQuery}
          placeholder="Search issues or terms..."
          placeholderTextColor="#64748b"
          style={styles.input}
        />
        <Pressable accessibilityRole="button" onPress={() => onSearch(query)} style={styles.btn}>
          <Text style={styles.btnText}>Search</Text>
        </Pressable>
      </View>
      {items.map((item) => (
        <Pressable
          key={item.issue_id}
          accessibilityRole="button"
          onPress={() => onSelectIssue(item.issue_id)}
          style={styles.item}
        >
          <Text style={styles.itemTitle}>{item.title}</Text>
          <Text style={styles.meta}>{item.asset_class}</Text>
        </Pressable>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  card: { borderWidth: 1, borderColor: '#334155', borderRadius: 10, padding: 12, gap: 8 },
  row: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 },
  title: { fontSize: 14, fontWeight: '600', color: '#f8fafc' },
  badge: { fontSize: 11, color: '#fde68a' },
  input: { flex: 1, borderWidth: 1, borderColor: '#475569', borderRadius: 6, paddingHorizontal: 8, paddingVertical: 6, color: '#f8fafc', fontSize: 12 },
  btn: { borderWidth: 1, borderColor: '#475569', borderRadius: 6, paddingHorizontal: 10, paddingVertical: 6 },
  btnText: { fontSize: 12, color: '#f8fafc' },
  item: { borderTopWidth: 1, borderTopColor: '#1e293b', paddingTop: 6 },
  itemTitle: { fontSize: 13, color: '#e2e8f0' },
  meta: { fontSize: 11, color: '#94a3b8' },
});
