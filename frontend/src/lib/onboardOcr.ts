/**
 * Optional native browser onboard OCR using the Shape Detection API (`TextDetector`).
 * Returns `{ available: false, fullText: "" }` cleanly on browsers without `TextDetector`.
 */

const MAX_ONBOARD_OCR_CHARS = 4000;

interface DetectedTextResult {
  rawValue?: string;
}

interface TextDetectorLike {
  detect(source: ImageBitmapSource): Promise<DetectedTextResult[]>;
}

type TextDetectorCtor = new () => TextDetectorLike;

function getTextDetectorCtor(): TextDetectorCtor | null {
  const ctor = (globalThis as { TextDetector?: unknown }).TextDetector;
  return typeof ctor === "function" ? (ctor as TextDetectorCtor) : null;
}

export function isBrowserOnboardOcrAvailable(): boolean {
  return getTextDetectorCtor() !== null;
}

export async function extractBrowserOnboardOcr(
  files: File[],
): Promise<{ available: boolean; fullText: string }> {
  const Detector = getTextDetectorCtor();
  if (!files.length || !Detector) {
    return { available: false, fullText: "" };
  }

  const detector = new Detector();
  const lines: string[] = [];
  const seen = new Set<string>();

  for (const file of files) {
    let bitmap: ImageBitmap | null = null;
    try {
      const source: ImageBitmapSource =
        typeof globalThis.createImageBitmap === "function"
          ? (bitmap = await globalThis.createImageBitmap(file))
          : file;
      const detected = await detector.detect(source);
      for (const entry of detected) {
        const text = String(entry.rawValue ?? "").trim();
        if (!text) continue;
        const key = text.toLowerCase();
        if (!seen.has(key)) {
          seen.add(key);
          lines.push(text);
        }
      }
    } catch {
      // Fail open so AI identification always runs even if browser OCR fails on one image.
    } finally {
      bitmap?.close();
    }
  }

  return {
    available: true,
    fullText: lines.join("\n").slice(0, MAX_ONBOARD_OCR_CHARS),
  };
}
