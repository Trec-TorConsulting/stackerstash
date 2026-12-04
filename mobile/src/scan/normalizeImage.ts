import { Image } from 'react-native';
import { manipulateAsync, SaveFormat } from 'expo-image-manipulator';
import { registerTempFile } from '../services/storage';

const PROBE_TIMEOUT_MS = 1500;

function probeImageSize(uri: string): Promise<{ width: number; height: number } | null> {
  return new Promise((resolve) => {
    let settled = false;
    const finish = (value: { width: number; height: number } | null) => {
      if (settled) return;
      settled = true;
      resolve(value);
    };
    const timer = setTimeout(() => finish(null), PROBE_TIMEOUT_MS);
    Image.getSize(
      uri,
      (width, height) => {
        clearTimeout(timer);
        finish({ width, height });
      },
      () => {
        clearTimeout(timer);
        finish(null);
      }
    );
  });
}

/** Longest-edge cap for scan uploads — keep enough pixels after subject cutout. */
export const NORMALIZE_MAX_DIMENSION = 2048;

/**
 * Client-side image normalizer: bounds longest edge without upscaling,
 * strips EXIF via JPEG re-encode, and fails closed on error.
 * Single manipulateAsync pass — probing size first avoids a double re-encode on large stills.
 * If size probe times out, still force a bounded resize so 12–48MP camera stills cannot
 * block the UI on a full-resolution re-encode.
 */
export async function normalizeImage(uri: string): Promise<string> {
  const size = await probeImageSize(uri);
  let actions: { resize: { width: number } | { height: number } }[] = [];
  if (!size) {
    // Unknown dimensions (probe timeout): force a bound so we never re-encode 48MP full-res.
    // Prefer height for typical portrait phone captures when we cannot measure.
    actions = [{ resize: { height: NORMALIZE_MAX_DIMENSION } }];
  } else if (Math.max(size.width, size.height) > NORMALIZE_MAX_DIMENSION) {
    actions = [
      size.width >= size.height
        ? { resize: { width: NORMALIZE_MAX_DIMENSION } }
        : { resize: { height: NORMALIZE_MAX_DIMENSION } },
    ];
  }
  // Always re-encode to JPEG — bakes EXIF orientation and gives Vision/cutout a stable buffer.
  const out = await manipulateAsync(uri, actions, {
    compress: 0.92,
    format: SaveFormat.JPEG,
  });
  if (!out?.uri) {
    throw new Error('Failed to normalize image for EXIF removal');
  }
  registerTempFile(out.uri);
  return out.uri;
}
