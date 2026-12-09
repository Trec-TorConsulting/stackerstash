import React from 'react';
import { render, screen, fireEvent } from '@testing-library/react-native';
import { ValuationBreakdownCard, getValuationFreshness } from '../components/ValuationBreakdownCard';
import { buildSpecCards, fmtMoney, formatVaultWeight } from '../utils/itemSpecs';
import * as api from '../services/api';

describe('buildSpecCards / fmtMoney', () => {
  it('formats money from numbers and currency strings, rejecting junk', () => {
    expect(fmtMoney(1234.5)).toBe('$1,234.50');
    expect(fmtMoney('$2,000')).toBe('$2,000.00');
    expect(fmtMoney('abc')).toBeNull();
    expect(fmtMoney(null)).toBeNull();
    expect(fmtMoney('')).toBeNull();
  });

  it('returns no cards for an empty item', () => {
    expect(buildSpecCards({} as never)).toEqual([]);
  });

  it('builds a full coin card set', () => {
    const cards = buildSpecCards({
      category: 'coin', year: 1921, mint_mark: 'D', denomination: '$1', country: 'USA', series: 'Morgan',
      mintage: 20345000, quantity: 3, metal_type: 'SILVER', composition: '90% Ag',
      weight_value: '26.73', weight_unit: 'G', purity: '0.9', fine_troy_oz: '0.77344',
      diameter_mm: 38.1, thickness_mm: 2.4, gross_weight_grams: 26.7, edge_type: 'Reeded', designer: 'Morgan',
      grading_service: 'PCGS', cert_number: '123', estimated_grade: 'MS-64', estimated_grade_range: 'MS63-65',
      purchase_price: '$45', purchase_date: '2020-01-01', vendor: 'Show', container_name: 'Safe', status: 'IN_VAULT',
    } as never);
    expect(cards.map((c) => c.key)).toEqual(['identity', 'metal', 'physical', 'grading', 'provenance']);
    const byKey = Object.fromEntries(cards.map((c) => [c.key, c]));
    expect(byKey.identity.title).toBe('IDENTIFICATION');
    expect(byKey.identity.rows).toContainEqual({ label: 'Mintage', value: '20,345,000' });
    expect(byKey.identity.rows).toContainEqual({ label: 'Quantity', value: '3' });
    expect(byKey.metal.rows).toContainEqual({ label: 'Weight', value: '26.73 g' });
    expect(formatVaultWeight({ weight_value: '26.73', weight_unit: 'G', fine_troy_oz: '0.77344' })).toBe(
      '26.73 g · 0.77344 ozt fine',
    );
    expect(byKey.metal.rows).toContainEqual({ label: 'Purity', value: '90.00%' });
    expect(byKey.metal.rows).toContainEqual({ label: 'Fine Troy Oz', value: '0.77344 ozt' });
    expect(byKey.physical.rows).toContainEqual({ label: 'Diameter', value: '38.1 mm' });
    expect(byKey.grading.rows).toContainEqual({ label: 'Estimated Grade', value: 'MS-64' });
    expect(byKey.provenance.rows).toContainEqual({ label: 'Purchase Price', value: '$45.00' });
    expect(byKey.provenance.rows).toContainEqual({ label: 'Status', value: 'IN VAULT' });
  });

  it('builds paper and card specifics and hides placeholders', () => {
    const paper = buildSpecCards({ category: 'PAPER', year: 1935, serial_number: 'A1', grade: '60', estimated_grade: 'x', cert_number: 'NONE', quantity: 1 } as never);
    expect(paper.map((c) => c.key)).toEqual(['identity', 'paper', 'grading']);
    expect(paper[0].title).toBe('NOTE DETAILS');
    expect(paper[2].rows.map((r) => r.label)).toEqual(['Grade']);

    const card = buildSpecCards({ category: 'CARD', year: 1999, card_game: 'Pokemon', set_name: 'Base', card_number: '4', rarity: 'Rare', is_card_item: true } as never);
    expect(card.map((c) => c.key)).toEqual(['identity', 'card']);
    expect(card[0].title).toBe('CARD DETAILS');

    const flagged = buildSpecCards({ category: 'OTHER', is_card_item: true, card_game: 'MTG' } as never);
    expect(flagged.map((c) => c.key)).toEqual(['card']);

    const zeroMetal = buildSpecCards({ metal_type: 'GOLD', weight_value: 0, purity: 0, fine_troy_oz: 0, weight_unit: 'ODD' } as never);
    expect(zeroMetal[0].rows).toEqual([{ label: 'Metal', value: 'GOLD' }]);
    const oddUnit = buildSpecCards({ weight_value: 2, weight_unit: 'ODD' } as never);
    expect(oddUnit[0].rows).toEqual([{ label: 'Weight', value: '2 ODD' }]);
    const noUnit = buildSpecCards({ weight_value: 2 } as never);
    expect(noUnit[0].rows).toEqual([{ label: 'Weight', value: '2' }]);
    const badPrice = buildSpecCards({ purchase_price: 'n/a' } as never);
    expect(badPrice[0].rows).toEqual([{ label: 'Purchase Price', value: 'n/a' }]);
  });
});

