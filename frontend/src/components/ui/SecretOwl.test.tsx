import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { owlSound } from '../../lib/owlSound';
import { FacetOwl } from './FacetOwl';
import { Owl } from './Owl';
import { SecretOwl } from './SecretOwl';

const renderOwl = () =>
  render(
    <SecretOwl mood="happy" className="w-32">
      {(mood) => <Owl mood={mood} label="owl" />}
    </SecretOwl>
  );
const owl = () => screen.getByRole('img', { name: 'owl' });
const tap = (times: number) => {
  for (let index = 0; index < times; index += 1) fireEvent.click(owl());
};
const wait = (ms: number) => act(() => vi.advanceTimersByTime(ms));

describe('SecretOwl', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.spyOn(owlSound, 'allow').mockReturnValue();
    vi.spyOn(owlSound, 'play').mockReturnValue();
    vi.useFakeTimers();
  });
  afterEach(() => {
    localStorage.clear();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('stays an ordinary owl without five quick taps', () => {
    renderOwl();
    tap(4);
    wait(3000);
    tap(4);
    wait(600_000);
    expect(screen.queryByTestId('secret-owl')).toBeNull();
    expect(owl()).toHaveAttribute('data-owl-mood', 'happy');
  });

  it('hoots at the fifth tap, calms down, and hoots again later', () => {
    vi.spyOn(Math, 'random').mockReturnValue(0.3);
    renderOwl();
    tap(5);
    expect(screen.getByTestId('secret-owl')).toHaveTextContent("HOO HOO I'M AN OWL");
    expect(owl()).toHaveAttribute('data-owl-mood', 'wild');
    expect(owlSound.allow).toHaveBeenCalled();
    expect(owlSound.play).toHaveBeenLastCalledWith('hoot');

    wait(3200);
    expect(screen.queryByTestId('secret-owl')).toBeNull();
    expect(owl()).toHaveAttribute('data-owl-mood', 'happy');

    wait(40_000);
    expect(owl()).toHaveAttribute('data-owl-mood', 'wild');
  });

  it('spits out fluff while its eyes keep showing the real mood', () => {
    vi.spyOn(Math, 'random').mockReturnValue(0.6);
    localStorage.setItem('janus.secretOwl', 'on');
    renderOwl();
    wait(40_000);
    expect(screen.getByTestId('secret-owl').querySelector('.secret-owl-fluff')).not.toBeNull();
    expect(owlSound.play).toHaveBeenLastCalledWith('spit');
    expect(owl()).toHaveAttribute('data-owl-mood', 'happy');
  });

  it('leaves its place to chase a mouse, and comes back', () => {
    vi.spyOn(Math, 'random').mockReturnValue(0.9);
    localStorage.setItem('janus.secretOwl', 'on');
    const { container } = renderOwl();
    wait(40_000);
    expect(screen.getByTestId('secret-owl').querySelector('[data-prey="mouse"]')).not.toBeNull();
    expect(owlSound.play).toHaveBeenLastCalledWith('squeak');
    expect(container.querySelector('.opacity-0')).not.toBeNull();
    wait(5500);
    expect(screen.queryByTestId('secret-owl')).toBeNull();
    expect(container.querySelector('.opacity-0')).toBeNull();
  });

  it('does not fly when motion is reduced', () => {
    vi.spyOn(Math, 'random').mockReturnValue(0.9);
    vi.stubGlobal('matchMedia', () => ({ matches: true }));
    localStorage.setItem('janus.secretOwl', 'on');
    renderOwl();
    wait(40_000);
    expect(screen.getByTestId('secret-owl').querySelector('[data-prey]')).toBeNull();
    vi.unstubAllGlobals();
  });

  it('is switched off for good by five more taps', () => {
    const { unmount } = renderOwl();
    tap(5);
    tap(5);
    expect(owlSound.play).toHaveBeenCalledTimes(1);
    expect(screen.getByTestId('secret-owl')).toHaveTextContent('Fine. Back to work.');
    unmount();
    renderOwl();
    wait(600_000);
    expect(screen.queryByTestId('secret-owl')).toBeNull();
  });

  it('may sound again after a reload once the page is touched', () => {
    localStorage.setItem('janus.secretOwl', 'on');
    renderOwl();
    expect(owlSound.allow).not.toHaveBeenCalled();
    fireEvent.pointerUp(document.body);
    expect(owlSound.allow).toHaveBeenCalled();
  });

  it('finds the beak of the faceted owl too', () => {
    render(
      <SecretOwl mood="awake" className="w-32">
        {(mood) => <FacetOwl shell="v1" mood={mood} label="owl" />}
      </SecretOwl>
    );
    tap(5);
    expect(screen.getByTestId('secret-owl')).toBeInTheDocument();
  });
});
