/**
 * Offline-first deterministic reference cascade & SHA-256-verified IndexedDB bundle sync.
 * Queries the compiled 15-sheet static knowledge bundle locally before falling back to Vision AI.
 */

import { api, type OfflineReferenceManifest, type SpotCheckItem } from "./api";

export interface OfflineCorpusBundle {
  version: string;
  chunks: Record<string, Array<Record<string, unknown>>>;
}

export interface LocalCascadeResult {
  matched: boolean;
  confidence: number;
  stage:
    | "SLAB_CERT"
    | "BANKNOTE"
    | "FRACTIONAL_OR_BULLION"
    | "US_COIN_SERIES"
    | "NONE";
  candidate: Record<string, unknown> | null;
  spotChecks: SpotCheckItem[];
  pmdAlerts: string[];
  setMatches: Array<{ set_id: string; set_name: string }>;
  fallbackToVisionAi: boolean;
}

export const OFFLINE_CORPUS_DB_NAME = "stackerstash-offline-corpus";
const IDB_NAME = OFFLINE_CORPUS_DB_NAME;
const IDB_STORE = "bundle";
const IDB_VERSION = 1;

export const OFFLINE_PREFS_KEYS = {
  ASK_BEFORE_BYOK_ESCALATION: "stackerstash_ask_before_byok_escalation",
  ENABLE_OFFLINE_WASM_OCR: "stackerstash_enable_offline_wasm_ocr",
} as const;

