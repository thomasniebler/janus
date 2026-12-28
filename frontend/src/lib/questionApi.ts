import api from './httpClient';
import type { UIBlockRow } from './uiBlocks';

/** What the user presses under a question Janus asks, or on a mail card. */
export const questionApi = {
  /**
   * Keeps the answer; `null` skips the question. With `send` the server also sends the answer to
   * the thread, which has no chat session here.
   */
  answer: (conversationId: number, blockId: string, option: number | null, { send = false }: { send?: boolean } = {}) =>
    api.post<UIBlockRow>(`/api/conversations/${conversationId}/ui-blocks/${encodeURIComponent(blockId)}/answer`, {
      option,
      ...(send && { send }),
    }),
  /** Sends the reply on a mail card to the mail's sender; `null` skips the mail. */
  mail: (conversationId: number, blockId: string, reply: string | null) =>
    api.post<UIBlockRow>(`/api/conversations/${conversationId}/ui-blocks/${encodeURIComponent(blockId)}/mail`, { reply }),
  /** Marks a thread read: its report was seen in the main chat. */
  read: (conversationId: number) => api.post<void>(`/api/conversations/${conversationId}/read`),
  /** Marks a conversation read without opening it, and skips its question. */
  skip: (conversationId: number) => api.post<void>(`/api/conversations/${conversationId}/skip`),
};
