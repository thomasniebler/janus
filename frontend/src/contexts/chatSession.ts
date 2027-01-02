import { createContext, useContext } from 'react';

import type { ChatAttachment } from '../lib/chatAttachments';
import type { PlanStepRecord } from '../lib/planSteps';
import type { MailUIBlock, QuestionAnswers, RepliesUIBlock } from '../lib/uiBlocks';
import type { ToolCallRecord } from '../types';

/** A chat approval answer; `always` also switches the tool to Always allow in chat (JAN-359). */
export type ToolApprovalAnswer = NonNullable<ToolCallRecord['approvalAnswer']>;

export interface ChatMessage {
  /** The stored message's id; absent on what this tab showed live. */
  id?: number;
  role: 'user' | 'assistant';
  content: string;
  /** Where in `content` each note Janus wrote before a tool call ends (`lib/stepText.ts`). */
  stepEnds?: number[];
  /** When it was stored, or shown live. */
  createdAt?: string;
  /** Files the user attached. */
  attachments?: ChatAttachment[];
  /** Tool calls of an assistant message, in call order (JAN-249). */
  toolCalls?: ToolCallRecord[];
  /** Raw UI blocks of an assistant message, in render order (JAN-252); validated when they render. */
  uiBlocks?: unknown[];
  /** What the user pressed under the questions among them. */
  questionAnswers?: QuestionAnswers;
  /** Live only: the steps of the turn that produced this reply (JAN-316); never stored or reloaded. */
  planSteps?: PlanStepRecord[];
}

/** How a message was entered: `voice` asks Janus for a short reply that reads well aloud. */
type InputMode = 'text' | 'voice';

export interface SendOptions {
  inputMode?: InputMode;
  /** The answer to a question that is already shown as settled: while it waits it cannot be edited or removed. */
  isAnswer?: boolean;
  /** Uploaded files that go with the message; then its text may be empty. */
  attachments?: ChatAttachment[];
}

/** A file picked for the message being written. */
export interface DraftAttachment {
  key: string;
  name: string;
  status: 'uploading' | 'ready' | 'error';
  /** Once uploaded. */
  file?: ChatAttachment;
  /** Why it cannot be sent. */
  error?: string;
}

/** Messages that may wait while Janus works on a reply; one more is refused. */
export const MAX_QUEUED_MESSAGES = 8;

/**
 * A message typed while Janus works on a reply. It is sent when that reply ends
 * (`queued`, editable and removable until then), or the user sent it into the
 * running reply (`steering`) and the backend has not yet said where it went. A
 * `sent` one already waits on the server, because the user left the chat meanwhile.
 */
export interface QueuedMessage {
  id: string;
  text: string;
  status: 'queued' | 'steering' | 'sent';
  inputMode?: InputMode;
  isAnswer?: boolean;
  attachments?: ChatAttachment[];
  /** How many files a message that waits on the server carries. */
  fileCount?: number;
}

// Backend runtime-adapter tool-lifecycle event (JAN-163/JAN-167): the plan-driven
// runtime authorizes tools fresh per message and streams the resulting decision
// before __START__. This is display-only state, never appended to message text.
export interface ToolSelectionEvent {
  task_id: string;
  step_id: string;
  tools: Array<{ id: string; confirmation: 'never' | 'recommended' | 'required' }>;
  denied: Array<{ tool_id: string; reason: string }>;
  /** The brain-selected toolset of this message and why (JAN-300); absent or null when no selection ran. */
  toolset?: ToolsetSelection | null;
  /** The memory facts and history lines the reply looked up; arrives when the reply is done. */
  sources?: TurnSource[];
}

/** Something of the user's own that a tool handed to the model during the reply. */
export interface TurnSource {
  kind: 'fact' | 'history';
  id: number;
  text: string;
  /** The chat it comes from, when there is one to open. */
  conversation_id: number | null;
}

/** Which authorized toolboxes a message was offered (JAN-300). `tool_ids` null = all of them. */
export interface ToolsetSelection {
  source: 'selected' | 'persisted' | 'fallback' | 'unnarrowed';
  reason: string;
  tool_ids: string[] | null;
  trimmed: string[];
  widened: string[];
  authorized_count: number;
  narrowed: boolean;
}

