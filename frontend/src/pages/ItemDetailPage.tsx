import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  AlertTriangle,
  Camera,
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  ExternalLink,
  Lock,
  Maximize2,
  Pencil,
  Receipt,
  RotateCw,
  Sparkles,
  Star,
  Trash2,
  Unlock,
  Upload,
  WifiOff,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { useEffect, useId, useState } from "react";
import { Modal } from "../components/Modal";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { GetQuotesModal } from "../components/liquidity/GetQuotesModal";
import { RecordSaleModal } from "../components/tax/RecordSaleModal";
import { SignedImage } from "../components/SignedImage";
import { VerificationLabPanel } from "../components/VerificationLabPanel";
import { useToast } from "../components/ToastProvider";
import { useAppraisalJob } from "../hooks/useAppraisalJob";
import { sanitizeExternalUrl } from "../lib/urlSafety";
import {
  api,
  ApiError,
  getActiveWorkspaceId,
  type CollectionItem,
  type ContainerNode,
  type ItemPhoto,
  type UserWorkspace,
  type ValuationHistoryEntry,
} from "../lib/api";
import { usePrivacyBlur } from "../lib/privacyBlur";
import { useWorkspacePermissions } from "../lib/workspaceContext";
import {
  CARD_GRADING_SERVICES,
  CATEGORY_LABELS,
  GRADING_SERVICE_OPTIONS,
  METAL_LABELS,
  SORT_CATEGORY_LABELS,
  SORT_CATEGORY_ORDER,
  STATUS_LABELS,
  formatEnteredWeight,
  formatOz,
  formatUsd,
  hasPreciousMetal,
  isBanknoteItem,
  isBullionItem,
  isCardItem,
} from "../lib/format";
import {
  SUPPORTED_IMAGE_ACCEPT,
  convertHeicToJpeg,
  isHeicFile,
  isSupportedImageFile,
  normalizeImageFileForUpload,
} from "../lib/imageUtils";
import { cacheItemSnapshot, getCachedItemSnapshot } from "../lib/offlineCache";
import { AppraisalProgressBanner } from "../components/valuation/AppraisalProgressBanner";
import { BanknoteSpecsCard } from "../components/valuation/BanknoteSpecsCard";
import { CardSpecsCard } from "../components/valuation/CardSpecsCard";
import { CollectibilityThesisCard } from "../components/valuation/CollectibilityThesisCard";
import { EstimatedGradeCard } from "../components/valuation/EstimatedGradeCard";
import { NumismaticSpecsCard } from "../components/valuation/NumismaticSpecsCard";
import { ValuationBreakdownCard } from "../components/valuation/ValuationBreakdownCard";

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

export function getItemPhotoAspectClass(item: CollectionItem): string {
  const isSlab = Boolean(item.grading_service && item.grading_service !== "NONE");
  if (item.category === "CARD" || isSlab) {
    return "aspect-[2.5/3.5] max-h-[620px]";
  }
  if (item.category === "PAPER") {
    return "aspect-[3/2] max-h-[460px]";
  }
  return "aspect-square max-h-[520px]";
}

export function ItemDetailPage({ activeWorkspace }: { activeWorkspace?: UserWorkspace } = {}) {
  const { id } = useParams<{ id: string }>();
  return <ItemDetailContent key={id || "none"} id={id} activeWorkspace={activeWorkspace} />;
}

