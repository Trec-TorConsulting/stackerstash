/** Offline IndexedDB lookup for container NFC/QR tags. */

const DB_NAME = "stackerstash-container-tags";
const STORE = "tags";

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE)) {
        db.createObjectStore(STORE, { keyPath: "id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export type OfflineTag = {
  id: string;
  deep_link: string;
  label: string;
  offline_snapshot: Record<string, unknown>;
};

export async function cacheContainerTag(tag: OfflineTag): Promise<void> {
  const db = await openDb();
  await new Promise<void>((resolve, reject) => {
    const tx = db.transaction(STORE, "readwrite");
    tx.objectStore(STORE).put(tag);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
  db.close();
}

export async function lookupContainerTag(idOrLink: string): Promise<OfflineTag | null> {
  const id = idOrLink.includes("stackerstash://container/")
    ? idOrLink.split("/").pop() || idOrLink
    : idOrLink;
  const db = await openDb();
  const tag = await new Promise<OfflineTag | null>((resolve, reject) => {
    const tx = db.transaction(STORE, "readonly");
    const req = tx.objectStore(STORE).get(id);
    req.onsuccess = () => resolve((req.result as OfflineTag) || null);
    req.onerror = () => reject(req.error);
  });
  db.close();
  return tag;
}
