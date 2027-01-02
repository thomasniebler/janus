import type { WaitingItem, WaitingList } from '../../../lib/waitingApi';

const item = (kind: WaitingItem['kind'], id: number, title: string, extra: Partial<WaitingItem> = {}): WaitingItem => ({
  kind, id, title, is_blocking: false, detail: '', created_at: '2026-12-28T08:12:00Z', open_url: '/', thread: null, topic: null,
  approval: null, question: null, suggestion: null, ...extra,
});

export const approvalItem = item('approval', 3, 'Send mail?', {
  is_blocking: true, open_url: '/chat?conversation=30', thread: { id: 30, title: 'Get the heating repaired', is_main: false }, topic: { id: 1, title: 'Heating' },
  approval: {
    call_id: 'call-3', tool_id: 'mail.send', tool_name: 'send_email', display_name: 'Send mail', risk_level: 'high', reason: 'Send email from your connected accounts.',
    args: { to: 'office@heating.example', subject: 'Appointment on Thursday', body: 'Hello,\n\nThursday at 9 works for me.\n\nThank you!', reply_to: null },
  },
});

export const questionItem = item('question', 41, 'Which hotel should I book?', {
  is_blocking: true, open_url: '/chat?conversation=31', thread: { id: 31, title: 'Plan the trip to Lisbon', is_main: false },
  question: { block_id: 'hotel', options: ['Casa Azul', 'Hotel Sol'] },
});

export const mailItem = item('mail', 5, 'Offer for the roof', { detail: 'Anna Berg <anna@example.com>', open_url: '/emails?email=5' });

export const suggestionItem = (id: number, title: string, type: NonNullable<WaitingItem['suggestion']>['suggestion_type'] = 'task'): WaitingItem =>
  item('planner_suggestion', id, title, {
    detail: 'She needs it soon.', open_url: '/day', suggestion: { suggestion_type: type, when: null, all_day: false, sender: 'Anna Berg <anna@example.com>' },
  });

export const coachItem = item('coach_question', 11, 'How did it go today?', { detail: 'Running, 45 min planned', open_url: '/coaches' });
export const peerItem = item('peer_question', 8, 'May I tell Mia’s Janus when you are free?', { open_url: '/settings?tab=connections' });
export const conversationItem = item('conversation', 9, 'Is the electricity bill paid?', {
  open_url: '/chat?conversation=9', thread: { id: 9, title: 'Is the electricity bill paid?', is_main: false },
});
export const automationItem = item('trigger_proposal', 12, 'File invoices every Friday', { detail: 'You did this three times.', open_url: '/automations' });
export const vacationItem = item('vacation_proposal', 2, 'Are you away from January 4 to January 9?', { open_url: '/settings?tab=vacation' });
export const memoryItem = item('memory_check', 14, 'Is this still true? Works at the harbour', {
  detail: 'I learned it on Mar 02, 2026. I have used it 12 times.', open_url: '/memory',
});
export const memoryQuestionItem = item('memory_question', 21, 'Should I remember this? Wants short answers', {
  detail: 'You said: "Keep it short"', open_url: '/memory',
});

export const allItems = [
  approvalItem, questionItem, mailItem, suggestionItem(7, 'Parents’ evening', 'event'), coachItem, peerItem, conversationItem, automationItem, vacationItem,
];

export const waitingList = (items: WaitingItem[] = allItems): WaitingList => ({
  items, tidying: items.length ? [{ kind: 'knowledge', count: 4 }, { kind: 'wiki', count: 1 }] : [],
});
