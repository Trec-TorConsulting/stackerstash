import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { GradingModifiersSection } from '../components/GradingModifiersSection';
import { PhotogradeCompareModal } from '../components/PhotogradeCompareModal';
import { getEligibleDesignations } from '../utils/gradingModifiers';

describe('Photograde & Strike/Surface Modifiers (Mobile)', () => {
  it('filters strike/color designations deterministically by coin series', () => {
    const cent = getEligibleDesignations('Lincoln Wheat Cent', '1955 Lincoln Cent');
    expect(cent.strike.map((s) => s.code)).not.toContain('FB');
    expect(cent.color.map((c) => c.code)).toContain('RD');

    const merc = getEligibleDesignations('Mercury Dime', '1916-D Mercury Dime');
    expect(merc.strike.map((s) => s.code)).toContain('FB');
    expect(merc.color.map((c) => c.code)).not.toContain('RD');
  });

  it('selects milestone in PhotogradeCompareModal and saves it', async () => {
    const onSave = jest.fn().mockResolvedValue(undefined);
    const onClose = jest.fn();

    await render(
      <PhotogradeCompareModal
        visible
        onClose={onClose}
        title="1881-S Morgan Dollar"
        series="Morgan Dollar"
        initialGrade="VF-20"
        onSavePhotograde={onSave}
      />,
    );

    expect(screen.getByText(/Photograde — Morgan Dollar/)).toBeTruthy();
    await fireEvent.press(screen.getByText('AU-50'));
    await fireEvent.press(screen.getByText('Save AU-50'));

    expect(onSave).toHaveBeenCalledWith('AU-50');
  });

  it('toggles multi-problem Details chips and hides ineligible strike codes', async () => {
    const onChange = jest.fn();
    await render(
      <GradingModifiersSection
        series="Lincoln Wheat Cent"
        title="1955 Lincoln Cent"
        value={{ strike_designation: 'NONE', surface_problems: ['CLEANED'] }}
        onChange={onChange}
      />,
    );

    expect(screen.queryByText('FB')).toBeNull();
    expect(screen.getByText('RD')).toBeTruthy();

    await fireEvent.press(screen.getByText('Scratched'));
    expect(onChange).toHaveBeenCalledWith({
      surface_problems: ['CLEANED', 'SCRATCHED'],
      is_details_grade: true,
      details_reason: 'CLEANED',
    });
  });
});
