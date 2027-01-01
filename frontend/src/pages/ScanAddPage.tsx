import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Loader2,
  ScanLine,
  Sparkles,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useToast } from "../components/ToastProvider";
import { notifyWantListMatches } from "../lib/dealerApi";
import { PhotoCropRotateView } from "../components/PhotoCropRotateView";
import { GuidedCameraModal } from "../components/GuidedCameraModal";
import { Modal } from "../components/Modal";
import { ScanDestinationContainerBar } from "../components/scan/ScanDestinationContainerBar";
import { ScanPhotoSlots, type StagedPhoto } from "../components/scan/ScanPhotoSlots";
import { ScanDetailsForm, type ScanItemFormState } from "../components/scan/ScanDetailsForm";
import { normalizeExperienceMode, type ExperienceMode } from "../lib/experienceMode";
import {
  GEIGER_SERIAL_REQUIRED_MESSAGE,
  isGeigerSilverBar,
  normalizeSerialForCompare,
} from "../lib/geigerSerial";
import {
  api,
  isPlatformVisionQuotaError,
  isPlanLimitError,
  type ContainerNode,
  type SpotCheckItem,
  type UserWorkspace,
  type VisionCandidate,
} from "../lib/api";

const VISION_BYOK_PROVIDERS = new Set([
  "GEMINI",
  "OPENAI_API_KEY",
  "ANTHROPIC_API_KEY",
  "GROQ_API_KEY",
  "OPENROUTER_API_KEY",
  "OLLAMA_URL",
]);
import { useWorkspacePermissions } from "../lib/workspaceContext";
import {
  isAutoCropSupported,
  readAutoCropPreference,
  writeAutoCropPreference,
} from "../lib/autoCrop";
import { evaluateImageFileGlare } from "../lib/cameraMetrics";
import { mergeIdentifyFaces } from "../lib/identifyMerge";
import {
  extractBrowserOnboardOcr,
  isBrowserOnboardOcrAvailable,
} from "../lib/onboardOcr";
import type { JunkSilverIntakePreset } from "../lib/valuationView";
import {
  MAX_UPLOAD_FILE_BYTES,
  MAX_VISION_FILES,
  SUPPORTED_IMAGE_ACCEPT,
  convertHeicToJpegResult,
  isHeicFile,
  isSupportedImageFile,
  normalizeImageFileForUpload,
} from "../lib/imageUtils";
import {
  clearScanDraft,
  enqueueScanOutbox,
  saveScanDraft,
} from "../lib/offlineCache";
import { replayScanOutbox, type ExtendedScanOutboxEntry } from "../lib/scanOutboxReplay";

const IDENTIFIED_TEXT_FIELDS: (keyof VisionCandidate)[] = [
  "title",
  "country",
  "year",
  "mint_or_refiner",
  "denomination",
  "series",
  "cert_number",
  "grade",
  "slab_designation",
  "estimated_grade",
  "serial_number",
  "notes",
  "card_game",
  "set_name",
  "set_code",
  "card_number",
  "rarity",
  "card_finish",
  "card_edition",
  "raw_condition",
];

/** Return true when an identified Vision AI candidate carries meaningful item metadata. */
export function hasIdentifiedCandidateInfo(candidate: Partial<VisionCandidate>): boolean {
  if (
    IDENTIFIED_TEXT_FIELDS.some((key) => {
      const value = candidate[key];
      return typeof value === "string" && value.trim().length > 0;
    })
  ) {
    return true;
  }
  if (candidate.metal_type && candidate.metal_type !== "NONE") {
    return true;
  }
  if (candidate.grading_service && candidate.grading_service !== "NONE") {
    return true;
  }
  if (Number(candidate.weight_value) > 0 || Number(candidate.estimated_value_usd) > 0) {
    return true;
  }
  return false;
}

const PAPER_GRADING = new Set(["PMG", "PCGS_BANKNOTE"]);
const CARD_GRADING = new Set(["PSA", "BGS", "CGC", "SGC", "TAG"]);

/** Canonical server-authoritative upload options for ALL categories (API-first). */
export function gradedSlabUploadOptions(
  category: string,
  gradingService: string,
  label: string,
  autoCrop = true,
  extra: { grade?: string; certNumber?: string; recommendedShapeHint?: string | null } = {}
): {
  autoCrop: boolean;
  removeBackground?: boolean;
  cleanCutout?: boolean;
  shapeHint?: string;
} {
  const face = label === "OBVERSE" || label === "REVERSE";
  const hasGradeOrCert = Boolean((extra.grade || "").trim() || (extra.certNumber || "").trim());
  let shapeHint = extra.recommendedShapeHint || "";
  if (!shapeHint) {
    if (category === "PAPER" || PAPER_GRADING.has(gradingService)) {
      shapeHint = "note";
    } else if (category === "CARD" || CARD_GRADING.has(gradingService)) {
      shapeHint = "rect";
    } else if (category === "BAR") {
      shapeHint = "bar";
    } else if (
      face &&
      (category === "SLAB" ||
        (gradingService &&
          gradingService !== "NONE" &&
          !CARD_GRADING.has(gradingService) &&
          !PAPER_GRADING.has(gradingService) &&
          (category !== "COIN" && category !== "ROUND" ? true : hasGradeOrCert)))
    ) {
      shapeHint = "slab";
    } else if (category === "COIN" || category === "ROUND" || category === "FLIPPER") {
      shapeHint = "coin";
    }
  }
  if (!autoCrop) {
    return {
      autoCrop: false,
      removeBackground: false,
      cleanCutout: false,
      ...(shapeHint ? { shapeHint } : {}),
    };
  }
  return {
    autoCrop: true,
    removeBackground: true,
    cleanCutout: true,
    ...(shapeHint ? { shapeHint } : {}),
  };
}

export function applyGuidedShapeCategory(
  prevCategory: string,
  detectedShape?: string,
): string {
  if (detectedShape === "card" && prevCategory !== "CARD") return "CARD";
  if (detectedShape === "coin" && prevCategory !== "COIN") return "COIN";
  if (detectedShape === "slab" && prevCategory !== "SLAB") return "SLAB";
  if (detectedShape === "note" && prevCategory !== "PAPER") return "PAPER";
  return prevCategory;
}

/** Infer PAPER/CARD/SLAB when Vision leaves category as OTHER/COIN. */
export function categoryFromTaxonomyOrTitle(
  taxonomyPath: string | undefined | null,
  title: string | undefined | null,
  currentCategory?: string,
): string | null {
  const tax = (taxonomyPath || "").toLowerCase();
  const titleL = (title || "").toLowerCase();
  const blob = `${tax} ${titleL}`;
  if (
    tax.startsWith("paper") ||
    tax.includes("paper currency") ||
    tax.includes("banknote") ||
    /\b(goldback|silverback|banknote|mythic bucks|playboy|payboy)\b/.test(blob) ||
    /\$\d+/.test(titleL) ||
    /\b(bill|note|currency)\b/.test(titleL)
  ) {
    return "PAPER";
  }
  if (tax.includes("trading card") || tax.includes("/cards") || /\b(psa|bgs|cgc)\b/.test(blob)) {
    return "CARD";
  }
  if (tax.includes("slab") || /\b(ngc|pcgs|anacs)\b/.test(blob)) {
    return "SLAB";
  }
  if (currentCategory === "OTHER" || currentCategory === "COIN" || !currentCategory) {
    return null;
  }
  return null;
}

export function mergeGuidedIdentifyFields<
  T extends {
    title: string;
    category: string;
    country: string;
    year: string;
    mint_or_refiner: string;
    denomination: string;
    series: string;
    grading_service: string;
    cert_number: string;
    grade: string;
    taxonomy_path: string;
    notes: string;
  },
>(
  form: T,
  identifySession?: { front?: Record<string, unknown>; back?: Record<string, unknown> },
): { nextForm: T; matched: boolean } {
  if (!identifySession?.front && !identifySession?.back) {
    return { nextForm: form, matched: false };
  }
  const merged = mergeIdentifyFaces(identifySession.front, identifySession.back);
  const c = merged.merged;
  return {
    matched: true,
    nextForm: {
      ...form,
      title: String(c.title || form.title || ""),
      category: String(c.category || form.category || "COIN"),
      country: String(c.country || form.country || ""),
      year: String(c.year || form.year || ""),
      mint_or_refiner: String(c.mint_or_refiner || form.mint_or_refiner || ""),
      denomination: String(c.denomination || form.denomination || ""),
      series: String(c.series || form.series || ""),
      grading_service: String(c.grading_service || form.grading_service || "NONE"),
      cert_number: String(c.cert_number || form.cert_number || ""),
      grade: String(c.grade || form.grade || ""),
      taxonomy_path: String(c.taxonomy_path || form.taxonomy_path || ""),
      notes: String(c.notes || form.notes || ""),
    },
  };
}

// StagedPhoto is imported from ../components/scan/ScanPhotoSlots

