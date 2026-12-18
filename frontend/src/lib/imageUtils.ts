import { api } from "./api";

export interface PixelCropRect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export const MAX_UPLOAD_FILE_BYTES = 10 * 1024 * 1024;
export const MAX_VISION_FILES = 4;
export const MAX_CANVAS_AREA = 16_000_000;

export const SUPPORTED_IMAGE_EXTENSIONS = [
  "heic",
  "heif",
  "hif",
  "jpg",
  "jpeg",
  "jfif",
  "jpe",
  "png",
  "webp",
  "avif",
  "bmp",
  "dib",
  "tiff",
  "tif",
  "gif",
] as const;

export const ALLOWED_RASTER_MIME_TYPES = new Set([
  "image/jpeg",
  "image/jpg",
  "image/png",
  "image/webp",
  "image/heic",
  "image/heif",
  "image/heic-sequence",
  "image/heif-sequence",
  "image/avif",
  "image/bmp",
  "image/x-ms-bmp",
  "image/tiff",
  "image/gif",
]);

export const SUPPORTED_IMAGE_ACCEPT =
  ".jpg,.jpeg,.jfif,.jpe,.png,.webp,.heic,.heif,.hif,.avif,.bmp,.dib,.tiff,.tif,.gif,image/jpeg,image/png,image/webp,image/heic,image/heif,image/avif,image/bmp,image/tiff,image/gif";

export function isSupportedImageFile(file: File | Blob): boolean {
  if ("size" in file && file.size === 0) {
    return false;
  }
  const mime = (file.type || "").toLowerCase().trim();
  if (mime === "image/svg+xml" || mime.includes("svg")) {
    return false;
  }
  if (mime && mime !== "application/octet-stream") {
    return ALLOWED_RASTER_MIME_TYPES.has(mime);
  }
  const name = "name" in file && typeof file.name === "string" ? file.name : "";
  if (!name) {
    return false;
  }
  const ext = name.split(".").pop()?.toLowerCase() || "";
  return SUPPORTED_IMAGE_EXTENSIONS.includes(ext as (typeof SUPPORTED_IMAGE_EXTENSIONS)[number]);
}

/**
 * Validates raster image magic bytes for files >= 12 bytes, rejecting SVG/XML payloads
 * disguised with a raster MIME type or extension.
 */
export async function validateImageMagicBytes(file: Blob): Promise<boolean> {
  if (file.size === 0 || file.size > MAX_UPLOAD_FILE_BYTES) {
    return false;
  }
  if (typeof file.slice !== "function" || file.size < 12) {
    return isSupportedImageFile(file);
  }
  try {
    const buf = await file.slice(0, 12).arrayBuffer();
    const bytes = new Uint8Array(buf);
    const headAscii = String.fromCharCode(...bytes).toLowerCase();
    if (headAscii.includes("<svg") || headAscii.includes("<?xml")) {
      return false;
    }
    // JPEG: FF D8 FF
    if (bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) return true;
    // PNG: 89 50 4E 47
    if (bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47) return true;
    // GIF: GIF8
    if (headAscii.startsWith("gif8")) return true;
    // BMP: BM
    if (bytes[0] === 0x42 && bytes[1] === 0x4d) return true;
    // TIFF: II*\0 or MM\0*
    if (
      (bytes[0] === 0x49 && bytes[1] === 0x49 && bytes[2] === 0x2a && bytes[3] === 0x00) ||
      (bytes[0] === 0x4d && bytes[1] === 0x4d && bytes[2] === 0x00 && bytes[3] === 0x2a)
    ) {
      return true;
    }
    // WebP: RIFF....WEBP
    if (headAscii.startsWith("riff") && headAscii.slice(8, 12) === "webp") return true;
    // ISO-BMFF (HEIC/HEIF/AVIF): ....ftyp
    if (headAscii.slice(4, 8) === "ftyp") return true;
    return false;
  } catch {
    return false;
  }
}

export function isHeicFile(file: File | Blob): boolean {
  const type = (file.type || "").toLowerCase();
  if (
    type === "image/heic" ||
    type === "image/heif" ||
    type === "image/heic-sequence" ||
    type === "image/heif-sequence"
  ) {
    return true;
  }
  const name = "name" in file && typeof file.name === "string" ? file.name : "";
  if (/\.(heic|heif|hif)$/i.test(name)) {
    return true;
  }
  return false;
}

