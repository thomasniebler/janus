import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { Owl } from './Owl';

const handTip = (container: HTMLElement, index: number) => {
  const hand = container.querySelectorAll('g.stroke-v4-sheet line')[index];
  return [Number(hand.getAttribute('x2')), Number(hand.getAttribute('y2'))].map(Math.round);
};

describe('Owl', () => {
  it('reads the time with one eye and the open questions with the other', () => {
    const { container } = render(<Owl mood="awake" time={new Date(2026, 0, 1, 15, 30)} count={3} label="Janus" />);

    expect(screen.getByRole('img', { name: 'Janus' })).toHaveTextContent('3');
    // 15:30: the hour hand halfway between 3 and 4, the minute hand straight down.
    expect(handTip(container, 0)).toEqual([143, 196]);
    expect(handTip(container, 1)).toEqual([120, 228]);
  });

  it('caps the count so that it fits the eye', () => {
    const { container } = render(<Owl mood="awake" count={12} />);
    expect(container.querySelector('text')).toHaveTextContent('9+');
  });

  it.each(['alert', 'thinking', 'ruffled', 'happy', 'asleep', 'sick', 'wild'] as const)('shows neither clock nor count while %s', (mood) => {
    const { container } = render(<Owl mood={mood} count={3} />);
    expect(container.querySelector('svg')).toHaveAttribute('data-owl-mood', mood);
    expect(container.querySelector('text')).toBeNull();
    expect(container.querySelector('line')).toBeNull();
  });

  it('is decorative without a label', () => {
    const { container } = render(<Owl mood="happy" />);
    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true');
  });
});
