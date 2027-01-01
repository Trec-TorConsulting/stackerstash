import { detectTitleDenominationMismatch, syncFieldsFromTitle } from '../identityMismatch';

describe('identityMismatch', () => {
  it('detects Dime title with ONE DOLLAR / American Innovation Dollar mismatch', () => {
    const mismatch = detectTitleDenominationMismatch(
      '1776-1976 Roosevelt Dime',
      'ONE DOLLAR',
      'American Innovation Dollar',
    );
    expect(mismatch).not.toBeNull();
    expect(mismatch?.expectedDenomination).toBe('10 Cents');
    expect(mismatch?.label).toBe('Dime');
  });

  it('returns null when title and denomination/series agree', () => {
    expect(
      detectTitleDenominationMismatch(
        '2026 Emerging Liberty Dime',
        '10 Cents',
        'Emerging Liberty',
      ),
    ).toBeNull();
  });

  it('syncs mismatched fields from title and clears conflicting staticRefKey', () => {
    const synced = syncFieldsFromTitle('2026 Emerging Liberty Dime', {
      denomination: 'ONE DOLLAR',
      series: 'American Innovation Dollar',
      staticRefKey: 'us_innovation_dollar_2025',
    });
    expect(synced).toEqual({
      denomination: '10 Cents',
      series: 'Emerging Liberty',
      staticRefKey: 'us_emerging_liberty_dime_2026',
    });

    const roosevelt = syncFieldsFromTitle('1964 Roosevelt Dime', {
      denomination: 'ONE DOLLAR',
      series: 'American Innovation Dollar',
      staticRefKey: 'us_innovation_dollar_2025',
    });
    expect(roosevelt).toEqual({
      denomination: '10 Cents',
      series: '',
      staticRefKey: '',
    });
  });
});
