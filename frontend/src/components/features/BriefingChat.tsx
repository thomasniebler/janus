import React, { useState } from 'react';
import { Bot, ExternalLink, MessageSquare, Plus } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { characterApi, linearApi } from '../../api';
import { useChatNavigation } from '../../contexts/chatNavigation';
import { useChatSession, type ChatMessage } from '../../contexts/chatSession';
import { Button } from '../ui/Button';
import { ChatTurnStatus } from './TurnTimeline';
import { ChatPanel } from './ChatPanel';
import { SubmitIdeaDialog } from './SubmitIdeaDialog';
import { useConfirmDialog } from '../../hooks/useConfirmDialog';
import { useMediaQuery } from '../../hooks/useMediaQuery';
import { useConversations } from './janusConversations';
import { ConversationList } from './ConversationList';
import { isDone, isThread, useStartThread } from './chatThreads';
import { conversationTitle } from './conversationTitle';
import { ShellRail } from '../layout-v2/ShellRail';
import { useHasShellRail } from '../layout-v2/shellRailsContext';
import type { ConversationSummary } from '../../types';

// Lets the compact chat panel take the drawer's height left below the conversation
// history card. The drawer is fixed to the viewport: the floor (and the history list's
// cap below) must leave room on a short (720px) viewport, or the end of a long reply
// and the composer are pushed out of the drawer (JAN-220, as in JAN-212). Should the
// drawer still be too short, the compact view scrolls as a whole instead of clipping.
const COMPACT_SIDEBAR_PANEL_CLASS = 'flex-1 min-h-[10rem]';
// Fills the grid row it sits in; the row is bounded (`minmax(0,1fr)`) so the
// transcript below scrolls instead of growing the page (JAN-273). The floor only
// applies where the parent is unbounded (the inline chat below page content).
const FULL_PAGE_PANEL_CLASS = 'h-full min-h-[18rem]';

/** Tailwind's `md` breakpoint as an upper bound: there the chat page shows the list or the chat, not both. */
const PHONE_MEDIA_QUERY = '(max-width: 767.98px)';

interface ChatHeaderProps {
  characterName: string;
  isStartingThread: boolean;
  onNewThread: () => void;
  /** Files an idea in Linear; absent while Linear is not connected. */
  onSubmitIdea?: () => void;
}

const ChatHeader: React.FC<ChatHeaderProps> = ({ characterName, isStartingThread, onNewThread, onSubmitIdea }) => {
  const { isChatting } = useChatSession();
  return (
    <div className="flex items-center justify-between gap-3">
      <h2 className="text-xl font-bold flex items-center gap-2">
        <MessageSquare size={24} className="text-primary" />
        Chat with Janus
      </h2>
      <div className="flex items-center gap-2">
        <div className="hidden items-center gap-1.5 rounded-full border border-primary/40 sm:flex bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
          <Bot size={13} />
          {characterName}
          {isChatting && <span className="opacity-70">• responding</span>}
        </div>
        {onSubmitIdea && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onSubmitIdea}
            icon={<ExternalLink size={14} />}
            title="Submit idea as Linear issue"
          >
            Submit Idea
          </Button>
        )}
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="whitespace-nowrap"
          isLoading={isStartingThread}
          onClick={onNewThread}
          icon={<Plus size={14} />}
        >
          New thread
        </Button>
      </div>
    </div>
  );
};

const PhoneTabs: React.FC<{ showsList: boolean; onMain: boolean; openThreads: number; onChange: (list: boolean) => void }> = ({
  showsList,
  onMain,
  openThreads,
  onChange,
}) => {
  const tab = (label: string, selected: boolean, list: boolean) => (
    <button
      type="button"
      aria-pressed={selected}
      onClick={() => onChange(list)}
      className={`flex-1 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
        selected
          ? 'bg-white text-primary shadow-sm dark:bg-gray-900 uiv2:text-v2-accent uiv3:text-v3-accent'
          : 'text-gray-600 dark:text-gray-300'
      }`}
    >
      {label}
    </button>
  );
  return (
    <div role="group" aria-label="Chat view" className="flex gap-1 rounded-xl bg-gray-100 p-1 dark:bg-gray-800">
      {tab('Main chat', !showsList && onMain, false)}
      {tab(openThreads > 0 ? `Threads ${openThreads}` : 'Threads', showsList || !onMain, true)}
    </div>
  );
};

const lastReply = (messages: ChatMessage[]): string =>
  [...messages].reverse().find((message) => message.role === 'assistant')?.content ?? '';

