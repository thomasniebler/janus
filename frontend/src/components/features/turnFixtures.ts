import type { ChatSessionValue } from '../../contexts/chatSession';

/** A session whose latest reply had one failed step, picked tools and a withheld one. */
export const failedTurn: Partial<ChatSessionValue> = {
  messages: [
    {
      role: 'assistant',
      content: 'I could not read your mail.',
      planSteps: [{ step_id: 'step-1', index: 1, status: 'failed', tool_names: ['search_emails'] }],
    },
  ],
  toolSelection: {
    task_id: 'task-1',
    step_id: 'plan-1',
    tools: [],
    denied: [{ tool_id: 'github', reason: 'missing_capability' }],
    toolset: {
      source: 'selected',
      reason: 'The user asks about mail.',
      tool_ids: ['core', 'mail'],
      trimmed: [],
      widened: [],
      authorized_count: 36,
      narrowed: true,
    },
  },
};