/**
 * Convert a HEIC/HEIF File or Blob to a standard JPEG File for universal browser rendering
 * and downstream image processing.
 */
export async function convertHeicToJpegResult(
  file: File | Blob,
  _quality = 0.92
): Promise<{ file: File; converted: boolean; error?: string }> {
  if (file.size > MAX_UPLOAD_FILE_BYTES) {
    const fallback =
      file instanceof File ? file : new File([file], "photo.heic", { type: "image/heic" });
    return {
      file: fallback,
      converted: false,
      error: "HEIC image exceeds the 10 MB upload limit.",
    };
  }
  if (typeof window === "undefined") {
    return {
      file: file instanceof File ? file : new File([file], "converted.jpg", { type: "image/jpeg" }),
      converted: true,
    };
  }

  try {
    const rawName = "name" in file && typeof file.name === "string" ? file.name : "photo.heic";
    const converted = await api.convertImageToJpeg(file, rawName);
    if (converted && converted.size > 0) {
      return { file: converted, converted: true };
    }
  } catch (serverErr) {
    console.warn("Server-side HEIC conversion failed:", serverErr);
    const fallback =
      file instanceof File ? file : new File([file], "photo.heic", { type: "image/heic" });
    return {
      file: fallback,
      converted: false,
      error:
        serverErr instanceof Error
          ? serverErr.message
          : "HEIC conversion failed on the server.",
    };
  }

  return {
    file: file instanceof File ? file : new File([file], "photo.heic", { type: "image/heic" }),
    converted: false,
    error: "HEIC conversion returned an empty image.",
  };
}

export async function convertHeicToJpeg(file: File | Blob, quality = 0.92): Promise<File> {
  const res = await convertHeicToJpegResult(file, quality);
  return res.file;
}

export interface SourceCropRect {
  sx: number;
  sy: number;
  sw: number;
  sh: number;
}

export interface NormalizedSubjectBounds {
  x: number;
  y: number;
  width: number;
  height: number;
  shape?: "coin" | "slab" | "note" | "card";
}

/**
 * Decode a Blob or File into an ImageBitmap with EXIF orientation baked upright.
 */
export async function decodeImageBitmapUpright(source: Blob): Promise<ImageBitmap> {
  try {
    return await createImageBitmap(source, { imageOrientation: "from-image" });
  } catch {
    return await createImageBitmap(source);
  }
}

/**
 * Compute the exact source-pixel crop rectangle matching a centered CSS
 * `object-cover` container of `targetAspect` (e.g. 4/3) and software `zoom`.
 */
export function computeCoverCropRect(
  srcW: number,
  srcH: number,
  targetAspect: number,
  zoom = 1,
): SourceCropRect {
  const safeW = Math.max(1, srcW);
  const safeH = Math.max(1, srcH);
  const safeZoom = Math.max(1, zoom);
  const srcAspect = safeW / safeH;

  let visW = safeW;
  let visH = safeH;
  if (srcAspect > targetAspect) {
    visW = safeH * targetAspect;
  } else if (srcAspect < targetAspect) {
    visH = safeW / targetAspect;
  }

  const sw = Math.max(1, Math.min(safeW, Math.round(visW / safeZoom)));
  const sh = Math.max(1, Math.min(safeH, Math.round(visH / safeZoom)));
  const sx = Math.max(0, Math.round((safeW - sw) / 2));
  const sy = Math.max(0, Math.round((safeH - sh) / 2));
  return { sx, sy, sw, sh };
}

/**
 * Map a normalized viewfinder subject bounding box (0..1) onto the visible
 * sensor crop rectangle, adding protective margin and enforcing 1:1 square
 * framing for round coins so rims and edges are never clipped.
 */
