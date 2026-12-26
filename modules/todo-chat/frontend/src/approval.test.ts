import { describe, expect, it } from 'vitest';
import { describeApproval } from './approval';
import { toDueAt } from './dates';
import { task } from './test/task';

const today = new Date(2026, 11, 26);
const tasks = [task({ id: 4, title: 'Zahnarzt', due_at: toDueAt(new Date(2026, 11, 29)), children: [task({ id: 5, title: 'Anrufen' })] })];
const describeCall = (tool: string, args: unknown, truncated = false) =>
  describeApproval({ call_id: 'c', tool_name: tool, display_name: tool, reason: '', args, args_truncated: truncated }, tasks, today);

describe('describeApproval', () => {
  it('names the task and compares old and new values', () => {
    expect(describeCall('update_local_task', { task_id: 4, title: null, due_at: '2027-01-04T12:00:00', urgency: 'high', sort_order: null })).toEqual({
      question: 'Darf ich das ändern?',
      yes: 'Ja, ändern',
      subject: 'Zahnarzt',
      changes: [expect.stringMatching(/^fällig am 4\. Januar(, \d\d:00 Uhr)? statt am 29\. Dezember$/), 'Dringlichkeit hoch statt normal'],
    });
  });

  it('words creating, moving and completing', () => {
    expect(describeCall('create_local_task', { title: 'Röntgenbild holen', parent_task_id: 4, urgency: 'normal' })).toMatchObject({ subject: 'Röntgenbild holen', changes: ['als Schritt von „Zahnarzt“', 'Dringlichkeit normal'] });
    expect(describeCall('move_local_task', { task_id: 5, parent_task_id: null })).toMatchObject({ subject: 'Anrufen', changes: ['auf die oberste Ebene'] });
    expect(describeCall('complete_local_task', { task_id: 5 })).toMatchObject({ question: 'Darf ich das abhaken?', subject: 'Anrufen', changes: [] });
  });

  it.each([
    ['an unknown tool', 'send_mail', { to: 'x' }, false],
    ['an unknown task', 'complete_local_task', { task_id: 99 }, false],
    ['an unknown argument', 'update_local_task', { task_id: 4, color: 'red' }, false],
    ['an unknown parent', 'move_local_task', { task_id: 4, parent_task_id: 99 }, false],
    ['cut off details', 'update_local_task', { task_id: 4, title: 'Neu' }, true],
  ])('leaves %s to the raw details', (_name, tool, args, truncated) => {
    expect(describeCall(tool, args, truncated)).toMatchObject({ subject: null, changes: [] });
  });
});
