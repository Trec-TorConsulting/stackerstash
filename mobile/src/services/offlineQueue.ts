import AsyncStorage from '@react-native-async-storage/async-storage';
import { api, ApiError, type CollectionItem } from './api';

const QUEUE_KEY = 'stackerstash_offline_scan_queue_v1';
const MAX_ATTEMPTS = 5;
export const OFFLINE_PHOTO_DIR_NAME = 'stackerstash_offline';

export type QueuedPhoto = {
  uri: string;
  label: 'OBVERSE' | 'REVERSE';
  isPrimary: boolean;
  uploaded?: boolean;
  /** Stable per-photo key so retries/resumes never create duplicate photos on the server. */
  idempotencyKey?: string;
};

export interface QueuedScan {
  id: string;
  userId: string;
  workspaceId: string;
  createdAt: string;
  item: Partial<CollectionItem>;
  photos: QueuedPhoto[];
  shapeHint: string;
  createdItemId?: string | null;
  attempts: number;
  lastError?: string | null;
}

type Listener = (queue: QueuedScan[]) => void;
const listeners = new Set<Listener>();
let processing = false;

async function readQueue(): Promise<QueuedScan[]> {
  try {
    const raw = await AsyncStorage.getItem(QUEUE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as QueuedScan[]) : [];
  } catch {
    return [];
  }
}

async function writeQueue(queue: QueuedScan[]): Promise<void> {
  await AsyncStorage.setItem(QUEUE_KEY, JSON.stringify(queue));
  listeners.forEach((l) => l(queue));
}

export function subscribeOfflineQueue(listener: Listener): () => void {
  listeners.add(listener);
  void readQueue().then(listener);
  return () => {
    listeners.delete(listener);
  };
}

export async function getOfflineQueue(): Promise<QueuedScan[]> {
  return readQueue();
}

/**
 * Copy a captured photo from volatile cache into persistent app storage so the
 * queued scan survives app restarts. Falls back to the original URI on failure.
 */
export async function persistPhotoForQueue(uri: string): Promise<string> {
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const FileSystem = require('expo-file-system/legacy');
    const docDir: string | undefined = FileSystem?.documentDirectory;
    if (!docDir || !FileSystem.copyAsync || !FileSystem.makeDirectoryAsync) return uri;
    const dir = `${docDir}${OFFLINE_PHOTO_DIR_NAME}/`;
    await FileSystem.makeDirectoryAsync(dir, { intermediates: true }).catch(() => {});
    const name = `${Date.now()}_${Math.floor(Math.random() * 1e6)}.jpg`;
    const dest = `${dir}${name}`;
    await FileSystem.copyAsync({ from: uri, to: dest });
    return dest;
  } catch {
    return uri;
  }
}

async function deletePhotoFile(uri: string): Promise<void> {
  if (!uri.includes(OFFLINE_PHOTO_DIR_NAME)) return;
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const FileSystem = require('expo-file-system/legacy');
    await FileSystem?.deleteAsync?.(uri, { idempotent: true });
  } catch {
    // ignore
  }
}

export async function enqueueScan(
  entry: Omit<QueuedScan, 'id' | 'createdAt' | 'attempts' | 'createdItemId' | 'lastError'>
): Promise<QueuedScan> {
  const photos: QueuedPhoto[] = [];
  for (let i = 0; i < entry.photos.length; i += 1) {
    const p = entry.photos[i];
    photos.push({
      ...p,
      uri: await persistPhotoForQueue(p.uri),
      uploaded: false,
      idempotencyKey: p.idempotencyKey || `oq_${Date.now()}_${i}_${Math.floor(Math.random() * 1e6)}`,
    });
  }
  const queued: QueuedScan = {
    ...entry,
    photos,
    id: `scan_${Date.now()}_${Math.floor(Math.random() * 1e6)}`,
    createdAt: new Date().toISOString(),
    attempts: 0,
    createdItemId: null,
    lastError: null,
  };
  const queue = await readQueue();
  queue.push(queued);
  await writeQueue(queue);
  return queued;
}

export async function removeQueuedScan(id: string): Promise<void> {
  const queue = await readQueue();
  const target = queue.find((q) => q.id === id);
  if (target) await Promise.all(target.photos.map((p) => deletePhotoFile(p.uri)));
  await writeQueue(queue.filter((q) => q.id !== id));
}

export async function clearOfflineQueue(): Promise<void> {
  const queue = await readQueue();
  await Promise.all(queue.flatMap((q) => q.photos.map((p) => deletePhotoFile(p.uri))));
  await AsyncStorage.removeItem(QUEUE_KEY);
  listeners.forEach((l) => l([]));
}

function isNetworkFailure(err: unknown): boolean {
  return !(err instanceof ApiError);
}

export interface ProcessResult {
  synced: number;
  failed: number;
  remaining: number;
  stoppedOffline: boolean;
}

/**
 * Replay queued scans in order. Only entries owned by `userId` + `workspaceId`
 * (the active session) are replayed; others remain untouched. Resumable: item
 * creation and each photo upload are checkpointed to storage.
 */
export async function processOfflineQueue(opts: {
  userId: string;
  workspaceId: string;
}): Promise<ProcessResult> {
  const result: ProcessResult = { synced: 0, failed: 0, remaining: 0, stoppedOffline: false };
  if (processing) return { ...result, remaining: (await readQueue()).length };
  processing = true;
  try {
    let queue = await readQueue();
    const eligible = queue.filter(
      (q) =>
        q.userId === opts.userId && q.workspaceId === opts.workspaceId && q.attempts < MAX_ATTEMPTS
    );
    for (const entry of eligible) {
      try {
        let itemId = entry.createdItemId || null;
        if (!itemId) {
          const created = await api.createItem(entry.item);
          itemId = created.id;
          entry.createdItemId = itemId;
          await writeQueue(queue.map((q) => (q.id === entry.id ? entry : q)));
        }
        for (const photo of entry.photos) {
          if (photo.uploaded) continue;
          await api.uploadPhoto(itemId, photo.uri, photo.label, photo.isPrimary, entry.shapeHint, true, {
            idempotencyKey: photo.idempotencyKey,
          });
          photo.uploaded = true;
          await writeQueue(queue.map((q) => (q.id === entry.id ? entry : q)));
        }
        try {
          await api.appraiseItem(itemId);
        } catch {
          // Appraisal is best-effort after reconnect
        }
        await Promise.all(entry.photos.map((p) => deletePhotoFile(p.uri)));
        queue = (await readQueue()).filter((q) => q.id !== entry.id);
        await writeQueue(queue);
        result.synced += 1;
      } catch (err) {
        if (isNetworkFailure(err)) {
          result.stoppedOffline = true;
          break;
        }
        entry.attempts += 1;
        entry.lastError = err instanceof Error ? err.message : 'Sync failed';
        result.failed += 1;
        queue = await readQueue();
        await writeQueue(queue.map((q) => (q.id === entry.id ? entry : q)));
        if ((err as ApiError).status === 401) break;
      }
    }
    result.remaining = (await readQueue()).length;
    return result;
  } finally {
    processing = false;
  }
}

/** Reset attempt counter for a failed queued scan and replay it. */
export async function retryQueuedScan(id: string, opts: { userId: string; workspaceId: string }): Promise<ProcessResult> {
  const queue = await readQueue();
  const next = queue.map((q) => (q.id === id ? { ...q, attempts: 0, lastError: null } : q));
  await writeQueue(next);
  return processOfflineQueue(opts);
}