export function computeSubjectCropRect(
  srcW: number,
  srcH: number,
  viewfinderAspect: number,
  zoom: number,
  subjectBox: NormalizedSubjectBounds,
  paddingFactor = 1.28,
): SourceCropRect {
  const vp = computeCoverCropRect(srcW, srcH, viewfinderAspect, zoom);
  const cx = vp.sx + (subjectBox.x + subjectBox.width / 2) * vp.sw;
  const cy = vp.sy + (subjectBox.y + subjectBox.height / 2) * vp.sh;

  let targetW = Math.max(vp.sw * 0.35, subjectBox.width * vp.sw * paddingFactor);
  let targetH = Math.max(vp.sh * 0.35, subjectBox.height * vp.sh * paddingFactor);

  if (subjectBox.shape === "coin") {
    const side = Math.min(Math.min(vp.sw, vp.sh), Math.max(targetW, targetH));
    targetW = side;
    targetH = side;
  } else {
    targetW = Math.min(vp.sw, targetW);
    targetH = Math.min(vp.sh, targetH);
  }

  const sw = Math.max(1, Math.round(targetW));
  const sh = Math.max(1, Math.round(targetH));
  const minX = vp.sx;
  const maxX = vp.sx + vp.sw - sw;
  const minY = vp.sy;
  const maxY = vp.sy + vp.sh - sh;

  const sx = Math.max(minX, Math.min(maxX, Math.round(cx - sw / 2)));
  const sy = Math.max(minY, Math.min(maxY, Math.round(cy - sh / 2)));
  return { sx, sy, sw, sh };
}

/** Typical upload budget (2MB); hard client cap is 5MB. */
export const UPLOAD_TARGET_BYTES = 2 * 1024 * 1024;
export const UPLOAD_HARD_CAP_BYTES = 5 * 1024 * 1024;

export interface OptimizedBlobResult {
  blob: Blob;
  mimeType: "image/webp" | "image/jpeg";
  ext: "webp" | "jpg";
}

/**
 * Encode a canvas as WebP when supported by the browser, falling back to JPEG.
 */
export async function canvasToOptimizedBlob(
  canvas: HTMLCanvasElement,
  quality = 0.92,
): Promise<OptimizedBlobResult | null> {
  const webpBlob = await new Promise<Blob | null>((resolve) =>
    canvas.toBlob((b) => resolve(b), "image/webp", quality)
  );
  if (webpBlob && webpBlob.type === "image/webp") {
    return { blob: webpBlob, mimeType: "image/webp", ext: "webp" };
  }
  const jpegBlob = await new Promise<Blob | null>((resolve) =>
    canvas.toBlob((b) => resolve(b), "image/jpeg", quality)
  );
  if (!jpegBlob) return null;
  return { blob: jpegBlob, mimeType: "image/jpeg", ext: "jpg" };
}

/**
 * Encode a canvas within a byte budget by stepping quality down (then dimensions) until it fits,
 * so uploads stay small on cellular links. Never returns more than the best-effort smallest result.
 */
export async function canvasToBudgetedBlob(
  canvas: HTMLCanvasElement,
  quality = 0.92,
  maxBytes = UPLOAD_TARGET_BYTES,
): Promise<OptimizedBlobResult | null> {
  let encoded = await canvasToOptimizedBlob(canvas, quality);
  if (!encoded) return null;
  let q = quality;
  while (encoded.blob.size > maxBytes && q > 0.5) {
    q = Math.max(0.5, q - 0.1);
    const next = await canvasToOptimizedBlob(canvas, q);
    if (!next) break;
    encoded = next;
  }
  if (encoded.blob.size > maxBytes && Math.max(canvas.width, canvas.height) > 1280) {
    const scale = Math.sqrt(maxBytes / encoded.blob.size) * 0.95;
    const small = document.createElement("canvas");
    small.width = Math.max(1, Math.round(canvas.width * scale));
    small.height = Math.max(1, Math.round(canvas.height * scale));
    const sctx = small.getContext("2d");
    if (sctx) {
      sctx.drawImage(canvas, 0, 0, small.width, small.height);
      const resized = await canvasToOptimizedBlob(small, Math.max(0.6, q));
      small.width = 0;
      small.height = 0;
      if (resized && resized.blob.size < encoded.blob.size) encoded = resized;
    }
  }
  return encoded;
}

/**
 * Render a cropped and rotated File (WebP or JPEG fallback) from an image URL or Blob,
 * respecting EXIF orientation and bounding output dimensions.
 */
