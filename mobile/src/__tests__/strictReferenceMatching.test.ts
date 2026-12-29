import cases from '../../../data/corpus/reference_matching_cases.json';
import {
  detectBanknoteCatalogQuery,
  isUnmarkedPhiladelphiaEra,
  lookupCoinMasterStrict,
  lookupStarNoteRunStrict,
  matchCardStrict,
  varietyMintMatches,
} from '../services/offlineCorpus';
import { findDieMarkerOverlay } from '../utils/attribution';

describe('kb-fix-4 strict reference matching parity (mobile)', () => {
  it('passes shared variety_mint_cases', () => {
    for (const c of cases.variety_mint_cases) {
      expect(varietyMintMatches(c.row_mint, c.cand_mint, c.series, c.year)).toBe(c.expected);
    }
  });

  it('passes shared unmarked_era_cases', () => {
    for (const c of cases.unmarked_era_cases) {
      expect(isUnmarkedPhiladelphiaEra(c.series, c.year)).toBe(c.expected);
    }
  });

  it('passes shared coin_lookup_cases (order-independent)', () => {
    for (const c of cases.coin_lookup_cases) {
      const fwd = lookupCoinMasterStrict(c.rows, c.query);
      const rev = lookupCoinMasterStrict([...c.rows].reverse(), c.query);
      expect(fwd?.original_mintage ?? null).toBe(c.expected_mintage);
      expect(rev?.original_mintage ?? null).toBe(c.expected_mintage);
    }
  });

  it('passes shared card_lookup_cases', () => {
    for (const c of cases.card_lookup_cases) {
      const hit = matchCardStrict(c.candidates, c.query);
      expect(hit?.ref_key ?? null).toBe(c.expected_ref_key);
    }
  });

  it('passes shared star_note_cases', () => {
    for (const c of cases.star_note_cases) {
      const hit = lookupStarNoteRunStrict(c.rows, c.query);
      expect(hit?.ref_key ?? null).toBe(c.expected_ref_key);
    }
  });

  it('passes shared banknote_catalog_cases', () => {
    for (const c of cases.banknote_catalog_cases) {
      const hit = detectBanknoteCatalogQuery(c.catalog_number, c.ocr_text);
      expect(hit.system).toBe(c.expected_system);
      expect(hit.key).toBe(c.expected_key);
    }
  });

  it('requires exact series, year, mint, and catalog code for die marker overlays', () => {
    expect(
      findDieMarkerOverlay({
        series: 'Lincoln Cent',
        year: 1955,
        mintMark: 'P',
        catalogCode: 'FS-101',
      })?.id,
    ).toBe('lincoln_1955_ddo');

    expect(
      findDieMarkerOverlay({
        series: 'Lincoln Cent',
        year: 1955,
        mintMark: 'P',
        catalogCode: 'FS-801',
      }),
    ).toBeNull();

    expect(
      findDieMarkerOverlay({
        series: 'Wisconsin State Quarter',
        year: 2004,
        mintMark: 'P',
        catalogCode: 'FS-901',
      }),
    ).toBeNull();
  });
});
