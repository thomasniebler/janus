import { describe, expect, it } from 'vitest';

import { approvalItem, conversationItem, mailItem, questionItem, suggestionItem } from './waitingFixtures';
import { argumentLines, waitingDetail, waitingKind, waitingTitle, yesNo } from './waitingText';

describe('the words for what waits', () => {
  it('says what it is and since when a thread stands still', () => {
    expect(waitingKind(approvalItem)).toMatch(/^Approval, asked /);
    expect(waitingKind(mailItem)).toBe('Mail that needs an answer');
  });

  it('asks for a suggestion and names who it comes from', () => {
    const event = suggestionItem(7, 'Parents’ evening', 'event');
    expect(waitingTitle(event)).toBe('Put “Parents’ evening” in your calendar?');
    expect(waitingDetail(event)).toBe('From a mail by Anna Berg · She needs it soon.');
    const dated = { ...event, suggestion: { ...event.suggestion!, when: '2027-01-08T00:00:00', all_day: true } };
    expect(waitingDetail(dated)).toMatch(/Jan.*8.* · From a mail/);
  });

  it('names the thread, the main chat, or nothing twice', () => {
    expect(waitingDetail(questionItem)).toBe('From the thread “Plan the trip to Lisbon”');
    expect(waitingDetail({ ...approvalItem, thread: { id: 1, title: 'Main chat', is_main: true } })).toBe('From the main chat');
    expect(waitingDetail(conversationItem)).toBe('');
    expect(waitingDetail(mailItem)).toMatch(/^Anna Berg, /);
  });

  it('words the buttons after what the call does', () => {
    expect(yesNo(approvalItem).yes).toBe('Send it');
    expect(yesNo({ ...approvalItem, approval: { ...approvalItem.approval!, tool_id: 'drive.write' } }).yes).toBe('Yes, do it');
    expect(yesNo(suggestionItem(1, 'A', 'task_update'))).toEqual({ yes: 'Yes, update it', no: 'No' });
  });

  it('shows every argument that says something, in full', () => {
    const body = 'x'.repeat(5000);
    expect(argumentLines({ due_at: 'Friday', body, cc: null, notify: false, ids: [1] })).toEqual([
      { label: 'Due at', value: 'Friday' },
      { label: 'Body', value: body },
      { label: 'Notify', value: 'false' },
      { label: 'Ids', value: '[\n  1\n]' },
    ]);
    expect(argumentLines('raw')).toEqual([{ label: 'Arguments', value: 'raw' }]);
    expect(argumentLines(null)).toEqual([]);
  });
});
