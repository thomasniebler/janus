import React from 'react';
import { MessageSquare, Trash2 } from 'lucide-react';

import type { ConversationSummary } from '../../types';
import { ConversationEntryTitle, JanusSection } from './JanusConversationMarkers';
import { isJanusStarted } from './janusConversations';

interface ConversationListProps {
  variant: 'fullPage' | 'compactSidebar';
  conversations: ConversationSummary[];
  activeConversationId: number | null;
  deletingConversationId: number | null;
  displayTitle: (conversation: ConversationSummary) => string;
  onSelect: (id: number) => void;
  onDelete: (conversation: ConversationSummary) => void;
}

/**
 * The chat's conversation picker: a card in the compact drawer, a plain list on the full page. What
 * Janus started is folded into one row, so it never pushes the user's own chats down.
 */
export const ConversationList: React.FC<ConversationListProps> = ({
  variant,
  conversations,
  activeConversationId,
  deletingConversationId,
  displayTitle,
  onSelect,
  onDelete,
}) => {
  const handleKeyDown = (event: React.KeyboardEvent<HTMLDivElement>, conv: ConversationSummary) => {
    if (event.key === 'Enter' || event.key === ' ') {
      if (event.key === ' ') event.preventDefault();
      onSelect(conv.id);
    }
  };

  const entry = (conv: ConversationSummary) => (
    <div
      key={conv.id}
      className={`group flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm cursor-pointer transition-colors ${
        conv.id === activeConversationId
          ? 'bg-primary/10 text-primary font-medium'
          : 'hover:bg-gray-100 dark:hover:bg-gray-800 text-gray-700 dark:text-gray-300'
      }`}
      role="button"
      aria-current={conv.id === activeConversationId ? 'true' : undefined}
      tabIndex={0}
      onClick={() => onSelect(conv.id)}
      onKeyDown={(event) => handleKeyDown(event, conv)}
    >
      <ConversationEntryTitle conversation={conv} title={displayTitle(conv)} />
      <button
        type="button"
        className={`shrink-0 rounded-md p-1 transition-colors ${
          deletingConversationId === conv.id
            ? 'cursor-wait text-gray-300'
            : conv.id === activeConversationId
              ? 'text-red-500 hover:bg-red-500/10'
              : 'text-gray-400 hover:bg-red-500/10 hover:text-red-500 md:opacity-0 md:group-hover:opacity-100 md:group-focus-within:opacity-100'
        }`}
        onClick={(e) => {
          e.stopPropagation();
          onDelete(conv);
        }}
        aria-label={`Delete chat ${displayTitle(conv)}`}
        title="Delete chat"
        disabled={deletingConversationId != null}
      >
        <Trash2 size={13} />
      </button>
    </div>
  );
  const fromJanus = conversations.filter(isJanusStarted);

  return (
    <div
      className={
        variant === 'compactSidebar'
          ? 'rounded-xl border border-gray-200 bg-white/60 p-2.5 dark:border-gray-800 dark:bg-gray-900/40'
          : 'min-h-0'
      }
    >
      {variant === 'compactSidebar' && (
        <div className="mb-2 flex items-center gap-2">
          <MessageSquare size={14} className="text-primary" />
          <p className="text-xs font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">Recent chats</p>
        </div>
      )}
      <div
        className={
          variant === 'compactSidebar'
            ? 'max-h-[min(11rem,15vh)] space-y-1 overflow-y-auto'
            : 'max-h-32 space-y-1 overflow-y-auto md:h-full md:max-h-none'
        }
      >
        {conversations.length === 0 && <p className="text-xs text-gray-400 italic px-2">No conversations yet.</p>}
        {fromJanus.length > 0 && (
          <JanusSection conversations={fromJanus}>{fromJanus.map(entry)}</JanusSection>
        )}
        {conversations.filter((conv) => !isJanusStarted(conv)).map(entry)}
      </div>
    </div>
  );
};
