import { api } from "./api";
import { enqueueScanOutbox, listScanOutbox, removeScanOutbox, type ScanOutboxEntry } from "./offlineCache";

export interface OutboxPhoto {
  blob: Blob;
  filename: string;
  label: string;
  isPrimary: boolean;
  shapeHint?: string;
  autoCrop: boolean;
  idempotencyKey: string;
  uploaded?: boolean;
}

export interface ExtendedScanOutboxEntry extends ScanOutboxEntry {
  photos?: OutboxPhoto[];
  createdItemId?: string;
  appraised?: boolean;
  attempts?: number;
  lastError?: string;
}

let replaying = false;

function isNetworkError(err: unknown): boolean {
  if (typeof navigator !== "undefined" && navigator.onLine === false) return true;
  if (err instanceof TypeError) return true;
  const status = (err as { status?: number })?.status;
  return status === undefined && /network|fetch|offline|timeout/i.test(err instanceof Error ? err.message : "");
}

/**
 * Replay queued offline scans in canonical API-first order:
 *   createItem(auto_appraise=false) -> sequential uploadPhoto(Idempotency-Key) -> appraiseItem
 */
export async function replayScanOutbox(
  workspaceId?: string,
): Promise<{ synced: number; failed: number; remaining: number; stoppedOffline: boolean }> {
  if (replaying) {
    return { synced: 0, failed: 0, remaining: 0, stoppedOffline: false };
  }
  if (typeof navigator !== "undefined" && navigator.onLine === false) {
    const entries = await listScanOutbox(workspaceId);
    return { synced: 0, failed: 0, remaining: entries.length, stoppedOffline: true };
  }
  replaying = true;
  const result = { synced: 0, failed: 0, remaining: 0, stoppedOffline: false };
  try {
    const entries = (await listScanOutbox(workspaceId)) as ExtendedScanOutboxEntry[];
    for (const rawEntry of entries) {
      const entry: ExtendedScanOutboxEntry = {
        ...rawEntry,
        photos: rawEntry.photos ? rawEntry.photos.map((p) => ({ ...p })) : [],
      };
      try {
        let itemId = entry.createdItemId;
        const photos = entry.photos || [];
        if (!itemId) {
          const payload = {
            ...(entry.payload as Record<string, unknown>),
            auto_appraise: photos.length === 0,
          };
          const created = await api.createItem(payload);
          itemId = created.id;
          entry.createdItemId = itemId;
          await enqueueScanOutbox(entry);
        }

        // Upload OBVERSE before REVERSE sequentially using persisted idempotency keys.
        const ordered = [...photos].sort((a, b) => {
          if (a.label === "OBVERSE" && b.label !== "OBVERSE") return -1;
          if (b.label === "OBVERSE" && a.label !== "OBVERSE") return 1;
          return 0;
        });
        for (const photo of ordered) {
          if (photo.uploaded) continue;
          const file = new File([photo.blob], photo.filename, {
            type: photo.blob.type || "image/jpeg",
          });
          await api.uploadPhoto(itemId, file, photo.label, photo.isPrimary, {
            autoCrop: photo.autoCrop,
            removeBackground: photo.autoCrop,
            cleanCutout: photo.autoCrop,
            shapeHint: photo.shapeHint,
            idempotencyKey: photo.idempotencyKey,
          });
          photo.uploaded = true;
          await enqueueScanOutbox(entry);
        }

        if (photos.length > 0 && !entry.appraised) {
          try {
            await api.appraiseItem(itemId);
            entry.appraised = true;
          } catch {
            // Appraisal is best-effort once item + photos are persisted.
          }
        }

        await removeScanOutbox(entry.id);
        result.synced += 1;
      } catch (err) {
        if (isNetworkError(err)) {
          result.stoppedOffline = true;
          break;
        }
        entry.attempts = (entry.attempts ?? 0) + 1;
        entry.lastError = err instanceof Error ? err.message : "Replay failed";
        await enqueueScanOutbox(entry);
        result.failed += 1;
      }
    }
    result.remaining = (await listScanOutbox(workspaceId)).length;
    return result;
  } finally {
    replaying = false;
  }
}
