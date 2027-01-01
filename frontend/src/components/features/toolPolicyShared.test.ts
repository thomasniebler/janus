import { describe, expect, it } from 'vitest';
import { isOfferedToTriggers } from './toolPolicyShared';
import { toolRegistrySample } from './triggers/triggerFixtures';

const tool = (id: string) => toolRegistrySample.builtins.find((candidate) => candidate.id === id)!;

describe('isOfferedToTriggers', () => {
  it('leaves out a tool whose service is not connected, unless the trigger already uses it', () => {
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

  it('never offers the core tools as a choice, also when an older automation lists them', () => {
    expect(isOfferedToTriggers(tool('core'), [])).toBe(false);
    expect(isOfferedToTriggers(tool('core'), ['core'])).toBe(false);
  });
});
