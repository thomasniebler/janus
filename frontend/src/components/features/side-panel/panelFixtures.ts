import type { RelevantMail } from '../../../lib/relevantMailApi';
import type { Task } from '../../../types';

export const panelTask = (id: number, title: string, extra: Partial<Task> = {}): Task => ({
  id,
  kind: 'task',
  source: 'manual',
  source_label: 'Janus',
  read_only: false,
  title,
  status: 'To Do',
  due_at: null,
  scheduled_for: null,
  ...extra,
});

export const relevantEmail = (id: number, subject: string, sender: string, snippet: string): RelevantMail['needs_answer'][number] => ({
  id,
  message_id: `<${id}@example.org>`,
  sender,
  subject,
  snippet,
  priority: 'important',
  received_at: '2026-12-21T09:30:00',
  account_id: 1,
  topics: [],
});

export const relevantMail: RelevantMail = {
  needs_answer: [relevantEmail(7, 'Your appointment on Monday', 'Dr. White <desk@white.example>', 'Could you come at 11:30 instead?')],
  good_to_know: [relevantEmail(8, 'Your bill for December', 'City Power <bill@power.example>', '84.20 EUR, due on Friday.')],
  other_count: 3,
};
