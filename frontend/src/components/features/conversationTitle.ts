import { formatServerDateTime } from '../../lib/serverTime';
import type { ConversationSummary } from '../../types';
import { isThread } from './chatThreads';

/** What a conversation is called where it is listed; an unnamed one goes by its date, a new thread by what it is. */
export const conversationTitle = (conversation: ConversationSummary): string =>
  conversation.title?.trim() ||
  (isThread(conversation) && conversation.state === 'empty'
    ? 'New thread'
    : (formatServerDateTime(conversation.created_at) ?? conversation.created_at));
