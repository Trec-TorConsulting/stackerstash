import React from 'react';
import { fireEvent, render } from '@testing-library/react-native';
import { DieMarkerOverlay } from '../components/DieMarkerOverlay';
import { PmdTriageWizard } from '../components/PmdTriageWizard';
import { FilterModal } from '../screens/vault/FilterModal';
import {
  findDieMarkerOverlay,
  findSpecificDieMarkerOverlay,
  isEligibleForCoinTriage,
  normalizeAttributionCode,
  routeCatalogCodeToField,
} from '../utils/attribution';
import { buildSpecCards } from '../utils/itemSpecs';
import type { CollectionItem } from '../services/api';

describe('mobile attribution utilities & itemSpecs', () => {
  it('normalizes and routes catalog codes', () => {
    expect(normalizeAttributionCode('fs', 'fs 101')).toBe('FS-101');
    expect(normalizeAttributionCode('vam', 'vam 14')).toBe('VAM-14');
    expect(normalizeAttributionCode('overton', 'overton 101')).toBe('O-101');
    expect(normalizeAttributionCode('sheldon', 'sheldon 1')).toBe('S-1');
    expect(normalizeAttributionCode('coneca', 'ddo 2')).toBe('DDO-002');
    expect(routeCatalogCodeToField('o-101')).toEqual({ overton_number: 'O-101' });
    expect(routeCatalogCodeToField('s-1', 'Early Large Cent')).toEqual({ sheldon_number: 'S-1' });
    expect(findDieMarkerOverlay({ series: 'Lincoln Cent', year: 1955, mintMark: 'P', catalogCode: 'FS-101' })?.id).toBe('lincoln_1955_ddo');
    expect(findDieMarkerOverlay({ series: 'Lincoln Cent', year: 1955, mintMark: 'P' })).toBeNull();
    expect(findDieMarkerOverlay({ series: 'Morgan Dollar', year: 1901, mintMark: 'P' })).toBeNull();
  });

  it('includes Overton, Sheldon, CONECA, and PMD fields in buildSpecCards', () => {
    const cards = buildSpecCards({
      id: '1',
      title: '1955 Cent',
      category: 'COIN',
      overton_number: 'O-101',
      sheldon_number: 'S-1',
      coneca_number: 'DDO-001',
      attribution_status: 'PMD_RULED_OUT',
      error_classification: 'PMD',
      pmd_type: 'MACHINE_DOUBLING',
    } as CollectionItem);
    const idRows = cards.find((c) => c.key === 'identity')?.rows || [];
    expect(idRows.some((r) => r.label === 'Overton #' && r.value === 'O-101')).toBe(true);
    expect(idRows.some((r) => r.label === 'Sheldon #' && r.value === 'S-1')).toBe(true);
    expect(idRows.some((r) => r.label === 'CONECA #' && r.value === 'DDO-001')).toBe(true);
    expect(idRows.some((r) => r.label === 'PMD Type' && r.value === 'MACHINE DOUBLING')).toBe(true);
  });
});

