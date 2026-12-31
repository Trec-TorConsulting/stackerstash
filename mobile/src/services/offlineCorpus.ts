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

export interface MobileOfflinePrecheckResult {
  matched: boolean;
  confidence: number;
  stage: 'SLAB_CERT' | 'BANKNOTE' | 'TCG_PACK' | 'NONE';
  candidate: Record<string, unknown> | null;
  spotChecks: Array<{ title: string; detail: string }>;
}

/**
 * Offline mobile precheck against cached AsyncStorage corpus chunks and installed TCG/Sports packs.
 */
export async function runMobileOfflinePrecheck(params: {
  queryText: string;
  barcodeHint?: string;
}): Promise<MobileOfflinePrecheckResult> {
  const combined = `${params.barcodeHint || ''} ${params.queryText || ''}`.trim();
  const upper = combined.toUpperCase();
  if (!combined) {
    return { matched: false, confidence: 0, stage: 'NONE', candidate: null, spotChecks: [] };
  }

  // 1. Slab cert regex check from cached compiled slab_and_barcode_rules (+ pmd_rules)
  const slabPrimary = await getOfflineChunk('slab_and_barcode_rules');
  const slabRows = slabPrimary.length > 0 ? slabPrimary : await getOfflineChunk('pmd_rules');
  // 1a. PCGS composite spec.grade/cert — extract post-slash cert digits only.
  const pcgsComposite = upper.match(/\b(\d{3,8})\.(\d{1,2})\/(\d{7,9})\b/);
  if (pcgsComposite && upper.includes('PCGS')) {
    return {
      matched: true,
      confidence: 0.94,
      stage: 'SLAB_CERT',
      candidate: { category: 'SLAB', grading_service: 'PCGS', cert_number: pcgsComposite[3] },
      spotChecks: [
        {
          title: 'PCGS Cert Format',
          detail: `Matched PCGS cert ${pcgsComposite[3]}`,
        },
      ],
    };
  }

  for (const row of slabRows) {
    if (String(row.table_type ?? '').toLowerCase() !== 'slab_rule') continue;
    const issuer = String(row.series_or_issuer ?? '').toUpperCase();
    const pattern = String(row.attribution_code ?? '');
    if (issuer && upper.includes(issuer) && pattern) {
      try {
        const re = new RegExp(pattern.replace(/^\^/, '').replace(/\$$/, ''));
        const m = upper.match(re);
        if (m) {
          return {
            matched: true,
            confidence: 0.92,
            stage: 'SLAB_CERT',
            candidate: { category: 'SLAB', grading_service: issuer, cert_number: m[0] },
            spotChecks: [
              {
                title: `${issuer} Cert Format`,
                detail: String(row.diagnostic_prompt_or_rule ?? `Matched ${issuer} ${m[0]}`),
              },
            ],
          };
        }
      } catch {
        // ignore invalid regex
      }
    }
  }

  // 2. Installed TCG/Sports packs lookup
  try {
    const { lookupCardInInstalledPacks } = await import('../utils/tcgPacks');
    const m = combined.match(/\b([A-Za-z0-9]{2,12})[\s#-]+(\d{1,5}[A-Za-z]?)\b/);
    if (m) {
      const card = await lookupCardInInstalledPacks(m[1], m[2]);
      if (card) {
        return {
          matched: true,
          confidence: 0.9,
          stage: 'TCG_PACK',
          candidate: {
            category: 'CARD',
            title: `${card.set_code.toUpperCase()} #${card.card_number} ${card.card_name}`,
            series: card.set_code.toUpperCase(),
            card_number: card.card_number,
            set_code: card.set_code,
          },
          spotChecks: [],
        };
      }
    }
  } catch {
    // fail open
  }

  // 3. Banknote serial check
  const frnMatch = upper.match(/\b([A-L])\s*(\d{8})\s*([A-Z*])\b/);
  if (frnMatch) {
    const serial = `${frnMatch[1]}${frnMatch[2]}${frnMatch[3]}`;
    return {
      matched: true,
      confidence: 0.85,
      stage: 'BANKNOTE',
      candidate: { category: 'PAPER', title: 'Federal Reserve Note', serial_number: serial },
      spotChecks: [
        {
          title: 'Serial Check',
          detail: serial.endsWith('*') ? 'Star note detected — verify BEP run rarity.' : `FRB district ${frnMatch[1]} serial.`,
        },
      ],
    };
  }

  return { matched: false, confidence: 0, stage: 'NONE', candidate: null, spotChecks: [] };
}

const KNOWN_US_MINTS = new Set(['', 'P', 'D', 'S', 'O', 'CC', 'C', 'W']);
const UNMARKED_MINT_TOKENS = new Set(['', 'PLAIN', 'NONE', 'NO MINT MARK']);
const DESIGN_QUALIFIERS: Array<[string, string[]]> = [
  ['vdb', ['vdb', 'v.d.b.']],
  ['type_2', ['type 2', 'type ii', 't2']],
  ['type_1', ['type 1', 'type i', 't1']],
  ['small_date', ['small date']],
  ['large_date', ['large date']],
  ['proof', ['proof', 'pf', 'pr']],
  ['silver', ['silver']],
  ['clad', ['clad']],
  ['steel', ['steel']],
  ['copper', ['copper', 'bronze']],
  ['zinc', ['zinc']],
];

function normWords(val: unknown): string {
  return String(val ?? '').trim().toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
}

export function normalizeMintMark(mint: unknown): string {
  const mm = String(mint ?? '').trim().toUpperCase();
  return UNMARKED_MINT_TOKENS.has(mm) ? '' : mm;
}

export function isUnmarkedPhiladelphiaEra(series: string, year: number): boolean {
  const s = normWords(series);
  if (!s) return false;
  if (
    s.includes('silver eagle') ||
    s.includes('gold eagle') ||
    s.includes('platinum eagle') ||
    s.includes('palladium eagle') ||
    s.includes('gold buffalo') ||
    s.includes('american eagle')
  ) {
    return false;
  }
  if (s.includes('cent') || s.includes('penny')) return year !== 2017;
  if (s.includes('nickel') || s.includes('5 cent')) return year <= 1942 || (year >= 1946 && year <= 1979);
  if (
    s.includes('susan b anthony') ||
    s.includes('sba') ||
    s.includes('sacagawea') ||
    s.includes('native american') ||
    s.includes('presidential') ||
    s.includes('innovation')
  ) {
    return false;
  }
  if (
    s.includes('dime') ||
    s.includes('quarter') ||
    s.includes('half') ||
    s.includes('mercury') ||
    s.includes('roosevelt') ||
    s.includes('standing liberty') ||
    s.includes('washington') ||
    s.includes('wisconsin') ||
    s.includes('franklin') ||
    s.includes('kennedy')
  ) {
    return year <= 1979;
  }
  if (s.includes('morgan') || s.includes('peace') || s.includes('trade dollar') || s.includes('dollar')) {
    return year <= 1978;
  }
  if (s.includes('eagle')) return year <= 1933;
  return false;
}

export function varietyMintMatches(
  rowMint: unknown,
  detectedMint: string,
  series = '',
  year: number | null = null,
): boolean {
  const raw = String(rowMint ?? '').trim().toUpperCase();
  const cm = normalizeMintMark(detectedMint);
  if (raw === 'ANY' || raw === 'ALL') return true;
  const tokensRaw = raw.split(/[/,;\s]+/).map((t) => t.trim()).filter(Boolean);
  if (tokensRaw.length === 0 || UNMARKED_MINT_TOKENS.has(raw)) {
    if (cm === '') return true;
    return cm === 'P' && year != null && isUnmarkedPhiladelphiaEra(series, year);
  }
  const tokens = new Set(tokensRaw.map(normalizeMintMark));
  if (tokens.has('ANY') || tokens.has('ALL') || tokens.has(cm)) return true;
  if (year != null && isUnmarkedPhiladelphiaEra(series, year)) {
    if (cm === '' && tokens.has('P')) return true;
    if (cm === 'P' && tokens.has('')) return true;
  }
  return false;
}

function extractQualifiers(text: string): Set<string> {
  const low = normWords(text);
  const found = new Set<string>();
  for (const [canon, aliases] of DESIGN_QUALIFIERS) {
    if (aliases.some((a) => new RegExp(`\\b${a.replace(/\./g, '\\.')}\\b`).test(low))) {
      found.add(canon);
    }
  }
  return found;
}

function resolveCoinCandidates(
  candidates: Array<Record<string, unknown>>,
  title: string,
): Record<string, unknown> | null {
  if (!candidates.length) return null;
  let pool = candidates;
  if (pool.length > 1) {
    const qQuals = extractQualifiers(title);
    if (qQuals.size > 0) {
      const narrowed = pool.filter((r) => {
        const rQuals = extractQualifiers(`${r.series_name ?? ''} ${r.variety ?? ''} ${r.mint_mark ?? ''}`);
        return [...qQuals].every((q) => rQuals.has(q));
      });
      if (narrowed.length === 1) return narrowed[0];
      if (narrowed.length > 0) pool = narrowed;
    }
    const sigs = new Set(
      pool.map((r) =>
        JSON.stringify([
          r.original_mintage ?? null,
          r.survival_estimate_total ?? null,
          r.survival_estimate_ms ?? null,
          r.key_date_tier ?? null,
        ]),
      ),
    );
    if (sigs.size > 1) return null;
  }
  return [...pool].sort((a, b) =>
    String(a.variety ?? a.ref_key ?? '').localeCompare(String(b.variety ?? b.ref_key ?? '')),
  )[0];
}

export function lookupCoinMasterStrict(
  rows: Array<Record<string, unknown>>,
  query: { series?: string; title?: string; year?: string | number | null; mint_mark?: string | null },
): Record<string, unknown> | null {
  const yrMatch = String(query.year ?? query.title ?? '').match(/\b(1[7-9]\d{2}|20[0-2]\d)\b/);
  if (!yrMatch) return null;
  const yi = Number(yrMatch[1]);
  const mm = normalizeMintMark(query.mint_mark);
  if (!KNOWN_US_MINTS.has(mm)) return null;

  const byKey = new Map<string, Array<Record<string, unknown>>>();
  const seriesWords = new Map<string, string>();
  for (const r of rows) {
    const rawSer = String(r.series_name ?? '').trim();
    const sKey = rawSer.toLowerCase().replace(/[^a-z0-9]/g, '');
    const yStr = String(r.year ?? '').trim();
    if (!sKey || !/^\d+$/.test(yStr)) continue;
    const rMm = normalizeMintMark(r.mint_mark);
    const key = `${sKey}|${Number(yStr)}|${rMm}`;
    const list = byKey.get(key) ?? [];
    list.push(r);
    byKey.set(key, list);
    if (!seriesWords.has(sKey)) seriesWords.set(sKey, normWords(rawSer));
  }

  const collect = (sKey: string, sWords: string) => {
    const hits = [...(byKey.get(`${sKey}|${yi}|${mm}`) ?? [])];
    if (mm === '' && isUnmarkedPhiladelphiaEra(sWords, yi)) {
      hits.push(...(byKey.get(`${sKey}|${yi}|P`) ?? []));
    } else if (mm === 'P' && isUnmarkedPhiladelphiaEra(sWords, yi)) {
      hits.push(...(byKey.get(`${sKey}|${yi}|`) ?? []));
    }
    return hits;
  };

  const qSer = String(query.series ?? '').trim().toLowerCase().replace(/[^a-z0-9]/g, '');
  if (qSer) {
    const sWords = seriesWords.get(qSer) ?? normWords(query.series);
    return resolveCoinCandidates(collect(qSer, sWords), String(query.title ?? ''));
  }
  const tWords = normWords(query.title);
  if (!tWords) return null;
  const matchedSeries: Array<Array<Record<string, unknown>>> = [];
  for (const [sKey, sWords] of seriesWords.entries()) {
    if (!sWords || !new RegExp(`\\b${sWords}\\b`).test(tWords)) continue;
    const hits = collect(sKey, sWords);
    if (hits.length) matchedSeries.push(hits);
  }
  if (matchedSeries.length !== 1) return null;
  return resolveCoinCandidates(matchedSeries[0], String(query.title ?? ''));
}

const CARD_BRANDS = ['topps chrome', 'panini prizm', 'topps', 'panini', 'donruss', 'bowman', 'upper deck'];
const FRANCHISE_ALIASES: Record<string, string> = {
  pokemon: 'POKEMON',
  mtg: 'MTG',
  magic: 'MTG',
  yugioh: 'YUGIOH',
  nfl: 'FOOTBALL',
  football: 'FOOTBALL',
  mlb: 'BASEBALL',
  baseball: 'BASEBALL',
  nba: 'BASKETBALL',
  basketball: 'BASKETBALL',
};

function detectBrand(text: string): string {
  const low = normWords(text);
  return CARD_BRANDS.find((b) => new RegExp(`\\b${b}\\b`).test(low)) ?? '';
}

function detectFranchise(text: string): string {
  const low = normWords(text);
  for (const [alias, canon] of Object.entries(FRANCHISE_ALIASES)) {
    if (new RegExp(`\\b${alias}\\b`).test(low)) return canon;
  }
  return '';
}

export function matchCardStrict(
  candidates: Array<Record<string, unknown>>,
  query: {
    card_game?: string;
    set_code?: string;
    set_name?: string;
    card_number?: string;
    year?: string | number | null;
    brand?: string;
    query_text?: string;
  },
): Record<string, unknown> | null {
  const qText = String(query.query_text ?? '').trim();
  const qGame = String(query.card_game ?? '').trim().toUpperCase() || detectFranchise(qText);
  const qSc = String(query.set_code ?? '').trim().toLowerCase();
  const qSn = normWords(query.set_name);
  const qNum =
    String(query.card_number ?? '').trim().toLowerCase() ||
    (qText.match(/#\s*([A-Za-z0-9-]+)/)?.[1]?.toLowerCase() ?? '');
  const qYearMatch = String(query.year ?? qText).match(/\b(19\d{2}|20[0-3]\d)\b/);
  const qYear = qYearMatch ? Number(qYearMatch[1]) : null;
  const qBrand = detectBrand(query.brand ?? '') || detectBrand(query.set_name ?? '') || detectBrand(qText);

  if (qSc && qNum) {
    const hits = candidates.filter((c) => {
      if (String(c.set_code ?? '').trim().toLowerCase() !== qSc) return false;
      if (String(c.card_number ?? '').trim().toLowerCase() !== qNum) return false;
      if (String(c.card_number ?? '').trim().toLowerCase() === 'set_index') return false;
      const cGame = String(c.card_game ?? '').trim().toUpperCase();
      if (qGame && cGame && cGame !== qGame) return false;
      const cy = String(c.release_year ?? c.year ?? '').match(/\b(19\d{2}|20[0-3]\d)\b/);
      if (qYear != null && cy && Number(cy[1]) !== qYear) return false;
      const cb = detectBrand(`${c.set_name ?? ''} ${c.brand ?? ''}`);
      if (qBrand && cb && cb !== qBrand) return false;
      return true;
    });
    return hits.length === 1 ? hits[0] : null;
  }

  const qWords = normWords(qText);
  if (!qWords) return null;
  const hits = candidates.filter((c) => {
    if (String(c.card_number ?? '').trim().toLowerCase() === 'set_index') return false;
    const cName = normWords(c.card_name);
    if (!cName || !new RegExp(`\\b${cName}\\b`).test(qWords)) return false;
    const cGame = String(c.card_game ?? '').trim().toUpperCase();
    if (qGame && cGame && cGame !== qGame) return false;
    let corroborated = 0;
    let conflict = false;
    const cy = String(c.release_year ?? c.year ?? '').match(/\b(19\d{2}|20[0-3]\d)\b/);
    if (qYear != null && cy) {
      if (qYear === Number(cy[1])) corroborated += 1;
      else conflict = true;
    }
    const cb = detectBrand(`${c.set_name ?? ''} ${c.brand ?? ''}`);
    if (qBrand && cb) {
      if (qBrand === cb) corroborated += 1;
      else conflict = true;
    }
    const cSc = String(c.set_code ?? '').trim().toLowerCase();
    const cSn = normWords(c.set_name);
    if (qSc && cSc) {
      if (qSc === cSc) corroborated += 1;
      else conflict = true;
    } else if (qSn && cSn) {
      if (qSn === cSn) corroborated += 1;
      else conflict = true;
    } else if (cSn && new RegExp(`\\b${cSn}\\b`).test(qWords)) {
      corroborated += 1;
    }
    const cNum = String(c.card_number ?? '').trim().toLowerCase();
    if (qNum && cNum) {
      if (qNum === cNum) corroborated += 1;
      else conflict = true;
    }
    return !conflict && corroborated >= 2;
  });
  return hits.length === 1 ? hits[0] : null;
}

const FRB_NUM_TO_LETTER: Record<string, string> = {
  '1': 'A', '2': 'B', '3': 'C', '4': 'D', '5': 'E', '6': 'F',
  '7': 'G', '8': 'H', '9': 'I', '10': 'J', '11': 'K', '12': 'L',
};

function normStarSeries(val: unknown): string {
  return String(val ?? '').trim().toUpperCase().replace(/[\s-]+/g, '');
}

function normStarDenom(val: unknown): number | null {
  const cleaned = String(val ?? '').trim().toUpperCase().replace(/[$,]/g, '').replace(/\s*DOLLARS?$/, '').trim();
  if (!cleaned) return null;
  const n = Number(cleaned);
  return Number.isFinite(n) && n > 0 ? n : null;
}

function normFrbDistrict(val: unknown): string {
  const raw = String(val ?? '').trim().toUpperCase();
  if (!raw) return '';
  if (raw in FRB_NUM_TO_LETTER) return FRB_NUM_TO_LETTER[raw];
  const m = raw.match(/^([A-L])(?:1[0-2]|[1-9])?$/);
  return m ? m[1] : raw;
}

export function lookupStarNoteRunStrict(
  rows: Array<Record<string, unknown>>,
  query: { series?: string; denomination?: string; frb_district?: string; serial_num?: number | null; block?: string },
): Record<string, unknown> | null {
  if (query.serial_num == null || query.serial_num <= 0) return null;
  const tSeries = normStarSeries(query.series);
  const tDenom = normStarDenom(query.denomination);
  if (!tSeries || tDenom == null) return null;
  const tDist = normFrbDistrict(query.frb_district);
  const tBlock = String(query.block ?? '').trim().toUpperCase().replace(/[\s*]+/g, '');

  const hits = rows.filter((r) => {
    const start = Number(r.serial_range_start ?? 0);
    const end = Number(r.serial_range_end ?? 0);
    if (!(start <= query.serial_num! && query.serial_num! <= end)) return false;
    if (normStarSeries(r.series) !== tSeries) return false;
    if (normStarDenom(r.denomination) !== tDenom) return false;
    const rDist = normFrbDistrict(r.frb_district);
    if (rDist && (!tDist || rDist !== tDist)) return false;
    const rBlock = String((r.extra_specs as Record<string, unknown> | undefined)?.block ?? r.block ?? '')
      .trim()
      .toUpperCase()
      .replace(/[\s*]+/g, '');
    if (rBlock && rBlock !== tBlock) return false;
    return true;
  });
  return hits.length === 1 ? hits[0] : null;
}

export function detectBanknoteCatalogQuery(
  catalogNumber = '',
  ocrText = '',
): { system: 'pick' | 'friedberg' | null; key: string } {
  const raw = catalogNumber.trim().toUpperCase();
  if (raw) {
    const mp = raw.match(/^(?:PICK|P)[.\s#-]*(\d{1,5}[A-Z]?)$/);
    if (mp) return { system: 'pick', key: `P${mp[1]}` };
    const mf = raw.match(/^(?:FRIEDBERG|FR)[.\s#-]*(\d{1,5}[A-Z]?)$/);
    if (mf) return { system: 'friedberg', key: `FR${mf[1]}` };
    return { system: null, key: '' };
  }
  const upper = ocrText.toUpperCase();
  const mf = upper.match(/\b(?:FRIEDBERG|FR)[.\s#-]*(\d{1,5}[A-Z]?)\b/);
  if (mf) return { system: 'friedberg', key: `FR${mf[1]}` };
  const mp = upper.match(/\b(?:PICK|P)[.\s#-]*(\d{1,5}[A-Z]?)\b/);
  if (mp) return { system: 'pick', key: `P${mp[1]}` };
  return { system: null, key: '' };
}
