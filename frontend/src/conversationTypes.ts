import type { ChatAttachment } from './lib/chatAttachments';
import type { UIBlockRow } from './lib/uiBlocks';
import type { TopicRef } from './lib/topicLinksApi';
import type { ToolCallRecord } from './types';

export interface ConversationMessage {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  created_at: string;
  tool_calls?: ToolCallRecord[];
  attachments?: ChatAttachment[];
}

export interface ConversationSummary {
  id: number;
  title: string | null;
  created_at: string;
  updated_at: string;
  /** `janus` when Janus opened it by itself (JAN-319); absent on older payloads. */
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
  /** How Janus goes about a thread's work, and the steps it ticks off. */
  work_steps?: WorkSteps | null;
  done_at?: string | null;
  /** Whether Janus marked the thread as done by itself. */
  done_by_janus?: boolean;
  /** The local task a thread is linked to; both close together. */
  todo?: { id: number; title: string; done: boolean } | null;
  /** The topic a thread is about. */
  topic?: TopicRef | null;
  /** The task was ticked off while the thread worked: the user chooses whether it stops. */
  close_asked?: boolean;
  /** What a thread (or the main chat) is doing; null for a chat outside the main chat. */
  state?: ThreadState | null;
  /** The start of a thread's newest reply, as plain text. */
  preview?: string | null;
  /** What a thread has to say in the main chat: what Janus opened it with, or its newest reply nobody watched. */
  report?: ThreadReport | null;
  /** When its owner last looked at the main chat; what came later is new to them. */
  seen_at?: string | null;
}

/** The steps of a thread in order: the first `done` are finished, the next one is current. */
export interface WorkSteps {
  approach: string;
  steps: string[];
  done: number;
}

/** A thread's message as the main chat shows it. */
export interface ThreadReport {
  message_id: number;
  content: string;
  /** Whether `content` is only the start of it. */
  is_cut: boolean;
  /** Where in `content` each note before a tool call ends; may point past a cut `content`. */
  step_ends?: number[] | null;
  created_at: string;
  ui_blocks: UIBlockRow[];
}

export type ThreadState = 'empty' | 'waiting' | 'running' | 'approval' | 'interrupted' | 'open' | 'done';

/** Some messages of a conversation, oldest first. */
export interface ConversationMessagePage {
  messages: ConversationMessage[];
  has_earlier?: boolean;
}

export interface ConversationDetail extends ConversationSummary, ConversationMessagePage {}
