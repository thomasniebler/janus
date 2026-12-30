import React from 'react';
import { Check, History, Trash2 } from 'lucide-react';

import type { ConversationSummary } from '../../types';
import { ConversationEntryTitle, FoldedSection } from './JanusConversationMarkers';
import { isDone, isThread } from './chatThreads';

interface ConversationListProps {
  conversations: ConversationSummary[];
  activeConversationId: number | null;
  deletingConversationId: number | null;
  displayTitle: (conversation: ConversationSummary) => string;
  onSelect: (conversation: ConversationSummary) => void;
  onDelete: (conversation: ConversationSummary) => void;
}

/**
 * The chat page's conversation picker. The main chat comes first, then its open threads; done
 * threads and chats from before the main chat are folded into one row each.
 */
export const ConversationList: React.FC<ConversationListProps> = ({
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
      onSelect(conv);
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
      onClick={() => onSelect(conv)}
      onKeyDown={(event) => handleKeyDown(event, conv)}
    >
      <ConversationEntryTitle conversation={conv} title={displayTitle(conv)} />
      {!conv.is_main && (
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
      )}
    </div>
  );
  const threads = conversations.filter(isThread);
  const open = threads.filter((conv) => !isDone(conv));
  const done = threads.filter(isDone);
  const earlier = conversations.filter((conv) => !conv.is_main && !isThread(conv));
  const rowIcon = 'shrink-0 text-gray-400';

  return (
    <div className="min-h-0 max-md:px-1.5">
      <div className="h-full space-y-1 overflow-y-auto">
        {conversations.length === 0 && <p className="text-xs text-gray-400 italic px-2">No conversations yet.</p>}
        {conversations.filter((conv) => conv.is_main).map(entry)}
        {open.length > 0 && (
          <div role="group" aria-label="Threads" className="space-y-1">
            <p className="px-3 pt-2 text-xs font-semibold text-gray-500 dark:text-gray-400">Threads</p>
            {open.map(entry)}
          </div>
        )}
        {done.length > 0 && (
          <FoldedSection
            id="done"
            label="Done"
            icon={<Check size={13} className={rowIcon} aria-hidden="true" />}
            count={String(done.length)}
          >
            {done.map(entry)}
          </FoldedSection>
        )}
        {earlier.length > 0 && (
          <FoldedSection
            id="earlier"
            label="Earlier chats"
            icon={<History size={13} className={rowIcon} aria-hidden="true" />}
            count={String(earlier.length)}
          >
            {earlier.map(entry)}
          </FoldedSection>
        )}
      </div>
    </div>
  );
};
