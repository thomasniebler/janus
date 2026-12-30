import React, { useMemo } from 'react';

import { BriefingChat } from '../components/features/BriefingChat';
import { ThreadPane } from '../components/features/ThreadPane';
import { SidePanel } from '../components/features/side-panel/SidePanel';
import { SidePanelContext, type SidePanelValue } from '../components/features/side-panel/sidePanel';
import { useSidePanelState } from '../components/features/side-panel/useSidePanelState';
import { TurnTimeline } from '../components/features/TurnTimeline';
import { TurnTimelineDockContext } from '../components/features/turnTimelineDock';
import { ErrorBoundary } from '../components/ui/ErrorBoundary';
import { ChatNavigationContext } from '../contexts/chatNavigation';
import { useChatSession } from '../contexts/chatSession';
import { useConversationDeepLink } from '../hooks/useConversationDeepLink';
import { useMediaQuery } from '../hooks/useMediaQuery';
import { useThreadPane } from '../hooks/useThreadPane';
import { ShellRail } from '../components/layout-v2/ShellRail';
import { useHasShellRail } from '../components/layout-v2/shellRailsContext';

// Viewport height minus each shell's chrome (measured in a browser): UIv1's 56px
// header (plus its 56px nav row below `lg`), UIv2's/UIv3's taller top nav (plus its compact nav row below `md`),
// the owl's band (56px, 84px from `md`), the
// `<main>` padding and the footer. `dvh` keeps mobile browser toolbars from
// pushing the composer off screen; the floor keeps the panel usable on very short
// viewports (the page then scrolls as a whole, but still never overlaps the
// footer). On a phone the shells hide their footer on this page and the page eats most of the
// `<main>` padding, so the transcript gets the room. Update these offsets when a shell's header, padding or footer changes.
const CHAT_PAGE_HEIGHT_CLASS = [
  'flex min-h-[22rem] flex-col gap-4 md:min-h-[32rem] max-md:-my-1 max-md:uiv4:-mt-3 max-md:uiv4:mb-0',
  'h-[calc(100dvh-12.25rem)] md:h-[calc(100dvh-20rem)] lg:h-[calc(100dvh-15.25rem)]',
  'uiv2:h-[calc(100dvh-12.125rem)] md:uiv2:h-[calc(100dvh-16.25rem)]',
  'uiv3:h-[calc(100dvh-12.75rem)] md:uiv3:h-[calc(100dvh-16.875rem)]',
  'uiv5:h-[calc(100dvh-7.5rem)] md:uiv5:h-[calc(100dvh-9rem)] lg:uiv5:h-[calc(100dvh-6.5rem)]',
  'uiv4:h-[calc(100dvh-12.75rem)] lg:uiv4:h-[calc(100dvh-13.5rem)] uiv4:min-h-[22rem] md:uiv4:h-[calc(100dvh-13.5rem)] md:uiv4:min-h-[24rem]',
].join(' ');

/** Tailwind's `xl` breakpoint: wide enough for a thread beside the transcript. */
const SECOND_COLUMN_MEDIA_QUERY = '(min-width: 1280px)';

const columnsClass = (hasThread: boolean, hasPanel: boolean): string => {
  if (hasThread) return 'grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]';
  return hasPanel ? 'grid-cols-[minmax(0,1fr)_18rem] 2xl:grid-cols-[minmax(0,1fr)_22rem]' : 'grid-cols-1';
};

/** The panel as it shows: a thread beside the chat covers it, and asking for the panel closes that thread. */
const useShownPanel = (isBeside: boolean, inShell: boolean, paneThreadId: number | null, closeThread: () => void): SidePanelValue => {
  const panel = useSidePanelState(isBeside);
  const isCovered = paneThreadId != null && !inShell;
  return useMemo(
    () => ({
      ...panel,
      isOpen: panel.isOpen && !isCovered,
      open: (tab) => {
        if (isCovered) closeThread();
        panel.open(tab);
      },
    }),
    [closeThread, isCovered, panel]
  );
};

/**
 * The full-width chat surface (JAN-248): conversation list plus transcript, a
 * view of the same tab-wide session the shell sidebar shows elsewhere. The
 * shells render no sidebar/inline chat on this route, so the session is never
 * shown twice.
 *
 * The page is pinned to the viewport (JAN-273): its height is the viewport minus
 * the active shell's chrome (header, `<main>` padding and footer), so it never
 * pushes the footer down or paints over it. Only the transcript inside
 * `BriefingChat` scrolls; the grid row is `minmax(0,1fr)` so the panel is bounded
 * by the page instead of growing to fit its content.
 *
 * A thread opens beside the main chat at `xl` and above (`useThreadPane`).
 * The turn timeline (JAN-316) of a reply with steps is a collapsed line above the conversation;
 * UIv2 shows it in its right sidebar instead while no thread is open. Exactly one copy is mounted.
 * Tasks and relevant mail (`side-panel/`) stand in the second column too, behind an open thread; in UIv2
 * they take the right sidebar.
 */
const ChatPage: React.FC = () => {
  const hasSecondColumn = useMediaQuery(SECOND_COLUMN_MEDIA_QUERY);
  // UIv2 docks the timeline in its own right sidebar and keeps the transcript at a readable width.
  const timelineInShell = useHasShellRail('right');
  const { userId } = useChatSession();
  const { navigation, close } = useThreadPane(hasSecondColumn);
  const { paneThreadId } = navigation;
  useConversationDeepLink(navigation.openConversation);
  const panel = useShownPanel(hasSecondColumn, timelineInShell, paneThreadId, close);
  const showsTimeline = timelineInShell && hasSecondColumn && paneThreadId == null && !panel.isOpen;
  const showsPanel = panel.isBeside && panel.isOpen;
  return (
    <ChatNavigationContext.Provider value={navigation}>
      <SidePanelContext.Provider value={panel}>
      <div className={CHAT_PAGE_HEIGHT_CLASS} data-testid="chat-page">
        <h1 className="sr-only">Chat</h1>
        <div className={`grid min-h-0 flex-1 grid-rows-[minmax(0,1fr)] gap-4 ${columnsClass(paneThreadId != null, showsPanel && !timelineInShell)}`}>
          <section
            aria-label="Conversation"
            className={`flex min-h-0 flex-col ${timelineInShell && paneThreadId == null ? 'mx-auto w-full max-w-[61.25rem]' : ''}`}
          >
            <ErrorBoundary title="The chat crashed">
              <TurnTimelineDockContext.Provider value={showsTimeline}>
                <BriefingChat variant="fullPage" />
              </TurnTimelineDockContext.Provider>
            </ErrorBoundary>
          </section>
          {paneThreadId != null && (
            <section aria-label="Thread" className="flex min-h-0 flex-col">
              <ErrorBoundary title="The thread crashed">
                <ThreadPane key={paneThreadId} userId={userId} threadId={paneThreadId} onClose={close} />
              </ErrorBoundary>
            </section>
          )}
          {showsPanel && (
            <ErrorBoundary title="Tasks and mail crashed">
              <ShellRail side="right" fallback={<SidePanel />}>
                <SidePanel className="h-full" />
              </ShellRail>
            </ErrorBoundary>
          )}
          {showsTimeline && (
            <ShellRail side="right">
              {/* Tool details and approvals stay inline under each reply (`ToolCallInspector`, JAN-249/JAN-254). */}
              <ErrorBoundary title="The turn timeline crashed">
                <TurnTimeline />
              </ErrorBoundary>
            </ShellRail>
          )}
        </div>
      </div>
      </SidePanelContext.Provider>
    </ChatNavigationContext.Provider>
  );
};

export default ChatPage;
