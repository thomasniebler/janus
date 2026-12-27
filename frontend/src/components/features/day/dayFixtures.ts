import type { PlannerSuggestion } from '../../../types';

export const suggestion = (id: number, title: string, extra: Partial<PlannerSuggestion> = {}): PlannerSuggestion => ({
  id, suggestion_type: 'task', status: 'pending', source: 'email_agent', title, all_day: false,
  created_at: '2026-12-28T07:00:00', updated_at: '2026-12-28T07:00:00', ...extra,
});