function ItemDetailContent({
  id,
  activeWorkspace,
}: {
  id: string | undefined;
  activeWorkspace?: UserWorkspace;
}) {
  const { workspace, canEdit } = useWorkspacePermissions(activeWorkspace);
  const { maskMoney, maskLocation, enabled: privacyBlurOn } = usePrivacyBlur();
  const activeWorkspaceId = workspace?.id ?? getActiveWorkspaceId() ?? "default";
  const [searchParams] = useSearchParams();
  const initialJobId = searchParams.get("job");
  const navigate = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const idPrefix = useId();
  const [activePhotoId, setActivePhotoId] = useState<string | null>(null);
  const [uploadLabel, setUploadLabel] = useState("AUTO");
  const [confirmDeleteItem, setConfirmDeleteItem] = useState(false);
  const [isSaleOpen, setIsSaleOpen] = useState(false);
  const [isQuotesOpen, setIsQuotesOpen] = useState(false);
  const [pendingDeletePhoto, setPendingDeletePhoto] = useState<ItemPhoto | null>(null);
  const [isRotating, setIsRotating] = useState(false);
  const [isEditing, setIsEditing] = useState(false);
  const [isLightboxOpen, setIsLightboxOpen] = useState(false);
  const [lightboxIndex, setLightboxIndex] = useState(0);
  const [lightboxZoom, setLightboxZoom] = useState(1);
  const [isOnline, setIsOnline] = useState(
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [offlineFallback, setOfflineFallback] = useState<{
    item: CollectionItem;
    valuations: ValuationHistoryEntry[];
    cachedAt: string;
  } | null>(null);
  const [initialEditForm, setInitialEditForm] = useState<Record<string, unknown> | null>(null);

  const { activeJob, timedOut, isPolling: isJobPolling, startJob, dismissJob } = useAppraisalJob({
    itemId: id,
    workspaceId: activeWorkspaceId,
    initialJobId,
  });
  const [editForm, setEditForm] = useState({
    title: "",
    category: "COIN",
    quantity: 1,
    year: "",
    country: "",
    denomination: "",
    series: "",
    mint_or_refiner: "",
    sort_category: "",
    sort_subcategory: "",
    status: "IN_COLLECTION",
    container_id: "",
    metal_type: "NONE",
    weight_value: "0",
    weight_unit: "OZ_T",
    purity: "0.999000",
    grading_service: "NONE",
    grade: "",
    cert_number: "",
    slab_designation: "",
    estimated_grade: "",
    serial_number: "",
    purchase_price: "",
    purchase_date: "",
    sold_price: "",
    sold_date: "",
    vendor: "",
    market_value_unit: "0.00",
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
  });

  useEffect(() => {
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  const {
    data: fetchedResult,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["item", activeWorkspaceId, id],
    queryFn: async () => {
      try {
        const live = await api.getItem(id!);
        setOfflineFallback(null);
        return { item: live, fromCache: false as const };
      } catch (err) {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403 || err.status === 404)) {
          throw err;
        }
        const cached = await getCachedItemSnapshot(id!, { workspaceId: activeWorkspaceId });
        if (cached) {
          setOfflineFallback(cached);
          return { item: cached.item, fromCache: true as const };
        }
        throw err;
      }
    },
    enabled: Boolean(id),
  });

  const { data: valuations = [] } = useQuery({
    queryKey: ["item-valuations", activeWorkspaceId, id],
    queryFn: () => api.getItemValuations(id!),
    enabled: Boolean(id) && isOnline,
  });

  const fetchedItem = fetchedResult?.item;
  const item = fetchedItem || offlineFallback?.item;
  const effectiveValuations = valuations.length > 0 ? valuations : offlineFallback?.valuations || [];

  useEffect(() => {
    if (fetchedResult && !fetchedResult.fromCache && isOnline) {
      void cacheItemSnapshot(fetchedResult.item, valuations, { workspaceId: activeWorkspaceId });
    }
  }, [fetchedResult, valuations, isOnline, activeWorkspaceId]);

  useEffect(() => {
    if (!isLightboxOpen) return;
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setIsLightboxOpen(false);
      } else if (e.key === "ArrowLeft") {
        setLightboxIndex((idx) => (idx > 0 ? idx - 1 : (item?.photos?.length || 1) - 1));
        setLightboxZoom(1);
      } else if (e.key === "ArrowRight") {
        setLightboxIndex((idx) => (idx < (item?.photos?.length || 1) - 1 ? idx + 1 : 0));
        setLightboxZoom(1);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isLightboxOpen, item?.photos?.length]);

  const { data: containers = [] } = useQuery({
    queryKey: ["containers", activeWorkspaceId],
    queryFn: api.getContainers,
  });

  const { data: certInfo } = useQuery({
    queryKey: ["cert-url", activeWorkspaceId, id],
    queryFn: () => api.getCertUrl(id!),
    enabled: Boolean(id),
  });

  const updateMut = useMutation({
    mutationFn: (payload: Record<string, unknown>) => api.updateItem(id!, payload),
    onSuccess: () => {
      setIsEditing(false);
      toast.success("Item updated.");
      qc.invalidateQueries({ queryKey: ["item", activeWorkspaceId, id] });
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["cert-url", activeWorkspaceId, id] });
      qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
      qc.invalidateQueries({ queryKey: ["containers", activeWorkspaceId] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to update item.");
    },
  });

  const appraiseMut = useMutation({
    mutationFn: () => api.appraiseItem(id!),
    onSuccess: (job) => {
      startJob(job);
      toast.info("Appraisal started.");
      qc.invalidateQueries({ queryKey: ["item", activeWorkspaceId, id] });
      qc.invalidateQueries({ queryKey: ["item-valuations", activeWorkspaceId, id] });
      qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to start appraisal.");
    },
  });

  const duplicateMut = useMutation({
    mutationFn: () => api.duplicateItem(id!),
    onSuccess: (cloned) => {
      toast.success(`Duplicated as "${cloned.title}".`);
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
      navigate(`/items/${cloned.id}`);
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to duplicate item.");
    },
  });

  const deleteMut = useMutation({
    mutationFn: () => api.deleteItem(id!),
    onSuccess: () => {
      setConfirmDeleteItem(false);
      toast.success("Item deleted.");
      qc.invalidateQueries({ queryKey: ["items"] });
      qc.invalidateQueries({ queryKey: ["portfolio-summary"] });
      qc.invalidateQueries({ queryKey: ["containers"] });
      navigate("/collection");
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to delete item.");
    },
  });

  const deletePhotoMut = useMutation({
    mutationFn: (photoId: string) => api.deletePhoto(id!, photoId),
    onSuccess: (_, deletedId) => {
      if (pendingDeletePhoto?.id === activePhotoId || deletedId === activePhotoId) {
        setActivePhotoId(null);
      }
      setPendingDeletePhoto(null);
      toast.success("Photo removed.");
      qc.invalidateQueries({ queryKey: ["item", activeWorkspaceId, id] });
      qc.invalidateQueries({ queryKey: ["items"] });
    },
    onError: (err: Error) => {
      toast.error(err.message || "Failed to delete photo.");
    },
  });

  async function handleAddPhoto(e: React.ChangeEvent<HTMLInputElement>) {
    const rawFile = e.target.files?.[0];
    e.target.value = "";
    if (!rawFile || !id) return;
    if (!isSupportedImageFile(rawFile)) {
      toast.error("Please select a supported image file (HEIC, JPEG, PNG, WebP, AVIF, TIFF, BMP).");
      return;
    }
    setIsRotating(true);
    try {
      const file = isHeicFile(rawFile) ? await convertHeicToJpeg(rawFile) : rawFile;
      const normalized = await normalizeImageFileForUpload(file, 2048, 0.92);
      const existingLabels = new Set((item?.photos || []).map((p) => p.label));
      const nextLabel =
        uploadLabel !== "AUTO"
          ? uploadLabel
          : !existingLabels.has("OBVERSE")
            ? "OBVERSE"
            : !existingLabels.has("REVERSE")
              ? "REVERSE"
              : "OTHER";
      const gradedCoinSlab =
        (nextLabel === "OBVERSE" || nextLabel === "REVERSE") &&
        item &&
        !["PSA", "BGS", "CGC", "SGC", "TAG", "PMG", "PCGS_BANKNOTE"].includes(item.grading_service) &&
        (item.category === "SLAB" || (item.grading_service && item.grading_service !== "NONE"));
      const uploaded = await api.uploadPhoto(id, normalized, nextLabel, !existingLabels.size, {
        autoCrop: true,
        ...(gradedCoinSlab
          ? { removeBackground: true, cleanCutout: true, shapeHint: "slab" }
          : {}),
      });
      setActivePhotoId(uploaded.id);
      toast.success("Photo uploaded.");
      qc.invalidateQueries({ queryKey: ["item", activeWorkspaceId, id] });
      qc.invalidateQueries({ queryKey: ["items"] });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Failed to upload photo.");
    } finally {
      setIsRotating(false);
    }
  }

  function startEditing() {
    const nextForm = {
      title: item!.title,
      category: item!.category,
      quantity: item!.quantity || 1,
      year: item!.year || "",
      country: item!.country || "",
      denomination: item!.denomination || "",
      series: item!.series || "",
      mint_or_refiner: item!.mint_or_refiner || "",
      sort_category: item!.sort_category || "",
      sort_subcategory: item!.sort_subcategory || "",
      status: item!.status,
      container_id: item!.container_id || "",
      metal_type: item!.metal_type || "NONE",
      weight_value: item!.weight_value || "0",
      weight_unit: item!.weight_unit || "OZ_T",
      purity: item!.purity || "0.999000",
      grading_service: item!.grading_service || "NONE",
      grade: item!.grade || "",
      cert_number: item!.cert_number || "",
      slab_designation: String(item!.attributes?.slab_designation || ""),
      estimated_grade: item!.estimated_grade || "",
      serial_number: item!.serial_number || "",
      purchase_price: item!.purchase_price ?? "",
      purchase_date: item!.purchase_date || "",
      sold_price: item!.sold_price ?? "",
      sold_date: item!.sold_date || "",
      vendor: item!.vendor || "",
      market_value_unit: item!.market_value_unit || "0.00",
      tagsText: (item!.tags || []).join(", "),
      notes: item!.notes || "",
      card_game: String(item!.card_game || item!.attributes?.card_game || ""),
      set_name: String(item!.set_name || item!.attributes?.set_name || ""),
      set_code: String(item!.set_code || item!.attributes?.set_code || ""),
      card_number: String(item!.card_number || item!.attributes?.card_number || ""),
      rarity: String(item!.rarity || item!.attributes?.rarity || ""),
      card_finish: String(item!.card_finish || item!.attributes?.card_finish || ""),
      card_edition: String(item!.card_edition || item!.attributes?.card_edition || ""),
      language: String(item!.language || item!.attributes?.language || ""),
      raw_condition: String(item!.raw_condition || item!.attributes?.raw_condition || ""),
    };
    setEditForm(nextForm);
    setInitialEditForm(nextForm);
    setIsEditing(true);
  }

  function rawCategoryForClearedSlab(currentCategory: string, prevService: string) {
    if (currentCategory !== "SLAB") return currentCategory;
    if (prevService === "PMG" || prevService === "PCGS_BANKNOTE") return "PAPER";
    if (CARD_GRADING_SERVICES.has(prevService) || isCardItem(item)) return "CARD";
    return "COIN";
  }

  function handleRemoveSlab() {
    const nextAttrs = { ...(item!.attributes || {}) };
    delete nextAttrs.slab_designation;
    updateMut.mutate({
      category: rawCategoryForClearedSlab(item!.category, item!.grading_service),
      grading_service: "NONE",
      grade: "",
      cert_number: "",
      attributes: nextAttrs,
    });
  }

  function handleSaveEdit(e: React.FormEvent) {
    e.preventDefault();
    const isRaw = editForm.grading_service === "NONE";
    const nextAttrs = { ...(item!.attributes || {}) };
    if (!isRaw && editForm.slab_designation.trim()) {
      nextAttrs.slab_designation = editForm.slab_designation.trim();
    } else {
      delete nextAttrs.slab_designation;
    }
    const payload: Record<string, unknown> = {
      title: editForm.title,
      category: editForm.category,
      quantity: Math.max(1, Math.floor(Number(editForm.quantity) || 1)),
      year: editForm.year.trim(),
      country: editForm.country.trim(),
      denomination: editForm.denomination.trim(),
      series: editForm.series.trim(),
      mint_or_refiner: editForm.mint_or_refiner.trim(),
      status: editForm.status,
      container_id: editForm.container_id || null,
      metal_type: editForm.metal_type,
      weight_value: editForm.weight_value || "0",
      weight_unit: editForm.weight_unit,
      purity: editForm.purity || "0.999000",
      grading_service: editForm.grading_service,
      grade: isRaw ? "" : editForm.grade,
      cert_number: isRaw ? "" : editForm.cert_number,
      estimated_grade: editForm.estimated_grade,
      serial_number: editForm.serial_number,
      purchase_price: editForm.purchase_price || null,
      purchase_date: editForm.purchase_date || null,
      sold_price: editForm.sold_price || null,
      sold_date: editForm.sold_date || null,
      vendor: editForm.vendor.trim(),
      market_value_unit: editForm.market_value_unit || "0.00",
      tags: editForm.tagsText
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean),
      attributes: nextAttrs,
      notes: editForm.notes,
    };
    if (isCardItem(item) || editForm.category === "CARD") {
      payload.card_game = editForm.card_game.trim();
      payload.set_name = editForm.set_name.trim();
      payload.set_code = editForm.set_code.trim();
      payload.card_number = editForm.card_number.trim();
      payload.rarity = editForm.rarity.trim();
      payload.card_finish = editForm.card_finish.trim();
      payload.card_edition = editForm.card_edition.trim();
      payload.language = editForm.language.trim();
      payload.raw_condition = editForm.raw_condition.trim();
    }
    if (
      editForm.sort_category !== (item!.sort_category || "") ||
      editForm.sort_subcategory !== (item!.sort_subcategory || "")
    ) {
      payload.sort_category = editForm.sort_category;
      payload.sort_subcategory = editForm.sort_subcategory.trim() || "Uncategorized";
    }

    let finalPayload: Record<string, unknown> = payload;
    if (initialEditForm) {
      const initIsRaw = initialEditForm.grading_service === "NONE";
      const initAttrs = { ...(item!.attributes || {}) };
      if (!initIsRaw && String(initialEditForm.slab_designation || "").trim()) {
        initAttrs.slab_designation = String(initialEditForm.slab_designation).trim();
      } else {
        delete initAttrs.slab_designation;
      }
      const initialNormalized: Record<string, unknown> = {
        title: initialEditForm.title,
        category: initialEditForm.category,
        quantity: Math.max(1, Math.floor(Number(initialEditForm.quantity) || 1)),
        year: String(initialEditForm.year || "").trim(),
        country: String(initialEditForm.country || "").trim(),
        denomination: String(initialEditForm.denomination || "").trim(),
        series: String(initialEditForm.series || "").trim(),
        mint_or_refiner: String(initialEditForm.mint_or_refiner || "").trim(),
        status: initialEditForm.status,
        container_id: initialEditForm.container_id || null,
        metal_type: initialEditForm.metal_type,
        weight_value: initialEditForm.weight_value || "0",
        weight_unit: initialEditForm.weight_unit,
        purity: initialEditForm.purity || "0.999000",
        grading_service: initialEditForm.grading_service,
        grade: initIsRaw ? "" : initialEditForm.grade,
        cert_number: initIsRaw ? "" : initialEditForm.cert_number,
        estimated_grade: initialEditForm.estimated_grade,
        serial_number: initialEditForm.serial_number,
        purchase_price: initialEditForm.purchase_price || null,
        purchase_date: initialEditForm.purchase_date || null,
        sold_price: initialEditForm.sold_price || null,
        sold_date: initialEditForm.sold_date || null,
        vendor: String(initialEditForm.vendor || "").trim(),
        market_value_unit: initialEditForm.market_value_unit || "0.00",
        tags: String(initialEditForm.tagsText || "")
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
        attributes: initAttrs,
        notes: initialEditForm.notes,
        card_game: String(initialEditForm.card_game || "").trim(),
        set_name: String(initialEditForm.set_name || "").trim(),
        set_code: String(initialEditForm.set_code || "").trim(),
        card_number: String(initialEditForm.card_number || "").trim(),
        rarity: String(initialEditForm.rarity || "").trim(),
        card_finish: String(initialEditForm.card_finish || "").trim(),
        card_edition: String(initialEditForm.card_edition || "").trim(),
        language: String(initialEditForm.language || "").trim(),
        raw_condition: String(initialEditForm.raw_condition || "").trim(),
      };
      const diff: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(payload)) {
        if (JSON.stringify(v) !== JSON.stringify(initialNormalized[k])) {
          diff[k] = v;
        }
      }
      finalPayload = diff;
    }

    if (Object.keys(finalPayload).length === 0) {
      setIsEditing(false);
      return;
    }
    updateMut.mutate(finalPayload);
  }

  if (isError && !item) {
    return (
      <div className="max-w-3xl mx-auto p-6 rounded-2xl bg-rose-950/20 border border-rose-500/30 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3 text-sm text-rose-200">
          <AlertCircle className="h-5 w-5 text-rose-400 shrink-0" />
          <span>{error instanceof Error ? error.message : "Failed to load item details."}</span>
        </div>
        <button
          type="button"
          onClick={() => refetch()}
          className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-100"
        >
          Retry
        </button>
      </div>
    );
  }

  if (isLoading || !item) {
    return <div className="text-sm text-slate-400">Loading item...</div>;
  }

  const activePhoto =
    (activePhotoId ? item.photos.find((p) => p.id === activePhotoId) : null) ||
    item.photos.find((p) => p.is_primary) ||
    item.photos[0] ||
    null;
  const displayUrl = activePhoto?.url || item.primary_photo_url;
  const slabDesignation = String(item.attributes?.slab_designation || "");
  const flatContainers = flattenContainers(containers);

  const PHOTO_LABEL_SHORT: Record<string, string> = {
    OBVERSE: "Front Coin",
    REVERSE: "Back Coin",
    SLAB_FRONT: "Full Slab Front",
    SLAB_BACK: "Full Slab Back",
    SLAB_LABEL: "Slab Label",
    ASSAY: "Assay",
    RECEIPT: "Receipt",
    OTHER: "Other",
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs text-slate-400 mb-1">
            <span>{CATEGORY_LABELS[item.category]}</span>
            <span>•</span>
            <span>{STATUS_LABELS[item.status] || item.status}</span>
            {item.container_name && (
              <>
                <span>•</span>
                <span>{maskLocation(item.container_name)}</span>
              </>
            )}
            {(item.sort_category || item.sort_subcategory) && (
              <>
                <span>•</span>
                <span className="text-amber-300/90">
                  {SORT_CATEGORY_LABELS[item.sort_category || ""] || item.sort_category}
                  {item.sort_subcategory ? ` › ${item.sort_subcategory}` : ""}
                </span>
                {item.sort_override && (
                  <span className="px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30 text-[10px]">
                    Pinned
                  </span>
                )}
              </>
            )}
          </div>
          <h1 className="text-2xl font-bold tracking-tight">{item.title}</h1>
          {(item.photo_verification_status === "FLAGGED" ||
            item.photo_verification_status === "OVERRIDDEN") && (
            <div className="mt-1.5 inline-flex items-center gap-1.5 rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-0.5 text-xs font-medium text-amber-300">
              <AlertTriangle className="h-3.5 w-3.5" />
              Photo Verification:{" "}
              {item.photo_verification_status === "OVERRIDDEN" ? "Overridden" : "Flagged"}
              {item.photo_verification_notes?.length
                ? ` — ${item.photo_verification_notes[0]}`
                : ""}
            </div>
          )}
          {item.physically_verified && (
            <div className="mt-1.5 inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
              PHYSICALLY VERIFIED
            </div>
          )}
        </div>
        <div className="flex items-center gap-2">
          {!canEdit ? (
            <span className="px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-800 text-xs font-medium text-sky-300">
              Read-Only Viewer
            </span>
          ) : (
            <>
              <button
                onClick={() => appraiseMut.mutate()}
                disabled={!isOnline || appraiseMut.isPending || isJobPolling}
                title={!isOnline ? "Unavailable while offline" : "Run multi-source appraisal"}
                className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white text-sm font-medium transition disabled:opacity-50"
              >
                <Sparkles className="h-4 w-4" />
                {appraiseMut.isPending || isJobPolling
                  ? "Appraising..."
                  : "Appraise Now"}
              </button>
              <button
                type="button"
                disabled={!isOnline || duplicateMut.isPending}
                onClick={() => duplicateMut.mutate()}
                className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-slate-200 text-sm font-medium transition disabled:opacity-50"
              >
                <Copy className="h-4 w-4" />
                {duplicateMut.isPending ? "Duplicating..." : "Duplicate Item"}
              </button>
              {item.status !== "SOLD" && item.status !== "WISHLIST" && (
                <>
                  <button
                    type="button"
                    disabled={!isOnline}
                    onClick={() => setIsQuotesOpen(true)}
                    title={!isOnline ? "Unavailable while offline" : "Get buyback/consignment quotes without sharing your address"}
                    className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-slate-200 text-sm font-medium transition disabled:opacity-50"
                  >
                    Get 3 Quotes
                  </button>
                  <button
                    type="button"
                    disabled={!isOnline}
                    onClick={() => setIsSaleOpen(true)}
                    title={!isOnline ? "Unavailable while offline" : "Record a full or partial sale (tax lots)"}
                    className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-slate-200 text-sm font-medium transition disabled:opacity-50"
                  >
                    <Receipt className="h-4 w-4 text-amber-400" />
                    Record Sale
                  </button>
                </>
              )}
              <button
                type="button"
                onClick={() => setConfirmDeleteItem(true)}
                className="p-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-rose-500/40 text-slate-400 hover:text-rose-400 transition"
                aria-label="Delete item"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </>
          )}
        </div>
      </div>

      {!isOnline && (
        <div className="rounded-2xl border border-amber-500/40 bg-amber-950/30 px-4 py-2.5 flex items-center gap-2.5 text-xs text-amber-200">
          <WifiOff className="h-4 w-4 text-amber-400 shrink-0" />
          <span>
            Offline mode — showing cached valuation breakdown and specifications
            {offlineFallback?.cachedAt ? ` (cached ${new Date(offlineFallback.cachedAt).toLocaleString()})` : ""}.
          </span>
        </div>
      )}

      <AppraisalProgressBanner
        job={activeJob}
        timedOut={timedOut}
        onDismiss={dismissJob}
        onRetry={canEdit ? () => appraiseMut.mutate() : undefined}
      />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Photo Gallery */}
        <div className="space-y-3">
          <div
            className={`w-full ${getItemPhotoAspectClass(
              item
            )} rounded-2xl bg-gradient-to-b from-slate-900 via-slate-900 to-slate-950 border border-slate-800 shadow-xl overflow-hidden flex items-center justify-center relative group/photo`}
          >
            {displayUrl ? (
              <button
                type="button"
                onClick={() => {
                  const photoIdx = item.photos.findIndex((p) => p.url === displayUrl);
                  setLightboxIndex(photoIdx >= 0 ? photoIdx : 0);
                  setLightboxZoom(1);
                  setIsLightboxOpen(true);
                }}
                className="h-full w-full flex items-center justify-center relative cursor-zoom-in focus:outline-none focus:ring-2 focus:ring-amber-500/50 rounded-2xl"
                title="Click to view full screen"
                aria-label="Open high-resolution photo in full screen lightbox"
              >
                <SignedImage
                  src={displayUrl}
                  variants={activePhoto?.variants}
                  placeholder={activePhoto?.placeholder}
                  sizes="(min-width:1024px) 50vw, 100vw"
                  displayWidth={640}
                  loading="eager"
                  cacheKey={`item:${item.id}:${activePhoto?.id || "primary"}`}
                  onRefreshUrl={() => void refetch()}
                  alt={item.title}
                  className="h-full w-full object-contain p-3.5 transition-transform duration-200 group-hover/photo:scale-[1.02]"
                />
                <div className="absolute bottom-3 left-3 bg-slate-950/80 backdrop-blur border border-slate-800 text-slate-300 text-xs px-2.5 py-1 rounded-lg opacity-0 group-hover/photo:opacity-100 transition flex items-center gap-1.5 pointer-events-none">
                  <Maximize2 className="h-3.5 w-3.5 text-amber-400" />
                  <span>Expand</span>
                </div>
              </button>
            ) : (
              <span className="text-sm text-slate-500">No photos attached</span>
            )}
            {canEdit && displayUrl && isOnline && activePhoto && (
                <div className="absolute top-3 right-3 flex items-center gap-1.5 z-10">
                  <button
                    type="button"
                    disabled={isRotating}
                    title="Rotate 90° clockwise"
                    onClick={async (e) => {
                      e.stopPropagation();
                      setIsRotating(true);
                      try {
                        const updated = await api.rotatePhoto(item.id, activePhoto.id, 90);
                        setActivePhotoId(updated.id);
                        toast.success("Photo rotated.");
                        qc.invalidateQueries({ queryKey: ["item", activeWorkspaceId, id] });
                        qc.invalidateQueries({ queryKey: ["items"] });
                      } catch (err) {
                        toast.error(err instanceof Error ? err.message : "Failed to rotate photo.");
                      } finally {
                        setIsRotating(false);
                      }
                    }}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950/85 hover:bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-slate-200 transition disabled:opacity-50"
                  >
                    <RotateCw className={`h-3.5 w-3.5 ${isRotating ? "animate-spin" : ""}`} />
                    Rotate 90°
                  </button>
                </div>
              )}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {item.photos.map((p) => (
              <div key={p.id} className="relative group">
                <button
                  type="button"
                  onClick={() => setActivePhotoId(p.id)}
                  className={`h-16 w-16 rounded-xl overflow-hidden border relative ${
                    activePhoto?.id === p.id ? "border-amber-400" : "border-slate-800"
                  }`}
                >
                  <SignedImage
                    src={p.thumbnail_url || p.url}
                    variants={p.variants}
                    placeholder={p.placeholder}
                    sizes="64px"
                    displayWidth={64}
                    width={64}
                    height={64}
                    cacheKey={`thumb:${item.id}:${p.id}`}
                    onRefreshUrl={() => void refetch()}
                    alt={p.label}
                    className="h-full w-full object-cover"
                  />
                  <span className="absolute inset-x-0 bottom-0 bg-slate-950/80 text-[9px] text-slate-200 px-1 py-0.5 text-center truncate">
                    {PHOTO_LABEL_SHORT[p.label] || p.label}
                  </span>
                </button>
                {canEdit && (
                  <>
                    <button
                      type="button"
                      title="Set as primary"
                      onClick={async () => {
                        try {
                          await api.setPrimaryPhoto(item.id, p.id);
                          toast.success("Primary photo updated.");
                          qc.invalidateQueries({ queryKey: ["item", id] });
                        } catch (err) {
                          toast.error(err instanceof Error ? err.message : "Failed to set primary photo.");
                        }
                      }}
                      className={`absolute -top-1 -right-1 p-1 rounded-full bg-slate-950 border border-slate-700 ${
                        p.is_primary ? "text-amber-400" : "text-slate-500 opacity-0 group-hover:opacity-100"
                      }`}
                    >
                      <Star className="h-3 w-3 fill-current" />
                    </button>
                    <button
                      type="button"
                      title="Delete photo"
                      aria-label={`Delete photo ${p.label}`}
                      onClick={() => setPendingDeletePhoto(p)}
                      className="absolute -top-1 -left-1 p-1 rounded-full bg-slate-950 border border-slate-700 text-slate-400 hover:text-rose-400 opacity-0 group-hover:opacity-100 focus:opacity-100 transition"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </>
                )}
              </div>
            ))}
            {canEdit && (
              <>
                <label className="h-16 w-16 rounded-xl border border-dashed border-amber-500/60 hover:border-amber-400 bg-amber-500/10 flex flex-col items-center justify-center text-amber-300 cursor-pointer text-[10px] focus-within:ring-2 focus-within:ring-amber-400">
                  <Camera className="h-4 w-4 mb-0.5" />
                  Camera
                  <input type="file" accept={SUPPORTED_IMAGE_ACCEPT} capture="environment" className="sr-only" onChange={handleAddPhoto} />
                </label>
                <label className="h-16 w-16 rounded-xl border border-dashed border-slate-700 hover:border-amber-500/50 flex flex-col items-center justify-center text-slate-400 cursor-pointer text-[10px] focus-within:ring-2 focus-within:ring-amber-400">
                  <Upload className="h-4 w-4 mb-0.5" />
                  Upload
                  <input type="file" accept={SUPPORTED_IMAGE_ACCEPT} className="sr-only" onChange={handleAddPhoto} />
                </label>
                <select
                  aria-label="Upload photo label"
                  value={uploadLabel}
                  onChange={(e) => setUploadLabel(e.target.value)}
                  className="h-9 px-2.5 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-300"
                >
                  <option value="AUTO">Label: Auto</option>
                  <option value="OBVERSE">Front Coin</option>
                  <option value="REVERSE">Back Coin</option>
                  <option value="SLAB_FRONT">Full Slab Front</option>
                  <option value="SLAB_BACK">Full Slab Back</option>
                  <option value="SLAB_LABEL">Slab Label</option>
                  <option value="ASSAY">Assay / CoA</option>
                  <option value="RECEIPT">Receipt</option>
                  <option value="OTHER">Other</option>
                </select>
              </>
            )}
          </div>
        </div>

        {/* Valuation & Specs */}
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800 flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <div className="text-xs text-slate-400">
                    Market Value {item.is_estimate ? "(Estimate)" : ""}
                  </div>
                  {canEdit && (
                    <button
                      type="button"
                      onClick={() => {
                        const isLocked = item.specs_provenance?.market_value_unit === "USER";
                        updateMut.mutate({ lock_market_value: !isLocked });
                      }}
                      disabled={!isOnline || updateMut.isPending}
                      title={
                        item.specs_provenance?.market_value_unit === "USER"
                          ? "Unlock market value for scheduled re-appraisal"
                          : "Lock market value against scheduled re-appraisal"
                      }
                      aria-label={
                        item.specs_provenance?.market_value_unit === "USER"
                          ? "Value Locked"
                          : "Lock Value"
                      }
                      className={`inline-flex items-center p-1 rounded-lg border transition ${
                        item.specs_provenance?.market_value_unit === "USER"
                          ? "bg-sky-500/20 text-sky-200 border-sky-500/40 hover:bg-sky-500/30"
                          : "bg-slate-800/80 text-slate-400 border-slate-700/60 hover:text-slate-200 hover:border-slate-500"
                      } disabled:opacity-50`}
                    >
                      {item.specs_provenance?.market_value_unit === "USER" ? (
                        <Lock className="h-3.5 w-3.5 text-sky-300" />
                      ) : (
                        <Unlock className="h-3.5 w-3.5" />
                      )}
                    </button>
                  )}
                </div>
                <div className="text-2xl font-mono font-bold text-amber-300 mt-1">
                  {formatUsd(item.total_market_value)}
                </div>
              </div>
              <div className="text-xs text-slate-500 mt-1">Source: {item.valuation_source}</div>
            </div>
            {isCardItem(item) ? (
              <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800">
                <div className="text-xs text-slate-400">Grade / Condition</div>
                <div className="text-2xl font-mono font-bold text-slate-100 mt-1">
                  {item.grading_service !== "NONE" && item.grade
                    ? `${item.grading_service} ${item.grade}`
                    : String(item.attributes?.raw_condition || item.grade || "Raw")}
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  {String(
                    item.attributes?.card_finish ||
                      item.attributes?.rarity ||
                      (item.serial_number ? `Serial: ${item.serial_number}` : "Trading Card")
                  )}
                </div>
              </div>
            ) : isBanknoteItem(item) && !hasPreciousMetal(item) ? (
              <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800">
                <div className="text-xs text-slate-400">Grade / Serial</div>
                <div className="text-2xl font-mono font-bold text-slate-100 mt-1">
                  {item.grading_service !== "NONE" && item.grade
                    ? `${item.grading_service} ${item.grade}`
                    : String(item.estimated_grade || item.grade || "Raw")}
                </div>
                <div className="text-xs text-slate-500 mt-1 truncate">
                  {item.serial_number
                    ? `Serial: ${item.serial_number}`
                    : item.series || "Paper Currency"}
                </div>
              </div>
            ) : (
              <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800">
                <div className="text-xs text-slate-400">Melt Value</div>
                <div className="text-2xl font-mono font-bold text-slate-100 mt-1">
                  {item.melt_incomplete ? "Melt incomplete" : formatUsd(item.total_melt_value)}
                </div>
                <div className="text-xs text-slate-500 mt-1">
                  Premium: {formatUsd(item.collector_premium_total)}
                </div>
              </div>
            )}
          </div>

          <div className="p-4 rounded-2xl bg-slate-900 border border-slate-800 space-y-2.5 text-sm">
            <div className="flex items-center justify-between pb-2 border-b border-slate-800">
              <h2 className="text-sm font-semibold text-slate-100 tracking-wide uppercase">
                Item Details
              </h2>
              {canEdit &&
                (!isEditing ? (
                  <button
                    type="button"
                    onClick={startEditing}
                    className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-amber-300 transition"
                    aria-label="Edit Details"
                  >
                    <Pencil className="h-3.5 w-3.5" /> Edit details
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => setIsEditing(false)}
                    className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-slate-200 transition"
                    aria-label="Cancel"
                  >
                    <X className="h-3.5 w-3.5" /> Cancel
                  </button>
                ))}
            </div>
            {item.year && (
              <div className="flex justify-between">
                <span className="text-slate-400">
                  {isCardItem(item)
                    ? "Release Year"
                    : isBanknoteItem(item)
                      ? "Series / Year"
                      : item.category === "BAR"
                        ? "Production Year / Vintage"
                        : "Year / Mint Date"}
                </span>
                <span className="font-mono">{item.year}</span>
              </div>
            )}
            {item.country && (
              <div className="flex justify-between">
                <span className="text-slate-400">Country</span>
                <span>{item.country}</span>
              </div>
            )}
            {item.denomination &&
              (item.category === "COIN" ||
                isBanknoteItem(item) ||
                (item.category !== "CARD" && item.category !== "BAR" && item.category !== "ROUND")) && (
              <div className="flex justify-between">
                <span className="text-slate-400">Denomination</span>
                <span className="font-mono">{item.denomination}</span>
              </div>
            )}
            {item.series && (
              <div className="flex justify-between">
                <span className="text-slate-400">Series</span>
                <span>{item.series}</span>
              </div>
            )}
            {item.mint_or_refiner && (
              <div className="flex justify-between">
                <span className="text-slate-400">
                  {isCardItem(item)
                    ? "Manufacturer / Publisher"
                    : isBanknoteItem(item)
                      ? "Issuing Bank / Printer"
                      : "Mint / Refiner"}
                </span>
                <span>{item.mint_or_refiner}</span>
              </div>
            )}
            <div className="flex justify-between items-center">
              <span className="text-slate-400">Quantity</span>
              <div className="flex items-center gap-2">
                {canEdit && (
                  <button
                    type="button"
                    aria-label="Decrease quantity"
                    disabled={item.quantity <= 1 || updateMut.isPending}
                    onClick={() => updateMut.mutate({ quantity: Math.max(1, item.quantity - 1) })}
                    className="h-6 w-6 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-mono text-xs flex items-center justify-center disabled:opacity-40"
                  >
                    -
                  </button>
                )}
                <span className="font-mono min-w-[1.5rem] text-center">{item.quantity}</span>
                {canEdit && (
                  <button
                    type="button"
                    aria-label="Increase quantity"
                    disabled={updateMut.isPending}
                    onClick={() => updateMut.mutate({ quantity: item.quantity + 1 })}
                    className="h-6 w-6 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-mono text-xs flex items-center justify-center disabled:opacity-40"
                  >
                    +
                  </button>
                )}
              </div>
            </div>
            {(hasPreciousMetal(item) || isBullionItem(item)) && (
              <div className="flex justify-between">
                <span className="text-slate-400">Metal &amp; Fine Weight</span>
                <span className="font-mono">
                  {METAL_LABELS[item.metal_type]} ({formatOz(Number(item.fine_troy_oz) * item.quantity)})
                </span>
              </div>
            )}
            {formatEnteredWeight(item) && (
              <div className="flex justify-between">
                <span className="text-slate-400">Weight</span>
                <span className="font-mono" data-testid="item-weight">
                  {formatEnteredWeight(item)}
                </span>
              </div>
            )}
            <div className="flex justify-between">
              <span className="text-slate-400">Cost Basis</span>
              <span className="font-mono">{maskMoney(formatUsd(item.purchase_price))}</span>
            </div>
            {item.purchase_date && (
              <div className="flex justify-between">
                <span className="text-slate-400">Purchase Date</span>
                <span className="font-mono">{item.purchase_date}</span>
              </div>
            )}
            {item.vendor && (
              <div className="flex justify-between">
                <span className="text-slate-400">Vendor</span>
                <span>{privacyBlurOn ? maskMoney("") : item.vendor}</span>
              </div>
            )}
            <div className="flex justify-between">
              <span className="text-slate-400">Unrealized P&amp;L</span>
              <span className="font-mono">{maskMoney(formatUsd(item.unrealized_gain_loss))}</span>
            </div>
            {(item.grading_service !== "NONE" ||
              item.category === "SLAB" ||
              Boolean(slabDesignation) ||
              Boolean(item.grade) ||
              Boolean(item.cert_number)) && (
              <div className="pt-2 border-t border-slate-800 space-y-2">
                <div className="flex justify-between items-center gap-2">
                  <span className="text-slate-400">Slabbed / Graded</span>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-amber-300">
                      {item.grading_service !== "NONE"
                        ? `${item.grading_service} ${item.grade}`.trim()
                        : "Slabbed"}
                    </span>
                    {canEdit && (
                      <button
                        type="button"
                        disabled={updateMut.isPending}
                        onClick={handleRemoveSlab}
                        className="px-2 py-0.5 rounded-lg bg-slate-800 hover:bg-rose-500/20 hover:text-rose-200 border border-slate-700 text-[11px] font-medium text-slate-300 disabled:opacity-40"
                      >
                        Remove Slab
                      </button>
                    )}
                  </div>
                </div>
                {slabDesignation && (
                  <div className="flex justify-between items-center">
                    <span className="text-slate-400">Slab Designation</span>
                    <span className="text-slate-200">{slabDesignation}</span>
                  </div>
                )}
                {item.cert_number && (
                  <div className="flex justify-between items-center">
                    <span className="text-slate-400">Slab Cert #</span>
                    {(() => {
                      const safeCertUrl = sanitizeExternalUrl(certInfo?.url);
                      return safeCertUrl ? (
                        <a
                          href={safeCertUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-amber-400 hover:text-amber-300 flex items-center gap-1 font-mono text-xs"
                        >
                          #{item.cert_number} <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      ) : (
                        <span className="font-mono text-xs">#{item.cert_number}</span>
                      );
                    })()}
                  </div>
                )}
              </div>
            )}
            {item.grading_service === "NONE" && item.estimated_grade && (
              <div className="flex justify-between pt-2 border-t border-slate-800">
                <span className="text-slate-400">Estimated Grade (Raw)</span>
                <span className="font-mono">{item.estimated_grade}</span>
              </div>
            )}
            {item.serial_number && (
              <div className="flex justify-between">
                <span className="text-slate-400">Serial Number</span>
                <span className="font-mono">{item.serial_number}</span>
              </div>
            )}
            {item.notes && (
              <div className="pt-2 border-t border-slate-800">
                <div className="text-xs text-slate-400 mb-1">Notes</div>
                <p className="text-xs text-slate-300 whitespace-pre-wrap">{item.notes}</p>
              </div>
            )}
          </div>

          {isEditing && (
            <form
              onSubmit={handleSaveEdit}
              className="p-4 rounded-2xl bg-slate-900 border border-amber-500/40 space-y-3 text-sm"
            >
              <div className="text-xs font-semibold uppercase tracking-wider text-amber-300">
                Edit Item &amp; Slab Details
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="sm:col-span-2">
                  <label htmlFor={`${idPrefix}-title`} className="block text-xs text-slate-400 mb-1">Title</label>
                  <input
                    id={`${idPrefix}-title`}
                    required
                    value={editForm.title}
                    onChange={(e) => setEditForm({ ...editForm, title: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor={`${idPrefix}-category`} className="block text-xs text-slate-400 mb-1">Category</label>
                  <select
                    id={`${idPrefix}-category`}
                    value={editForm.category}
                    onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  >
                    {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="edit-quantity" className="block text-xs text-slate-400 mb-1">Quantity</label>
                  <input
                    id="edit-quantity"
                    type="number"
                    min={1}
                    step={1}
                    required
                    value={editForm.quantity}
                    onChange={(e) =>
                      setEditForm({ ...editForm, quantity: Math.max(1, Number(e.target.value) || 1) })
                    }
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm font-mono"
                  />
                </div>
                <div>
                  <label htmlFor={`${idPrefix}-status`} className="block text-xs text-slate-400 mb-1">Status</label>
                  <select
                    id={`${idPrefix}-status`}
                    value={editForm.status}
                    onChange={(e) => setEditForm({ ...editForm, status: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  >
                    {Object.entries(STATUS_LABELS).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor={`${idPrefix}-container`} className="block text-xs text-slate-400 mb-1">Container</label>
                  <select
                    id={`${idPrefix}-container`}
                    value={editForm.container_id}
                    onChange={(e) => setEditForm({ ...editForm, container_id: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  >
                    <option value="">Unassigned</option>
                    {flatContainers.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor={`${idPrefix}-sort-category`} className="block text-xs text-slate-400 mb-1">
                    Primary Sort Group (Override)
                  </label>
                  <select
                    id={`${idPrefix}-sort-category`}
                    aria-label="Primary Sort Group"
                    value={editForm.sort_category}
                    onChange={(e) => setEditForm({ ...editForm, sort_category: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  >
                    <option value="">Auto</option>
                    {SORT_CATEGORY_ORDER.map((k) => (
                      <option key={k} value={k}>
                        {SORT_CATEGORY_LABELS[k]}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor={`${idPrefix}-sort-subcategory`} className="block text-xs text-slate-400 mb-1">
                    Sub-Category (Country / Ancient / Mint)
                  </label>
                  <div className="flex items-center gap-2">
                    <input
                      id={`${idPrefix}-sort-subcategory`}
                      aria-label="Sub-Category"
                      type="text"
                      value={editForm.sort_subcategory}
                      onChange={(e) =>
                        setEditForm({ ...editForm, sort_subcategory: e.target.value })
                      }
                      placeholder="e.g., United States, Mexico, Ancient, Geiger"
                      className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                    />
                    {item.sort_override && (
                      <button
                        type="button"
                        onClick={() => updateMut.mutate({ sort_override: false })}
                        className="shrink-0 px-2.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-slate-200"
                      >
                        Reset to Auto-Sort
                      </button>
                    )}
                  </div>
                </div>
                <div>
                  <div className="flex items-center justify-between mb-1">
                    <label htmlFor="edit-grading-service" className="block text-xs text-slate-400">
                      Grading Service
                    </label>
                    {(editForm.grading_service !== "NONE" || editForm.category === "SLAB") && (
                      <button
                        type="button"
                        onClick={() =>
                          setEditForm({
                            ...editForm,
                            category: rawCategoryForClearedSlab(
                              editForm.category,
                              editForm.grading_service
                            ),
                            grading_service: "NONE",
                            grade: "",
                            cert_number: "",
                            slab_designation: "",
                          })
                        }
                        className="text-[11px] text-rose-300 hover:text-rose-200"
                      >
                        Remove Slab / Mark Raw
                      </button>
                    )}
                  </div>
                  <select
                    id="edit-grading-service"
                    value={editForm.grading_service}
                    onChange={(e) => {
                      const nextSvc = e.target.value;
                      if (nextSvc === "NONE") {
                        setEditForm({
                          ...editForm,
                          category: rawCategoryForClearedSlab(
                            editForm.category,
                            editForm.grading_service
                          ),
                          grading_service: "NONE",
                          grade: "",
                          cert_number: "",
                          slab_designation: "",
                        });
                      } else {
                        setEditForm({ ...editForm, grading_service: nextSvc });
                      }
                    }}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  >
                    {GRADING_SERVICE_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                {editForm.grading_service !== "NONE" ? (
                  <>
                    <div>
                      <label htmlFor={`${idPrefix}-grade`} className="block text-xs text-slate-400 mb-1">Certified Grade</label>
                      <input
                        id={`${idPrefix}-grade`}
                        value={editForm.grade}
                        onChange={(e) => setEditForm({ ...editForm, grade: e.target.value })}
                        placeholder="MS65, PF70 UC"
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor={`${idPrefix}-cert-number`} className="block text-xs text-slate-400 mb-1">Slab Cert #</label>
                      <input
                        id={`${idPrefix}-cert-number`}
                        value={editForm.cert_number}
                        onChange={(e) => setEditForm({ ...editForm, cert_number: e.target.value })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm font-mono"
                      />
                    </div>
                    <div>
                      <label htmlFor={`${idPrefix}-slab-designation`} className="block text-xs text-slate-400 mb-1">Slab Designation</label>
                      <input
                        id={`${idPrefix}-slab-designation`}
                        value={editForm.slab_designation}
                        onChange={(e) =>
                          setEditForm({ ...editForm, slab_designation: e.target.value })
                        }
                        placeholder="First Strike, DCAM, EPQ"
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                      />
                    </div>
                  </>
                ) : (
                  <div>
                    <label htmlFor={`${idPrefix}-est-grade`} className="block text-xs text-slate-400 mb-1">Estimated Grade</label>
                    <input
                      id={`${idPrefix}-est-grade`}
                      value={editForm.estimated_grade}
                      onChange={(e) =>
                        setEditForm({ ...editForm, estimated_grade: e.target.value })
                      }
                      className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                    />
                  </div>
                )}
                <div>
                  <label htmlFor={`${idPrefix}-serial-number`} className="block text-xs text-slate-400 mb-1">Serial #</label>
                  <input
                    id={`${idPrefix}-serial-number`}
                    value={editForm.serial_number}
                    onChange={(e) => setEditForm({ ...editForm, serial_number: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm font-mono"
                  />
                </div>
                <div>
                  <label htmlFor={`${idPrefix}-year`} className="block text-xs text-slate-400 mb-1">
                    {editForm.category === "CARD"
                      ? "Release Year"
                      : editForm.category === "PAPER"
                        ? "Series / Year Date"
                        : editForm.category === "BAR"
                          ? "Production Year / Vintage"
                          : "Year / Mint Date"}
                  </label>
                  <input
                    id={`${idPrefix}-year`}
                    value={editForm.year}
                    onChange={(e) => setEditForm({ ...editForm, year: e.target.value })}
                    placeholder={
                      editForm.category === "CARD"
                        ? "e.g. 1999, 2023"
                        : editForm.category === "PAPER"
                          ? "e.g. 1934, 2017A"
                          : "e.g. 2017A, 1921"
                    }
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm font-mono"
                  />
                </div>
                <div>
                  <label htmlFor={`${idPrefix}-country`} className="block text-xs text-slate-400 mb-1">Country</label>
                  <input
                    id={`${idPrefix}-country`}
                    value={editForm.country}
                    onChange={(e) => setEditForm({ ...editForm, country: e.target.value })}
                    placeholder="e.g. United States"
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
                {editForm.category !== "CARD" &&
                  editForm.category !== "BAR" &&
                  editForm.category !== "ROUND" && (
                    <div>
                      <label htmlFor={`${idPrefix}-denomination`} className="block text-xs text-slate-400 mb-1">Denomination</label>
                      <input
                        id={`${idPrefix}-denomination`}
                        value={editForm.denomination}
                        onChange={(e) => setEditForm({ ...editForm, denomination: e.target.value })}
                        placeholder="e.g. $100, $1"
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                      />
                    </div>
                  )}
                {editForm.category !== "BAR" && editForm.category !== "ROUND" && (
                  <div>
                    <label htmlFor={`${idPrefix}-series`} className="block text-xs text-slate-400 mb-1">Series</label>
                    <input
                      id={`${idPrefix}-series`}
                      value={editForm.series}
                      onChange={(e) => setEditForm({ ...editForm, series: e.target.value })}
                      placeholder={
                        editForm.category === "CARD"
                          ? "e.g. Base Set, Sun & Moon"
                          : "e.g. Federal Reserve Note, Morgan Dollar"
                      }
                      className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                    />
                  </div>
                )}
                <div>
                  <label htmlFor={`${idPrefix}-mint`} className="block text-xs text-slate-400 mb-1">
                    {editForm.category === "CARD"
                      ? "Manufacturer / Publisher"
                      : editForm.category === "PAPER"
                        ? "Issuing Bank / Printer"
                        : "Mint / Refiner"}
                  </label>
                  <input
                    id={`${idPrefix}-mint`}
                    value={editForm.mint_or_refiner}
                    onChange={(e) => setEditForm({ ...editForm, mint_or_refiner: e.target.value })}
                    placeholder={
                      editForm.category === "CARD"
                        ? "e.g. WotC, Nintendo, Topps"
                        : editForm.category === "PAPER"
                          ? "e.g. BEP, New York Fed"
                          : "e.g. U.S. Mint, BEP, Geiger"
                    }
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="edit-purchase-price" className="block text-xs text-slate-400 mb-1">
                    Purchase Price / Total Cost Basis ($)
                  </label>
                  <input
                    id="edit-purchase-price"
                    type="number"
                    step="0.01"
                    value={editForm.purchase_price}
                    onChange={(e) => setEditForm({ ...editForm, purchase_price: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                  {Math.max(1, Math.floor(Number(editForm.quantity) || 1)) > 1 &&
                    Number(editForm.purchase_price) > 0 && (
                      <p className="text-[11px] text-slate-400 mt-1">
                        ~{formatUsd(Number(editForm.purchase_price) / Math.max(1, Math.floor(Number(editForm.quantity) || 1)))} per unit across {Math.max(1, Math.floor(Number(editForm.quantity) || 1))} units
                      </p>
                    )}
                </div>
                <div>
                  <label htmlFor="edit-purchase-date" className="block text-xs text-slate-400 mb-1">
                    Purchase Date
                  </label>
                  <input
                    id="edit-purchase-date"
                    type="date"
                    value={editForm.purchase_date}
                    onChange={(e) => setEditForm({ ...editForm, purchase_date: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="edit-sold-price" className="block text-xs text-slate-400 mb-1">
                    Sold Price / Total ($)
                  </label>
                  <input
                    id="edit-sold-price"
                    type="number"
                    step="0.01"
                    value={editForm.sold_price}
                    onChange={(e) => setEditForm({ ...editForm, sold_price: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="edit-sold-date" className="block text-xs text-slate-400 mb-1">
                    Sold Date
                  </label>
                  <input
                    id="edit-sold-date"
                    type="date"
                    value={editForm.sold_date}
                    onChange={(e) => setEditForm({ ...editForm, sold_date: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
                <>
                  <div>
                    <label htmlFor="edit-metal-type" className="block text-xs text-slate-400 mb-1">
                      Metal Type
                    </label>
                    <select
                      id="edit-metal-type"
                      value={editForm.metal_type}
                      onChange={(e) => setEditForm({ ...editForm, metal_type: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                    >
                      {Object.entries(METAL_LABELS).map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </div>
                  {(editForm.metal_type !== "NONE" ||
                    editForm.category === "BAR" ||
                    editForm.category === "ROUND" ||
                    editForm.category === "COIN") && (
                    <div className="grid grid-cols-3 gap-2">
                      <div>
                        <label htmlFor="edit-weight-value" className="block text-xs text-slate-400 mb-1">
                          Weight
                        </label>
                        <input
                          id="edit-weight-value"
                          type="number"
                          step="0.0001"
                          value={editForm.weight_value}
                          onChange={(e) => setEditForm({ ...editForm, weight_value: e.target.value })}
                          className="w-full px-2.5 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                        />
                      </div>
                      <div>
                        <label htmlFor="edit-weight-unit" className="block text-xs text-slate-400 mb-1">
                          Unit
                        </label>
                        <select
                          id="edit-weight-unit"
                          value={editForm.weight_unit}
                          onChange={(e) => setEditForm({ ...editForm, weight_unit: e.target.value })}
                          className="w-full px-2 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                        >
                          <option value="OZ_T">ozt</option>
                          <option value="G">g</option>
                          <option value="KG">kg</option>
                          <option value="OZ_AVDP">oz</option>
                        </select>
                      </div>
                      <div>
                        <label htmlFor="edit-purity" className="block text-xs text-slate-400 mb-1">
                          Purity
                        </label>
                        <input
                          id="edit-purity"
                          type="number"
                          step="0.0001"
                          value={editForm.purity}
                          onChange={(e) => setEditForm({ ...editForm, purity: e.target.value })}
                          className="w-full px-2.5 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                        />
                      </div>
                    </div>
                  )}
                </>
                {(editForm.category === "PAPER" || editForm.category === "CARD") &&
                  editForm.metal_type === "NONE" && (
                  <div className="sm:col-span-2">
                    <button
                      type="button"
                      onClick={() =>
                        setEditForm({
                          ...editForm,
                          metal_type: "GOLD",
                          weight_value: editForm.category === "CARD" ? "0" : "0.001",
                          weight_unit: "OZ_T",
                          purity: "0.999000",
                        })
                      }
                      className="text-xs text-amber-400 hover:text-amber-300 transition"
                    >
                      {editForm.category === "CARD"
                        ? "+ Add Precious Metal Content (e.g. metal card)"
                        : "+ Add Precious Metal Content (e.g. Goldback)"}
                    </button>
                  </div>
                )}
                <div>
                  <label htmlFor={`${idPrefix}-vendor`} className="block text-xs text-slate-400 mb-1">Vendor</label>
                  <input
                    id={`${idPrefix}-vendor`}
                    value={editForm.vendor}
                    onChange={(e) => setEditForm({ ...editForm, vendor: e.target.value })}
                    placeholder="e.g. LCS, APMEX"
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor={`${idPrefix}-market-value`} className="block text-xs text-slate-400 mb-1">Market Value / Unit ($)</label>
                  <input
                    id={`${idPrefix}-market-value`}
                    type="number"
                    step="0.01"
                    value={editForm.market_value_unit}
                    onChange={(e) =>
                      setEditForm({ ...editForm, market_value_unit: e.target.value })
                    }
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label htmlFor="edit-tags" className="block text-xs text-slate-400 mb-1">
                    Tags (comma-separated)
                  </label>
                  <input
                    id="edit-tags"
                    value={editForm.tagsText}
                    onChange={(e) => setEditForm({ ...editForm, tagsText: e.target.value })}
                    placeholder="morgan, silver, key-date"
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
                {(isCardItem(item) || editForm.category === "CARD") && (
                  <div className="sm:col-span-2 grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-1 border-t border-slate-800/70">
                    <div>
                      <label htmlFor="edit-card-game" className="block text-xs text-slate-400 mb-1">
                        Card Game
                      </label>
                      <input
                        id="edit-card-game"
                        value={editForm.card_game}
                        onChange={(e) => setEditForm({ ...editForm, card_game: e.target.value })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="edit-set-name" className="block text-xs text-slate-400 mb-1">
                        Set Name
                      </label>
                      <input
                        id="edit-set-name"
                        value={editForm.set_name}
                        onChange={(e) => setEditForm({ ...editForm, set_name: e.target.value })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="edit-set-code" className="block text-xs text-slate-400 mb-1">
                        Set Code
                      </label>
                      <input
                        id="edit-set-code"
                        value={editForm.set_code}
                        onChange={(e) => setEditForm({ ...editForm, set_code: e.target.value })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="edit-card-number" className="block text-xs text-slate-400 mb-1">
                        Card #
                      </label>
                      <input
                        id="edit-card-number"
                        value={editForm.card_number}
                        onChange={(e) => setEditForm({ ...editForm, card_number: e.target.value })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="edit-rarity" className="block text-xs text-slate-400 mb-1">
                        Rarity
                      </label>
                      <input
                        id="edit-rarity"
                        value={editForm.rarity}
                        onChange={(e) => setEditForm({ ...editForm, rarity: e.target.value })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="edit-card-finish" className="block text-xs text-slate-400 mb-1">
                        Finish
                      </label>
                      <input
                        id="edit-card-finish"
                        value={editForm.card_finish}
                        onChange={(e) => setEditForm({ ...editForm, card_finish: e.target.value })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="edit-card-edition" className="block text-xs text-slate-400 mb-1">
                        Edition
                      </label>
                      <input
                        id="edit-card-edition"
                        value={editForm.card_edition}
                        onChange={(e) => setEditForm({ ...editForm, card_edition: e.target.value })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="edit-card-language" className="block text-xs text-slate-400 mb-1">
                        Language
                      </label>
                      <input
                        id="edit-card-language"
                        value={editForm.language}
                        onChange={(e) => setEditForm({ ...editForm, language: e.target.value })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                      />
                    </div>
                    <div>
                      <label htmlFor="edit-raw-condition" className="block text-xs text-slate-400 mb-1">
                        Raw Condition
                      </label>
                      <input
                        id="edit-raw-condition"
                        value={editForm.raw_condition}
                        onChange={(e) => setEditForm({ ...editForm, raw_condition: e.target.value })}
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                      />
                    </div>
                  </div>
                )}
                <div className="sm:col-span-2">
                  <label htmlFor={`${idPrefix}-notes`} className="block text-xs text-slate-400 mb-1">Notes</label>
                  <textarea
                    id={`${idPrefix}-notes`}
                    rows={2}
                    value={editForm.notes}
                    onChange={(e) => setEditForm({ ...editForm, notes: e.target.value })}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-sm"
                  />
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setIsEditing(false)}
                  className="px-3 py-1.5 rounded-xl bg-slate-800 text-xs text-slate-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={updateMut.isPending}
                  className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-50"
                >
                  <Check className="h-3.5 w-3.5" />
                  {updateMut.isPending ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>

      {/* Collector Intelligence: Why It's Valued Here, Collectibility & Numismatic Specs */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="space-y-6">
          <ValuationBreakdownCard
            key={`val-${item.id}`}
            item={item}
            latestHistory={effectiveValuations[0] || null}
            onReappraise={canEdit ? () => appraiseMut.mutate() : undefined}
            reappraising={appraiseMut.isPending || isJobPolling}
          />
          <CollectibilityThesisCard key={`thesis-${item.id}`} item={item} />
          <EstimatedGradeCard
            key={`grade-${item.id}`}
            item={item}
            isSaving={updateMut.isPending}
            onSaveGrade={
              canEdit
                ? async (estimated_grade) => {
                    await updateMut.mutateAsync({ estimated_grade });
                  }
                : undefined
            }
          />
        </div>
        {isCardItem(item) ? (
          <CardSpecsCard
            key={`card-specs-${item.id}`}
            item={item}
            isSaving={updateMut.isPending}
            onSaveSpecs={
              canEdit
                ? async (patch) => {
                    await updateMut.mutateAsync(patch);
                  }
                : undefined
            }
          />
        ) : isBanknoteItem(item) ? (
          <BanknoteSpecsCard
            key={`banknote-specs-${item.id}`}
            item={item}
            isSaving={updateMut.isPending}
            onSaveSpecs={
              canEdit
                ? async (patch) => {
                    await updateMut.mutateAsync(patch);
                  }
                : undefined
            }
          />
        ) : (
          <NumismaticSpecsCard
            key={`numismatic-specs-${item.id}`}
            item={item}
            isSaving={updateMut.isPending}
            onSaveSpecs={
              canEdit
                ? async (patch) => {
                    await updateMut.mutateAsync(patch);
                  }
                : undefined
            }
          />
        )}
      </div>

      <section className="mt-2" aria-label="Verification Lab">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400 mb-2">
          Verification
        </h2>
        <VerificationLabPanel itemId={item.id} physicallyVerified={item.physically_verified} />
      </section>

      <ConfirmDialog
        open={confirmDeleteItem}
        title="Delete Catalog Item?"
        description={`Permanently delete "${item.title}" and all attached photos? This action cannot be undone.`}
        confirmLabel="Delete Item"
        isPending={deleteMut.isPending}
        onCancel={() => setConfirmDeleteItem(false)}
        onConfirm={() => deleteMut.mutate()}
      />

      <ConfirmDialog
        open={pendingDeletePhoto !== null}
        title="Delete Photo?"
        description="Remove this photo permanently from storage?"
        confirmLabel="Delete Photo"
        isPending={deletePhotoMut.isPending}
        onCancel={() => setPendingDeletePhoto(null)}
        onConfirm={() => {
          if (pendingDeletePhoto) {
            deletePhotoMut.mutate(pendingDeletePhoto.id);
          }
        }}
      />

      {isSaleOpen && (
        <RecordSaleModal
          open={isSaleOpen}
          onClose={() => setIsSaleOpen(false)}
          item={{ id: item.id, title: item.title, quantity: item.quantity }}
        />
      )}

      {isQuotesOpen && (
        <GetQuotesModal
          open={isQuotesOpen}
          onClose={() => setIsQuotesOpen(false)}
          item={{ id: item.id, title: item.title }}
        />
      )}

      {isLightboxOpen && (() => {
        const currentPhoto = item.photos[lightboxIndex] || item.photos[0];
        // Progressive: fit-to-screen uses the 1080 variant; the 2048px original loads only when zoomed.
        const photoUrl =
          (lightboxZoom <= 1 ? currentPhoto?.variants?.["1080"]?.url : undefined) ||
          currentPhoto?.url ||
          displayUrl;
        return (
          <Modal
            open={isLightboxOpen}
            onClose={() => setIsLightboxOpen(false)}
            ariaLabel="Photo Lightbox"
            backdropClassName="fixed inset-0 z-50 bg-slate-950/95 backdrop-blur-md flex flex-col justify-between p-4 select-none"
            panelClassName="flex flex-col justify-between w-full h-full"
          >
            {/* Top controls */}
            <div
              className="flex items-center justify-between gap-3 text-slate-200 z-10 px-2 pt-2"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center gap-2 min-w-0">
                <span className="font-semibold text-sm truncate text-slate-100">{item.title}</span>
                {currentPhoto && (
                  <span className="px-2 py-0.5 rounded-full bg-slate-800 text-amber-300 text-xs font-medium shrink-0">
                    {PHOTO_LABEL_SHORT[currentPhoto.label] || currentPhoto.label}
                  </span>
                )}
                {item.photos.length > 1 && (
                  <span className="text-xs text-slate-400 shrink-0">
                    ({lightboxIndex + 1} of {item.photos.length})
                  </span>
                )}
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => setLightboxZoom((z) => Math.max(1, z - 0.5))}
                  disabled={lightboxZoom <= 1}
                  className="p-2 rounded-xl bg-slate-900 border border-slate-700 hover:bg-slate-800 text-slate-300 disabled:opacity-40 transition"
                  title="Zoom out"
                  aria-label="Zoom out"
                >
                  <ZoomOut className="h-4 w-4" />
                </button>
                <span className="text-xs font-mono text-slate-400 w-12 text-center">
                  {Math.round(lightboxZoom * 100)}%
                </span>
                <button
                  type="button"
                  onClick={() => setLightboxZoom((z) => Math.min(4, z + 0.5))}
                  disabled={lightboxZoom >= 4}
                  className="p-2 rounded-xl bg-slate-900 border border-slate-700 hover:bg-slate-800 text-slate-300 disabled:opacity-40 transition"
                  title="Zoom in"
                  aria-label="Zoom in"
                >
                  <ZoomIn className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => setIsLightboxOpen(false)}
                  className="p-2 rounded-xl bg-slate-900 border border-slate-700 hover:bg-rose-500/20 hover:text-rose-300 text-slate-300 transition ml-2"
                  title="Close (Esc)"
                  aria-label="Close lightbox"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            {/* Center image container */}
            <div
              className={`flex-1 overflow-auto flex p-4 relative ${
                lightboxZoom > 1 ? "items-start justify-start" : "items-center justify-center"
              }`}
              onClick={() => setIsLightboxOpen(false)}
            >
              {photoUrl && (
                <img
                  src={photoUrl}
                  alt={item.title}
                  style={
                    lightboxZoom > 1
                      ? { width: `${lightboxZoom * 100}%`, maxWidth: "none", maxHeight: "none" }
                      : undefined
                  }
                  className={
                    lightboxZoom > 1
                      ? "h-auto rounded-lg shadow-2xl cursor-zoom-out"
                      : "max-h-[85vh] max-w-[90vw] object-contain rounded-lg shadow-2xl cursor-zoom-in"
                  }
                  onClick={(e) => {
                    e.stopPropagation();
                    setLightboxZoom((z) => (z > 1 ? 1 : 2));
                  }}
                />
              )}

              {item.photos.length > 1 && (
                <>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setLightboxIndex((idx) =>
                        idx > 0 ? idx - 1 : item.photos.length - 1
                      );
                      setLightboxZoom(1);
                    }}
                    className="absolute left-4 top-1/2 -translate-y-1/2 p-3 rounded-full bg-slate-950/80 border border-slate-700 hover:bg-slate-800 text-slate-200 transition"
                    title="Previous photo (Left arrow)"
                    aria-label="Previous photo"
                  >
                    <ChevronLeft className="h-5 w-5" />
                  </button>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setLightboxIndex((idx) =>
                        idx < item.photos.length - 1 ? idx + 1 : 0
                      );
                      setLightboxZoom(1);
                    }}
                    className="absolute right-4 top-1/2 -translate-y-1/2 p-3 rounded-full bg-slate-950/80 border border-slate-700 hover:bg-slate-800 text-slate-200 transition"
                    title="Next photo (Right arrow)"
                    aria-label="Next photo"
                  >
                    <ChevronRight className="h-5 w-5" />
                  </button>
                </>
              )}
            </div>

            {/* Bottom hint */}
            <div
              className="text-center text-xs text-slate-400 pb-2 z-10"
              onClick={(e) => e.stopPropagation()}
            >
              Click image to toggle 2x zoom • Arrow keys to switch photos • Esc to close
            </div>
          </Modal>
        );
      })()}
    </div>
  );
}

