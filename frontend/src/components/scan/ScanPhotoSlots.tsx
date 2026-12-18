import {
  AlertTriangle,
  ArrowLeftRight,
  Camera,
  Crop,
  Layers,
  Loader2,
  Sparkles,
  Undo2,
  Upload,
  X,
} from "lucide-react";
import type { AutoCropResult } from "../../lib/autoCrop";
import { SUPPORTED_IMAGE_ACCEPT } from "../../lib/imageUtils";

/** A photo staged for identification / upload on the scan page. */
export interface StagedPhoto {
  file: File;
  label: string;
  preview: string;
  /** Pre-crop original, retained so the user can undo an automatic crop. */
  originalFile?: File;
  /** Metadata from client-side auto-crop so Front/Back pairs can be harmonized. */
  cropResult?: AutoCropResult;
  /** True when `file` is the result of client-side auto-crop. */
  autoCropped?: boolean;
  /**
   * Whether the server may apply its own edge-detect crop on upload. Disabled
   * once the client has cropped or the user has explicitly chosen the framing
   * (manual edit or undo), so user intent is never overridden.
   */
  serverAutoCrop: boolean;
  /** Non-blocking capture/staging quality hints (e.g., glare, clipped edges). */
  qualityWarnings?: string[];
}

const PHOTO_LABEL_OPTIONS = [
  { value: "OBVERSE", label: "Front" },
  { value: "REVERSE", label: "Back" },
  { value: "SLAB_FRONT", label: "Slab Front" },
  { value: "SLAB_BACK", label: "Slab Back" },
  { value: "SLAB_LABEL", label: "Slab Label" },
  { value: "ASSAY", label: "Assay" },
  { value: "RECEIPT", label: "Receipt" },
];

interface ScanPhotoSlotsProps {
  files: StagedPhoto[];
  batchMode: boolean;
  fastBulkMode: boolean;
  batchProgress: string | null;
  saving: boolean;
  identifying: boolean;
  hasObverse: boolean;
  hasReverse: boolean;
  missingRequiredSides: boolean;
  missingSidesMessage: string;
  barcodeHint: string;
  onBarcodeHintChange: (value: string) => void;
  onToggleBatchMode: () => void;
  onToggleFastBulk: (enabled: boolean) => void;
  onBatchCatalogAll: () => void;
  onRemovePhoto: (idx: number) => void;
  onEditPhoto: (idx: number) => void;
  onUndoAutoCrop: (idx: number) => void;
  onChangeLabel: (idx: number, nextLabel: string) => void;
  onSwapFrontBack: () => void;
  onIngestFiles: (picked: File[], defaultLabel: string, source: "CAMERA" | "UPLOAD") => void;
  onSkipBack: () => void;
  onIdentify: () => void;
}

