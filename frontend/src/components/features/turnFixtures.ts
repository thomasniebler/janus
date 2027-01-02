import type { ChatSessionValue, TurnSource } from '../../contexts/chatSession';

/** What a reply looked up: two facts (one with the chat it was learned in) and two lines of finished work. */
export const turnSources: TurnSource[] = [
  { kind: 'fact', id: 1, text: 'Works at the harbour', conversation_id: 4 },
  { kind: 'fact', id: 2, text: 'Takes the train to work', conversation_id: null },
  { kind: 'history', id: 7, text: 'Heating repaired', conversation_id: 30 },
  { kind: 'history', id: 8, text: 'Chose the blue sofa', conversation_id: null },
];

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
