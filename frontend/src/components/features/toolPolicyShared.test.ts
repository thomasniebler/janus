import { describe, expect, it } from 'vitest';
import { isOfferedToTriggers } from './toolPolicyShared';
import { toolRegistrySample } from './triggers/triggerFixtures';

const tool = (id: string) => toolRegistrySample.builtins.find((candidate) => candidate.id === id)!;

describe('isOfferedToTriggers', () => {
  it('leaves out a Google or Microsoft tool without an account, unless the trigger already uses it', () => {
    const calendar = { ...tool('calendar'), available: false };

    expect(isOfferedToTriggers(tool('calendar'), [])).toBe(true);
    expect(isOfferedToTriggers(calendar, [])).toBe(false);
    expect(isOfferedToTriggers(calendar, ['calendar'])).toBe(true);
  });

  it('leaves out a locked tool until the lock is lifted', () => {
    const locked = tool('triggers');

    expect(isOfferedToTriggers(locked, [])).toBe(false);
    expect(isOfferedToTriggers(locked, ['triggers'])).toBe(true);
    expect(isOfferedToTriggers({ ...locked, effective_unattended_allowed: true }, [])).toBe(true);
  });
});
