import React, { useState } from 'react';
import { ExternalLink, MessageSquare, Plus } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { characterApi, linearApi } from '../../api';
import { useChatNavigation } from '../../contexts/chatNavigation';
import { useChatSession, type ChatMessage } from '../../contexts/chatSession';
import { Button } from '../ui/Button';
import { TurnDetails } from './TurnDetails';
import { ChatPanel } from './ChatPanel';
import { ShowPanelButton } from './side-panel/SidePanel';
import { SubmitIdeaDialog } from './SubmitIdeaDialog';
import { useConfirmDialog } from '../../hooks/useConfirmDialog';
import { PHONE_MEDIA_QUERY, useMediaQuery } from '../../hooks/useMediaQuery';
import { useConversations } from './janusConversations';
import { ConversationList } from './ConversationList';
import { isDone, isThread, useStartThread } from './chatThreads';
import { conversationTitle } from './conversationTitle';
import { PhoneMenu } from '../layout/PhoneMenu';
import { ShellRail } from '../layout-v2/ShellRail';
import { useHasShellRail } from '../layout-v2/shellRailsContext';
import type { ConversationSummary } from '../../types';

// Lets the compact chat panel take the drawer's height left below its head. The drawer
// is fixed to the viewport: the floor must leave room on a short (720px) viewport, or the
// end of a long reply and the composer are pushed out of the drawer (JAN-220, as in JAN-212). Should the
// drawer still be too short, the compact view scrolls as a whole instead of clipping.
const COMPACT_SIDEBAR_PANEL_CLASS = 'flex-1 min-h-[10rem]';
// Fills the grid row it sits in; the row is bounded (`minmax(0,1fr)`) so the
// transcript below scrolls instead of growing the page (JAN-273). On a phone it
// reaches the edges of the screen.
const FULL_PAGE_PANEL_CLASS =
  'h-full md:min-h-[18rem] max-md:rounded-none! max-md:border-x-0! max-md:border-b-0! max-md:shadow-none!';

interface ChatHeaderProps {
  title: string;
  /** The phone's switch between chat and threads; it names the chat, so it takes the title's place. */
  tabs?: React.ReactNode;
  /** Leads to the other pages, where the chat has the screen for itself. */
  hasMenu?: boolean;
  /** Keeps the title in sight beside `tabs`, for an older chat they do not name. */
  isOutside?: boolean;
  isStartingThread: boolean;
  onNewThread: () => void;
  /** Leads back to the main chat; absent where something else does. */
  onBack?: () => void;
  /** Files an idea in Linear; absent while Linear is not connected. */
  onSubmitIdea?: () => void;
}

/** A button's label, left out where the head is narrow; the button names itself with `aria-label`. */
const WideLabel: React.FC<{ children: React.ReactNode }> = ({ children }) => <span className="hidden @xl:inline">{children}</span>;

const HEADER_BUTTON = 'h-10 whitespace-nowrap px-2.5 @xl:h-auto @xl:px-3';

const ChatHeader: React.FC<ChatHeaderProps> = ({ title, tabs, hasMenu, isOutside, isStartingThread, onNewThread, onBack, onSubmitIdea }) => (
  <div className="relative z-20 @container max-md:px-1.5 max-md:pt-1.5">
    <div className="flex items-center justify-between gap-1 md:gap-2">
      {hasMenu && (
        <PhoneMenu>
          {(rowClass) =>
            onSubmitIdea && (
              <button type="button" onClick={onSubmitIdea} className={rowClass}>
                <ExternalLink size={20} aria-hidden="true" />
                Submit idea
              </button>
            )
          }
        </PhoneMenu>
      )}
      {tabs ? (
        <h2 className="sr-only">{title}</h2>
      ) : (
        <h2 className="flex min-w-0 items-center gap-2 text-xl font-bold">
          <MessageSquare size={24} className="shrink-0 text-primary uiv2:text-v2-accent uiv3:text-v3-accent uiv4:text-v4-ink" aria-hidden="true" />
          <span className="truncate">{title}</span>
        </h2>
      )}
      {tabs}
      <div className="flex shrink-0 items-center @xl:gap-2">
        <TurnDetails />
        {onBack && (
          <Button type="button" variant="ghost" size="sm" onClick={onBack}>
            Back to the main chat
          </Button>
        )}
        {onSubmitIdea && !hasMenu && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className={HEADER_BUTTON}
            onClick={onSubmitIdea}
            icon={<ExternalLink size={16} />}
            aria-label="Submit Idea"
            title="Submit idea as Linear issue"
          >
            <WideLabel>Submit Idea</WideLabel>
          </Button>
        )}
        <ShowPanelButton />
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className={HEADER_BUTTON}
          isLoading={isStartingThread}
          onClick={onNewThread}
          icon={<Plus size={16} />}
          aria-label="New thread"
          title="New thread"
        >
          <WideLabel>New thread</WideLabel>
        </Button>
      </div>
    </div>
    {tabs && isOutside && (
      <p aria-hidden="true" className="mt-1.5 truncate px-1 text-sm font-semibold">
        {title}
      </p>
    )}
  </div>
);

