import { Camera, Crop, Lock, Maximize2, RotateCcw, RotateCw, Star, Trash2, Unlock, Upload } from "lucide-react";
import type { ChangeEvent } from "react";
import { SignedImage } from "../SignedImage";
import type { CollectionItem, ItemPhoto } from "../../lib/api";
import { SUPPORTED_IMAGE_ACCEPT } from "../../lib/imageUtils";

const PHOTO_LABEL_SHORT: Record<string, string> = {
  OBVERSE: "Front",
  REVERSE: "Back",
  SLAB_FRONT: "Slab Front",
  SLAB_BACK: "Slab Back",
  SLAB_LABEL: "Slab Label",
  ASSAY: "Assay",
  RECEIPT: "Receipt",
  OTHER: "Other",
};

interface ItemPhotosPanelProps {
  item: CollectionItem;
  activePhoto: ItemPhoto | null | undefined;
  displayUrl: string | null | undefined;
  aspectClass: string;
  canEdit: boolean;
  isOnline: boolean;
  isRotating: boolean;
  uploadLabel: string;
  onSelectPhoto: (photoId: string) => void;
  onOpenLightbox: (index: number) => void;
  onCropPhoto?: (photoId: string) => void;
  onRotatePhoto: (photoId: string) => void;
  onTogglePhotoLock?: (photoId: string, nextLocked: boolean) => void;
  onRevertPhoto?: (photoId: string) => void;
  onSetPrimaryPhoto: (photoId: string) => void;
  onRequestDeletePhoto: (photo: ItemPhoto) => void;
  onAddPhoto: (e: ChangeEvent<HTMLInputElement>) => void;
  onUploadLabelChange: (label: string) => void;
  onRefreshUrl: () => void;
}

/**
 * Interactive photo gallery, thumbnail strip, and upload/rotate/primary controls for Item Detail.
 */
export function ItemPhotosPanel({
  item,
  activePhoto,
  displayUrl,
  aspectClass,
  canEdit,
  isOnline,
  isRotating,
  uploadLabel,
  onSelectPhoto,
  onOpenLightbox,
  onCropPhoto,
  onRotatePhoto,
  onTogglePhotoLock,
  onRevertPhoto,
  onSetPrimaryPhoto,
  onRequestDeletePhoto,
  onAddPhoto,
  onUploadLabelChange,
  onRefreshUrl,
}: ItemPhotosPanelProps) {
  return (
    <div className="space-y-3">
      <div
        className={`w-full ${aspectClass} rounded-2xl bg-gradient-to-b from-slate-900 via-slate-900 to-slate-950 border border-slate-800 shadow-xl overflow-hidden flex items-center justify-center relative group/photo`}
      >
        {displayUrl ? (
          <button
            type="button"
            onClick={() => {
              const photoIdx = item.photos.findIndex((p) => p.url === displayUrl);
              onOpenLightbox(photoIdx >= 0 ? photoIdx : 0);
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
              onRefreshUrl={onRefreshUrl}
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
          <div className="absolute top-3 right-3 flex flex-wrap items-center justify-end gap-1.5 z-10">
            {onTogglePhotoLock && (
              <button
                type="button"
                title={activePhoto.is_locked ? "Unlock photo for automated cleanup" : "Lock photo against automated cleanup"}
                onClick={(e) => {
                  e.stopPropagation();
                  onTogglePhotoLock(activePhoto.id, !activePhoto.is_locked);
                }}
                className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs transition ${
                  activePhoto.is_locked
                    ? "bg-amber-500/20 text-amber-200 border-amber-500/50 hover:bg-amber-500/30"
                    : "bg-slate-950/85 hover:bg-slate-900 border-slate-700 text-slate-200"
                }`}
              >
                {activePhoto.is_locked ? <Lock className="h-3.5 w-3.5" /> : <Unlock className="h-3.5 w-3.5" />}
                {activePhoto.is_locked ? "Photo Locked" : "Lock Photo"}
              </button>
            )}
            {onRevertPhoto && activePhoto.has_reversible_original && (
              <button
                type="button"
                title="Revert to original uncleaned photo"
                onClick={(e) => {
                  e.stopPropagation();
                  onRevertPhoto(activePhoto.id);
                }}
                className="inline-flex items-center gap-1 rounded-lg bg-slate-950/85 hover:bg-slate-900 border border-sky-500/50 px-2.5 py-1.5 text-xs text-sky-200 transition"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Revert to Original
              </button>
            )}
            {onCropPhoto && (
              <button
                type="button"
                disabled={isRotating}
                title="Crop photo in-place"
                aria-label="Crop photo"
                onClick={(e) => {
                  e.stopPropagation();
                  onCropPhoto(activePhoto.id);
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950/85 hover:bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-slate-200 transition disabled:opacity-50"
              >
                <Crop className="h-3.5 w-3.5" />
                Crop
              </button>
            )}
            <button
              type="button"
              disabled={isRotating}
              title="Rotate 90° clockwise"
              onClick={(e) => {
                e.stopPropagation();
                onRotatePhoto(activePhoto.id);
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
              onClick={() => onSelectPhoto(p.id)}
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
                onRefreshUrl={onRefreshUrl}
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
                  onClick={() => onSetPrimaryPhoto(p.id)}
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
                  onClick={() => onRequestDeletePhoto(p)}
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
              <input
                type="file"
                accept={SUPPORTED_IMAGE_ACCEPT}
                capture="environment"
                className="sr-only"
                onChange={onAddPhoto}
              />
            </label>
            <label className="h-16 w-16 rounded-xl border border-dashed border-slate-700 hover:border-amber-500/50 flex flex-col items-center justify-center text-slate-400 cursor-pointer text-[10px] focus-within:ring-2 focus-within:ring-amber-400">
              <Upload className="h-4 w-4 mb-0.5" />
              Upload
              <input
                type="file"
                accept={SUPPORTED_IMAGE_ACCEPT}
                className="sr-only"
                onChange={onAddPhoto}
              />
            </label>
            <select
              aria-label="Upload photo label"
              value={uploadLabel}
              onChange={(e) => onUploadLabelChange(e.target.value)}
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
  );
}
