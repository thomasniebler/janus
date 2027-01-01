import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { FacetOwl } from './FacetOwl';

describe('FacetOwl', () => {
  it('reads the time with one eye and the open questions with the other', () => {
    const { container } = render(<FacetOwl shell="v2" mood="awake" time={new Date(2026, 0, 1, 15, 30)} count={3} label="Janus" />);
    expect(screen.getByRole('img', { name: 'Janus' })).toHaveTextContent('3');
    // 15:30: the hour hand halfway between 3 and 4, the minute hand straight down.
    const tips = [...container.querySelectorAll('[data-owl-hands] line')].map((hand) => ['x2', 'y2'].map((name) => Math.round(Number(hand.getAttribute(name)))));
    expect(tips).toEqual([[94, 85], [82, 101]]);
  });

  it('caps the count so that it fits the eye', () => {
    const { container } = render(<FacetOwl shell="v2" mood="awake" count={12} />);
    expect(container.querySelector('text')).toHaveTextContent('9+');
    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true');
  });

  it.each(['alert', 'thinking', 'ruffled', 'happy', 'asleep', 'sick'] as const)('shows neither clock nor count while %s', (mood) => {
    const { container } = render(<FacetOwl shell="v2" mood={mood} count={3} />);
    expect(container.querySelector('svg')).toHaveAttribute('data-owl-mood', mood);
    expect(container.querySelector('text')).toBeNull();
    expect(container.querySelector('line')).toBeNull();
  });
});
