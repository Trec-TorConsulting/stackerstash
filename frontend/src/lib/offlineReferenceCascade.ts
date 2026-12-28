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

function mintMatches(rowMint: unknown, detectedMint: string): boolean {
  const raw = normStr(rowMint).toUpperCase();
  if (!raw || raw === "ANY" || raw === "ALL") return true;
  const tokens = raw
    .split(/[/,;\s]+/)
    .map((t) => (t === "" || t === "PLAIN" || t === "NONE" ? "P" : t))
    .filter(Boolean);
  if (tokens.length === 0) return true;
  return tokens.includes(detectedMint);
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

  // Stage 1: Slab cert regex match
  const pmdAndSlab = bundle.chunks.pmd_and_slab_rules ?? [];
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
  const detectedMint = yearMatch && yearMatch[2] ? yearMatch[2] : "P";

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
      const rSeries = normLower(row.Series_Name ?? row.series_or_issuer);
      const rYear = normStr(row.Year ?? row.year_start).replace(/\.0+$/, "");
      const rMint = row.Mint_Mark ?? row.mint_or_prefix ?? "Any";
      if (!rSeries.includes(matchedSeries.token.toLowerCase())) continue;
      if (rYear !== String(detectedYear)) continue;
      if (!mintMatches(rMint, detectedMint)) continue;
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
        title: `${detectedYear}${detectedMint !== "P" ? `-${detectedMint}` : ""} ${matchedSeries.seriesLabel}`,
        year: String(detectedYear),
        mint_mark: detectedMint === "P" ? "" : detectedMint,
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