describe('getValuationFreshness', () => {
  it('describes unvalued, fresh and stale valuations', () => {
    expect(getValuationFreshness(null)).toEqual({ label: 'Unvalued', isStale: true });
    expect(getValuationFreshness('nonsense')).toEqual({ label: 'Unvalued', isStale: true });
    expect(getValuationFreshness(new Date().toISOString())).toEqual({ label: 'Valued today', isStale: false });
    const daysAgo = (n: number) => new Date(Date.now() - n * 86400000).toISOString();
    expect(getValuationFreshness(daysAgo(3))).toEqual({ label: 'Valued 3d ago', isStale: false });
    expect(getValuationFreshness(daysAgo(10))).toEqual({ label: 'Stale (10d ago)', isStale: true });
    expect(getValuationFreshness(daysAgo(2), 1).isStale).toBe(true);
  });
});

describe('ValuationBreakdownCard', () => {
  const history = [
    {
      id: 'h1', source: 'PCGS', recorded_at: '2024-01-02T00:00:00Z', market_value_unit: '100', melt_value_unit: '60',
      raw_payload: {
        valuation_drivers: ['Low mintage'],
        grounded_sources: [{ title: 'Heritage', uri: 'https://heritage.test/x' }, { uri: 'https://bare.test' }],
        sources: {
          PCGS: { status: 'OK_FRESH', value: '100', verification_url: 'https://pcgs.test' },
          CUSTOM_SRC: { status: 'NO_DATA' },
        },
      },
    },
    { id: 'h2', source: 'UNKNOWN_SRC', recorded_at: '2024-01-01T00:00:00Z', market_value_unit: null, melt_value_unit: null },
  ] as never;

  const baseItem = {
    id: 'i1', valued_at: new Date().toISOString(), market_value_unit: '100', melt_value_unit: '60',
    market_value_low: '80', market_value_high: '120', valuation_confidence: 'HIGH', collector_premium_pct: '40',
    unrealized_gain_loss: '55', collectibility_tier: 'A', hold_outlook: 'Strong',
  } as never;

  it('renders breakdown, range, premium, P/L, tier and drivers', async () => {
    await render(<ValuationBreakdownCard item={baseItem} history={history} canEdit={false} />);
    expect(screen.getByText('High Confidence')).toBeTruthy();
    expect(screen.getByText('Valued today')).toBeTruthy();
    expect(screen.getByLabelText('Melt value 60 percent, collector premium 40 percent')).toBeTruthy();
    expect(screen.getByText('Melt $60.00')).toBeTruthy();
    expect(screen.getByText('Premium $40.00')).toBeTruthy();
    expect(screen.getByTestId('valuation-range')).toHaveTextContent('Range $80.00 – $120.00');
    expect(screen.getByText('Collector premium 40.0%')).toBeTruthy();
    expect(screen.getByText('Unrealized P/L $55.00')).toBeTruthy();
    expect(screen.getByText('Tier: A  •  Outlook: Strong')).toBeTruthy();
    expect(screen.getByText('• Low mintage')).toBeTruthy();
    expect(screen.queryByTestId('reappraise-button')).toBeNull();
    expect(screen.queryByTestId('lock-value-button')).toBeNull();
  });

  it('toggles sources and opens verification and grounded links safely', async () => {
    const open = jest.spyOn(api, 'openSafeExternalUrl').mockResolvedValue(true);
    await render(<ValuationBreakdownCard item={baseItem} history={history} canEdit={false} />);
    expect(screen.queryByTestId('valuation-sources')).toBeNull();
    await fireEvent.press(screen.getByTestId('toggle-sources'));
    expect(screen.getByText('PCGS Price Guide')).toBeTruthy();
    expect(screen.getByText('CUSTOM_SRC')).toBeTruthy();
    expect(screen.getByText('NO DATA')).toBeTruthy();
    expect(screen.getByText('—')).toBeTruthy();
    await fireEvent.press(screen.getByLabelText('Open PCGS Price Guide source'));
    await fireEvent.press(screen.getByLabelText('Open source Heritage'));
    expect(open).toHaveBeenCalledWith('https://pcgs.test');
    expect(open).toHaveBeenCalledWith('https://heritage.test/x');
    expect(screen.getByText('https://bare.test')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('toggle-sources'));
    expect(screen.queryByTestId('valuation-sources')).toBeNull();
  });

  it('toggles history, including the empty state and unknown sources', async () => {
    await render(<ValuationBreakdownCard item={baseItem} history={history} canEdit={false} />);
    await fireEvent.press(screen.getByTestId('toggle-history'));
    expect(screen.getByText('UNKNOWN_SRC')).toBeTruthy();
    expect(screen.getAllByText('—').length).toBeGreaterThan(0);
    await fireEvent.press(screen.getByTestId('toggle-history'));
    expect(screen.queryByTestId('valuation-history')).toBeNull();
  });

  it('shows the empty history message and a stale, unlabeled estimate', async () => {
    const item = { id: 'i2', valued_at: null, is_estimate: true } as never;
    await render(<ValuationBreakdownCard item={item} history={[]} canEdit={false} />);
    expect(screen.getByText('Unvalued')).toBeTruthy();
    expect(screen.getByText('Estimate')).toBeTruthy();
    expect(screen.queryByText('Melt vs Collector Premium')).toBeNull();
    expect(screen.queryByText(/^Sources/)).toBeNull();
    await fireEvent.press(screen.getByTestId('toggle-history'));
    expect(screen.getByText('No valuations recorded yet.')).toBeTruthy();
  });

  it('uses item drivers, "Recorded" label, and lets editors re-appraise and lock/unlock', async () => {
    const onReappraise = jest.fn();
    const onToggleLock = jest.fn();
    const item = { id: 'i3', valuation_drivers: ['Driver X'], market_value_unit: '10', melt_value_unit: '0' } as never;
    const { rerender } = await render(
      <ValuationBreakdownCard item={item} history={[]} canEdit onReappraise={onReappraise} onToggleLock={onToggleLock} />
    );
    expect(screen.getByText('Recorded')).toBeTruthy();
    expect(screen.getByText('• Driver X')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('reappraise-button'));
    expect(onReappraise).toHaveBeenCalled();
    await fireEvent.press(screen.getByTestId('lock-value-button'));
    expect(onToggleLock).toHaveBeenLastCalledWith(true);
    expect(screen.getByText('Lock Value')).toBeTruthy();

    const locked = { ...(item as object), specs_provenance: { market_value_unit: "USER" } } as never;
    await rerender(
      <ValuationBreakdownCard item={locked} history={[]} canEdit onReappraise={onReappraise} onToggleLock={onToggleLock} reappraising lockBusy />
    );
    expect(screen.getByText('Value Locked')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('lock-value-button'));
    expect(onToggleLock).toHaveBeenCalledTimes(1); // disabled while busy
  });

  it('caps melt share at 100% and unlocks a locked value', async () => {
    const onToggleLock = jest.fn();
    const item = { id: 'i4', market_value_unit: '10', melt_value_unit: '50', specs_provenance: { market_value_unit: 'USER' } } as never;
    await render(<ValuationBreakdownCard item={item} history={[]} canEdit onToggleLock={onToggleLock} />);
    expect(screen.getByLabelText('Melt value 100 percent, collector premium 0 percent')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('lock-value-button'));
    expect(onToggleLock).toHaveBeenCalledWith(false);
  });
});
