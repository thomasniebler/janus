import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { AWAY_MS, chatVisit } from './chatVisit';
import { questionApi } from './questionApi';

const setVisibility = (state: 'visible' | 'hidden') => {
  Object.defineProperty(document, 'visibilityState', { value: state, configurable: true });
  document.dispatchEvent(new Event('visibilitychange'));
};

describe('chatVisit', () => {
  let read: ReturnType<typeof vi.spyOn>;
  let unsubscribe: () => void;
  const changes = vi.fn();

  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-12-26T09:00:00Z'));
    read = vi.spyOn(questionApi, 'read').mockResolvedValue({} as never);
    chatVisit.reset();
    changes.mockClear();
    unsubscribe = chatVisit.subscribe(changes);
  });
  afterEach(() => {
    unsubscribe();
    setVisibility('visible');
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('begins with what the server last saw and tells it that the chat is seen now', () => {
    chatVisit.begin(1, '2026-12-25T21:40:00Z');
    expect(chatVisit.get()).toEqual({ chatId: 1, since: Date.parse('2026-12-25T21:40:00Z'), until: Date.now() });
    expect(read).toHaveBeenCalledWith(1);
    chatVisit.begin(1, '2026-12-26T08:00:00Z'); // the list was loaded again: still the same look
    expect(chatVisit.get()?.since).toBe(Date.parse('2026-12-25T21:40:00Z'));
    expect(changes).toHaveBeenCalledTimes(1);
  });

  it('has no earlier look on the very first one', () => {
    chatVisit.begin(1, null);
    expect(chatVisit.get()?.since).toBeNull();
  });

  it('trusts its own last look over a list that was loaded before it', () => {
    chatVisit.begin(1, '2026-12-25T21:40:00Z');
    vi.advanceTimersByTime(60_000);
    chatVisit.end(1);
    expect(chatVisit.get()).toBeNull();
    const left = Date.now();
    vi.advanceTimersByTime(60_000);
    chatVisit.begin(1, '2026-12-25T21:40:00Z');
    expect(chatVisit.get()?.since).toBe(left);
  });

  it('counts a return after a while away as a new look, a short glance elsewhere not', () => {
    chatVisit.begin(1, null);
    setVisibility('hidden');
    vi.advanceTimersByTime(AWAY_MS - 1);
    setVisibility('visible');
    expect(chatVisit.get()?.since).toBeNull();

    setVisibility('hidden');
    const hiddenAt = Date.now();
    vi.advanceTimersByTime(AWAY_MS);
    setVisibility('visible');
    expect(chatVisit.get()).toEqual({ chatId: 1, since: hiddenAt, until: Date.now() });
    expect(read).toHaveBeenCalledTimes(5); // the beginning, and every time the tab was left or came back
  });

  it('ignores the end of a look that is not the current one', () => {
    chatVisit.begin(1, null);
    chatVisit.end(2);
    expect(chatVisit.get()?.chatId).toBe(1);
  });
});