function flattenContainers(nodes: ContainerNode[], depth = 0): Array<{ id: string; label: string }> {
  const out: Array<{ id: string; label: string }> = [];
  for (const n of nodes) {
    out.push({ id: n.id, label: `${"— ".repeat(depth)}${n.name}` });
    if (n.children.length) {
      out.push(...flattenContainers(n.children, depth + 1));
    }
  }
  return out;
}

export function ScanAddPage({ activeWorkspace }: { activeWorkspace?: UserWorkspace } = {}) {
  const { workspace, canEdit } = useWorkspacePermissions(activeWorkspace);
  const activeWorkspaceId = workspace?.id ?? "default";
  const navigate = useNavigate();
  const location = useLocation();
  const qc = useQueryClient();
  const toast = useToast();

  const { data: containers = [] } = useQuery({
    queryKey: ["containers", activeWorkspaceId],
    queryFn: api.getContainers,
    enabled: canEdit,
  });

  const { data: billingStatus } = useQuery({
    queryKey: ["billing-status", activeWorkspaceId],
    queryFn: api.getBillingStatus,
    enabled: canEdit,
  });

  const { data: credentials = [] } = useQuery({
    queryKey: ["credentials", activeWorkspaceId],
    queryFn: api.getCredentials,
    enabled: canEdit,
  });

  const hasVisionByok = credentials.some(
    (c) => VISION_BYOK_PROVIDERS.has(c.provider) && c.is_configured,
  );
  const platformScansLimit =
    typeof billingStatus?.platform_vision_limit === "number"
      ? billingStatus.platform_vision_limit
      : null;
  const platformScansRemaining =
    !hasVisionByok &&
    billingStatus?.platform_vision_configured &&
    billingStatus.platform_vision_enforced &&
    typeof billingStatus.platform_vision_remaining === "number"
      ? billingStatus.platform_vision_remaining
      : null;
  const platformScansLowThreshold =
    platformScansLimit != null
      ? Math.max(2, Math.min(10, Math.floor(platformScansLimit * 0.1)))
      : 2;
  const showLowPlatformScansWarning =
    platformScansRemaining != null && platformScansRemaining <= platformScansLowThreshold;

  const savingRef = useRef(false);
  const createdItemIdRef = useRef<string | null>(null);
  const createdJobIdRef = useRef<string | null>(null);
  const uploadedPhotoKeysRef = useRef<Set<string>>(new Set());
  const batchCreatedItemsRef = useRef<Map<string, { itemId: string; category: string; gradingService: string }>>(new Map());
  const identifySeqRef = useRef(0);
  const identifyAbortRef = useRef<AbortController | null>(null);

  const [files, setFilesState] = useState<StagedPhoto[]>([]);
  // Mirror of `files` that is always current, so async intake (auto-crop) merges
  // against the latest list rather than a stale render closure.
  const filesRef = useRef<StagedPhoto[]>([]);
  const setFiles = (next: StagedPhoto[] | ((prev: StagedPhoto[]) => StagedPhoto[])) => {
    const resolved = typeof next === "function" ? next(filesRef.current) : next;
    filesRef.current = resolved;
    setFilesState(resolved);
  };
  const [autoCropEnabled, setAutoCropEnabled] = useState<boolean>(() => readAutoCropPreference());
  const [autoCropPending, setAutoCropPending] = useState(0);
  const [autoCropNotice, setAutoCropNotice] = useState<string | null>(null);
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      filesRef.current.forEach((f) => URL.revokeObjectURL(f.preview));
    };
  }, []);
  const [editingPhotoIndex, setEditingPhotoIndex] = useState<number | null>(null);
  const [intakeSource, setIntakeSource] = useState<"CAMERA" | "UPLOAD" | "MANUAL">("MANUAL");
  const [guidedModalOpen, setGuidedModalOpen] = useState(false);
  const [verificationStatus, setVerificationStatus] = useState<"NONE" | "VERIFIED" | "FLAGGED" | "OVERRIDDEN">("NONE");
  const [verificationWarnings, setVerificationWarnings] = useState<string[]>([]);
  const [overrideConfirmed, setOverrideConfirmed] = useState(false);
  const [barcodeHint, setBarcodeHint] = useState("");
  const [identifying, setIdentifying] = useState(false);
  const [aiNotice, setAiNotice] = useState<string | null>(null);
  const [quotaDeferred, setQuotaDeferred] = useState(false);
  const [lastGateDecision, setLastGateDecision] = useState<string | null>(null);
  const [lastProviderUsed, setLastProviderUsed] = useState<string | null>(null);
  const [recommendedShapeHint, setRecommendedShapeHint] = useState<string | null>(null);
  const [apiRequiredFields, setApiRequiredFields] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Upload-only: user explicitly chose to continue with a single Front (Obverse) photo.
  const [skipBack, setSkipBack] = useState(false);
  const [planLimitError, setPlanLimitError] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [batchMode, setBatchMode] = useState(false);
  const [fastBulkMode, setFastBulkMode] = useState(true);
  const [batchProgress, setBatchProgress] = useState<string | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(false);

  const [form, setForm] = useState<ScanItemFormState>({
    category: "COIN",
    title: "",
    country: "",
    year: "",
    mint_or_refiner: "",
    denomination: "",
    series: "",
    quantity: 1,
    metal_type: "NONE",
    weight_value: "0",
    weight_unit: "OZ_T",
    purity: "0.999000",
    grading_service: "NONE",
    cert_number: "",
    grade: "",
    slab_designation: "",
    estimated_grade: "",
    photograde_user_grade: "",
    strike_designation: "NONE",
    color_designation: "NONE",
    is_details_grade: false,
    details_reason: "NONE",
    surface_problems: [] as string[],
    cac_sticker: "NONE",
    slab_stickers: [] as Array<{
      service: string;
      tier?: string;
      source?: string;
      confidence?: number;
      name?: string;
      market_impact?: string;
      comp_qualifier?: string;
    }>,
    eye_appeal_tier: "UNRATED",
    slab_generation: "",
    ai_confidence: null as number | null,
    serial_number: "",
    container_id: "",
    purchase_price: "",
    purchase_date: "",
    vendor: "",
    market_value_unit: "0.00",
    valuation_source: "MANUAL",
    is_estimate: false,
    tagsText: "",
    notes: "",
    card_game: "",
    set_name: "",
    set_code: "",
    card_number: "",
    rarity: "",
    card_finish: "",
    card_edition: "",
    language: "",
    raw_condition: "",
    taxonomy_path: "",
    mint_mark: "",
    mintage: null as number | null,
    is_key_date: false,
    transition_variant: "",
    composition: "",
    diameter_mm: null as string | null,
    thickness_mm: null as string | null,
    edge_type: "",
    designer: "",
    variety: "",
    variety_candidates: [] as Array<Record<string, unknown>>,
    friedberg_number: "",
    pick_number: "",
    fancy_serial_tags: [] as string[],
    vam_number: "",
    fs_number: "",
    overton_number: "",
    sheldon_number: "",
    coneca_number: "",
    breen_number: "",
    snow_number: "",
    attribution_status: "UNCHECKED",
    error_classification: "NONE",
    pmd_type: "NONE",
    error_type: "",
    catalog_numbers: {} as Record<string, string>,
  });

  // Pre-fill from the Junk Silver calculator ("X × Face" intake preset) passed via router state.
  const junkSilverPreset = (location.state as { junkSilverPreset?: JunkSilverIntakePreset } | null)
    ?.junkSilverPreset;

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const paramContainerId = params.get("container_id")?.trim() || "";
    if (paramContainerId) {
      setForm((prev) =>
        prev.container_id === paramContainerId ? prev : { ...prev, container_id: paramContainerId }
      );
    }
  }, [location.search]);
  const [duplicateMatch, setDuplicateMatch] = useState<{
    id: string;
    title: string;
    field: "cert_number" | "serial_number";
    value: string;
  } | null>(null);
  const [spotChecks, setSpotChecks] = useState<SpotCheckItem[]>([]);

  useEffect(() => {
    const cert = form.cert_number.trim();
    const serial = form.serial_number.trim();
    const lookupTerm = cert || serial;
    if (!lookupTerm || lookupTerm.length < 3) {
      setDuplicateMatch(null);
      return;
    }
    let active = true;
    const timer = window.setTimeout(async () => {
      try {
        if (typeof api.checkDuplicate === "function") {
          const check = await api.checkDuplicate({
            cert_number: cert,
            serial_number: serial,
            category: form.category,
            title: form.title,
          });
          if (!active) return;
          if (check?.duplicate && check.match) {
            setDuplicateMatch({
              id: check.match.id,
              title: check.match.title,
              field: check.match.matched_field === "cert_number" ? "cert_number" : "serial_number",
              value: check.match.matched_value,
            });
          } else {
            setDuplicateMatch(null);
          }
          return;
        }
        const res = await api.getItems({ q: lookupTerm, limit: "10" });
        if (!active || !Array.isArray(res)) return;
        const lowerCert = cert.toLowerCase();
        const normSerial = normalizeSerialForCompare(serial);
        const lowerTitle = form.title.trim().toLowerCase();
        const match = res.find((item) => {
          if (lowerCert && item.cert_number?.trim().toLowerCase() === lowerCert) {
            return true;
          }
          if (normSerial) {
            const itemSerialNorm = normalizeSerialForCompare(item.serial_number);
            const itemAssayNorm = normalizeSerialForCompare(item.assay_serial);
            if (itemSerialNorm === normSerial || itemAssayNorm === normSerial) {
              if (form.category === "CARD" && item.category === "CARD") {
                return !lowerTitle || item.title.trim().toLowerCase() === lowerTitle;
              }
              return item.category !== "CARD";
            }
          }
          return false;
        });
        if (match) {
          const matchedCert = Boolean(lowerCert && match.cert_number?.trim().toLowerCase() === lowerCert);
          setDuplicateMatch({
            id: match.id,
            title: match.title,
            field: matchedCert ? "cert_number" : "serial_number",
            value: matchedCert ? cert : serial,
          });
        } else {
          setDuplicateMatch(null);
        }
      } catch {
        // Non-blocking pre-check; backend enforces duplicate checks on save.
      }
    }, 350);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [form.cert_number, form.serial_number, form.category, form.title, activeWorkspaceId]);

  useEffect(() => {
    if (!junkSilverPreset) return;
    setForm((f) => ({
      ...f,
      category: junkSilverPreset.category,
      title: junkSilverPreset.title,
      country: junkSilverPreset.country,
      denomination: junkSilverPreset.denomination,
      metal_type: junkSilverPreset.metal_type,
      weight_value: junkSilverPreset.weight_value,
      weight_unit: junkSilverPreset.weight_unit,
      purity: junkSilverPreset.purity,
      quantity: junkSilverPreset.quantity,
      notes: junkSilverPreset.notes,
    }));
    setDetailsOpen(true);
  }, [junkSilverPreset]);

  function canIdentifyFiles(targetFiles: StagedPhoto[]) {
    const needsBothSides =
      form.category === "COIN" || form.category === "SLAB" || form.category === "PAPER";
    if (!needsBothSides || skipBack) return true;
    return (
      targetFiles.some((f) => f.label === "OBVERSE") &&
      targetFiles.some((f) => f.label === "REVERSE")
    );
  }

  function ingestFiles(picked: File[], defaultLabel: string, source: "CAMERA" | "UPLOAD" = "UPLOAD") {
    const supported = picked.filter(isSupportedImageFile);
    if (!supported.length) return;
    const oversized = supported.filter((f) => f.size > MAX_UPLOAD_FILE_BYTES);
    const rawCandidates = supported.filter((f) => f.size <= MAX_UPLOAD_FILE_BYTES);
    if (oversized.length > 0) {
      setError(`${oversized.length} image(s) exceeded the 10 MB upload limit and were skipped.`);
    }
    if (!rawCandidates.length) return;
    setIntakeSource(source);
    setVerificationStatus("NONE");
    setVerificationWarnings([]);
    setOverrideConfirmed(false);

    if (rawCandidates.some(isHeicFile)) {
      void Promise.all(
        rawCandidates.map(async (file) =>
          isHeicFile(file) ? await convertHeicToJpegResult(file) : { file, converted: true }
        )
      ).then((results) => {
        if (!mountedRef.current) return;
        const firstErr = results.find((r) => r.error)?.error;
        if (firstErr) {
          setError(firstErr);
        }
        processIngestFiles(
          results.map((r) => r.file),
          defaultLabel,
          source
        );
      });
      return;
    }

    processIngestFiles(rawCandidates, defaultLabel, source);
  }

  function processIngestFiles(imageFiles: File[], defaultLabel: string, source: "CAMERA" | "UPLOAD") {
    // API-first image pipeline: skip destructive browser autoCrop.ts / harmonizeCropPair.
    // Stage clean unclipped full-frame previews and evaluate non-blocking glare warnings only.
    if (!autoCropEnabled || !isAutoCropSupported()) {
      commitIngest(
        imageFiles.map((file) => ({ file, autoCropped: false, serverAutoCrop: autoCropEnabled })),
        defaultLabel,
        source
      );
      return;
    }

    setAutoCropPending((n) => n + imageFiles.length);
    void Promise.all(imageFiles.map((file) => evaluateImageFileGlare(file)))
      .then((glares) => {
        if (!mountedRef.current) return;
        const prepared = imageFiles.map((file, i) => ({
          file,
          autoCropped: false,
          serverAutoCrop: true,
          qualityWarnings: glares[i]?.hasGlare
            ? ["Glare detected — tilt item or diffuse light."]
            : undefined,
        }));
        setAutoCropNotice(null);
        commitIngest(prepared, defaultLabel, source);
      })
      .finally(() => {
        if (mountedRef.current) setAutoCropPending((n) => Math.max(0, n - imageFiles.length));
      });
  }

  function commitIngest(
    prepared: Array<Pick<StagedPhoto, "file" | "originalFile" | "autoCropped" | "serverAutoCrop" | "qualityWarnings">>,
    defaultLabel: string,
    source: "CAMERA" | "UPLOAD"
  ) {
    const current = filesRef.current;
    let hasObverseSoFar = current.some((f) => f.label === "OBVERSE");
    let hasReverseSoFar = current.some((f) => f.label === "REVERSE");
    const nextItems: StagedPhoto[] = prepared.map((item, idx) => {
      let autoLabel = defaultLabel;
      if (defaultLabel === "OBVERSE") {
        if (!hasObverseSoFar) {
          autoLabel = "OBVERSE";
          hasObverseSoFar = true;
        } else if (!hasReverseSoFar) {
          autoLabel = "REVERSE";
          hasReverseSoFar = true;
        } else {
          autoLabel = idx % 2 === 0 ? "OBVERSE" : "REVERSE";
        }
      }
      return {
        ...item,
        label: autoLabel,
        preview: URL.createObjectURL(item.file),
      };
    });
    const nextFiles = [...current, ...nextItems];
    setFiles(nextFiles);

    // Auto-enable batch pairing when 4+ even-count photos are dropped/picked
    if (nextFiles.length >= 4 && nextFiles.length % 2 === 0) {
      setBatchMode(true);
      return;
    }

    if (canIdentifyFiles(nextFiles)) {
      void runIdentify(nextFiles, source);
    }
  }

  function undoAutoCrop(idx: number) {
    const target = filesRef.current[idx];
    URL.revokeObjectURL(target.preview);
    const original = target.originalFile!;
    setFiles((prev) =>
      prev.map((item, i) =>
        i === idx
          ? {
              ...item,
              file: original,
              preview: URL.createObjectURL(original),
              originalFile: undefined,
              cropResult: undefined,
              autoCropped: false,
              // User explicitly chose the uncropped framing: don't let the server crop either.
              serverAutoCrop: false,
            }
          : item
      )
    );
    setAutoCropNotice(null);
  }

  function toggleAutoCrop(enabled: boolean) {
    setAutoCropEnabled(enabled);
    writeAutoCropPreference(enabled);
  }

  function handleFilePick(e: React.ChangeEvent<HTMLInputElement>, defaultLabel: string) {
    const picked = Array.from(e.target.files || []);
    e.target.value = "";
    ingestFiles(picked, defaultLabel, "UPLOAD");
  }

  const ingestFilesRef = useRef(ingestFiles);
  ingestFilesRef.current = ingestFiles;

  useEffect(() => {
    if (!canEdit) return;
    const onPaste = (e: ClipboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA")) return;
      const items = Array.from(e.clipboardData?.items || []);
      const pastedFiles = items
        .filter((item) => item.kind === "file" && (item.type.startsWith("image/") || !item.type))
        .map((item) => item.getAsFile())
        .filter((f): f is File => Boolean(f) && isSupportedImageFile(f as File));
      if (pastedFiles.length > 0) {
        e.preventDefault();
        void ingestFilesRef.current(pastedFiles, "OBVERSE", "UPLOAD");
      }
    };
    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [canEdit]);

  useEffect(() => {
    if (!canEdit) return;
    const onOnline = () => {
      void replayScanOutbox(activeWorkspaceId).then((res) => {
        if (res.synced > 0) {
          toast.success(`Synced ${res.synced} queued offline scan${res.synced === 1 ? "" : "s"}.`);
          qc.invalidateQueries({ queryKey: ["items"] });
          qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
        }
      });
    };
    window.addEventListener("online", onOnline);
    if (typeof navigator === "undefined" || navigator.onLine !== false) {
      onOnline();
    }
    return () => window.removeEventListener("online", onOnline);
  }, [activeWorkspaceId, canEdit, qc, toast]);

  useEffect(() => {
    if (!canEdit || (files.length === 0 && !form.title.trim())) return;
    const timer = window.setTimeout(() => {
      void saveScanDraft(activeWorkspaceId, { form, barcodeHint });
    }, 500);
    return () => window.clearTimeout(timer);
  }, [activeWorkspaceId, barcodeHint, canEdit, files.length, form]);

  useEffect(() => {
    if (!canEdit) return;
    const onOnline = () => {
      void replayScanOutbox(activeWorkspaceId).then((res) => {
        if (res.synced > 0) {
          toast.success(`Synced ${res.synced} queued offline scan${res.synced === 1 ? "" : "s"}.`);
          qc.invalidateQueries({ queryKey: ["items"] });
          qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
        }
      });
    };
    window.addEventListener("online", onOnline);
    if (typeof navigator === "undefined" || navigator.onLine !== false) {
      onOnline();
    }
    return () => window.removeEventListener("online", onOnline);
  }, [activeWorkspaceId, canEdit, qc, toast]);

  useEffect(() => {
    if (!canEdit || (files.length === 0 && !form.title.trim())) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [canEdit, files.length, form.title]);

  const needsFrontBack =
    intakeSource === "UPLOAD" &&
    (form.category === "COIN" || form.category === "SLAB" || form.category === "PAPER");
  const hasObverse = files.some((f) => f.label === "OBVERSE");
  const hasReverse = files.some((f) => f.label === "REVERSE");
  const MISSING_SIDES_ERROR =
    "Upload requires both Front (Obverse) and Back (Reverse) photos for Coins, Slabs, and Paper Notes.";
  const missingRequiredSides = needsFrontBack && (!hasObverse || !hasReverse) && !skipBack;
  // Skip Back applies only to the current single-sided attempt: a Back photo or an empty tray clears it.
  useEffect(() => {
    if (hasReverse || files.length === 0) setSkipBack(false);
  }, [hasReverse, files.length]);

  function handleSkipBack() {
    setSkipBack(true);
    setError((prev) => (prev === MISSING_SIDES_ERROR ? null : prev));
    if (!identifying && files.length > 0) void runIdentify(files, intakeSource);
  }

  async function runIdentify(
    targetFiles: StagedPhoto[] = files,
    source: "CAMERA" | "UPLOAD" | "MANUAL" = intakeSource,
    opts?: { forceVisionAi?: boolean },
  ) {
    identifyAbortRef.current?.abort();
    const controller = new AbortController();
    identifyAbortRef.current = controller;
    const seq = ++identifySeqRef.current;

    setIdentifying(true);
    setAiNotice(null);
    setQuotaDeferred(false);
    setError(null);
    try {
      const cappedFiles = targetFiles.slice(0, MAX_VISION_FILES);
      const normalizedFiles = await Promise.all(
        cappedFiles.map((f) => normalizeImageFileForUpload(f.file))
      );
      if (controller.signal.aborted || seq !== identifySeqRef.current) return;
      const sanitizedHint = barcodeHint.trim().slice(0, 64) || undefined;
      let onboardOcrText = "";
      if (isBrowserOnboardOcrAvailable()) {
        const onboard = await extractBrowserOnboardOcr(normalizedFiles);
        if (controller.signal.aborted || seq !== identifySeqRef.current) return;
        onboardOcrText = onboard.fullText;
        if (onboardOcrText) {
          setAiNotice("On-device OCR extracted text — running AI identification…");
        }
      }
      const effectiveQueryText = [form.title.trim(), onboardOcrText].filter(Boolean).join("\n");
      if (sanitizedHint || effectiveQueryText) {
        try {
          const { runOfflineScanPrecheck } = await import("../lib/offlineReferenceCascade");
          const pre = await runOfflineScanPrecheck({
            queryText: effectiveQueryText,
            barcodeHint: sanitizedHint,
          });
          if (pre.matched && pre.candidate && pre.offlineOnly) {
            if (controller.signal.aborted || seq !== identifySeqRef.current || !mountedRef.current) return;
            setLastGateDecision("DEFERRED_OFFLINE");
            setLastProviderUsed("LOCAL_OFFLINE_CORPUS");
            const pc = pre.candidate;
            setForm((f) => ({
              ...f,
              category: typeof pc?.category === "string" && pc.category ? pc.category : f.category,
              title: typeof pc?.title === "string" && pc.title ? pc.title : f.title,
              year: typeof pc?.year === "string" && pc.year ? pc.year : f.year,
              mint_mark: typeof pc?.mint_mark === "string" && pc.mint_mark ? pc.mint_mark : f.mint_mark,
              series: typeof pc?.series === "string" && pc.series ? pc.series : f.series,
              grading_service: typeof pc?.grading_service === "string" && pc.grading_service ? pc.grading_service : f.grading_service,
              cert_number: typeof pc?.cert_number === "string" && pc.cert_number ? pc.cert_number : f.cert_number,
              serial_number: typeof pc?.serial_number === "string" && pc.serial_number ? pc.serial_number : f.serial_number,
            }));
            setAiNotice("Identified offline from cached static corpus (0 network / AI tokens).");
            return;
          }
        } catch {
          // Fail open to server identify
        }
      }
      const askBeforeByok =
        !opts?.forceVisionAi &&
        typeof window !== "undefined" &&
        window.localStorage.getItem("stackerstash_ask_before_byok_escalation") === "true";
      const res = await api.identifyImages(
        normalizedFiles,
        sanitizedHint,
        source === "CAMERA" ? "camera" : "upload",
        "full",
        {
          forceVisionAi: opts?.forceVisionAi,
          allowAiEscalation: opts?.forceVisionAi ? true : !askBeforeByok,
          ...(onboardOcrText ? { ocrTextHint: onboardOcrText } : {}),
        },
      );
      if (controller.signal.aborted || seq !== identifySeqRef.current || !mountedRef.current) return;
      setLastGateDecision(res.gate_decision ?? null);
      setLastProviderUsed(res.provider_used ?? null);
      setRecommendedShapeHint(res.recommended_shape_hint ?? null);
      setApiRequiredFields(Array.isArray(res.required_fields) ? res.required_fields : []);
      if (res.duplicate_match) {
        setDuplicateMatch({
          id: res.duplicate_match.id,
          title: res.duplicate_match.title,
          field: res.duplicate_match.matched_field === "cert_number" ? "cert_number" : "serial_number",
          value: res.duplicate_match.matched_value,
        });
      }
      const status = res.verification_status === "FLAGGED" ? "FLAGGED" : "VERIFIED";
      setVerificationStatus(status);
      const mergedWarnings = Array.from(
        new Set([...(res.verification_warnings || []), ...(res.validation_warnings || [])])
      );
      setVerificationWarnings(mergedWarnings);
      setOverrideConfirmed(false);
      const c = res.candidate;
      setForm((f) => {
        const rawCategory = String(c.category || f.category || "COIN");
        const taxPath = String(
          (c as { taxonomy_path?: string }).taxonomy_path ||
            (res as { taxonomy_path?: string }).taxonomy_path ||
            f.taxonomy_path ||
            "",
        );
        const title = String(c.title || f.title || "");
        const inferred = categoryFromTaxonomyOrTitle(taxPath, title, rawCategory);
        const nextCategory =
          inferred && (rawCategory === "OTHER" || rawCategory === "COIN" || !c.category)
            ? inferred
            : rawCategory;
        return {
        ...f,
        category: nextCategory,
        title: c.title || f.title,
        country: c.country || f.country,
        year: c.year || f.year,
        mint_or_refiner: c.mint_or_refiner || f.mint_or_refiner,
        denomination: c.denomination || f.denomination,
        series: c.series || f.series,
        metal_type: c.metal_type || f.metal_type,
        weight_value: c.weight_value ? String(c.weight_value) : f.weight_value,
        weight_unit: c.weight_unit || f.weight_unit,
        purity: c.purity ? String(Number(Number(c.purity).toFixed(4))) : f.purity,
        grading_service: c.grading_service || f.grading_service,
        cert_number: c.cert_number || f.cert_number,
        grade: c.grade || f.grade,
        slab_designation: c.slab_designation || f.slab_designation,
        strike_designation:
          c.strike_designation && c.strike_designation !== "NONE"
            ? c.strike_designation
            : f.strike_designation,
        color_designation:
          c.color_designation && c.color_designation !== "NONE"
            ? c.color_designation
            : f.color_designation,
        is_details_grade: Boolean(c.is_details_grade || f.is_details_grade),
        details_reason:
          c.details_reason && c.details_reason !== "NONE" ? c.details_reason : f.details_reason,
        surface_problems:
          Array.isArray(c.surface_problems) && c.surface_problems.length > 0
            ? c.surface_problems
            : f.surface_problems,
        cac_sticker: c.cac_sticker && c.cac_sticker !== "NONE" ? c.cac_sticker : f.cac_sticker,
        slab_stickers:
          Array.isArray(c.slab_stickers) && c.slab_stickers.length > 0
            ? c.slab_stickers
            : f.slab_stickers,
        estimated_grade: c.estimated_grade || f.estimated_grade,
        ai_confidence: c.ai_confidence ?? null,
        serial_number: c.serial_number || f.serial_number,
        market_value_unit: c.estimated_value_usd ? String(c.estimated_value_usd) : f.market_value_unit,
        valuation_source: c.estimated_value_usd ? "AI_ESTIMATE" : f.valuation_source,
        is_estimate: Boolean(c.estimated_value_usd),
        notes: c.notes || f.notes,
        card_game: String(c.card_game || f.card_game || ""),
        set_name: String(c.set_name || f.set_name || ""),
        set_code: String(c.set_code || f.set_code || ""),
        card_number: String(c.card_number || f.card_number || ""),
        rarity: String(c.rarity || f.rarity || ""),
        card_finish: String(c.card_finish || f.card_finish || ""),
        card_edition: String(c.card_edition || f.card_edition || ""),
        language: String(c.language || f.language || ""),
        raw_condition: String(c.raw_condition || f.raw_condition || ""),
        taxonomy_path: taxPath,
        mint_mark: String(c.mint_mark || f.mint_mark || ""),
        mintage: c.mintage ?? f.mintage,
        is_key_date: Boolean(c.is_key_date || f.is_key_date),
        composition: String(c.composition || f.composition || ""),
        diameter_mm: c.diameter_mm != null ? String(c.diameter_mm) : f.diameter_mm,
        thickness_mm: c.thickness_mm != null ? String(c.thickness_mm) : f.thickness_mm,
        edge_type: String(c.edge_type || f.edge_type || ""),
        designer: String(c.designer || f.designer || ""),
        variety: String(c.variety || f.variety || ""),
        variety_candidates: Array.isArray(c.variety_candidates)
          ? c.variety_candidates
          : f.variety_candidates,
        friedberg_number: String(c.friedberg_number || f.friedberg_number || ""),
        pick_number: String(c.pick_number || f.pick_number || ""),
        fancy_serial_tags: Array.isArray(c.fancy_serial_tags)
          ? c.fancy_serial_tags
          : f.fancy_serial_tags,
        vam_number: String(c.vam_number || f.vam_number || ""),
        fs_number: String(c.fs_number || f.fs_number || ""),
        overton_number: String(c.overton_number || f.overton_number || ""),
        sheldon_number: String(c.sheldon_number || f.sheldon_number || ""),
        coneca_number: String(c.coneca_number || f.coneca_number || ""),
        breen_number: String(c.breen_number || f.breen_number || ""),
        snow_number: String(c.snow_number || f.snow_number || ""),
        error_type: String(c.error_type || f.error_type || ""),
        catalog_numbers:
          c.catalog_numbers && typeof c.catalog_numbers === "object"
            ? c.catalog_numbers
            : f.catalog_numbers,
      };
      });
      if (Array.isArray(c.spot_checks)) {
        setSpotChecks(c.spot_checks);
      }
      if (hasIdentifiedCandidateInfo(c)) {
        setDetailsOpen(true);
      }
      setQuotaDeferred(Boolean(res.quota_deferred));
      setAiNotice(
        res.warning ||
          `Identified via ${res.provider_used} (confidence ${Math.round((c.ai_confidence || 0) * 100)}%). Review fields before saving.`
      );
    } catch (err) {
      if (isPlatformVisionQuotaError(err)) {
        const resetHint = err.reset_at
          ? ` Resets ${new Date(err.reset_at).toLocaleDateString(undefined, { timeZone: "UTC" })} UTC.`
          : "";
        const msg = `Platform scan allowance used (${err.current_usage ?? "?"}/${err.limit ?? "?"}). Upgrade or add a BYOK vision key.${resetHint}`;
        setError(msg);
        toast.error(msg);
        void qc.invalidateQueries({ queryKey: ["billing-status"] });
      } else if (isPlanLimitError(err)) {
        setError(err.message);
        toast.error(err.message);
      } else {
        setError(err instanceof Error ? err.message : "Identification failed");
      }
    } finally {
      setIdentifying(false);
    }
  }

  const geigerSerialRequired =
    (isGeigerSilverBar(form) || apiRequiredFields.includes("serial_number")) &&
    !form.serial_number.trim();
  const hasReversePhoto = files.some((f) => f.label === "REVERSE");

  function resetScanFormForNext() {
    filesRef.current.forEach((f) => URL.revokeObjectURL(f.preview));
    setFiles([]);
    setBatchMode(false);
    setSkipBack(false);
    setAiNotice(null);
    setVerificationStatus("NONE");
    setVerificationWarnings([]);
    setOverrideConfirmed(false);
    setSpotChecks([]);
    setRecommendedShapeHint(null);
    setApiRequiredFields([]);
    setDuplicateMatch(null);
    setError(null);
    setBarcodeHint("");
    createdItemIdRef.current = null;
    createdJobIdRef.current = null;
    uploadedPhotoKeysRef.current.clear();
    setForm((prev) => ({
      ...prev,
      category: "COIN",
      title: "",
      country: "",
      year: "",
      mint_or_refiner: "",
      denomination: "",
      series: "",
      quantity: 1,
      metal_type: "NONE",
      weight_value: "0",
      weight_unit: "OZ_T",
      purity: "0.999000",
      grading_service: "NONE",
      cert_number: "",
      grade: "",
      slab_designation: "",
      estimated_grade: "",
      serial_number: "",
      purchase_price: "",
      market_value_unit: "0.00",
      notes: "",
    }));
  }

  async function saveItemCore(scanNext: boolean) {
    if (savingRef.current) return;
    if (missingRequiredSides) {
      setError(MISSING_SIDES_ERROR);
      return;
    }
    if (geigerSerialRequired) {
      setError(GEIGER_SERIAL_REQUIRED_MESSAGE);
      setDetailsOpen(true);
      return;
    }
    if (verificationStatus === "FLAGGED" && !overrideConfirmed) {
      setError("Please review the photo verification warning and click 'Proceed Anyway' or replace the photos.");
      return;
    }
    savingRef.current = true;
    setSaving(true);
    setError(null);
    const tags = form.tagsText
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);
    const { slab_designation, tagsText, ...restForm } = form;
    const effectiveVerificationStatus =
      verificationStatus === "FLAGGED" && overrideConfirmed ? "OVERRIDDEN" : verificationStatus;
    const createPayload = {
      ...restForm,
      container_id: form.container_id || null,
      purchase_price: form.purchase_price || null,
      purchase_date: form.purchase_date || null,
      attributes: slab_designation.trim() ? { slab_designation: slab_designation.trim() } : {},
      tags,
      intake_source: files.length > 0 ? intakeSource : "MANUAL",
      photo_verification_status: effectiveVerificationStatus,
      photo_verification_notes: verificationWarnings,
      ai_enrichment_pending: quotaDeferred,
      // Canonical 3-step API-first lifecycle: defer appraisal until photos finish uploading.
      auto_appraise: files.length === 0,
    };

    const queueOffline = async () => {
      const id =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `outbox-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
      const entry: ExtendedScanOutboxEntry = {
        id,
        workspaceId: activeWorkspaceId,
        idempotencyKey: id,
        payload: createPayload,
        createdAt: new Date().toISOString(),
        photos: files.map((f, i) => {
          const opts = gradedSlabUploadOptions(
            form.category,
            form.grading_service,
            f.label,
            f.serverAutoCrop,
            { grade: form.grade, certNumber: form.cert_number, recommendedShapeHint }
          );
          return {
            blob: f.originalFile ?? f.file,
            filename: f.file.name || `scan-${i}.jpg`,
            label: f.label,
            isPrimary: i === 0,
            shapeHint: opts.shapeHint,
            autoCrop: opts.autoCrop,
            idempotencyKey: `${id}-photo-${i}`,
          };
        }),
      };
      await enqueueScanOutbox(entry);
      await clearScanDraft(activeWorkspaceId);
      toast.success("Saved offline — scan queued and will sync automatically when online.");
      if (scanNext) {
        resetScanFormForNext();
        setGuidedModalOpen(true);
      } else {
        resetScanFormForNext();
      }
    };

    try {
      if (
        !createdItemIdRef.current &&
        typeof navigator !== "undefined" &&
        navigator.onLine === false
      ) {
        await queueOffline();
        return;
      }

      let itemId = createdItemIdRef.current;
      let jobId = createdJobIdRef.current;
      if (!itemId) {
        const created = await api.createItem(createPayload);
        itemId = created.id;
        jobId = created.appraisal_job_id || null;
        notifyWantListMatches(toast, created.want_list_matches);
        createdItemIdRef.current = itemId;
        createdJobIdRef.current = jobId;
      }

      // Sequential upload: OBVERSE before REVERSE so server-side sibling alignment runs consistently.
      const indexed = files.map((f, i) => ({ f, i }));
      indexed.sort((a, b) => {
        if (a.f.label === "OBVERSE" && b.f.label !== "OBVERSE") return -1;
        if (b.f.label === "OBVERSE" && a.f.label !== "OBVERSE") return 1;
        return a.i - b.i;
      });
      for (const { f, i } of indexed) {
        const photoKey = `${f.preview}:${f.label}:${i}`;
        if (uploadedPhotoKeysRef.current.has(photoKey)) continue;
        const sourceFile = f.originalFile ?? f.file;
        const uploadFile = await normalizeImageFileForUpload(sourceFile, 2048, 0.92);
        await api.uploadPhoto(
          itemId,
          uploadFile,
          f.label,
          i === 0,
          gradedSlabUploadOptions(
            form.category,
            form.grading_service,
            f.label,
            f.serverAutoCrop,
            { grade: form.grade, certNumber: form.cert_number, recommendedShapeHint }
          )
        );
        uploadedPhotoKeysRef.current.add(photoKey);
      }

      if (files.length > 0 && typeof api.appraiseItem === "function") {
        try {
          const job = await api.appraiseItem(itemId);
          if (job?.id) jobId = job.id;
        } catch {
          // Appraisal is best-effort after item + photos are stored.
        }
      }

      await clearScanDraft(activeWorkspaceId);
      createdItemIdRef.current = null;
      createdJobIdRef.current = null;
      uploadedPhotoKeysRef.current.clear();
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
      qc.invalidateQueries({ queryKey: ["containers"] });
      if (scanNext) {
        const matchedContainer = form.container_id
          ? flatContainers.find((c) => c.id === form.container_id)
          : undefined;
        const containerLabel = matchedContainer
          ? matchedContainer.label.replace(/^(—\s*)+/, "")
          : "";
        toast.success(
          containerLabel
            ? `Item saved to "${containerLabel}" — ready for next scan.`
            : "Item saved to vault — ready for next scan."
        );
        resetScanFormForNext();
        setGuidedModalOpen(true);
      } else {
        navigate(
          jobId
            ? `/items/${itemId}?job=${encodeURIComponent(jobId)}`
            : `/items/${itemId}`
        );
      }
    } catch (err) {
      const isNet =
        !createdItemIdRef.current &&
        (err instanceof TypeError ||
          (typeof navigator !== "undefined" && navigator.onLine === false));
      if (isNet) {
        await queueOffline();
        return;
      }
      setPlanLimitError(isPlanLimitError(err));
      setError(err instanceof Error ? err.message : "Failed to save item");
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    await saveItemCore(false);
  }

  async function handleBatchCatalogAll() {
    if (!canEdit || savingRef.current) return;
    savingRef.current = true;
    setSaving(true);
    setError(null);
    const pairs: StagedPhoto[][] = [];
    for (let i = 0; i < files.length; i += 2) {
      pairs.push(files.slice(i, i + 2));
    }
    try {
      for (let p = 0; p < pairs.length; p++) {
        setBatchProgress(`Cataloging item ${p + 1} of ${pairs.length}…`);
        const pair = pairs[p];
        const pairKey = pair.map((item) => item.preview).join("|");
        let createdMeta = batchCreatedItemsRef.current.get(pairKey);

        if (!createdMeta) {
          const normalized = await Promise.all(
            pair.map((item) => normalizeImageFileForUpload(item.file, 2048, 0.92)),
          );
          let candidate: Partial<Awaited<ReturnType<typeof api.identifyImages>>["candidate"]> = {};
          let quotaDeferredItem = false;
          try {
            let batchOcrHint = "";
            if (isBrowserOnboardOcrAvailable()) {
              const onboard = await extractBrowserOnboardOcr(normalized);
              batchOcrHint = onboard.fullText;
            }
            const res = await api.identifyImages(
              normalized,
              undefined,
              "upload",
              fastBulkMode ? "fast_local" : "full",
              batchOcrHint ? { ocrTextHint: batchOcrHint } : undefined,
            );
            candidate = res.candidate;
            quotaDeferredItem = Boolean(res.quota_deferred);
          } catch {
            // Still create item with photos if identification times out or hits quota
          }

          const created = await api.createItem({
            category: candidate.category || "COIN",
            title: candidate.title || `Cataloged Item #${p + 1}`,
            country: candidate.country || "",
            year: candidate.year || "",
            mint_or_refiner: candidate.mint_or_refiner || "",
            denomination: candidate.denomination || "",
            series: candidate.series || "",
            quantity: 1,
            metal_type: candidate.metal_type || "NONE",
            weight_value: candidate.weight_value ? String(candidate.weight_value) : "0",
            weight_unit: candidate.weight_unit || "OZ_T",
            purity: candidate.purity ? String(Number(Number(candidate.purity).toFixed(4))) : "0.999000",
            grading_service: candidate.grading_service || "NONE",
            cert_number: candidate.cert_number || "",
            grade: candidate.grade || "",
            estimated_grade: candidate.estimated_grade || "",
            ai_confidence: candidate.ai_confidence ?? null,
            serial_number: candidate.serial_number || "",
            container_id: form.container_id || null,
            market_value_unit: candidate.estimated_value_usd ? String(candidate.estimated_value_usd) : "0.00",
            valuation_source: candidate.estimated_value_usd ? "AI_ESTIMATE" : "MANUAL",
            is_estimate: Boolean(candidate.estimated_value_usd),
            notes: candidate.notes || "",
            intake_source: "UPLOAD",
            ai_enrichment_pending: fastBulkMode ? (!candidate.title || quotaDeferredItem) : quotaDeferredItem,
            auto_appraise: false,
          });
          notifyWantListMatches(toast, created.want_list_matches);
          createdMeta = {
            itemId: created.id,
            category: candidate.category || "COIN",
            gradingService: candidate.grading_service || "NONE",
          };
          batchCreatedItemsRef.current.set(pairKey, createdMeta);
        }

        for (let i = 0; i < pair.length; i++) {
          const photoKey = `batch:${pairKey}:${i}`;
          if (uploadedPhotoKeysRef.current.has(photoKey)) continue;
          const uploadSource = pair[i].originalFile ?? pair[i].file;
          const uploadFile = await normalizeImageFileForUpload(uploadSource, 2048, 0.92);
          const faceLabel = i === 0 ? "OBVERSE" : "REVERSE";
          await api.uploadPhoto(
            createdMeta.itemId,
            uploadFile,
            faceLabel,
            i === 0,
            gradedSlabUploadOptions(
              createdMeta.category,
              createdMeta.gradingService,
              faceLabel,
              pair[i].serverAutoCrop
            )
          );
          uploadedPhotoKeysRef.current.add(photoKey);
        }
        if (!fastBulkMode && typeof api.appraiseItem === "function") {
          try {
            await api.appraiseItem(createdMeta.itemId);
          } catch {
            // Appraisal is best-effort once photos are stored.
          }
        }
      }
      batchCreatedItemsRef.current.clear();
      uploadedPhotoKeysRef.current.clear();
      await clearScanDraft(activeWorkspaceId);
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
      qc.invalidateQueries({ queryKey: ["containers"] });
      navigate(
        form.container_id
          ? `/collection?container_id=${encodeURIComponent(form.container_id)}`
          : "/collection"
      );
    } catch (err) {
      setPlanLimitError(isPlanLimitError(err));
      setError(err instanceof Error ? err.message : "Batch catalog failed");
    } finally {
      savingRef.current = false;
      setBatchProgress(null);
      setSaving(false);
    }
  }

  const flatContainers = flattenContainers(containers);
  const hasDetailsInfo = Boolean(
    form.title.trim() ||
      form.country.trim() ||
      form.year.trim() ||
      form.denomination.trim() ||
      form.series.trim() ||
      form.mint_or_refiner.trim() ||
      form.cert_number.trim() ||
      form.serial_number.trim() ||
      form.metal_type !== "NONE" ||
      form.grading_service !== "NONE" ||
      Number(form.weight_value) > 0 ||
      Number(form.market_value_unit) > 0 ||
      form.card_game.trim() ||
      form.set_name.trim() ||
      form.notes.trim()
  );

  function handleSwapFrontBack() {
    setFiles((prev) => {
      const frontIdx = prev.findIndex((f) => f.label === "OBVERSE");
      const backIdx = prev.findIndex((f) => f.label === "REVERSE");
      if (frontIdx === -1 || backIdx === -1) return prev;
      const next = [...prev];
      const front = next[frontIdx];
      const back = next[backIdx];
      next[frontIdx] = { ...back, label: "OBVERSE" };
      next[backIdx] = { ...front, label: "REVERSE" };
      return next;
    });
  }

  function handleClearAllPhotos() {
    filesRef.current.forEach((f) => URL.revokeObjectURL(f.preview));
    setFiles([]);
    setBatchMode(false);
    setSkipBack(false);
    setAiNotice(null);
    setVerificationStatus("NONE");
    setVerificationWarnings([]);
    setOverrideConfirmed(false);
    setSpotChecks([]);
    setError(null);
  }

  const hasCameraSupport =
    typeof navigator !== "undefined" && Boolean(navigator.mediaDevices?.getUserMedia);

  if (!canEdit) {
    return (
      <div className="max-w-xl mx-auto p-6 rounded-2xl bg-slate-900 border border-slate-800 text-center space-y-4">
        <h1 className="text-xl font-bold text-slate-100">Read-Only Vault Access</h1>
        <p className="text-sm text-slate-400">
          You have Viewer (read-only) permissions in this shared vault. Ask the vault
          owner to upgrade your role to Editor to scan, upload, or catalog items.
        </p>
        <Link
          to="/collection"
          className="inline-flex px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-sm"
        >
          Back to Collection Vault
        </Link>
      </div>
    );
  }

  return (
    <div className="max-w-3xl mx-auto space-y-5 pb-8">
      {/* Clean Header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-100">Scan &amp; Add</h1>
          <p className="text-sm text-slate-400">
            Capture or upload Front &amp; Back photos — AI fills in the details.
          </p>
        </div>
        {showLowPlatformScansWarning && (
          <span
            data-testid="platform-scans-remaining"
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium ${
              platformScansRemaining === 0
                ? "border-rose-500/40 bg-rose-500/10 text-rose-300"
                : "border-amber-500/40 bg-amber-500/10 text-amber-200"
            }`}
          >
            <Sparkles className="h-3.5 w-3.5 text-amber-400" />
            {platformScansRemaining} platform scans left this month
            {platformScansRemaining === 0
              ? " — upgrade or add a BYOK vision key"
              : " (running low — view usage in Settings)"}
          </span>
        )}
      </div>

      <ScanDestinationContainerBar
        containerId={form.container_id}
        flatContainers={flatContainers}
        onChange={(nextId) => setForm((prev) => ({ ...prev, container_id: nextId }))}
        activeWorkspaceId={activeWorkspaceId}
      />

      {/* Step 1: Camera & Photo Intake */}
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setIsDragging(false);
          const dropped = Array.from(e.dataTransfer.files || []);
          ingestFiles(dropped, "OBVERSE", "UPLOAD");
        }}
        className={`p-5 rounded-2xl bg-slate-900 border transition space-y-4 ${
          isDragging ? "border-amber-400 bg-amber-500/5" : "border-slate-800"
        }`}
      >
        <input
          id="scan-upload-input"
          type="file"
          accept={SUPPORTED_IMAGE_ACCEPT}
          multiple
          className="sr-only"
          onChange={(e) => handleFilePick(e, "OBVERSE")}
        />
        {files.length === 0 ? (
          /* Empty State: 2-Path KISS Intake (Camera + Upload) */
          <div className="space-y-4">
            <div className="flex flex-col sm:flex-row gap-3">
              {hasCameraSupport ? (
                <button
                  type="button"
                  onClick={() => setGuidedModalOpen(true)}
                  className="flex-1 inline-flex items-center justify-center gap-2.5 px-5 py-3.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-sm cursor-pointer shadow-md transition min-h-[48px]"
                >
                  <Camera className="h-4 w-4" />
                  Guided Scan
                </button>
              ) : (
                <label className="flex-1 inline-flex items-center justify-center gap-2.5 px-5 py-3.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold text-sm cursor-pointer shadow-md transition min-h-[48px] focus-within:ring-2 focus-within:ring-amber-300">
                  <Camera className="h-4 w-4" />
                  Camera Photo
                  <input
                    type="file"
                    accept={SUPPORTED_IMAGE_ACCEPT}
                    capture="environment"
                    className="sr-only"
                    onChange={(e) => {
                      const picked = Array.from(e.target.files || []);
                      e.target.value = "";
                      void ingestFiles(picked, "OBVERSE", "CAMERA");
                    }}
                  />
                </label>
              )}

              <label
                htmlFor="scan-upload-input"
                className="flex-1 inline-flex items-center justify-center gap-2.5 px-5 py-3.5 rounded-xl bg-slate-950 border border-slate-700 hover:border-slate-500 text-slate-100 text-sm font-semibold cursor-pointer transition min-h-[48px] focus-within:ring-2 focus-within:ring-amber-400"
              >
                <Upload className="h-4 w-4 text-amber-400" />
                Upload Photos
              </label>
            </div>

            <p className="text-center text-xs text-slate-400">
              Drag &amp; drop or paste (Ctrl/Cmd+V) Front &amp; Back photos — or drop 4+ photos for batch pairing.
            </p>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-800/80 pt-3">
              <div className="flex flex-wrap items-center gap-3">
                <label
                  htmlFor="auto-crop-toggle"
                  className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-300"
                  title="Detect the item's edges and crop away the background automatically. Tap Auto on a photo to undo."
                >
                  <input
                    id="auto-crop-toggle"
                    name="auto-crop-toggle"
                    type="checkbox"
                    role="switch"
                    checked={autoCropEnabled}
                    onChange={(e) => toggleAutoCrop(e.target.checked)}
                    className="h-3.5 w-3.5 accent-amber-500"
                  />
                  <ScanLine className="h-3.5 w-3.5 text-amber-400" />
                  Auto-crop to item edges
                </label>
                {autoCropPending > 0 && (
                  <span role="status" aria-live="polite" className="inline-flex items-center gap-1.5 text-xs text-amber-300">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Detecting edges…
                  </span>
                )}
              </div>

              <button
                type="button"
                onClick={() => setDetailsOpen(true)}
                className="text-xs font-medium text-amber-400 hover:text-amber-300 transition"
              >
                Enter details manually →
              </button>
            </div>
          </div>
        ) : (
          /* Staged Photos: Compact toolbar + iOS-inspired Photo Cards */
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-3">
              <div className="flex flex-wrap items-center gap-2">
                {hasCameraSupport && (
                  <button
                    type="button"
                    onClick={() => setGuidedModalOpen(true)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-amber-500/15 border border-amber-500/40 px-3 py-1.5 text-xs font-semibold text-amber-300 hover:bg-amber-500/25 transition"
                  >
                    <Camera className="h-3.5 w-3.5" />
                    Guided Scan
                  </button>
                )}
                <label
                  htmlFor="scan-upload-input"
                  className="inline-flex items-center gap-1.5 rounded-xl bg-slate-950 border border-slate-700 hover:border-slate-500 px-3 py-1.5 text-xs font-medium text-slate-200 cursor-pointer transition focus-within:ring-2 focus-within:ring-amber-400"
                >
                  <Upload className="h-3.5 w-3.5" />
                  Add Photos
                </label>
                <label
                  htmlFor="auto-crop-toggle"
                  className="inline-flex cursor-pointer items-center gap-1.5 text-xs text-slate-400 pl-1"
                  title="Detect the item's edges and crop away the background automatically."
                >
                  <input
                    id="auto-crop-toggle"
                    name="auto-crop-toggle"
                    type="checkbox"
                    role="switch"
                    checked={autoCropEnabled}
                    onChange={(e) => toggleAutoCrop(e.target.checked)}
                    className="h-3.5 w-3.5 accent-amber-500"
                  />
                  Auto-crop to item edges
                </label>
              </div>

              <button
                type="button"
                onClick={handleClearAllPhotos}
                className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs font-medium text-slate-400 hover:bg-slate-800 hover:text-rose-300 transition"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Clear
              </button>
            </div>

            {autoCropPending > 0 && (
              <div role="status" aria-live="polite" className="inline-flex items-center gap-1.5 text-xs text-amber-300">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Detecting edges…
              </div>
            )}
            {autoCropPending === 0 && autoCropNotice && (
              <div role="status" aria-live="polite" className="inline-flex items-center gap-1.5 text-xs text-emerald-300">
                <CheckCircle2 className="h-3.5 w-3.5" />
                {autoCropNotice}
              </div>
            )}

            <ScanPhotoSlots
              files={files}
              batchMode={batchMode}
              fastBulkMode={fastBulkMode}
              batchProgress={batchProgress}
              saving={saving}
              identifying={identifying}
              hasObverse={hasObverse}
              hasReverse={hasReverse}
              missingRequiredSides={missingRequiredSides}
              missingSidesMessage={MISSING_SIDES_ERROR}
              barcodeHint={barcodeHint}
              onBarcodeHintChange={setBarcodeHint}
              onToggleBatchMode={() => setBatchMode((v) => !v)}
              onToggleFastBulk={(enabled) => setFastBulkMode(enabled)}
              onBatchCatalogAll={() => void handleBatchCatalogAll()}
              onRemovePhoto={(idx) => {
                URL.revokeObjectURL(files[idx].preview);
                const nextFiles = files.filter((_, i) => i !== idx);
                setFiles(nextFiles);
                if (nextFiles.length < 4 || nextFiles.length % 2 !== 0) {
                  setBatchMode(false);
                }
              }}
              onEditPhoto={(idx) => setEditingPhotoIndex(idx)}
              onUndoAutoCrop={undoAutoCrop}
              onChangeLabel={(idx, nextLabel) => {
                const nextFiles = files.map((item, i) =>
                  i === idx ? { ...item, label: nextLabel } : item
                );
                setFiles(nextFiles);
                if (canIdentifyFiles(nextFiles)) {
                  void runIdentify(nextFiles, intakeSource);
                }
              }}
              onSwapFrontBack={handleSwapFrontBack}
              onIngestFiles={(picked, label, src) => ingestFiles(picked, label, src)}
              onSkipBack={handleSkipBack}
              onIdentify={() => void runIdentify(files, intakeSource)}
            />
          </div>
        )}

        {verificationStatus === "FLAGGED" && !overrideConfirmed && (
          <div className="space-y-2 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3.5 text-sm text-amber-100">
            <div className="flex items-center gap-2 font-semibold text-amber-300">
              <AlertTriangle className="h-4 w-4" />
              Photo Authenticity / Quality Warning
            </div>
            <ul className="list-disc space-y-1 pl-5 text-xs text-amber-200">
              {verificationWarnings.map((w, idx) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
            <div className="pt-1">
              <button
                type="button"
                onClick={() => setOverrideConfirmed(true)}
                className="rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
              >
                Proceed Anyway
              </button>
            </div>
          </div>
        )}

        {verificationStatus === "FLAGGED" && overrideConfirmed && (
          <div className="flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            Warning acknowledged — item will be saved with Overridden status.
          </div>
        )}

        {aiNotice && (
          <div className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-xl bg-indigo-500/10 border border-indigo-500/30 text-indigo-200 text-sm">
            <span>{aiNotice}</span>
            {files.length > 0 &&
              !identifying &&
              (lastGateDecision === "LOCAL_PASS" ||
                lastGateDecision === "DEFERRED_OFFLINE" ||
                lastProviderUsed === "LOCAL_CATALOG") && (
                <button
                  type="button"
                  onClick={() => void runIdentify(files, intakeSource, { forceVisionAi: true })}
                  className="shrink-0 rounded-lg border border-indigo-400/50 bg-indigo-500/20 px-2.5 py-1 text-xs font-medium text-indigo-100 hover:bg-indigo-500/30"
                >
                  Escalate to Vision AI anyway
                </button>
              )}
          </div>
        )}
      </div>

      <Modal
        open={editingPhotoIndex !== null && Boolean(files[editingPhotoIndex])}
        onClose={() => setEditingPhotoIndex(null)}
        ariaLabel="Edit Draft Photo"
        backdropClassName="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/90 p-4 backdrop-blur-sm"
        panelClassName="flex w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-800 bg-slate-900 shadow-2xl"
      >
        {editingPhotoIndex !== null && files[editingPhotoIndex] && (
          <>
            <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3">
              <span className="text-sm font-semibold text-white">
                Edit {files[editingPhotoIndex].label} Photo
              </span>
              <button
                type="button"
                onClick={() => setEditingPhotoIndex(null)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
                aria-label="Close photo editor"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <PhotoCropRotateView
              imageFile={files[editingPhotoIndex].originalFile ?? files[editingPhotoIndex].file}
              title={`Adjust ${files[editingPhotoIndex].label}`}
              initialPreset={
                form.category === "COIN"
                  ? "coin"
                  : form.category === "PAPER"
                    ? "note"
                    : "slab"
              }
              confirmLabel="Save Changes"
              cancelLabel="Cancel"
              onConfirm={(croppedFile) => {
                const targetIdx = editingPhotoIndex;
                setFiles((prev) =>
                  prev.map((item, idx) => {
                    if (idx !== targetIdx) return item;
                    URL.revokeObjectURL(item.preview);
                    return {
                      ...item,
                      file: croppedFile,
                      preview: URL.createObjectURL(croppedFile),
                      // Manual framing supersedes any automatic crop (client or server).
                      originalFile: undefined,
                      cropResult: undefined,
                      autoCropped: false,
                      serverAutoCrop: false,
                    };
                  })
                );
                setEditingPhotoIndex(null);
              }}
              onCancel={() => setEditingPhotoIndex(null)}
            />
          </>
        )}
      </Modal>

      {duplicateMatch && (
        <div
          role="status"
          className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/40 text-amber-200 text-sm flex flex-wrap items-center justify-between gap-2"
        >
          <span>
            Possible duplicate: <strong>{duplicateMatch.title}</strong> already exists in this vault
            with {duplicateMatch.field === "cert_number" ? "cert" : "serial"} number{" "}
            <span className="font-mono">{duplicateMatch.value}</span>.
          </span>
          <Link
            to={`/items/${duplicateMatch.id}`}
            className="px-3 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs"
          >
            View Existing Item
          </Link>
        </div>
      )}

      {error && (
        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm flex flex-wrap items-center justify-between gap-2">
          <span>{error}</span>
          {planLimitError && (
            <Link
              to="/settings#billing"
              className="px-3 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs"
            >
              Upgrade Plan
            </Link>
          )}
        </div>
      )}

      {/* Collapsible Item Details Accordion */}
      <div className="rounded-2xl bg-slate-900 border border-slate-800 overflow-hidden">
        <button
          type="button"
          aria-expanded={detailsOpen}
          aria-controls="scan-item-details-panel"
          onClick={() => setDetailsOpen((open) => !open)}
          className="w-full flex items-center justify-between gap-3 px-5 py-4 text-left hover:bg-slate-800/40 transition"
        >
          <div className="flex items-center gap-3 min-w-0">
            {detailsOpen ? (
              <ChevronDown className="h-4 w-4 shrink-0 text-amber-400" />
            ) : (
              <ChevronRight className="h-4 w-4 shrink-0 text-slate-400" />
            )}
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-sm font-semibold text-slate-100">Item Details</span>
                {hasDetailsInfo && (
                  <span className="px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-500/30 text-[11px] font-medium text-amber-300">
                    Ready to review
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-400 truncate mt-0.5">
                {form.title.trim()
                  ? form.title.trim()
                  : hasDetailsInfo
                    ? "Review identified details and save to vault"
                    : "Opens automatically after AI scan, or click to enter details manually"}
              </p>
            </div>
          </div>
          <span className="text-xs font-medium text-slate-400 shrink-0">
            {detailsOpen ? "Hide" : "Show"}
          </span>
        </button>

        {detailsOpen && (
          <div id="scan-item-details-panel" className="border-t border-slate-800 p-5">
            <ScanDetailsForm
              form={form}
              setForm={setForm}
              flatContainers={flatContainers}
              saving={saving}
              onSubmit={handleSave}
              onSaveAndScanNext={() => void saveItemCore(true)}
              geigerSerialRequired={geigerSerialRequired}
              hasReversePhoto={hasReversePhoto}
              spotChecks={spotChecks}
              experienceMode={normalizeExperienceMode(
                (qc.getQueryData(["me"]) as { experience_mode?: string } | undefined)?.experience_mode,
              )}
              onExperienceModeChange={(mode: ExperienceMode) => {
                void api.updateProfile({ experience_mode: mode }).then(() => {
                  qc.invalidateQueries({ queryKey: ["me"] });
                });
              }}
              obversePreviewUrl={files.find((f) => f.label === "OBVERSE")?.preview || files[0]?.preview || null}
              reversePreviewUrl={files.find((f) => f.label === "REVERSE")?.preview || files[1]?.preview || null}
              onConfirmVariety={(chk) => {
                setForm((prev) => {
                  const code = (chk.catalog_code || "").toUpperCase();
                  return {
                    ...prev,
                    variety: chk.title,
                    error_type: chk.error_type || prev.error_type,
                    attribution_status: "CONFIRMED",
                    error_classification: "DIE_VARIETY",
                    pmd_type: "NONE",
                    fs_number: code.startsWith("FS-") ? chk.catalog_code || prev.fs_number : prev.fs_number,
                    vam_number: code.startsWith("VAM-") ? chk.catalog_code || prev.vam_number : prev.vam_number,
                    overton_number: code.startsWith("O-") ? chk.catalog_code || prev.overton_number : prev.overton_number,
                    sheldon_number:
                      code.startsWith("S-") || code.startsWith("NC-")
                        ? chk.catalog_code || prev.sheldon_number
                        : prev.sheldon_number,
                    coneca_number: /^(DDO|DDR|RPM|OMM|DMO|BIE|RPD)-/.test(code)
                      ? chk.catalog_code || prev.coneca_number
                      : prev.coneca_number,
                  };
                });
              }}
            />
          </div>
        )}

      {guidedModalOpen && (
        <GuidedCameraModal
          open={guidedModalOpen}
          onClose={() => setGuidedModalOpen(false)}
          onComplete={({ frontFile, backFile, detectedShape, prefilledCert, identifySession }) => {
            setGuidedModalOpen(false);
            setForm((prev) => {
              let withShape = {
                ...prev,
                category: applyGuidedShapeCategory(prev.category, detectedShape),
              };
              if (prefilledCert?.cert_number) {
                withShape = {
                  ...withShape,
                  cert_number: prefilledCert.cert_number,
                  grading_service: prefilledCert.grading_service || withShape.grading_service,
                  grade: prefilledCert.grade || withShape.grade,
                };
              }
              const { nextForm, matched } = mergeGuidedIdentifyFields(withShape, identifySession);
              setDetailsOpen((open) => open || matched || Boolean(prefilledCert?.cert_number));
              return nextForm;
            });
            const captures = backFile ? [frontFile, backFile] : [frontFile];
            ingestFiles(captures, "OBVERSE", "CAMERA");
          }}
          initialShape="auto"
        />
      )}
      </div>
    </div>
  );
}

