import { describe, expect, it } from 'vitest';

import type { PlanStepRecord } from './planSteps';
import { noteStepEnd, splitReply } from './stepText';

const step = (status: PlanStepRecord['status'], ...tool_names: string[]): PlanStepRecord => ({ step_id: 'step-1', index: 1, status, tool_names });

describe('noteStepEnd', () => {
  it('marks the end of the text once per step', () => {
    const ends = noteStepEnd(undefined, 'Plan 🦉', step('pending', 'search_emails'));
    expect(ends).toEqual([7]);
    expect(noteStepEnd(ends, 'Plan 🦉', step('running', 'search_emails'))).toBe(ends);
    expect(noteStepEnd(ends, 'Plan 🦉\n\nNext', step('completed', 'search_emails'))).toBe(ends);
    expect(noteStepEnd(ends, 'Plan 🦉\n\nNext', step('pending', 'web_search'))).toEqual([7, 13]);
  });

  it('marks nothing before the first word or before a tool that goes with the answer', () => {
    expect(noteStepEnd(undefined, '', step('pending', 'search_emails'))).toBeUndefined();
    expect(noteStepEnd(undefined, 'You are free.', step('pending', 'render_ui'))).toBeUndefined();
    expect(noteStepEnd(undefined, 'Plan', step('pending', 'render_ui', 'web_search'))).toEqual([4]);
  });
});

describe('splitReply', () => {
  it('sets the notes apart from the answer', () => {
    expect(splitReply('Plan\n\nFound\n\nAnswer\n\nMore', [4, 11])).toEqual([
      { kind: 'note', text: 'Plan' },
      { kind: 'note', text: 'Found' },
      { kind: 'text', text: 'Answer\n\nMore' },
    ]);
  });

  it('keeps the newest text in full strength while nothing follows it', () => {
    expect(splitReply('Plan', [4])).toEqual([{ kind: 'text', text: 'Plan' }]);
  });

  it('keeps long text and text of several paragraphs before a tool call in full strength', () => {
    const long = 'x'.repeat(401);
    expect(splitReply(`${long}\n\nSaved`, [401])[0].kind).toBe('text');
    expect(splitReply('One\n\nTwo\n\nSaved', [8])[0]).toEqual({ kind: 'text', text: 'One\n\nTwo' });
  });

  it('keeps the indentation of a code block that starts the answer', () => {
    expect(splitReply('Plan\n\n    first()\n    second()', [4])[1].text).toBe('    first()\n    second()');
  });

  it('leaves a reply without steps, and ends past a cut text, alone', () => {
    expect(splitReply('One\n\nTwo', null)).toEqual([{ kind: 'text', text: 'One\n\nTwo' }]);
    expect(splitReply('Plan\n\nFou…', [4, 40])).toEqual([
      { kind: 'note', text: 'Plan' },
      { kind: 'text', text: 'Fou…' },
    ]);
  });
});
