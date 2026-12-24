import React from 'react';
import { Hand, RefreshCw, Sparkles } from 'lucide-react';
import type { ConversationSummary } from '../../types';
import { isJanusStarted } from './janusConversations';

const MARKER = 'mt-0.5 flex items-center gap-1 text-[11px] font-normal';

/** What Janus is doing in a chat right now, so the user can leave it and see from the list when it needs them. */
const ActivityMarker: React.FC<{ activity: ConversationSummary['activity'] }> = ({ activity }) => {
  if (activity === 'approval') {
    return (
      <span className={`${MARKER} text-amber-700 dark:text-amber-300`} data-testid="chat-activity">
        <Hand size={11} aria-hidden="true" />
        Needs your approval
      </span>
    );
  }
  if (activity !== 'running') return null;
  return (
    <span className={`${MARKER} text-gray-500 dark:text-gray-400`} data-testid="chat-activity">
      <RefreshCw size={11} className="animate-spin" aria-hidden="true" />
      Working…
    </span>
  );
};

const NewBadge: React.FC = () => (
  <span className="ml-1 rounded-full bg-primary px-1.5 text-[10px] font-semibold leading-4 text-white uiv2:bg-v2-accent uiv2:text-v2-bg uiv3:bg-v3-accent uiv3:text-[#1a0b07]">
    New
  </span>
);

/**
 * A conversation history entry's title, with what is going on in it under it: "Started by
 * Janus" when a trigger run started it (JAN-319), a reply that runs or waits for approval,
 * and "New" until a message the user has not seen is opened.
 */
export const ConversationEntryTitle: React.FC<{ conversation: ConversationSummary; title: string }> = ({
  conversation,
  title,
}) => {
  const fromJanus = isJanusStarted(conversation);
  return (
    <span className="flex-1 min-w-0 pr-1">
      <span className="flex items-center">
        <span className="truncate">{title}</span>
        {conversation.unread && !fromJanus && <NewBadge />}
      </span>
      {fromJanus && (
        <span className={`${MARKER} text-primary uiv2:text-v2-accent uiv3:text-v3-accent`} data-testid="janus-started-marker">
          <Sparkles size={11} aria-hidden="true" />
          Started by Janus
          {conversation.unread && <NewBadge />}
        </span>
      )}
      <ActivityMarker activity={conversation.activity} />
    </span>
  );
};

/** Shown above the transcript of the active conversation when a trigger run started it (JAN-319). */
export const JanusStartedNote: React.FC<{ conversation?: ConversationSummary }> = ({ conversation }) =>
  conversation && isJanusStarted(conversation) ? (
    <p
      className="flex items-center gap-1.5 rounded-lg border border-primary/30 bg-primary/5 px-3 py-1.5 text-xs text-gray-600 dark:text-gray-300"
      data-testid="janus-started-note"
    >
      <Sparkles size={12} className="text-primary" aria-hidden="true" />
      Janus started this conversation from a trigger run. Reply to continue it.
    </p>
  ) : null;
