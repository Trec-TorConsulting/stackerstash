import { getEligibleDesignations } from '../utils/gradingModifiers';

describe('kb-fix-5 mobile designation matching', () => {
  it('uses whole-word matching and exclude_series_patterns', () => {
    const baseMetal = getEligibleDesignations('Base metal coin', 'Base metal coin');
    expect(baseMetal.strike.map((s) => s.code)).not.toContain('DMPL');
    expect(baseMetal.strike.map((s) => s.code)).not.toContain('DPL');

    const ase = getEligibleDesignations('ASE', '2024 ASE Silver Bullion');
    expect(ase.strike.map((s) => s.code)).toContain('DMPL');

    const flyingEagle = getEligibleDesignations('Flying Eagle Cent', '1857 Flying Eagle Cent');
    expect(flyingEagle.color.map((c) => c.code)).not.toContain('RD');
    expect(flyingEagle.color.map((c) => c.code)).not.toContain('RB');
    expect(flyingEagle.color.map((c) => c.code)).not.toContain('BN');
  });
});
