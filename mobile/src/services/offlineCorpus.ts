import AsyncStorage from '@react-native-async-storage/async-storage';

export interface CorpusManifest {
  version: string;
  schema_version: number;
  chunks: Record<string, { file: string; sha256: string; url?: string }>;
  sqlite?: { version: string; url: string; sha256: string; gzip_bytes: number };
  deltas?: Record<string, string>;
}

export interface CorpusDeltaPatch {
  from_version: string;
  to_version: string;
  upserts: Record<string, Array<Record<string, unknown>>>;
  deletes: Record<string, string[]>;
  sha256?: string;
}

const CORPUS_MANIFEST_KEY = 'stackerstash_offline_corpus_manifest_v1';
const CORPUS_CHUNK_PREFIX = 'stackerstash_offline_corpus_chunk_v1_';

export async function getStoredCorpusManifest(): Promise<CorpusManifest | null> {
  try {
    const raw = await AsyncStorage.getItem(CORPUS_MANIFEST_KEY);
    return raw ? (JSON.parse(raw) as CorpusManifest) : null;
  } catch {
    return null;
  }
}

export async function saveStoredCorpusManifest(manifest: CorpusManifest): Promise<void> {
  await AsyncStorage.setItem(CORPUS_MANIFEST_KEY, JSON.stringify(manifest));
}

export async function applyDeltaPatch(
  chunkData: Array<Record<string, unknown>>,
  upserts: Array<Record<string, unknown>>,
  deletes: string[],
  keyField = 'id',
): Promise<Array<Record<string, unknown>>> {
  const delSet = new Set(deletes.map(String));
  const map = new Map<string, Record<string, unknown>>();
  for (const row of chunkData) {
    const k = String(row[keyField] ?? row['ref_key'] ?? '');
    if (k && !delSet.has(k)) map.set(k, row);
  }
  for (const row of upserts) {
    const k = String(row[keyField] ?? row['ref_key'] ?? '');
    if (k) map.set(k, row);
  }
  return [...map.values()];
}

export async function getOfflineChunk(name: string): Promise<Array<Record<string, unknown>>> {
  try {
    const raw = await AsyncStorage.getItem(`${CORPUS_CHUNK_PREFIX}${name}`);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export async function saveOfflineChunk(
  name: string,
  rows: Array<Record<string, unknown>>,
): Promise<void> {
  await AsyncStorage.setItem(`${CORPUS_CHUNK_PREFIX}${name}`, JSON.stringify(rows));
}

export const BYOK_ESCALATION_PREF_KEY = 'stackerstash_ask_before_byok_escalation';

export async function getAskBeforeByokEscalation(): Promise<boolean> {
  try {
    return (await AsyncStorage.getItem(BYOK_ESCALATION_PREF_KEY)) === 'true';
  } catch {
    return false;
  }
}

export async function setAskBeforeByokEscalation(enabled: boolean): Promise<void> {
  await AsyncStorage.setItem(BYOK_ESCALATION_PREF_KEY, enabled ? 'true' : 'false');
}

/**
 * Sync local offline corpus using delta patch when available, rolling back and
 * falling back to full chunk download if patch application fails or is missing.
 */
export async function syncCorpusWithDeltaOrFallback(params: {
  baseUrl: string;
  fetchImpl?: typeof fetch;
}): Promise<{ version: string; usedDelta: boolean } | null> {
  const f = params.fetchImpl ?? fetch;
  const manifestRes = await f(`${params.baseUrl}/api/corpus/manifest.json`);
  if (!manifestRes.ok) return null;
  const remote = (await manifestRes.json()) as CorpusManifest;
  const local = await getStoredCorpusManifest();

  if (local?.version && local.version !== remote.version) {
    try {
      const deltaRes = await f(
        `${params.baseUrl}/api/corpus/deltas/${encodeURIComponent(local.version)}..${encodeURIComponent(remote.version)}.json`,
      );
      if (deltaRes.ok) {
        const patch = (await deltaRes.json()) as CorpusDeltaPatch;
        const snapshots = new Map<string, Array<Record<string, unknown>>>();
        try {
          for (const name of Object.keys(remote.chunks)) {
            const cur = await getOfflineChunk(name);
            snapshots.set(name, cur);
            const up = patch.upserts?.[name] ?? [];
            const del = patch.deletes?.[name] ?? [];
            if (up.length || del.length) {
              const next = await applyDeltaPatch(cur, up, del);
              await saveOfflineChunk(name, next);
            }
          }
          await saveStoredCorpusManifest(remote);
          return { version: remote.version, usedDelta: true };
        } catch {
          for (const [name, prev] of snapshots.entries()) {
            await saveOfflineChunk(name, prev);
          }
        }
      }
    } catch {
      // Fall through to full chunk sync
    }
  }

  for (const [name, meta] of Object.entries(remote.chunks)) {
    const unchanged = local?.chunks?.[name]?.sha256 === meta.sha256;
    if (unchanged) continue;
    if (!meta.url) continue;
    const chunkRes = await f(`${params.baseUrl}${meta.url}`);
    if (chunkRes.ok) {
      const rows = (await chunkRes.json()) as Array<Record<string, unknown>>;
      await saveOfflineChunk(name, rows);
    }
  }
  await saveStoredCorpusManifest(remote);
  return { version: remote.version, usedDelta: false };
}

export async function evaluateLocalConfidenceGate(params: {
  localConfidence: number;
  missingFields: string[];
  forceVisionAi?: boolean;
  allowAiEscalation?: boolean;
}): Promise<{
  gate_decision: 'LOCAL_PASS' | 'ESCALATED_VISION' | 'DEFERRED_OFFLINE';
  local_confidence: number;
  escalation_reasons: string[];
}> {
  if (params.forceVisionAi) {
    return {
      gate_decision: 'ESCALATED_VISION',
      local_confidence: params.localConfidence,
      escalation_reasons: ['USER_FORCED_AI'],
    };
  }
  const reasons: string[] = [];
  if (params.localConfidence < 0.88) reasons.push('LOW_CONFIDENCE');
  reasons.push(...params.missingFields);
  if (reasons.length === 0) {
    return {
      gate_decision: 'LOCAL_PASS',
      local_confidence: params.localConfidence,
      escalation_reasons: [],
    };
  }
  return {
    gate_decision: params.allowAiEscalation === false ? 'DEFERRED_OFFLINE' : 'ESCALATED_VISION',
    local_confidence: params.localConfidence,
    escalation_reasons: reasons,
  };
}