describe('mobile DieMarkerOverlay & PmdTriageWizard & FilterModal', () => {
  it('renders DieMarkerOverlay with side toggle and zoom controls', async () => {
    const { getByText, getByTestId } = await render(
      <DieMarkerOverlay
        series="Lincoln Cent"
        year={1955}
        mintMark="P"
        catalogCode="FS-101"
        obverseImageUrl="https://example.com/obv.jpg"
        reverseImageUrl="https://example.com/rev.jpg"
      />
    );
    expect(getByTestId('die-marker-overlay')).toBeTruthy();
    await fireEvent.press(getByText('3x'));
    expect(getByText('Loupe 3x')).toBeTruthy();
  });

  it('hides DieMarkerOverlay when no marker matches', async () => {
    const { queryByTestId } = await render(<DieMarkerOverlay series="Morgan Dollar" year={1901} mintMark="P" />);
    expect(queryByTestId('die-marker-overlay')).toBeNull();
  });

  it('walks PmdTriageWizard to MACHINE_DOUBLING outcome', async () => {
    const onApply = jest.fn();
    const { getByText } = await render(<PmdTriageWizard onApplyOutcome={onApply} />);
    await fireEvent.press(getByText('Doubled letters, date, or mintmark'));
    await fireEvent.press(getByText('Flat, shelf-like doubling affecting the mint mark'));
    await fireEvent.press(getByText('Apply Triage Result'));
    expect(onApply).toHaveBeenCalledWith({
      attribution_status: 'PMD_RULED_OUT',
      error_classification: 'PMD',
      pmd_type: 'MACHINE_DOUBLING',
    });
  });

  it('applies attribution filters and sort in FilterModal', async () => {
    const onApply = jest.fn();
    const { getByLabelText, getByText } = await render(
      <FilterModal
        visible
        filters={{}}
        onApply={onApply}
        onClose={jest.fn()}
        onReset={jest.fn()}
      />
    );
    await fireEvent.changeText(getByLabelText('Filter by FS number'), 'FS-101');
    await fireEvent.press(getByText('Apply Filters'));
    expect(onApply).toHaveBeenCalledWith(expect.objectContaining({ fsNumber: 'FS-101' }));
  });

  it('hides specific die markers and triage eligibility for 2024 Proof Set and non-coins', async () => {
    expect(
      findSpecificDieMarkerOverlay({
        title: '2024 US Mint 50c Clad Proof Set',
        series: 'Kennedy Half Dollar',
        year: '2024',
      })
    ).toBeNull();
    expect(
      findSpecificDieMarkerOverlay({
        title: '2024 Lincoln Shield Cent',
        series: 'Lincoln Cent',
        year: '2024',
      })
    ).toBeNull();
    expect(
      findSpecificDieMarkerOverlay({
        title: '1955 Lincoln Cent',
        series: 'Lincoln Cent',
        year: '1955',
        mintMark: 'P',
        catalogCode: 'FS-101',
      })?.id
    ).toBe('lincoln_1955_ddo');

    expect(
      isEligibleForCoinTriage({
        category: 'COIN',
        title: '2024 US Mint 50c Clad Proof Set',
        series: 'Kennedy Half Dollar',
      })
    ).toBe(false);
    expect(
      isEligibleForCoinTriage({
        category: 'COIN',
        title: '2024 US Mint 50c Clad Proof Set',
        series: 'Kennedy Half Dollar',
        error_type: 'Off-Center',
      })
    ).toBe(true);
    expect(isEligibleForCoinTriage({ category: 'PAPER', title: '$1 Silver Cert' })).toBe(false);
    expect(isEligibleForCoinTriage({ category: 'BAR', title: '10 oz Silver Bar' })).toBe(false);
    expect(isEligibleForCoinTriage({ category: 'CARD', title: 'Charizard' })).toBe(false);
    expect(isEligibleForCoinTriage({ category: 'COIN', title: '2024 Kennedy Half Dollar' })).toBe(true);

    const { getByText } = await render(
      <PmdTriageWizard itemTitle="2024 Kennedy Half Dollar" onApplyOutcome={jest.fn()} />
    );
    expect(getByText('Triaging: 2024 Kennedy Half Dollar')).toBeTruthy();
    expect(getByText(/No cataloged die varieties for this date/)).toBeTruthy();

    const { getByText: getKnownText } = await render(
      <PmdTriageWizard
        itemTitle="1955 Lincoln Cent"
        knownVarietyTitle="1955 Doubled Die Obverse"
        onApplyOutcome={jest.fn()}
      />
    );
    expect(getKnownText('Triaging: 1955 Lincoln Cent')).toBeTruthy();
    expect(getKnownText('Known variety: 1955 Doubled Die Obverse')).toBeTruthy();
  });
});
