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
export const NORMALIZE_JPEG_QUALITY = 0.85;
export const NORMALIZE_TARGET_BYTES = 2 * 1024 * 1024;

async function getFileSizeBytes(uri: string): Promise<number | null> {
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const FileSystem = require('expo-file-system/legacy');
    const info = await FileSystem?.getInfoAsync?.(uri, { size: true });
    return typeof info?.size === 'number' ? info.size : null;
  } catch {
    return null;
  }
}

/**
 * Client-side image normalizer: bounds longest edge without upscaling,
 * strips EXIF via JPEG re-encode, caps payload around 2MB for cellular links,
 * and fails closed on error.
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
  let out = await manipulateAsync(uri, actions, {
    compress: NORMALIZE_JPEG_QUALITY,
    format: SaveFormat.JPEG,
  });
  if (!out?.uri) {
    throw new Error('Failed to normalize image for EXIF removal');
  }
  registerTempFile(out.uri);

  const bytes = await getFileSizeBytes(out.uri);
  if (bytes !== null && bytes > NORMALIZE_TARGET_BYTES) {
    const smaller = await manipulateAsync(out.uri, [], {
      compress: 0.7,
      format: SaveFormat.JPEG,
    });
    if (smaller?.uri) {
      registerTempFile(smaller.uri);
      out = smaller;
      const bytes2 = await getFileSizeBytes(out.uri);
      if (bytes2 !== null && bytes2 > NORMALIZE_TARGET_BYTES) {
        const downsized = await manipulateAsync(out.uri, [{ resize: { width: 1600 } }], {
          compress: 0.68,
          format: SaveFormat.JPEG,
        });
        if (downsized?.uri) {
          registerTempFile(downsized.uri);
          out = downsized;
        }
      }
    }
  }
  return out.uri;
}
