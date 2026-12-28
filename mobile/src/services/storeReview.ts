import AsyncStorage from '@react-native-async-storage/async-storage';
import * as StoreReview from 'expo-store-review';

const SAVE_COUNT_KEY = 'stackerstash_review_save_count_v1';
const LAST_PROMPT_KEY = 'stackerstash_review_last_prompt_ms_v1';

export const REVIEW_SAVE_THRESHOLD = 3;
export const REVIEW_COOLDOWN_MS = 90 * 24 * 60 * 60 * 1000; // 90 days

export async function recordSuccessfulScanSave(nowMs = Date.now()): Promise<boolean> {
  try {
    const rawCount = await AsyncStorage.getItem(SAVE_COUNT_KEY);
    const nextCount = (rawCount ? parseInt(rawCount, 10) || 0 : 0) + 1;
    await AsyncStorage.setItem(SAVE_COUNT_KEY, String(nextCount));

    if (nextCount < REVIEW_SAVE_THRESHOLD) return false;

    const rawLast = await AsyncStorage.getItem(LAST_PROMPT_KEY);
    const lastMs = rawLast ? parseInt(rawLast, 10) || 0 : 0;
    if (lastMs > 0 && nowMs - lastMs < REVIEW_COOLDOWN_MS) return false;

    const available = await StoreReview.isAvailableAsync();
    if (!available) return false;

    await StoreReview.requestReview();
    await AsyncStorage.setItem(LAST_PROMPT_KEY, String(nowMs));
    return true;
  } catch {
    return false;
  }
}