function openCorpusDb(): Promise<IDBDatabase | null> {
  if (typeof indexedDB === "undefined") return Promise.resolve(null);
  return new Promise((resolve) => {
    const req = indexedDB.open(IDB_NAME, IDB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(IDB_STORE)) {
        db.createObjectStore(IDB_STORE);
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => resolve(null);
  });
}

async function idbGet<T>(db: IDBDatabase, key: string): Promise<T | undefined> {
  return new Promise((resolve) => {
    const tx = db.transaction(IDB_STORE, "readonly");
    const req = tx.objectStore(IDB_STORE).get(key);
    req.onsuccess = () => resolve(req.result as T | undefined);
    req.onerror = () => resolve(undefined);
  });
}

async function idbSet<T>(db: IDBDatabase, key: string, value: T): Promise<void> {
  return new Promise((resolve) => {
    const tx = db.transaction(IDB_STORE, "readwrite");
    tx.objectStore(IDB_STORE).put(value, key);
    tx.oncomplete = () => resolve();
    tx.onerror = () => resolve();
  });
}

export function applyCorpusDeltaRows(
  current: Array<Record<string, unknown>>,
  upserts: Array<Record<string, unknown>>,
  deletes: string[],
  keyField = "id",
): Array<Record<string, unknown>> {
  const delSet = new Set(deletes.map(String));
  const map = new Map<string, Record<string, unknown>>();
  for (const row of current) {
    const k = String(row[keyField] ?? row["ref_key"] ?? "");
    if (k && !delSet.has(k)) map.set(k, row);
  }
  for (const row of upserts) {
    const k = String(row[keyField] ?? row["ref_key"] ?? "");
    if (k) map.set(k, row);
  }
  return [...map.values()];
}

/**
 * Sync public non-PII corpus via /api/corpus/manifest.json (ETag/304 + delta patches + content-addressed chunks).
 * Falls back cleanly to legacy authenticated manifest if public route is unavailable.
 * Stored in isolated IndexedDB `stackerstash-offline-corpus` so logout/401 user vault purges preserve it.
 */
export async function syncOfflineReferenceBundle(): Promise<OfflineCorpusBundle | null> {
  let remoteManifest: OfflineReferenceManifest;
  let usedPublic = false;
  try {
    const res = await fetch("/api/corpus/manifest.json", { credentials: "omit" });
    if (res.ok) {
      remoteManifest = (await res.json()) as OfflineReferenceManifest;
      usedPublic = true;
    } else {
      remoteManifest = await api.getOfflineReferenceManifest();
    }
  } catch {
    remoteManifest = await api.getOfflineReferenceManifest();
  }

  const db = await openCorpusDb();
  const cachedManifest = db ? await idbGet<OfflineReferenceManifest>(db, "manifest") : undefined;
  const chunks: Record<string, Array<Record<string, unknown>>> = {};

  // Attempt incremental delta patch first when upgrading across known versions
  if (
    usedPublic &&
    db &&
    cachedManifest?.version &&
    cachedManifest.version !== remoteManifest.version
  ) {
    try {
      const deltaRes = await fetch(
        `/api/corpus/deltas/${encodeURIComponent(cachedManifest.version)}..${encodeURIComponent(remoteManifest.version)}.json`,
        { credentials: "omit" },
      );
      if (deltaRes.ok) {
        const delta = (await deltaRes.json()) as {
          upserts?: Record<string, Array<Record<string, unknown>>>;
          deletes?: Record<string, string[]>;
        };
        if (delta && typeof delta === "object") {
          for (const [name, meta] of Object.entries(remoteManifest.chunks)) {
            const localRows = (await idbGet<Array<Record<string, unknown>>>(db, `chunk:${name}`)) ?? [];
            const up = delta.upserts?.[name] ?? [];
            const del = delta.deletes?.[name] ?? [];
            const patched = up.length || del.length ? applyCorpusDeltaRows(localRows, up, del) : localRows;
            if (patched.length > 0 || (meta as { row_count?: number }).row_count === 0) {
              chunks[name] = patched;
              await idbSet(db, `chunk:${name}`, patched);
            }
          }
          await idbSet(db, "manifest", remoteManifest);
          return { version: remoteManifest.version, chunks };
        }
      }
    } catch {
      // Fall through cleanly to content-addressed chunk sync
    }
  }

  for (const [name, meta] of Object.entries(remoteManifest.chunks)) {
    const unchanged = cachedManifest?.chunks?.[name]?.sha256 === meta.sha256;
    if (unchanged && db) {
      const localRows = await idbGet<Array<Record<string, unknown>>>(db, `chunk:${name}`);
      if (Array.isArray(localRows)) {
        chunks[name] = localRows;
        continue;
      }
    }
    const chunkUrl = (meta as { url?: string }).url;
    let fetched: Array<Record<string, unknown>>;
    if (usedPublic && chunkUrl) {
      const chunkRes = await fetch(chunkUrl, { credentials: "omit" });
      fetched = chunkRes.ok ? ((await chunkRes.json()) as Array<Record<string, unknown>>) : await api.getOfflineReferenceChunk(name);
    } else {
      fetched = await api.getOfflineReferenceChunk(name);
    }
    chunks[name] = fetched;
    if (db) {
      await idbSet(db, `chunk:${name}`, fetched);
    }
  }

  if (db) {
    await idbSet(db, "manifest", remoteManifest);
  }
  return { version: remoteManifest.version, chunks };
}

function normStr(val: unknown): string {
  return String(val ?? "").trim();
}

function normLower(val: unknown): string {
  return normStr(val).toLowerCase();
}

const KNOWN_US_MINTS = new Set(["", "P", "D", "S", "O", "CC", "C", "W"]);
const UNMARKED_MINT_TOKENS = new Set(["", "PLAIN", "NONE", "NO MINT MARK"]);
const DESIGN_QUALIFIERS: Array<[string, string[]]> = [
  ["vdb", ["vdb", "v.d.b."]],
  ["type_2", ["type 2", "type ii", "t2"]],
  ["type_1", ["type 1", "type i", "t1"]],
  ["small_date", ["small date"]],
  ["large_date", ["large date"]],
  ["proof", ["proof", "pf", "pr"]],
  ["silver", ["silver"]],
  ["clad", ["clad"]],
  ["steel", ["steel"]],
  ["copper", ["copper", "bronze"]],
  ["zinc", ["zinc"]],
];

export function normWords(val: unknown): string {
  return normStr(val).toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
}

export function normalizeMintMark(mint: unknown): string {
  const mm = normStr(mint).toUpperCase();
  return UNMARKED_MINT_TOKENS.has(mm) ? "" : mm;
}

export function isUnmarkedPhiladelphiaEra(series: string, year: number): boolean {
  const s = normWords(series);
  if (!s) return false;
  if (
    s.includes("silver eagle") ||
    s.includes("gold eagle") ||
    s.includes("platinum eagle") ||
    s.includes("palladium eagle") ||
    s.includes("gold buffalo") ||
    s.includes("american eagle")
  ) {
    return false;
  }
  if (s.includes("cent") || s.includes("penny")) return year !== 2017;
  if (s.includes("nickel") || s.includes("5 cent")) return year <= 1942 || (year >= 1946 && year <= 1979);
  if (
    s.includes("susan b anthony") ||
    s.includes("sba") ||
    s.includes("sacagawea") ||
    s.includes("native american") ||
    s.includes("presidential") ||
    s.includes("innovation")
  ) {
    return false;
  }
  if (
    s.includes("dime") ||
    s.includes("quarter") ||
    s.includes("half") ||
    s.includes("mercury") ||
    s.includes("roosevelt") ||
    s.includes("standing liberty") ||
    s.includes("washington") ||
    s.includes("wisconsin") ||
    s.includes("franklin") ||
    s.includes("kennedy")
  ) {
    return year <= 1979;
  }
  if (s.includes("morgan") || s.includes("peace") || s.includes("trade dollar") || s.includes("dollar")) {
    return year <= 1978;
  }
  if (s.includes("eagle")) return year <= 1933;
  return false;
}

export function varietyMintMatches(
  rowMint: unknown,
  detectedMint: string,
  series = "",
  year: number | null = null,
): boolean {
  const raw = normStr(rowMint).toUpperCase();
  const cm = normalizeMintMark(detectedMint);
  if (raw === "ANY" || raw === "ALL") return true;
  const tokensRaw = raw.split(/[/,;\s]+/).map((t) => t.trim()).filter(Boolean);
  if (tokensRaw.length === 0 || UNMARKED_MINT_TOKENS.has(raw)) {
    if (cm === "") return true;
    return cm === "P" && year != null && isUnmarkedPhiladelphiaEra(series, year);
  }
  const tokens = new Set(tokensRaw.map(normalizeMintMark));
  if (tokens.has("ANY") || tokens.has("ALL") || tokens.has(cm)) return true;
  if (year != null && isUnmarkedPhiladelphiaEra(series, year)) {
    if (cm === "" && tokens.has("P")) return true;
    if (cm === "P" && tokens.has("")) return true;
  }
  return false;
}

function extractQualifiers(text: string): Set<string> {
  const low = normWords(text);
  const found = new Set<string>();
  for (const [canon, aliases] of DESIGN_QUALIFIERS) {
    if (aliases.some((a) => new RegExp(`\\b${a.replace(/\./g, "\\.")}\\b`).test(low))) {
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
        const rQuals = extractQualifiers(`${r.series_name ?? ""} ${r.variety ?? ""} ${r.mint_mark ?? ""}`);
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
    String(a.variety ?? a.ref_key ?? "").localeCompare(String(b.variety ?? b.ref_key ?? "")),
  )[0];
}

export function lookupCoinMasterStrict(
  rows: Array<Record<string, unknown>>,
  query: { series?: string; title?: string; year?: string | number | null; mint_mark?: string | null },
): Record<string, unknown> | null {
  const yrMatch = String(query.year ?? query.title ?? "").match(/\b(1[7-9]\d{2}|20[0-2]\d)\b/);
  if (!yrMatch) return null;
  const yi = Number(yrMatch[1]);
  const mm = normalizeMintMark(query.mint_mark);
  if (!KNOWN_US_MINTS.has(mm)) return null;

  const byKey = new Map<string, Array<Record<string, unknown>>>();
  const seriesWords = new Map<string, string>();
  for (const r of rows) {
    const rawSer = normStr(r.series_name);
    const sKey = rawSer.toLowerCase().replace(/[^a-z0-9]/g, "");
    const yStr = normStr(r.year);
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
    if (mm === "" && isUnmarkedPhiladelphiaEra(sWords, yi)) {
      hits.push(...(byKey.get(`${sKey}|${yi}|P`) ?? []));
    } else if (mm === "P" && isUnmarkedPhiladelphiaEra(sWords, yi)) {
      hits.push(...(byKey.get(`${sKey}|${yi}|`) ?? []));
    }
    return hits;
  };

  const qSer = normStr(query.series).toLowerCase().replace(/[^a-z0-9]/g, "");
  if (qSer) {
    const sWords = seriesWords.get(qSer) ?? normWords(query.series);
    return resolveCoinCandidates(collect(qSer, sWords), normStr(query.title));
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
  return resolveCoinCandidates(matchedSeries[0], normStr(query.title));
}

const CARD_BRANDS = ["topps chrome", "panini prizm", "topps", "panini", "donruss", "bowman", "upper deck"];
const FRANCHISE_ALIASES: Record<string, string> = {
  pokemon: "POKEMON",
  mtg: "MTG",
  magic: "MTG",
  yugioh: "YUGIOH",
  nfl: "FOOTBALL",
  football: "FOOTBALL",
  mlb: "BASEBALL",
  baseball: "BASEBALL",
  nba: "BASKETBALL",
  basketball: "BASKETBALL",
};

function detectBrand(text: string): string {
  const low = normWords(text);
  return CARD_BRANDS.find((b) => new RegExp(`\\b${b}\\b`).test(low)) ?? "";
}

function detectFranchise(text: string): string {
  const low = normWords(text);
  for (const [alias, canon] of Object.entries(FRANCHISE_ALIASES)) {
    if (new RegExp(`\\b${alias}\\b`).test(low)) return canon;
  }
  return "";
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
  const qText = normStr(query.query_text);
  const qGame = normStr(query.card_game).toUpperCase() || detectFranchise(qText);
  const qSc = normLower(query.set_code);
  const qSn = normWords(query.set_name);
  const qNum =
    normLower(query.card_number) || (qText.match(/#\s*([A-Za-z0-9-]+)/)?.[1]?.toLowerCase() ?? "");
  const qYearMatch = String(query.year ?? qText).match(/\b(19\d{2}|20[0-3]\d)\b/);
  const qYear = qYearMatch ? Number(qYearMatch[1]) : null;
  const qBrand = detectBrand(query.brand ?? "") || detectBrand(query.set_name ?? "") || detectBrand(qText);

  if (qSc && qNum) {
    const hits = candidates.filter((c) => {
      if (normLower(c.set_code) !== qSc || normLower(c.card_number) !== qNum) return false;
      if (normLower(c.card_number) === "set_index") return false;
      const cGame = normStr(c.card_game).toUpperCase();
      if (qGame && cGame && cGame !== qGame) return false;
      const cy = String(c.release_year ?? c.year ?? "").match(/\b(19\d{2}|20[0-3]\d)\b/);
      if (qYear != null && cy && Number(cy[1]) !== qYear) return false;
      const cb = detectBrand(`${c.set_name ?? ""} ${c.brand ?? ""}`);
      if (qBrand && cb && cb !== qBrand) return false;
      return true;
    });
    return hits.length === 1 ? hits[0] : null;
  }

  const qWords = normWords(qText);
  if (!qWords) return null;
  const hits = candidates.filter((c) => {
    if (normLower(c.card_number) === "set_index") return false;
    const cName = normWords(c.card_name);
    if (!cName || !new RegExp(`\\b${cName}\\b`).test(qWords)) return false;
    const cGame = normStr(c.card_game).toUpperCase();
    if (qGame && cGame && cGame !== qGame) return false;
    let corroborated = 0;
    let conflict = false;
    const cy = String(c.release_year ?? c.year ?? "").match(/\b(19\d{2}|20[0-3]\d)\b/);
    if (qYear != null && cy) {
      if (qYear === Number(cy[1])) corroborated += 1;
      else conflict = true;
    }
    const cb = detectBrand(`${c.set_name ?? ""} ${c.brand ?? ""}`);
    if (qBrand && cb) {
      if (qBrand === cb) corroborated += 1;
      else conflict = true;
    }
    const cSc = normLower(c.set_code);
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
    const cNum = normLower(c.card_number);
    if (qNum && cNum) {
      if (qNum === cNum) corroborated += 1;
      else conflict = true;
    }
    return !conflict && corroborated >= 2;
  });
  return hits.length === 1 ? hits[0] : null;
}

const FRB_NUM_TO_LETTER: Record<string, string> = {
  "1": "A", "2": "B", "3": "C", "4": "D", "5": "E", "6": "F",
  "7": "G", "8": "H", "9": "I", "10": "J", "11": "K", "12": "L",
};

function normStarSeries(val: unknown): string {
  return normStr(val).toUpperCase().replace(/[\s-]+/g, "");
}

function normStarDenom(val: unknown): number | null {
  const cleaned = normStr(val).toUpperCase().replace(/[$,]/g, "").replace(/\s*DOLLARS?$/, "").trim();
  if (!cleaned) return null;
  const n = Number(cleaned);
  return Number.isFinite(n) && n > 0 ? n : null;
}

function normFrbDistrict(val: unknown): string {
  const raw = normStr(val).toUpperCase();
  if (!raw) return "";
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
  const tBlock = normStr(query.block).toUpperCase().replace(/[\s*]+/g, "");

  const hits = rows.filter((r) => {
    const start = Number(r.serial_range_start ?? 0);
    const end = Number(r.serial_range_end ?? 0);
    if (!(start <= query.serial_num! && query.serial_num! <= end)) return false;
    if (normStarSeries(r.series) !== tSeries) return false;
    if (normStarDenom(r.denomination) !== tDenom) return false;
    const rDist = normFrbDistrict(r.frb_district);
    if (rDist && (!tDist || rDist !== tDist)) return false;
    const rBlock = normStr((r.extra_specs as Record<string, unknown> | undefined)?.block ?? r.block)
      .toUpperCase()
      .replace(/[\s*]+/g, "");
    if (rBlock && rBlock !== tBlock) return false;
    return true;
  });
  return hits.length === 1 ? hits[0] : null;
}

export function detectBanknoteCatalogQuery(
  catalogNumber = "",
  ocrText = "",
): { system: "pick" | "friedberg" | null; key: string } {
  const raw = catalogNumber.trim().toUpperCase();
  if (raw) {
    const mp = raw.match(/^(?:PICK|P)[.\s#-]*(\d{1,5}[A-Z]?)$/);
    if (mp) return { system: "pick", key: `P${mp[1]}` };
    const mf = raw.match(/^(?:FRIEDBERG|FR)[.\s#-]*(\d{1,5}[A-Z]?)$/);
    if (mf) return { system: "friedberg", key: `FR${mf[1]}` };
    return { system: null, key: "" };
  }
  const upper = ocrText.toUpperCase();
  const mf = upper.match(/\b(?:FRIEDBERG|FR)[.\s#-]*(\d{1,5}[A-Z]?)\b/);
  if (mf) return { system: "friedberg", key: `FR${mf[1]}` };
  const mp = upper.match(/\b(?:PICK|P)[.\s#-]*(\d{1,5}[A-Z]?)\b/);
  if (mp) return { system: "pick", key: `P${mp[1]}` };
  return { system: null, key: "" };
}

/**
 * Pure, synchronous 6-stage deterministic cascade against compiled offline corpus chunks.
 */
export function runLocalReferenceCascade(
  ocrText: string,
  bundle: OfflineCorpusBundle
): LocalCascadeResult {
  const text = ocrText.trim();
  const upper = text.toUpperCase();
  const spotChecks: SpotCheckItem[] = [];
  const pmdAlerts: string[] = [];
  const setMatches: Array<{ set_id: string; set_name: string }> = [];

  if (!text) {
    return {
      matched: false,
      confidence: 0,
      stage: "NONE",
      candidate: null,
      spotChecks,
      pmdAlerts,
      setMatches,
      fallbackToVisionAi: true,
    };
  }

  // Stage 1: Slab cert regex match (reads real compiled slab_and_barcode_rules + legacy fallback)
  const pmdAndSlab = [
    ...(bundle.chunks.slab_and_barcode_rules ?? []),
    ...(bundle.chunks.pmd_rules ?? []),
    ...(bundle.chunks.pmd_and_slab_rules ?? []),
  ];
  // Stage 1a: PCGS composite spec.grade/cert — always extract post-slash cert digits only.
  const pcgsComposite = upper.match(/\b(\d{3,8})\.(\d{1,2})\/(\d{7,9})\b/);
  if (pcgsComposite && upper.includes("PCGS")) {
    return {
      matched: true,
      confidence: 0.94,
      stage: "SLAB_CERT",
      candidate: {
        category: "SLAB",
        grading_service: "PCGS",
        cert_number: pcgsComposite[3],
      },
      spotChecks: [
        {
          kind: "AUTHENTICITY",
          title: "PCGS Slab Cert Format",
          how_to_check: [`Matched PCGS cert ${pcgsComposite[3]}`],
          priority: 2,
        },
      ],
      pmdAlerts,
      setMatches,
      fallbackToVisionAi: false,
    };
  }

  for (const row of pmdAndSlab) {
    if (normLower(row.table_type) !== "slab_rule") continue;
    const issuer = normStr(row.series_or_issuer).toUpperCase();
    const pattern = normStr(row.attribution_code);
    if (issuer && upper.includes(issuer) && pattern) {
      try {
        const re = new RegExp(pattern.replace(/^\^/, "").replace(/\$$/, ""));
        const m = upper.match(re);
        if (m) {
          return {
            matched: true,
            confidence: 0.92,
            stage: "SLAB_CERT",
            candidate: {
              category: "SLAB",
              grading_service: issuer,
              cert_number: m[0],
            },
            spotChecks: [
              {
                kind: "AUTHENTICITY",
                title: `${issuer} Slab Cert Format`,
                how_to_check: [normStr(row.diagnostic_prompt_or_rule) || `Matched ${issuer} cert ${m[0]}`],
                priority: 2,
              },
            ],
            pmdAlerts,
            setMatches,
            fallbackToVisionAi: false,
          };
        }
      } catch {
        // Ignore invalid regex defensively
      }
    }
  }

  // Stage 2: Banknote serial/district/seal rule match
  const banknotes = bundle.chunks.banknotes ?? [];
  const frnSerialMatch = upper.match(/\b([A-L])\s*(\d{8})\s*([A-Z*])\b/);
  if (frnSerialMatch || upper.includes("FEDERAL RESERVE NOTE") || upper.includes("GOLDBACK")) {
    const isGoldback = upper.includes("GOLDBACK");
    const matchedRule = banknotes.find((r) => {
      const ntype = normStr(r.note_or_series_type).toUpperCase();
      return isGoldback ? ntype.includes("GOLDBACK") : ntype.includes("FEDERAL RESERVE NOTE");
    });
    if (matchedRule) {
      const checks: string[] = [
        normStr(matchedRule.district_or_code_rules),
        normStr(matchedRule.fancy_serial_or_rarity_rules),
        normStr(matchedRule.local_id_guardrails),
      ].filter(Boolean);
      if (checks.length) {
        spotChecks.push({
          kind: "NOTE",
          title: normStr(matchedRule.note_or_series_type) || "Banknote Rule",
          how_to_check: checks,
          priority: 4,
        });
      }
      return {
        matched: true,
        confidence: isGoldback ? 0.88 : 0.85,
        stage: "BANKNOTE",
        candidate: {
          category: "PAPER",
          serial_number: frnSerialMatch ? `${frnSerialMatch[1]}${frnSerialMatch[2]}${frnSerialMatch[3]}` : "",
          title: isGoldback ? "Goldback Note" : "Federal Reserve Note",
        },
        spotChecks,
        pmdAlerts,
        setMatches,
        fallbackToVisionAi: !isGoldback,
      };
    }
  }

  // Stage 3: Fractional cards (grain vs gram) & bullion refiners
  const fracRows = bundle.chunks.fractional_cards ?? [];
  for (const row of fracRows) {
    if (normStr(row.category) === "OCR_Conversion_Guardrails") continue;
    const kws = normStr(row.ocr_keywords)
      .split(/[;,|]/)
      .map((k) => k.trim().toUpperCase())
      .filter((k) => k.length >= 4);
    const hits = kws.filter((k) => upper.includes(k)).length;
    if (hits >= 2 || (upper.includes("GRAIN") && kws.some((k) => k.includes("GRAIN") && upper.includes(k)))) {
      const unitType = normLower(row.unit_type);
      if (unitType.includes("grain")) {
        spotChecks.push({
          kind: "COMPOSITION",
          title: "Grain vs Gram Unit Guardrail",
          how_to_check: [
            "1 grain = 0.06479891 g = 1/480 troy oz (0.0020833 ozt).",
            `Labeled ${normStr(row.labeled_weight)} ${normStr(row.unit_type)} = ${normStr(row.exact_troy_oz)} ozt (${normStr(row.exact_grams)} g).`,
          ],
          priority: 2,
        });
      }
      return {
        matched: true,
        confidence: 0.88,
        stage: "FRACTIONAL_OR_BULLION",
        candidate: {
          category: /round/i.test(normStr(row.unit_type) + " " + upper) ? "ROUND" : /bar|ingot|card/i.test(normStr(row.unit_type) + " " + upper) ? "BAR" : "COIN",
          title: `${normStr(row.brand_or_issuer).replace(/_/g, " ")} ${normStr(row.labeled_weight)} ${normStr(row.unit_type)} ${normStr(row.metal)}`.trim(),
          weight_value: normStr(row.exact_troy_oz),
          weight_unit: "OZ_T",
          metal_type: normStr(row.metal).toUpperCase(),
        },
        spotChecks,
        pmdAlerts,
        setMatches,
        fallbackToVisionAi: false,
      };
    }
  }

  // Stage 4: U.S. Coin Series + Year + Mint + Varieties/Errors
  const yearMatch = upper.match(/\b(1[7-9]\d{2}|20[0-2]\d)(?:[-\s]([PDSW]|CC|O))?\b/);
  const detectedYear = yearMatch ? Number(yearMatch[1]) : null;
  const detectedMint = yearMatch && yearMatch[2] ? yearMatch[2] : "";

  const seriesKeywords: Array<{ token: string; seriesLabel: string }> = [
    { token: "WISCONSIN", seriesLabel: "Wisconsin" },
    { token: "KANSAS", seriesLabel: "Kansas" },
    { token: "MINNESOTA", seriesLabel: "Minnesota" },
    { token: "DELAWARE", seriesLabel: "Delaware" },
    { token: "LINCOLN", seriesLabel: "Lincoln Cent" },
    { token: "WHEAT", seriesLabel: "Lincoln Wheat Cent" },
    { token: "JEFFERSON", seriesLabel: "Jefferson Nickel" },
    { token: "BUFFALO", seriesLabel: "Buffalo Nickel" },
    { token: "MERCURY", seriesLabel: "Mercury Dime" },
    { token: "ROOSEVELT", seriesLabel: "Roosevelt Dime" },
    { token: "STANDING LIBERTY", seriesLabel: "Standing Liberty Quarter" },
    { token: "WASHINGTON", seriesLabel: "Washington Quarter" },
    { token: "WALKING LIBERTY", seriesLabel: "Walking Liberty Half Dollar" },
    { token: "FRANKLIN", seriesLabel: "Franklin Half Dollar" },
    { token: "KENNEDY", seriesLabel: "Kennedy Half Dollar" },
    { token: "MORGAN", seriesLabel: "Morgan Dollar" },
    { token: "PEACE", seriesLabel: "Peace Dollar" },
  ];
  const matchedSeries = seriesKeywords.find((s) => upper.includes(s.token));

  if (matchedSeries && detectedYear !== null) {
    // Transition checks
    if (matchedSeries.token === "LINCOLN" || matchedSeries.token === "WHEAT") {
      if (detectedYear === 1944) {
        spotChecks.push({
          kind: "COMPOSITION",
          title: "1944 Bronze vs Wrong-Planchet Steel Check",
          how_to_check: [
            "Test with a magnet and 0.01 g scale: genuine 1944 bronze is non-magnetic (3.11 g); rare 1944 steel is magnetic (2.70 g).",
          ],
          priority: 2,
        });
      } else if (detectedYear === 1943) {
        spotChecks.push({
          kind: "COMPOSITION",
          title: "1943 Wartime Steel vs Off-Metal Copper Check",
          how_to_check: [
            "Normal 1943 steel is magnetic (2.70 g); rare 1943 copper is non-magnetic (3.11 g).",
          ],
          priority: 2,
        });
      } else if (detectedYear === 1982) {
        spotChecks.push({
          kind: "COMPOSITION",
          title: "1982 Copper vs Zinc & Small/Large Date Check",
          how_to_check: [
            "Weigh on a 0.01 g scale: copper ~3.11 g vs zinc ~2.50 g. Check Small Date vs Large Date '2'.",
          ],
          priority: 2,
        });
      }
    }

    // Match compiled varieties_errors
    const varieties = bundle.chunks.varieties_errors ?? [];
    for (const row of varieties) {
      const rSeries = normStr(row.series_name ?? row.Series_Name ?? row.series_or_issuer);
      const rYear = normStr(row.year ?? row.Year ?? row.year_start).replace(/\.0+$/, "");
      const rMint = row.mint_mark ?? row.Mint_Mark ?? row.mint_or_prefix ?? "";
      if (!rSeries.toLowerCase().includes(matchedSeries.token.toLowerCase())) continue;
      if (rYear !== String(detectedYear)) continue;
      if (!varietyMintMatches(rMint, detectedMint, rSeries, detectedYear)) continue;
      const code = normStr(row.Catalog_Code ?? row.attribution_code);
      const title = normStr(row.Variety_or_Error_Title ?? row.variety_or_rule_title);
      const cp = normStr(row.Diagnostic_Checkpoint ?? row.diagnostic_prompt_or_rule);
      const markers = normStr(row.Distinguishing_Markers);
      const pmd = normStr(row.False_Alarm_PMD_Check);
      spotChecks.push({
        kind: "VARIETY",
        title: code && !title.includes(code) ? `${title} (${code})` : title,
        how_to_check: [cp, markers].filter(Boolean),
        pmd_check: pmd || undefined,
        priority: 1,
        error_type: normLower(row.Record_Type || "variety"),
        catalog_code: code || undefined,
      });
    }

    // Stage 5: PMD filters & counterfeit diagnostics
    for (const row of bundle.chunks.counterfeit_diagnostics ?? []) {
      const subj = normStr(row.subject_name);
      if (subj.toUpperCase().includes(matchedSeries.token) && subj.includes(String(detectedYear))) {
        spotChecks.push({
          kind: "AUTHENTICITY",
          title: `Authenticity: ${subj}`,
          how_to_check: [
            normStr(row.expected_weight_g) ? `Weight: ${normStr(row.expected_weight_g)} g ± ${normStr(row.weight_tolerance_g)} g` : "",
            normStr(row.genuine_die_markers),
          ].filter(Boolean),
          pmd_check: normStr(row.common_counterfeit_tells) || undefined,
          priority: 1,
        });
      }
    }
    // Stage 1a: PCGS composite spec.grade/cert — always extract post-slash cert digits only.
  const pcgsComposite = upper.match(/\b(\d{3,8})\.(\d{1,2})\/(\d{7,9})\b/);
  if (pcgsComposite && upper.includes("PCGS")) {
    return {
      matched: true,
      confidence: 0.94,
      stage: "SLAB_CERT",
      candidate: {
        category: "SLAB",
        grading_service: "PCGS",
        cert_number: pcgsComposite[3],
      },
      spotChecks: [
        {
          kind: "AUTHENTICITY",
          title: "PCGS Slab Cert Format",
          how_to_check: [`Matched PCGS cert ${pcgsComposite[3]}`],
          priority: 2,
        },
      ],
      pmdAlerts,
      setMatches,
      fallbackToVisionAi: false,
    };
  }

  for (const row of pmdAndSlab) {
      if (normLower(row.table_type) === "pmd_filter") {
        const rule = normStr(row.diagnostic_prompt_or_rule);
        if (rule) pmdAlerts.push(`${normStr(row.variety_or_rule_title)}: ${rule}`);
      }
    }

    // Stage 6: Collector set auto-assign match
    for (const setRow of bundle.chunks.collector_sets ?? []) {
      const setName = normStr(setRow.set_name);
      if (setName.toUpperCase().includes(matchedSeries.token)) {
        setMatches.push({ set_id: normStr(setRow.set_id), set_name: setName });
      }
    }

    spotChecks.sort((a, b) => a.priority - b.priority || a.title.localeCompare(b.title));

    return {
      matched: true,
      confidence: 0.86,
      stage: "US_COIN_SERIES",
      candidate: {
        category: "COIN",
        title: `${detectedYear}${detectedMint ? `-${detectedMint}` : ""} ${matchedSeries.seriesLabel}`,
        year: String(detectedYear),
        mint_mark: detectedMint,
        series: matchedSeries.seriesLabel,
      },
      spotChecks,
      pmdAlerts,
      setMatches,
      fallbackToVisionAi: false,
    };
  }

  return {
    matched: false,
    confidence: 0,
    stage: "NONE",
    candidate: null,
    spotChecks,
    pmdAlerts,
    setMatches,
    fallbackToVisionAi: true,
  };
}

/**
 * Load the cached offline IndexedDB corpus bundle without triggering network requests.
 */
export async function getCachedOfflineBundle(): Promise<OfflineCorpusBundle | null> {
  const db = await openCorpusDb();
  if (!db) return null;
  try {
    const manifest = (await idbGet<OfflineReferenceManifest>(db, "manifest")) ?? null;
    if (!manifest?.version || !manifest.chunks) return null;
    const chunks: Record<string, Array<Record<string, unknown>>> = {};
    for (const name of Object.keys(manifest.chunks)) {
      const data = await idbGet<Array<Record<string, unknown>>>(db, `chunk:${name}`);
      if (Array.isArray(data)) chunks[name] = data;
    }
    return { version: manifest.version, chunks };
  } catch {
    return null;
  }
}

export interface OfflineScanPrecheckResult extends LocalCascadeResult {
  offlineOnly: boolean;
}

/**
 * Run instant local corpus + installed TCG/Sports pack precheck prior to network Vision AI.
 * Fails open with matched=false when offline cache is empty.
 */
export async function runOfflineScanPrecheck(params: {
  queryText: string;
  barcodeHint?: string;
}): Promise<OfflineScanPrecheckResult> {
  const combined = `${params.barcodeHint || ""} ${params.queryText || ""}`.trim();
  const isOffline = typeof navigator !== "undefined" && navigator.onLine === false;
  if (!combined) {
    return {
      matched: false,
      confidence: 0,
      stage: "NONE",
      candidate: null,
      spotChecks: [],
      pmdAlerts: [],
      setMatches: [],
      fallbackToVisionAi: true,
      offlineOnly: isOffline,
    };
  }
  const bundle = await getCachedOfflineBundle();
  if (bundle) {
    const res = runLocalReferenceCascade(combined, bundle);
    if (res.matched) {
      return { ...res, offlineOnly: isOffline };
    }
  }
  // Check installed opt-in TCG/Sports packs via simple "<set_code> <number>" pattern
  try {
    const { lookupCardInInstalledPacks } = await import("./tcgPacks");
    const m = combined.match(/\b([A-Za-z0-9]{2,12})[\s#-]+(\d{1,5}[A-Za-z]?)\b/);
    if (m) {
      const card = lookupCardInInstalledPacks(m[1], m[2]);
      if (card) {
        return {
          matched: true,
          confidence: 0.9,
          stage: "US_COIN_SERIES",
          candidate: {
            category: "CARD",
            title: `${card.set_code.toUpperCase()} #${card.card_number} ${card.card_name}`,
            series: card.set_code.toUpperCase(),
          },
          spotChecks: [],
          pmdAlerts: [],
          setMatches: [],
          fallbackToVisionAi: false,
          offlineOnly: isOffline,
        };
      }
    }
  } catch {
    // Fail open when localStorage unavailable
  }
  return {
    matched: false,
    confidence: 0,
    stage: "NONE",
    candidate: null,
    spotChecks: [],
    pmdAlerts: [],
    setMatches: [],
    fallbackToVisionAi: true,
    offlineOnly: isOffline,
  };
}
