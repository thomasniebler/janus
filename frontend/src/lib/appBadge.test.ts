import { afterEach, expect, it, vi } from 'vitest';
import { clearBadgeWhenOpened } from './appBadge';

afterEach(() => vi.unstubAllGlobals());

it('clears the badge on start and when the app comes back to the front', () => {
  const clearAppBadge = vi.fn().mockRejectedValue(new Error('not installed'));
  vi.stubGlobal('navigator', { clearAppBadge });
  clearBadgeWhenOpened();
  expect(clearAppBadge).toHaveBeenCalledTimes(1);
  document.dispatchEvent(new Event('visibilitychange'));
  expect(clearAppBadge).toHaveBeenCalledTimes(2);
});

it('does nothing in a browser without badges', () => {
  vi.stubGlobal('navigator', {});
  expect(clearBadgeWhenOpened).not.toThrow();
});