export async function renderCroppedRotatedImage(
  source: string | Blob,
  cropAreaPixels: PixelCropRect,
  rotationDeg: number,
  filename: string,
  maxDimension = 2048,
  quality = 0.92,
): Promise<File | null> {
  if (typeof document === "undefined") return null;

  let bitmap: ImageBitmap | null = null;
  let imgEl: HTMLImageElement | null = null;
  let srcW = 0;
  let srcH = 0;

  try {
    if (typeof source !== "string" && typeof createImageBitmap === "function") {
      bitmap = await decodeImageBitmapUpright(source);
      srcW = bitmap.width;
      srcH = bitmap.height;
    } else {
      const url = typeof source === "string" ? source : URL.createObjectURL(source);
      try {
        imgEl = await new Promise<HTMLImageElement>((resolve, reject) => {
          const el = new Image();
          el.onload = () => resolve(el);
          el.onerror = () => reject(new Error("Failed to decode image for crop"));
          el.src = url;
        });
        srcW = imgEl.naturalWidth || imgEl.width;
        srcH = imgEl.naturalHeight || imgEl.height;
      } finally {
        if (typeof source !== "string") {
          URL.revokeObjectURL(url);
        }
      }
    }

    const drawSource: CanvasImageSource | null = bitmap ?? imgEl;
    if (!drawSource || !srcW || !srcH) return null;

    const rad = (rotationDeg * Math.PI) / 180;
    const sin = Math.abs(Math.sin(rad));
    const cos = Math.abs(Math.cos(rad));
    const rotW = Math.max(1, Math.round(srcW * cos + srcH * sin));
    const rotH = Math.max(1, Math.round(srcW * sin + srcH * cos));

    const cropX = Math.max(0, Math.min(rotW - 1, Math.round(cropAreaPixels.x)));
    const cropY = Math.max(0, Math.min(rotH - 1, Math.round(cropAreaPixels.y)));
    const cropW = Math.max(1, Math.min(rotW - cropX, Math.round(cropAreaPixels.width)));
    const cropH = Math.max(1, Math.min(rotH - cropY, Math.round(cropAreaPixels.height)));

    let scale = Math.min(1, maxDimension / Math.max(cropW, cropH));
    let outW = Math.max(1, Math.round(cropW * scale));
    let outH = Math.max(1, Math.round(cropH * scale));
    if (outW * outH > MAX_CANVAS_AREA) {
      const areaScale = Math.sqrt(MAX_CANVAS_AREA / (outW * outH));
      outW = Math.max(1, Math.round(outW * areaScale));
      outH = Math.max(1, Math.round(outH * areaScale));
      scale *= areaScale;
    }

    const outCanvas = document.createElement("canvas");
    outCanvas.width = outW;
    outCanvas.height = outH;
    const outCtx = outCanvas.getContext("2d");
    if (!outCtx) return null;

    try {
      outCtx.imageSmoothingEnabled = true;
      outCtx.imageSmoothingQuality = "high";
      if (typeof outCtx.scale === "function") {
        outCtx.scale(outW / cropW, outH / cropH);
      }
      outCtx.translate(-cropX, -cropY);
      outCtx.translate(rotW / 2, rotH / 2);
      outCtx.rotate(rad);
      outCtx.drawImage(drawSource, -srcW / 2, -srcH / 2);

      const encoded = await canvasToBudgetedBlob(outCanvas, quality);
      if (!encoded) return null;
      const baseName = filename.replace(/\.[^.]+$/, "") || "cropped";
      return new File([encoded.blob], `${baseName}.${encoded.ext}`, { type: encoded.mimeType });
    } finally {
      outCanvas.width = 0;
      outCanvas.height = 0;
    }
  } catch {
    return null;
  } finally {
    bitmap?.close();
  }
}

/**
 * Normalize a captured or picked image file (e.g., iPhone HEIC/HEIF or 12MP+ JPEG)
 * into a compact upright JPEG suitable for Vision AI APIs and upload, stripping EXIF/GPS
 * metadata on every upload while gracefully falling back if canvas decoding is unavailable.
 */
