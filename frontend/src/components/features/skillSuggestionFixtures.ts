import type { SkillSuggestion } from '../../skillSuggestionsApi';

/** A written skill that waits for the user. */
export const skillSuggestion = (overrides: Partial<SkillSuggestion> = {}): SkillSuggestion => ({
  id: 7,
  goal: 'Turn new invoices into tasks with a due date',
  name: 'invoices-to-tasks',
  description: 'When the user asks to file invoices as tasks.',
  summary: ['Look for invoices in all mailboxes.', 'One task per invoice, due three days before the payment date.'],
  content: '## Steps\n\n1. Search all mailboxes for invoices.\n2. Create one task per invoice.',
  extends_skill_id: null,
  chats: 6,
  last_asked_at: '2026-12-29T08:00:00',
  ...overrides,
});
