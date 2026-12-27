import type { CalendarEvent, Email, Task } from '../../../types';
import { runningCoach } from '../../../test/coachFixtures';
import type { OpenQuestion } from './openQuestions';

export const NOW = new Date('2026-12-28T08:05:00Z');

export const event = (id: number, title: string, start: string, end: string, extra: Partial<CalendarEvent> = {}): CalendarEvent => ({
  id, kind: 'event', source: 'manual', source_label: 'Manual', read_only: false, title, start_time: start, end_time: end, all_day: false, ...extra,
});

export const task = (id: number, title: string, dueAt: string | null, extra: Partial<Task> = {}): Task => ({
  id, kind: 'task', source: 'manual', source_label: 'Manual', read_only: false, title, status: 'Todo', due_at: dueAt, ...extra,
});

export const email = (id: number, sender: string, subject: string): Email => ({
  id, message_id: `m${id}`, sender, subject, snippet: '', priority: 'important', received_at: '2026-12-28T07:00:00Z', account_id: 1, topics: [],
});

export const suggestionQuestion: OpenQuestion = {
  id: 'suggestion-7', kind: 'suggestion', suggestionId: 7, title: 'Add “Sign the contract” to your tasks?',
  detail: 'From a mail by Anna Berg · She needs it by Wednesday.', yes: 'Yes, add it',
};

export const conversationQuestion: OpenQuestion = {
  id: 'conversation-4', kind: 'link', title: 'I have something for you.', detail: 'Is the electricity bill paid?', to: '/chat?conversation=4', action: 'Read it', skipConversationId: 4,
};

export const approvalQuestion: OpenQuestion = {
  id: 'conversation-3', kind: 'link', title: 'May I go on?', detail: 'I need your approval in “Contract”.', to: '/chat?conversation=3', action: 'Take a look',
};

export const coachQuestion: OpenQuestion = {
  id: 'coach-11', kind: 'coach', coach: runningCoach, title: 'How did it go today?', detail: 'Running, 45 min planned',
};
