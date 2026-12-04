import { Image } from 'react-native';
import { manipulateAsync, SaveFormat } from 'expo-image-manipulator';
import { registerTempFile } from '../services/storage';

function probeImageSize(uri: string): Promise<{ width: number; height: number } | null> {
  return new Promise((resolve) => {
    Image.getSize(
      uri,
      (width, height) => resolve({ width, height }),
      () => resolve(null)
    );
  });
}

/**
 * Client-side image normalizer: bounds longest edge to max 1600px without upscaling,
 * strips EXIF via JPEG re-encode, and fails closed on error.
 * Single manipulateAsync pass — probing size first avoids a double re-encode on large stills.
 */
export async function normalizeImage(uri: string): Promise<string> {
  const size = await probeImageSize(uri);
  const actions =
    size && Math.max(size.width, size.height) > 1600
      ? [size.width >= size.height ? { resize: { width: 1600 } } : { resize: { height: 1600 } }]
      : [];
  const out = await manipulateAsync(uri, actions, {
    compress: 0.84,
    format: SaveFormat.JPEG,
  });
  if (!out?.uri) {
    throw new Error('Failed to normalize image for EXIF removal');
  }
  registerTempFile(out.uri);
  return out.uri;
}