const layoutClass = (variant: 'fullPage' | 'compactSidebar', isSingleColumn: boolean) => {
  if (variant === 'compactSidebar') return 'flex flex-1 min-h-0 flex-col gap-3';
  const columns = isSingleColumn ? '' : 'md:grid-cols-[220px_1fr]';
  return `grid flex-1 min-h-0 grid-cols-1 grid-rows-[minmax(0,1fr)] gap-4 items-stretch ${columns}`;
};

interface BriefingChatProps {
  variant?: 'fullPage' | 'compactSidebar';
}

/**
 * A view of the tab-wide chat session (JAN-248). The socket, transcript, draft
 * and tool activity live in `ChatSessionProvider`; this component only renders
 * them, so any number of remounts (or a switch between the sidebar and `/chat`)
 * keeps the same conversation. The full page shows the list beside the chat, or on a
 * phone either of them, switched with tabs.
 */
export const BriefingChat: React.FC<BriefingChatProps> = ({ variant = 'fullPage' }) => {
  // UIv2 lists the conversations in its left sidebar on wide screens (full page only).
  const listInShellRail = useHasShellRail('left') && variant === 'fullPage';
  const isPhonePage = useMediaQuery(PHONE_MEDIA_QUERY) && variant === 'fullPage';
  const [listOnPhone, setListOnPhone] = useState(false);
  const { confirm, dialog } = useConfirmDialog();
  const { messages, activeConversationId, deletingConversationId, deleteConversation } = useChatSession();
  const { openConversation, paneThreadId } = useChatNavigation();
  const startThread = useStartThread();
  const [showIssueModal, setShowIssueModal] = useState(false);

  const { data: conversations = [] } = useConversations();
  const main = conversations.find((conversation) => conversation.is_main);
  const active = conversations.find((conversation) => conversation.id === activeConversationId);

  // Display-only: chat always speaks as the user's Janus character.
  const { data: character } = useQuery({
    queryKey: ['character-profile'],
    queryFn: async () => (await characterApi.get()).data,
  });
  const { data: linearSettings } = useQuery({
    queryKey: ['linear-settings'],
    queryFn: async () => (await linearApi.getSettings()).data,
  });
  const characterName = character?.name ?? 'Janus';

  const handleDeleteConversation = (conv: ConversationSummary) =>
    confirm({
      title: 'Delete chat?',
      message: `Delete chat "${conversationTitle(conv)}"?`,
      confirmLabel: 'Delete',
      tone: 'warning',
      onConfirm: () => deleteConversation(conv.id),
    });
  const open = (conversation: ConversationSummary) => {
    setListOnPhone(false);
    openConversation(conversation);
  };
  const changePhoneView = (list: boolean) => {
    if (list || !main) setListOnPhone(list);
    else open(main);
  };

  const conversationList = (
    <ConversationList
      variant={variant}
      conversations={conversations}
      activeConversationId={paneThreadId ?? activeConversationId}
      deletingConversationId={deletingConversationId}
      displayTitle={conversationTitle}
      onSelect={open}
      onDelete={handleDeleteConversation}
    />
  );
  const list =
    variant === 'compactSidebar' ? (
      conversationList
    ) : (
      <ShellRail side="left" fallback={conversationList}>
        {/* The sidebar is outside this component's `data-janus-chat` root, so mark the list itself. */}
        <div data-janus-chat="" className="min-h-0">
          {conversationList}
        </div>
      </ShellRail>
    );

  return (
    <div data-janus-chat="" className={variant === 'compactSidebar' ? 'flex flex-1 min-h-0 flex-col gap-2.5 overflow-y-auto' : 'flex h-full min-h-0 flex-1 flex-col gap-4'}>
      <ChatHeader
        characterName={characterName}
        isStartingThread={startThread.isPending}
        onNewThread={() => {
          setListOnPhone(false);
          startThread.mutate(undefined);
        }}
        onSubmitIdea={linearSettings?.api_key_configured ? () => setShowIssueModal(true) : undefined}
      />

      <ChatTurnStatus />

      {isPhonePage && (
        <PhoneTabs
          showsList={listOnPhone}
          onMain={active?.is_main ?? true}
          openThreads={conversations.filter((conversation) => isThread(conversation) && !isDone(conversation)).length}
          onChange={changePhoneView}
        />
      )}
      <div className={layoutClass(variant, listInShellRail || isPhonePage)}>
        {(!isPhonePage || listOnPhone) && list}
        {!(isPhonePage && listOnPhone) && (
          <ChatPanel
            className={variant === 'compactSidebar' ? COMPACT_SIDEBAR_PANEL_CLASS : FULL_PAGE_PANEL_CLASS}
            characterName={characterName}
            conversations={conversations}
          />
        )}
      </div>

      {showIssueModal && (
        <SubmitIdeaDialog
          initialBody={lastReply(messages)}
          onClose={() => setShowIssueModal(false)}
        />
      )}
      {dialog}
    </div>
  );
};
