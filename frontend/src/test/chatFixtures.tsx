import type { Decorator } from '@storybook/react';

import { ChatSessionContext, type ChatSessionValue } from '../contexts/chatSession';
import type { ConversationSummary, ThreadReport, ToolCallRecord, WorkSteps } from '../types';

const nothing = () => {};

/** The user's main chat (id 1). */
export const mainChat: ConversationSummary = {
  id: 1,
  title: 'Main chat',
  created_at: '2026-12-26T08:00:00Z',
  updated_at: '2026-12-26T09:10:00Z',
  origin: 'user',
  unread: false,
  activity: null,
  is_main: true,
  parent_id: null,
  brief: null,
  done_at: null,
  state: 'open',
  preview: null,
};

/** A thread of the main chat. */
export const chatThread = (overrides: Partial<ConversationSummary> = {}): ConversationSummary => ({
  ...mainChat,
  id: 2,
  title: 'Train to Hamburg',
  created_at: '2026-12-26T09:00:05Z',
  is_main: false,
  parent_id: mainChat.id,
  preview: 'The 9:06 is direct and takes 2:15 h.',
  ...overrides,
});

/** A thread's steps with the first two finished. */
export const workSteps: WorkSteps = {
  approach: 'I compare direct trains first, because the meeting starts at noon, and then check the price.',
  steps: ['Find trains that arrive before noon', 'Check the calendar for the day', 'Compare prices', 'Suggest one'],
  done: 2,
};

/** What a thread says in the main chat. */
export const threadReport = (overrides: Partial<ThreadReport> = {}): ThreadReport => ({
  message_id: 20,
  content: 'The electricity bill is due on Friday and I found no payment for it.',
  is_cut: false,
  created_at: '2026-12-26T09:04:00Z',
  ui_blocks: [],
  ...overrides,
});

/** The tool call that passed words of the user on to a thread. */
export const passedOn = (handoverId: number): ToolCallRecord => ({
  call_id: `pass-${handoverId}`,
  tool_id: 'threads',
  tool_name: 'send_to_thread',
  phase: 'end',
  args: {},
  args_truncated: false,
  result_preview: JSON.stringify({ handover_id: handoverId, thread_id: 2, status: 'passed_on' }),
  result_truncated: false,
  duration_ms: 12,
});

/** A question with buttons under a stored message. */
export const questionRow = (answer: { answer?: string | null; answered_at?: string } = {}): ThreadReport['ui_blocks'][number] => ({
  block_id: 'question-1',
  payload: {
    version: 1,
    type: 'replies',
    id: 'question-1',
    title: 'Did you pay the bill?',
    options: ['Yes, paid', 'Remind me on Thursday'],
  },
  answer: null,
  answered_at: null,
  ...answer,
});

/** A chat session that holds what it is given and does nothing. */
export const chatSession = (overrides: Partial<ChatSessionValue> = {}): ChatSessionValue => ({
  userId: 1,
  messages: [],
  draft: '',
  setDraft: nothing,
  draftAttachments: [],
  addFiles: nothing,
  removeFile: nothing,
  isChatting: false,
  isBusy: false,
  isStopping: false,
  queuedMessages: [],
  activeToolCalls: [],
  toolSelection: null,
  connectionError: null,
  activeConversationId: mainChat.id,
  isRestoring: false,
  deletingConversationId: null,
  sendMessage: () => true,
  sendText: () => true,
  removeQueuedMessage: nothing,
  editQueuedMessage: nothing,
  sendQueuedNow: () => true,
  stopReply: () => true,
  hasEarlier: false,
  loadEarlier: async () => {},
  selectConversation: async () => {},
  deleteConversation: nothing,
  reconnect: nothing,
  answerToolApproval: () => true,
  answerQuestion: async () => true,
  answerMail: async () => null,
  ...overrides,
});

/** Shows a story with a chat session that stands still. */
export const withStillChat =
  (overrides: Partial<ChatSessionValue> = {}): Decorator =>
  (Story) => (
    <ChatSessionContext.Provider value={chatSession(overrides)}>
      <Story />
    </ChatSessionContext.Provider>
  );
