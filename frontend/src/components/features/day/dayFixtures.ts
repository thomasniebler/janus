import type { SentMail } from '../../../lib/waitingMailApi';
import type { CalendarEvent, Email, PlannerSuggestion, Task, WhatsAppMessage } from '../../../types';

export const suggestion = (id: number, title: string, extra: Partial<PlannerSuggestion> = {}): PlannerSuggestion => ({
  id, suggestion_type: 'task', status: 'pending', source: 'email_agent', title, all_day: false,
  created_at: '2026-12-28T07:00:00', updated_at: '2026-12-28T07:00:00', ...extra,
});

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

export const sentMail = (id: number, subject: string, extra: Partial<SentMail> = {}): SentMail => ({
  id, recipients: 'ann@example.org', subject, snippet: '', sent_at: '2026-12-28T08:00:00', ...extra,
});

export const whatsappMessage = (id: number, snippet: string, extra: Partial<WhatsAppMessage> = {}): WhatsAppMessage => ({
  id, whatsapp_account_id: 1, whatsapp_conversation_id: 2, provider_message_id: `m${id}`, provider_timestamp: '2026-12-28T07:30:00',
  direction: 'incoming', sender_display_name: 'Ada', body: snippet, snippet, priority: 'digest', ...extra,
});
