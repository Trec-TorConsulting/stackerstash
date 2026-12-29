import { buildSpecCards } from '../utils/itemSpecs';

describe('kb-foundation-1 estimate labeling (mobile)', () => {
  it('labels survival rows explicitly as estimates with source attribution', () => {
    const cards = buildSpecCards({
      category: 'COIN',
      title: '1893-S Morgan Dollar',
      mintage: 100000,
      survival_estimate_total: 10000,
      survival_estimate_ms65: 25,
      estimate_source: 'PCGS CoinFacts',
    } as never);

    const rows = cards.flatMap((c) => c.rows);
    const total = rows.find((r) => r.label === 'Survival (Estimate, Total)');
    const ms65 = rows.find((r) => r.label === 'Survival (Estimate, MS-65)');
    expect(total?.value).toContain('10,000');
    expect(total?.value).toContain('Estimate · PCGS CoinFacts');
    expect(ms65?.value).toContain('25');
    expect(ms65?.value).toContain('Estimate · PCGS CoinFacts');
  });
});