/**
 * A chat session (JAN-248). The tab's `ChatSessionProvider` owns one `/ws/chat`
 * socket; every chat view reads and drives it through `useChatSession()`, so
 * navigating, switching shells, or remounting a view never loses the transcript or
 * the draft. It shows one conversation at a time; the others go on working on the
 * server. On a wide Chat page a second provider, pinned to a thread, shows that
 * thread beside the main chat.
 */
export interface ChatSessionValue {
  /** The signed-in user whose chat this is. */
  userId: number;
  messages: ChatMessage[];
  draft: string;
  setDraft: (value: string) => void;
  /** Files picked for the message being written, uploaded as soon as they are picked. */
  draftAttachments: DraftAttachment[];
  addFiles: (files: File[]) => void;
  removeFile: (key: string) => void;
  /** True while a reply streams (`__START__` .. `__END__`). */
  isChatting: boolean;
  /** True from sending a message until its reply ended: new messages queue meanwhile. */
  isBusy: boolean;
  /** True after Stop until the stopped reply ended. */
  isStopping: boolean;
  /** Messages waiting for the running reply to end, oldest first. */
  queuedMessages: QueuedMessage[];
  activeToolCalls: string[];
  toolSelection: ToolSelectionEvent | null;
  connectionError: string | null;
  activeConversationId: number | null;
  /** True while a restored conversation's messages are loading on mount. */
  isRestoring: boolean;
  /** The conversation whose delete request is in flight, if any. */
  deletingConversationId: number | null;
  /**
   * Sends the current draft and its files with the current page's snapshot as `page_context`
   * (JAN-250), or queues it while a reply runs or the socket is not open yet; returns
   * false when there is nothing to send, a file still uploads, or the queue is full.
   */
  sendMessage: () => boolean;
  /**
   * Sends (or queues) `text` as a user message the same way, without touching the draft
   * (UI-block action buttons, JAN-252; talk mode with `inputMode: 'voice'`).
   */
  sendText: (text: string, options?: SendOptions) => boolean;
  /** Drops a queued message (one already sent into the reply stays). */
  removeQueuedMessage: (id: string) => void;
  /** Takes a queued message back into the draft for editing. */
  editQueuedMessage: (id: string) => void;
  /**
   * Sends a queued message into the running reply: the agent reads it at its next
   * step, or it runs right after the reply. Without a running reply it is sent now.
   */
  sendQueuedNow: (id: string) => boolean;
  /** Asks the backend to stop the running reply; false when nothing is running. */
  stopReply: () => boolean;
  /** Older messages of the conversation may exist; `loadEarlier` puts them in front. */
  hasEarlier: boolean;
  loadEarlier: () => Promise<void>;
  selectConversation: (conversationId: number) => Promise<void>;
  deleteConversation: (conversationId: number) => void;
  reconnect: () => void;
  /**
   * Answers one paused confirmation-required tool call (JAN-254). The decision
   * covers only that `callId`; returns false when there is no open socket.
   */
  answerToolApproval: (callId: string, decision: ToolApprovalAnswer) => boolean;
  /**
   * Sends an answer to a question of Janus as a chat message; `null` skips the question,
   * which sends nothing. False when it did not work.
   */
  answerQuestion: (block: RepliesUIBlock, option: number | null) => Promise<boolean>;
  /** Sends the reply on a mail card, or skips it with `null`; resolves to what went wrong, or null. */
  answerMail: (block: MailUIBlock, reply: string | null) => Promise<string | null>;
}

export const ChatSessionContext = createContext<ChatSessionValue | null>(null);

export const useChatSession = (): ChatSessionValue => {
  const value = useContext(ChatSessionContext);
  if (!value) {
    throw new Error('useChatSession must be used inside a ChatSessionProvider');
  }
  return value;
};

/** sessionStorage key holding a user's unsent chat draft for this tab. */
export const chatDraftStorageKey = (userId: number | string) => `janus.chat.draft.${userId}`;

/** sessionStorage key holding the uploaded files of that draft. */
export const chatDraftFilesStorageKey = (userId: number | string) => `janus.chat.draftFiles.${userId}`;

/** sessionStorage key holding the thread a user has open beside the main chat in this tab. */
export const threadPaneStorageKey = (userId: number | string) => `janus.chat.threadPane.${userId}`;

/** sessionStorage key holding a user's active conversation id for this tab. */
export const activeConversationStorageKey = (userId: number | string) =>
  `janus.chat.activeConversationId.${userId}`;
