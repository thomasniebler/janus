import type { Reminder, TaskBackends } from '../../../lib/taskBackendsApi';

/** Google is connected, with `access` to its tasks; nothing is chosen yet. */
export const taskBackends = (overrides: Partial<TaskBackends> = {}, access: 'none' | 'read' | 'write' = 'write'): TaskBackends => ({
  chosen: null,
  options: [
    { id: 'local', label: 'Janus', access: 'write', account: null, open_tasks: 3 },
    { id: 'google', label: 'Google Tasks', access, account: access === 'none' ? null : 'me@example.org', open_tasks: access === 'none' ? 0 : 12 },
  ],
  unsent: 0,
  error: null,
  last_sync_at: null,
  ...overrides,
});

export const reminder = (overrides: Partial<Reminder> = {}): Reminder => ({
  id: 1,
  title: 'Pay the electricity bill',
  kind: 'event',
  due_at: '2026-12-31T12:00:00',
  prepare_for_at: null,
  notes: '84.20 EUR, to City Power',
  source_email_id: 7,
  source_subject: 'Your bill for December',
  source_sender: 'City Power <bill@power.example>',
  ...overrides,
});