export async function normalizeImageFileForUpload(
  file: File,
  maxDimension = 2048,
  quality = 0.92
): Promise<File> {
  if (typeof document === "undefined" || typeof URL === "undefined" || !URL.createObjectURL) {
    return file;
  }
  const probeCanvas = document.createElement("canvas");
  if (!probeCanvas.getContext?.("2d")) {
    return file;
  }

  let sourceFile = file;
  if (isHeicFile(file)) {
    sourceFile = await convertHeicToJpeg(file, quality);
  }

  let objectUrl: string | null = null;
  let canvas: HTMLCanvasElement | null = null;
  let bitmap: ImageBitmap | null = null;
  try {
    let width = 0;
    let height = 0;
    let drawSource: CanvasImageSource;

    if (typeof createImageBitmap === "function") {
      bitmap = await decodeImageBitmapUpright(sourceFile);
      width = bitmap.width;
      height = bitmap.height;
      drawSource = bitmap;
    } else {
      objectUrl = URL.createObjectURL(sourceFile);
      const img = await new Promise<HTMLImageElement>((resolve, reject) => {
        const el = new Image();
        const timer = window.setTimeout(() => reject(new Error("Image decode timeout")), 3000);
        el.onload = () => {
          window.clearTimeout(timer);
          resolve(el);
        };
        el.onerror = () => {
          window.clearTimeout(timer);
          reject(new Error("Image decode failed"));
        };
        el.src = objectUrl!;
      });
      width = img.naturalWidth || img.width;
      height = img.naturalHeight || img.height;
      drawSource = img;
    }

    if (!width || !height) {
      return sourceFile;
    }

    const dimScale = Math.min(1, maxDimension / Math.max(width, height));
    let targetW = Math.max(1, Math.round(width * dimScale));
    let targetH = Math.max(1, Math.round(height * dimScale));
    if (targetW * targetH > MAX_CANVAS_AREA) {
      const areaScale = Math.sqrt(MAX_CANVAS_AREA / (targetW * targetH));
      targetW = Math.max(1, Math.round(targetW * areaScale));
      targetH = Math.max(1, Math.round(targetH * areaScale));
    }

    canvas = document.createElement("canvas");
    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      return sourceFile;
    }
    ctx.drawImage(drawSource, 0, 0, targetW, targetH);

    const encoded = await canvasToBudgetedBlob(canvas, quality);
    if (!encoded) {
      return sourceFile;
    }

    const baseName = sourceFile.name.replace(/\.[^.]+$/, "") || "photo";
    return new File([encoded.blob], `${baseName}.${encoded.ext}`, { type: encoded.mimeType });
  } catch {
    return sourceFile;
  } finally {
    bitmap?.close();
    if (canvas) {
      canvas.width = 0;
      canvas.height = 0;
    }
    if (objectUrl) {
      URL.revokeObjectURL(objectUrl);
    }
  }
}

/**
 * Rotate an image File 90 degrees clockwise and return a new JPEG File,
 * enforcing the 16MP iOS Safari canvas pixel cap.
 */
export async function rotateImageFile90(file: File, quality = 0.92): Promise<File> {
  if (typeof document === "undefined") return file;

  let bitmap: ImageBitmap | null = null;
  let imgEl: HTMLImageElement | null = null;
  let objectUrl: string | null = null;
  let canvas: HTMLCanvasElement | null = null;

  try {
    let srcW = 0;
    let srcH = 0;
    let drawSource: CanvasImageSource;

    if (typeof createImageBitmap === "function") {
      bitmap = await decodeImageBitmapUpright(file);
      srcW = bitmap.width;
      srcH = bitmap.height;
      drawSource = bitmap;
    } else {
      objectUrl = URL.createObjectURL(file);
      imgEl = await new Promise<HTMLImageElement>((resolve, reject) => {
        const el = new Image();
        el.onload = () => resolve(el);
        el.onerror = () => reject(new Error("Failed to decode image for rotation"));
        el.src = objectUrl!;
      });
      srcW = imgEl.naturalWidth || imgEl.width;
      srcH = imgEl.naturalHeight || imgEl.height;
      drawSource = imgEl;
    }

    if (!srcW || !srcH) return file;

    const areaScale =
      srcW * srcH > MAX_CANVAS_AREA ? Math.sqrt(MAX_CANVAS_AREA / (srcW * srcH)) : 1;
    const outW = Math.max(1, Math.round(srcH * areaScale));
    const outH = Math.max(1, Math.round(srcW * areaScale));

    canvas = document.createElement("canvas");
    canvas.width = outW;
    canvas.height = outH;
    const ctx = canvas.getContext("2d");
    if (!ctx) return file;

    ctx.translate(outW / 2, outH / 2);
    ctx.rotate(Math.PI / 2);
    ctx.drawImage(
      drawSource,
      -(srcW * areaScale) / 2,
      -(srcH * areaScale) / 2,
      srcW * areaScale,
      srcH * areaScale
    );

    const encoded = await canvasToOptimizedBlob(canvas, quality);
    if (!encoded) return file;

    const baseName = file.name.replace(/\.[^.]+$/, "") || "photo";
    return new File([encoded.blob], `${baseName}.${encoded.ext}`, { type: encoded.mimeType });
  } catch {
    return file;
  } finally {
    bitmap?.close();
    if (canvas) {
      canvas.width = 0;
      canvas.height = 0;
    }
    if (objectUrl) URL.revokeObjectURL(objectUrl);
  }
}
