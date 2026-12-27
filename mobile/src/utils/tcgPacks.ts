import AsyncStorage from '@react-native-async-storage/async-storage';

export interface TcgPackMeta {
  id: string;
  name: string;
  sha256: string;
  size_bytes: number;
  card_count: number;
}

export interface InstalledTcgPack {
  meta: TcgPackMeta;
  tuples: Array<[string, string, string, string]>;
  installedAt: string;
}

const STORAGE_PREFIX = 'stackerstash_tcg_pack_';
const INDEX_KEY = 'stackerstash_tcg_packs_index';

export async function listInstalledTcgPacks(): Promise<string[]> {
  try {
    const raw = await AsyncStorage.getItem(INDEX_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export async function saveInstalledTcgPack(pack: InstalledTcgPack): Promise<void> {
  await AsyncStorage.setItem(`${STORAGE_PREFIX}${pack.meta.id}`, JSON.stringify(pack));
  const ids = new Set(await listInstalledTcgPacks());
  ids.add(pack.meta.id);
  await AsyncStorage.setItem(INDEX_KEY, JSON.stringify([...ids]));
}

export async function removeInstalledTcgPack(packId: string): Promise<void> {
  await AsyncStorage.removeItem(`${STORAGE_PREFIX}${packId}`);
  const next = (await listInstalledTcgPacks()).filter((id) => id !== packId);
  await AsyncStorage.setItem(INDEX_KEY, JSON.stringify(next));
}

export async function lookupCardInInstalledPacks(
  setCode: string,
  cardNumber: string,
): Promise<{ franchise: string; set_code: string; card_number: string; card_name: string; rarity: string } | null> {
  const sc = setCode.trim().toLowerCase();
  const cn = cardNumber.trim().toLowerCase();
  for (const id of await listInstalledTcgPacks()) {
    const raw = await AsyncStorage.getItem(`${STORAGE_PREFIX}${id}`);
    if (!raw) continue;
    try {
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
