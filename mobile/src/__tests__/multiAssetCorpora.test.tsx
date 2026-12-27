import AsyncStorage from '@react-native-async-storage/async-storage';
import { GOLDBACK_STATES, decodeFrbDistrict, getGoldbackWeightOzt } from '../utils/banknoteUtils';
import {
  listInstalledTcgPacks,
  lookupCardInInstalledPacks,
  removeInstalledTcgPack,
  saveInstalledTcgPack,
} from '../utils/tcgPacks';

describe('Multi-Asset Static Corpora (Mobile)', () => {
  beforeEach(async () => {
    await AsyncStorage.clear();
  });

  it('decodes FRB districts and exact Goldback fractional weights', () => {
    expect(decodeFrbDistrict('PF00012345*')).toEqual({ code: 'F6', bank: 'Atlanta' });
    expect(GOLDBACK_STATES).toHaveLength(12);
    expect(getGoldbackWeightOzt('1/2')).toBe(0.0005);
    expect(getGoldbackWeightOzt('1')).toBe(0.001);
  });

  it('supports opt-in TCG pack install, offline lookup, and removal', async () => {
    await saveInstalledTcgPack({
      meta: { id: 'pokemon', name: 'Pokémon', sha256: 'abc', size_bytes: 540, card_count: 1 },
      tuples: [['base1', '4/102', 'Charizard', 'Rare Holo']],
      installedAt: '2026-12-27T00:00:00Z',
    });

    expect(await listInstalledTcgPacks()).toEqual(['pokemon']);
    const hit = await lookupCardInInstalledPacks('base1', '4/102');
    expect(hit?.card_name).toBe('Charizard');

    await removeInstalledTcgPack('pokemon');
    expect(await listInstalledTcgPacks()).toEqual([]);
  });
});
