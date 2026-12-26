import type { PlannerTask } from '../types';

export function task(overrides: Partial<PlannerTask> = {}): PlannerTask {
  return {
    id: 1,
    title: 'Steuererklärung',
    description: null,
    status: 'Todo',
    urgency: 'normal',
    priority: null,
    due_at: null,
    scheduled_for: null,
    completed_at: null,
    parent_task_id: null,
    sort_order: null,
    child_count: 0,
    open_child_count: 0,
    read_only: false,
    source: 'manual',
    children: [],
    ...overrides,
  };
}
