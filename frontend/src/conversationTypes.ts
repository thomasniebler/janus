import type { ToolCallRecord } from './types';

export interface ConversationMessage {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  created_at: string;
  tool_calls?: ToolCallRecord[];
}

export interface ConversationSummary {
  id: number;
  title: string | null;
  created_at: string;
  updated_at: string;
  /** `janus` when a trigger run started it with `start_conversation` (JAN-319); absent on older payloads. */
  origin?: 'user' | 'janus';
  /** It has something the user has not opened yet: Janus started it (JAN-319), or a reply ended unwatched. */
  unread?: boolean;
  /** What Janus is doing in it right now; null when nothing runs. */
  activity?: 'running' | 'approval' | null;
  /** The user's one main chat, from which threads are started. */
  is_main?: boolean;
  /** The main chat a thread belongs to; null for the main chat and for a chat outside it. */
  parent_id?: number | null;
  /** The task Janus wrote for a thread it started; null when the user started it. */
  brief?: string | null;
  done_at?: string | null;
  /** What a thread (or the main chat) is doing; null for a chat outside the main chat. */
  state?: ThreadState | null;
  /** The start of a thread's newest reply, as plain text. */
  preview?: string | null;
}

export type ThreadState = 'empty' | 'waiting' | 'running' | 'approval' | 'interrupted' | 'open' | 'done';

/** Some messages of a conversation, oldest first. */
export interface ConversationMessagePage {
  messages: ConversationMessage[];
  has_earlier?: boolean;
}

export interface ConversationDetail extends ConversationSummary, ConversationMessagePage {}