function PhotoCard({
  photo,
  idx,
  onRemove,
  onEdit,
  onUndoAutoCrop,
  onChangeLabel,
}: {
  photo: StagedPhoto;
  idx: number;
  onRemove: (idx: number) => void;
  onEdit: (idx: number) => void;
  onUndoAutoCrop: (idx: number) => void;
  onChangeLabel: (idx: number, nextLabel: string) => void;
}) {
  return (
    <div className="flex flex-col rounded-2xl border border-slate-800 bg-slate-950/80 overflow-hidden">
      {/* Clean card header — no overlapping controls on the image */}
      <div className="flex items-center justify-between gap-2 border-b border-slate-800/80 px-3 py-2">
        <select
          aria-label={`Photo ${idx + 1} side`}
          value={photo.label}
          onChange={(e) => onChangeLabel(idx, e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-xs font-medium text-slate-200 focus:border-amber-400 focus:outline-none"
        >
          {PHOTO_LABEL_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>

        <div className="flex items-center gap-1">
          {photo.autoCropped && photo.originalFile && (
            <button
              type="button"
              onClick={() => onUndoAutoCrop(idx)}
              aria-label={`Undo auto-crop for ${photo.label} photo`}
              title="Auto-cropped to the item's edges. Click to restore the original photo."
              className="inline-flex items-center gap-1 rounded-lg border border-emerald-700/60 bg-emerald-950/70 px-2 py-1 text-[11px] font-medium text-emerald-300 hover:bg-emerald-900/80 transition"
            >
              <Undo2 className="h-3 w-3" />
              <span>Auto</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => onEdit(idx)}
            aria-label={`Crop or rotate ${photo.label} photo`}
            title="Crop or rotate photo"
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-[11px] font-medium text-slate-200 hover:border-amber-400/60 hover:text-amber-300 transition"
          >
            <Crop className="h-3 w-3" />
            <span className="hidden sm:inline">Crop</span>
          </button>
          <button
            type="button"
            onClick={() => onRemove(idx)}
            aria-label={`Remove ${photo.label} photo`}
            title="Remove photo"
            className="inline-flex h-7 w-7 items-center justify-center rounded-lg border border-slate-700 bg-slate-900 text-slate-400 hover:border-rose-500/50 hover:bg-rose-600/20 hover:text-rose-300 transition"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Crisp preview */}
      <div className="relative flex aspect-[4/3] w-full items-center justify-center bg-black/50 p-2">
        <img
          src={photo.preview}
          alt={`Upload ${idx + 1}`}
          className="max-h-full max-w-full rounded-lg object-contain"
        />
        {photo.qualityWarnings && photo.qualityWarnings.length > 0 && (
          <span
            title={photo.qualityWarnings.join(" ")}
            aria-label={`Quality warning for ${photo.label} photo`}
            className="absolute top-2 left-2 inline-flex h-6 w-6 items-center justify-center rounded-full bg-amber-500/90 text-slate-950 ring-1 ring-amber-300 shadow"
          >
            <AlertTriangle className="h-3.5 w-3.5" />
          </span>
        )}
      </div>
    </div>
  );
}

/**
 * Displays staged photos in a clean iOS-inspired Front/Back card layout
 * (or batch pairing grid when 4+ even photos are staged), plus the AI Identify bar.
 */
export function ScanPhotoSlots({
  files,
  batchMode,
  fastBulkMode,
  batchProgress,
  saving,
  identifying,
  hasObverse,
  hasReverse,
  missingRequiredSides,
  missingSidesMessage,
  barcodeHint,
  onBarcodeHintChange,
  onToggleBatchMode,
  onToggleFastBulk,
  onBatchCatalogAll,
  onRemovePhoto,
  onEditPhoto,
  onUndoAutoCrop,
  onChangeLabel,
  onSwapFrontBack,
  onIngestFiles,
  onSkipBack,
  onIdentify,
}: ScanPhotoSlotsProps) {
  const isBatchCapable = files.length >= 4 && files.length % 2 === 0;
  const frontIdx = files.findIndex((f) => f.label === "OBVERSE");
  const backIdx = files.findIndex((f) => f.label === "REVERSE");
  const canSwap = frontIdx !== -1 && backIdx !== -1;

  // Quality warnings aggregated across staged photos
  const allQualityWarnings = Array.from(
    new Set(files.flatMap((f) => f.qualityWarnings ?? []))
  );

  return (
    <div className="space-y-4">
      {isBatchCapable && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/40 bg-amber-500/10 p-3.5">
          <div className="flex items-center gap-2 text-xs font-medium text-amber-200">
            <Layers className="h-4 w-4 shrink-0 text-amber-400" />
            <span>
              {batchMode
                ? `Batch Auto-Pair: ${files.length / 2} items (Front + Back pairs) ready to catalog.`
                : `${files.length} photos attached to 1 item.`}
            </span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {batchMode && (
              <label
                htmlFor="fast-bulk-toggle"
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-200"
                title="Use local OCR & static catalog only (0 AI tokens, instant melt valuation, parallel uploads)."
              >
                <input
                  id="fast-bulk-toggle"
                  type="checkbox"
                  checked={fastBulkMode}
                  onChange={(e) => onToggleFastBulk(e.target.checked)}
                  className="h-3.5 w-3.5 accent-amber-500"
                />
                Fast Bulk (Local OCR, 0 AI)
              </label>
            )}
            <button
              type="button"
              onClick={onToggleBatchMode}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800 transition"
            >
              {batchMode ? "Use all for 1 item" : `Pair as ${files.length / 2} items`}
            </button>
            {batchMode && (
              <button
                type="button"
                disabled={saving}
                onClick={onBatchCatalogAll}
                className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400 disabled:opacity-50 transition"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {batchProgress || `Catalog All ${files.length / 2} Items`}
              </button>
            )}
          </div>
        </div>
      )}

      {/* Batch grid vs Single-Item 2-column Front/Back cards */}
      {batchMode && isBatchCapable ? (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {files.map((f, idx) => (
            <PhotoCard
              key={idx}
              photo={f}
              idx={idx}
              onRemove={onRemovePhoto}
              onEdit={onEditPhoto}
              onUndoAutoCrop={onUndoAutoCrop}
              onChangeLabel={onChangeLabel}
            />
          ))}
        </div>
      ) : (
        <div className="space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 relative">
            {files.slice(0, 2).map((f, idx) => (
              <PhotoCard
                key={idx}
                photo={f}
                idx={idx}
                onRemove={onRemovePhoto}
                onEdit={onEditPhoto}
                onUndoAutoCrop={onUndoAutoCrop}
                onChangeLabel={onChangeLabel}
              />
            ))}

            {/* Inviting Back Photo slot when only 1 photo is staged */}
            {files.length === 1 && (
              <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-slate-700 bg-slate-950/50 p-5 text-center min-h-[200px]">
                <div className="space-y-1">
                  <p className="text-sm font-medium text-slate-200">
                    {hasObverse && !hasReverse ? "Add Back Photo" : "Add Second Photo"}
                  </p>
                  <p className="text-xs text-slate-400">
                    {missingRequiredSides
                      ? hasObverse && !hasReverse
                        ? "Front photo staged. Add a Back (Reverse) photo for better accuracy, or skip back to continue."
                        : missingSidesMessage
                      : "Optional: add a Back photo anytime."}
                  </p>
                </div>
                <div className="flex flex-wrap items-center justify-center gap-2">
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 border border-slate-700 px-3.5 py-2 text-xs font-medium text-slate-100 transition focus-within:ring-2 focus-within:ring-amber-400">
                    <Camera className="h-3.5 w-3.5 text-amber-400" />
                    <span>Snap Back</span>
                    <input
                      type="file"
                      accept={SUPPORTED_IMAGE_ACCEPT}
                      capture="environment"
                      className="sr-only"
                      onChange={(e) => {
                        const picked = Array.from(e.target.files || []);
                        e.target.value = "";
                        onIngestFiles(picked, "REVERSE", "CAMERA");
                      }}
                    />
                  </label>
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 hover:border-slate-500 px-3.5 py-2 text-xs font-medium text-slate-200 transition focus-within:ring-2 focus-within:ring-amber-400">
                    <Upload className="h-3.5 w-3.5" />
                    <span>Upload Back</span>
                    <input
                      type="file"
                      accept={SUPPORTED_IMAGE_ACCEPT}
                      className="sr-only"
                      onChange={(e) => {
                        const picked = Array.from(e.target.files || []);
                        e.target.value = "";
                        onIngestFiles(picked, "REVERSE", "UPLOAD");
                      }}
                    />
                  </label>
                  {hasObverse && missingRequiredSides && (
                    <button
                      type="button"
                      onClick={onSkipBack}
                      className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-3.5 py-2 text-xs font-semibold text-amber-200 hover:bg-amber-500/20 transition"
                    >
                      Skip Back
                    </button>
                  )}
                </div>
              </div>
            )}
          </div>

          {canSwap && (
            <div className="flex justify-center">
              <button
                type="button"
                onClick={onSwapFrontBack}
                className="inline-flex items-center gap-1.5 rounded-full border border-slate-700 bg-slate-950 px-3 py-1 text-xs font-medium text-slate-300 hover:border-amber-400/50 hover:text-amber-300 transition"
              >
                <ArrowLeftRight className="h-3 w-3" />
                Swap Front &amp; Back
              </button>
            </div>
          )}

          {/* Extra photos (3rd+ photo in single-item mode) */}
          {files.length > 2 && (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              {files.slice(2).map((f, offset) => (
                <PhotoCard
                  key={offset + 2}
                  photo={f}
                  idx={offset + 2}
                  onRemove={onRemovePhoto}
                  onEdit={onEditPhoto}
                  onUndoAutoCrop={onUndoAutoCrop}
                  onChangeLabel={onChangeLabel}
                />
              ))}
            </div>
          )}
        </div>
      )}

      {allQualityWarnings.length > 0 && (
        <div
          role="status"
          className="flex items-start gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-xs text-amber-200"
        >
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
          <div className="space-y-0.5">
            {allQualityWarnings.map((warning) => (
              <div key={warning}>{warning}</div>
            ))}
          </div>
        </div>
      )}

      {missingRequiredSides && files.length >= 2 && (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
          <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
          <span className="flex-1 min-w-[200px]">{missingSidesMessage}</span>
          {hasObverse && (
            <button
              type="button"
              onClick={onSkipBack}
              className="px-3 py-1.5 rounded-lg border border-amber-400/50 text-amber-100 font-semibold hover:bg-amber-500/20 transition"
            >
              Skip Back
            </button>
          )}
        </div>
      )}

      {/* AI Identify Bar — clean, prominent, single-item only */}
      {!(batchMode && isBatchCapable) && (
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 pt-1">
          <input
            type="text"
            maxLength={64}
            value={barcodeHint}
            onChange={(e) => onBarcodeHintChange(e.target.value.slice(0, 64))}
            placeholder="Optional slab cert / barcode hint"
            className="flex-1 px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-slate-100 placeholder:text-slate-500 focus:border-amber-400/60 focus:outline-none"
          />
          <button
            type="button"
            onClick={onIdentify}
            disabled={identifying || missingRequiredSides}
            className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-indigo-500 hover:bg-indigo-400 text-white text-sm font-semibold transition disabled:opacity-50 shadow-sm min-h-[44px]"
          >
            {identifying ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Sparkles className="h-4 w-4" />
            )}
            {identifying ? "Identifying..." : "Identify with AI"}
          </button>
        </div>
      )}
    </div>
  );
}
