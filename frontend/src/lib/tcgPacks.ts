export interface TcgPackMeta {
  id: string;
  name: string;
  file: string;
  sha256: string;
  size_bytes: number;
  card_count: number;
  source: string;
  license: string;
}

export interface InstalledTcgPack {
  meta: TcgPackMeta;
  tuples: Array<[string, string, string, string]>;
  installedAt: string;
}

const STORAGE_PREFIX = "stackerstash_tcg_pack_";
const INDEX_KEY = "stackerstash_tcg_packs_index";

export function listInstalledTcgPacks(): string[] {
  try {
    const raw = localStorage.getItem(INDEX_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveInstalledTcgPack(pack: InstalledTcgPack): void {
  localStorage.setItem(`${STORAGE_PREFIX}${pack.meta.id}`, JSON.stringify(pack));
  const ids = new Set(listInstalledTcgPacks());
  ids.add(pack.meta.id);
  localStorage.setItem(INDEX_KEY, JSON.stringify([...ids]));
}

export function removeInstalledTcgPack(packId: string): void {
  localStorage.removeItem(`${STORAGE_PREFIX}${packId}`);
  const next = listInstalledTcgPacks().filter((id) => id !== packId);
  localStorage.setItem(INDEX_KEY, JSON.stringify(next));
}

export function lookupCardInInstalledPacks(
  setCode: string,
  cardNumber: string,
): { franchise: string; set_code: string; card_number: string; card_name: string; rarity: string } | null {
  const sc = setCode.trim().toLowerCase();
  const cn = cardNumber.trim().toLowerCase();
  for (const id of listInstalledTcgPacks()) {
    try {
      const raw = localStorage.getItem(`${STORAGE_PREFIX}${id}`);
      if (!raw) continue;
      const pack = JSON.parse(raw) as InstalledTcgPack;
      const hit = pack.tuples.find(
        ([tSet, tNum]) => tSet.toLowerCase() === sc && tNum.toLowerCase() === cn,
      );
      if (hit) {
        return {
          franchise: id,
          set_code: hit[0],
          card_number: hit[1],
          card_name: hit[2],
          rarity: hit[3],
        };
      }
    } catch {
      continue;
    }
  }
  return null;
}
