import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { ExperienceModeSwitcher } from '../components/ExperienceModeSwitcher';
import { TOP_10_PMD_FALSE_ALARMS, formatBeginnerCallouts } from '../utils/experienceMode';

describe('Progressive Disclosure Collector Modes (Mobile)', () => {
  it('generates plain-English Beginner callouts and Top-10 PMD false alarms', () => {
    const callouts = formatBeginnerCallouts({
      title: '1982 Lincoln Cent',
      series: 'Lincoln Cent',
      year: '1982',
      denomination: 'Cent',
      metal_type: 'SILVER',
      purity: '0.900',
      is_key_date: true,
    });
    expect(callouts.some((c) => c.title.includes('1982 Cent Scale Check'))).toBe(true);
    expect(callouts.some((c) => c.title.includes('90% Silver'))).toBe(true);
    expect(callouts.some((c) => c.title.includes('Low-mintage key date'))).toBe(true);
    expect(TOP_10_PMD_FALSE_ALARMS).toHaveLength(10);
  });

  it('switches modes cleanly via ExperienceModeSwitcher', async () => {
    const onChange = jest.fn();
    await render(<ExperienceModeSwitcher value="BEGINNER" onChange={onChange} />);
    await fireEvent.press(screen.getByText('Dealer'));
    expect(onChange).toHaveBeenCalledWith('DEALER');
    await fireEvent.press(screen.getByText('Advanced'));
    expect(onChange).toHaveBeenCalledWith('ADVANCED');
  });
});
