import type { CalendarEvent, Email, Task } from '../../../types';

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