const PhoneTabs: React.FC<{ showsList: boolean; active?: ConversationSummary; conversations: ConversationSummary[]; onChange: (list: boolean) => void }> = ({
  showsList,
  active,
  conversations,
  onChange,
}) => {
  const onMain = active?.is_main ?? true;
  const openThreads = conversations.filter((conversation) => isThread(conversation) && !isDone(conversation)).length;
  const tab = (label: string, selected: boolean, list: boolean) => (
    <button
      type="button"
      aria-pressed={selected}
      onClick={() => onChange(list)}
      className={`flex-1 truncate rounded-lg px-1.5 py-2 text-sm font-medium transition-colors ${
        selected
          ? 'bg-white text-primary shadow-sm dark:bg-gray-900 uiv2:text-v2-accent uiv3:text-v3-accent'
          : 'text-gray-600 dark:text-gray-300'
      }`}
    >
      {label}
    </button>
  );
  return (
    <div role="group" aria-label="Chat view" className="flex min-w-0 flex-1 gap-1 rounded-xl bg-gray-100 p-1 dark:bg-gray-800">
      {tab('Main chat', !showsList && onMain, false)}
      {tab(openThreads > 0 ? `Threads ${openThreads}` : 'Threads', showsList || !onMain, true)}
    </div>
  );
};

const lastReply = (messages: ChatMessage[]): string =>
  [...messages].reverse().find((message) => message.role === 'assistant')?.content ?? '';

/** What the head above a chat says; a thread has a bar of its own with its name and the way back. */
const chatHead = (active: ConversationSummary | undefined) => {
  const isOutside = active != null && !active.is_main && !isThread(active);
  return { isOutside, title: isOutside ? conversationTitle(active) : 'Main chat' };
};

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
 * phone either of them, switched with tabs; the shells' sidebar chat has no list.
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
  const head = chatHead(active);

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
      conversations={conversations}
      activeConversationId={paneThreadId ?? activeConversationId}
      deletingConversationId={deletingConversationId}
      displayTitle={conversationTitle}
      onSelect={open}
      onDelete={handleDeleteConversation}
    />
  );
  const list = variant === 'compactSidebar' ? null : (
    <ShellRail side="left" fallback={conversationList}>
      {/* The sidebar is outside this component's `data-janus-chat` root, so mark the list itself. */}
      <div data-janus-chat="" className="min-h-0">
        {conversationList}
      </div>
    </ShellRail>
  );

  return (
    <div data-janus-chat="" className={variant === 'compactSidebar' ? 'flex flex-1 min-h-0 flex-col gap-2.5 overflow-y-auto' : 'flex h-full min-h-0 flex-1 flex-col gap-2 md:gap-4'}>
      <ChatHeader
        title={head.title}
        isOutside={head.isOutside}
        hasMenu={isPhonePage}
        tabs={
          isPhonePage && (
            <PhoneTabs showsList={listOnPhone} active={active} conversations={conversations} onChange={changePhoneView} />
          )
        }
        onBack={head.isOutside && main && list === null ? () => open(main) : undefined}
        isStartingThread={startThread.isPending}
        onNewThread={() => {
          setListOnPhone(false);
          startThread.mutate(undefined);
        }}
        onSubmitIdea={linearSettings?.api_key_configured ? () => setShowIssueModal(true) : undefined}
      />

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
