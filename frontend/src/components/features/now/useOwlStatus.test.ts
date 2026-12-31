import { describe, expect, it, vi } from 'vitest';

import { owlMood } from './useOwlStatus';

// The owl's mood reads vacation mode. Under `isolate: false`, loading `useVacation` here with the
// real client would leave it bound to that client and break Vacation.test.tsx.
vi.mock('../../../lib/vacationApi', async (importOriginal) => {
  const { mockApiModule } = await import('../../../test/apiMock');
  return mockApiModule(importOriginal);
});

const calm = {
  isBusy: false, isError: false, approvalWaiting: false, onVacation: false, dayFull: false, isKnown: true, count: 0, moreToday: true,
};

describe('owlMood', () => {
  it.each([
    [{}, 'awake', 'Nothing needs you'],
    [{ count: 1 }, 'awake', '1 thing needs you'],
    [{ count: 3 }, 'awake', '3 things need you'],
    [{ moreToday: false }, 'happy', 'All done for today'],
    [{ moreToday: false, count: 2 }, 'awake', '2 things need you'],
    [{ dayFull: true, count: 2 }, 'ruffled', 'Full day, and 2 things need you'],
    [{ dayFull: true }, 'ruffled', 'Your day is very full'],
    [{ onVacation: true, dayFull: true }, 'asleep', 'Vacation mode is on'],
    [{ isError: true, onVacation: true }, 'sick', 'I cannot reach your planner'],
    [{ isBusy: true, isError: true }, 'thinking', 'Let me think …'],
    [{ approvalWaiting: true, isBusy: true, count: 2 }, 'alert', '2 things need you'],
  ])('%o looks %s', (signals, mood, line) => {
    expect(owlMood({ ...calm, ...signals })).toEqual({ mood, line });
  });

  it('never claims that all is done before it knows', () => {
    expect(owlMood({ ...calm, isKnown: false, moreToday: false }).line).toBe('One moment …');
  });
});
