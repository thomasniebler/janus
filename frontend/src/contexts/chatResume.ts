import { toChatAttachments, type ChatAttachment } from '../lib/chatAttachments';
import type { ChatMessage } from './chatSession';

/** Sent when a socket opens a conversation: where it stands on the server, which works on without a browser. */
export const RESUME_PREFIX = '__RESUME__:';
/** A user message this socket did not send: queued before the user left, or typed in another tab. */
export const USER_MESSAGE_PREFIX = '__USER_MESSAGE__:';

export interface ResumeState {
  /** A reply is running; its frames so far follow. */
  running: boolean;
  /** The stored message the running reply answers. */
  user_message_id: number | null;
  /** The newest stored message. */
  last_message_id: number | null;
  /** Messages waiting on the server for the running reply to end. */
  queued: Array<{ id: string; text: string; attachments?: number }>;
  /** Why a reply nobody watched failed. */
  error: string | null;
}

const parse = (raw: string): Record<string, unknown> | null => {
  try {
    const value: unknown = JSON.parse(raw);
    return value && typeof value === 'object' ? (value as Record<string, unknown>) : null;
  } catch {
    return null;
  }
};

const numberOrNull = (value: unknown) => (typeof value === 'number' ? value : null);

export const parseResume = (message: string): ResumeState => {
  const value = parse(message.slice(RESUME_PREFIX.length)) ?? {};
  return {
    running: value.running === true,
    user_message_id: numberOrNull(value.user_message_id),
    last_message_id: numberOrNull(value.last_message_id),
    queued: Array.isArray(value.queued)
      ? value.queued.filter((item) => typeof item?.id === 'string' && typeof item?.text === 'string')
      : [],
    error: typeof value.error === 'string' && value.error ? value.error : null,
  };
};

export const parseUserMessage = (message: string): { id: string | null; text: string; attachments: ChatAttachment[] } | null => {
  const value = parse(message.slice(USER_MESSAGE_PREFIX.length));
  if (typeof value?.text !== 'string') return null;
  return { id: typeof value.id === 'string' ? value.id : null, text: value.text, attachments: toChatAttachments(value.attachments) };
};

/** The newest message a transcript must end with before the frames after `__RESUME__` are applied. */
const anchorOf = (state: ResumeState) => (state.running ? state.user_message_id : state.last_message_id);

/** Whether the loaded transcript reaches the state the server described, so no reload is needed. */
export const isUpToDate = (messages: ChatMessage[], state: ResumeState): boolean => {
  const anchor = anchorOf(state);
  return anchor == null ? messages.length === 0 : messages.some((message) => message.id === anchor);
};

/** `messages` without what the frames after `__RESUME__` will show again. */
export const cutAtResume = (messages: ChatMessage[], state: ResumeState): ChatMessage[] => {
  const anchor = anchorOf(state);
  if (anchor == null) return messages;
  const index = messages.findIndex((message) => message.id === anchor);
  return index === -1 ? messages : messages.slice(0, index + 1);
};
