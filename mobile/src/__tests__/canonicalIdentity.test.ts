import { canonicalizeClientCandidate } from '../lib/canonicalIdentity';

describe('canonicalizeClientCandidate (iOS platform standard)', () => {
  it('re-routes 1999-S 25C Pennsylvania Silver Proof mislabeled as ASE', () => {
    const out = canonicalizeClientCandidate(
      {
        category: 'COIN',
        title: '1999-S American Silver Eagle',
        series: 'American Silver Eagle',
        year: '1999',
        mint_mark: 'S',
        denomination: '$1',
        grading_service: 'PCGS',
        cert_number: '913000.69/54158729',
        grade: 'PR69 DCAM',
        metal_type: 'SILVER',
        weight_value: 1,
        weight_unit: 'OZ_T',
        purity: 0.999,
        notes: '1999-S, Silver, 25C, PCGS PR69DCAM',
      },
      '1999-S 25C PCGS PR69DCAM Pennsylvania Silver',
    );

    expect(out.category).toBe('SLAB');
    expect(out.cert_number).toBe('54158729');
    expect(out.title).toBe('1999-S Pennsylvania State Quarter');
    expect(out.series).toBe('50 State Quarters');
    expect(out.denomination).toBe('25 Cents');
    expect(out.metal_type).toBe('SILVER');
    expect(out.weight_value).toBe(6.25);
    expect(out.weight_unit).toBe('G');
    expect(out.purity).toBe(0.9);
  });

  it('normalizes corrupted 1 oz ASE weights and US circulating unit errors', () => {
    const ase = canonicalizeClientCandidate({
      category: 'SLAB',
      title: '2005 American Silver Eagle',
      series: 'American Gold Eagle',
      year: '2005',
      weight_value: 0.01,
      weight_unit: 'OZ_T',
    });
    expect(ase.series).toBe('American Silver Eagle');
    expect(ase.weight_value).toBe(1);
    expect(ase.weight_unit).toBe('OZ_T');
    expect(ase.purity).toBe(0.999);

    const nickel = canonicalizeClientCandidate({
      title: '1980-S Jefferson Nickel',
      year: '1980',
      denomination: '5 Cents',
      weight_value: 2.5,
      weight_unit: 'OZ_T',
    });
    expect(nickel.weight_value).toBe(5.0);
    expect(nickel.weight_unit).toBe('G');
    expect(nickel.metal_type).toBe('NONE');
  });
});
