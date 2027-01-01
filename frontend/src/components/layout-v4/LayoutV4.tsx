import React, { useEffect, useRef, useState } from 'react';
import { MessageSquare, X } from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';

import { useLogout } from '../../hooks/useLogout';
import { DESKTOP_CHAT_MEDIA_QUERY, useMediaQuery } from '../../hooks/useMediaQuery';
import type { User } from '../../types';
import { BriefingChat } from '../features/BriefingChat';
import { useOwlStatus } from '../features/now/useOwlStatus';
import { OwlLine } from '../features/waiting/OwlLine';
import { isChatRoute, useNavItems } from '../layout/useNavItems';
import { ErrorBoundary } from '../ui/ErrorBoundary';
import { Owl } from '../ui/Owl';
import { SecretOwl } from '../ui/SecretOwl';
import { AppNavV4 } from './AppNavV4';

interface LayoutV4Props {
  children: React.ReactNode;
  currentUser: User;
}

/** The chat over a wide page: a panel at the right. */
const ChatPanel: React.FC<{ line: string; onClose: () => void }> = ({ line, onClose }) => {
  const panelRef = useRef<HTMLElement>(null);
  useEffect(() => {
    panelRef.current?.querySelector('textarea')?.focus();
  }, []);

  return (
    <aside
      ref={panelRef}
      aria-label="Chat with Janus"
      data-janus-chat=""
      onKeyDown={(event) => {
        if (event.key === 'Escape' && !event.defaultPrevented) onClose();
      }}
      className="fixed bottom-5 right-5 top-5 z-50 flex w-(--janus-side-chat) flex-col rounded-[32px] bg-v4-sheet"
    >
      <div className="flex items-center justify-between px-5 pt-3">
        <p className="text-base font-semibold">{line}</p>
        <button
          type="button"
          aria-label="Close chat"
          onClick={onClose}
          className="flex h-11 w-11 items-center justify-center rounded-full hover:bg-v4-surface-strong"
        >
          <X size={22} aria-hidden="true" />
        </button>
      </div>
      <div className="flex min-h-0 flex-1 flex-col overflow-hidden p-4 pt-1">
        <ErrorBoundary title="The chat panel crashed">
          <BriefingChat variant="compactSidebar" />
        </ErrorBoundary>
      </div>
    </aside>
  );
};

interface TalkBarProps {
  isHome: boolean;
  onOpen: () => void;
}

/** Looks like a message field and opens the chat, whose composer takes the focus. */
const TalkBar: React.FC<TalkBarProps> = ({ isHome, onOpen }) => (
  <button
    type="button"
    aria-label="Talk to Janus"
    onClick={onOpen}
    className={`flex h-14 min-w-0 items-center justify-between gap-3 rounded-full bg-v4-surface-strong pl-6 pr-1.5 text-left text-lg text-v4-ink-muted hover:text-v4-ink lg:h-16 lg:flex-1 ${
      isHome ? 'lg:bg-v4-sheet' : ''
    }`}
  >
    <span className="truncate">Tell me something …</span>
    <span className="flex h-11 shrink-0 items-center gap-2 rounded-full bg-v4-orange px-5 text-base font-semibold text-v4-ink lg:h-[3.25rem]">
      <MessageSquare size={18} aria-hidden="true" />
      Talk
    </span>
  </button>
);

/**
 * UIv4 app shell: a light lilac room with a living owl. Pages lie on a cream sheet the owl
 * looks over; the home page draws its own, large owl. Navigation and the bar that opens the
 * chat sit at the bottom. On a wide screen the chat opens over the page, so Janus still sees what is
 * on it; on a narrow one the bar is on the home page only and leads to the chat page.
 */
const LayoutV4: React.FC<LayoutV4Props> = ({ children, currentUser }) => {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const navItems = useNavItems();
  const owl = useOwlStatus();
  const isWide = useMediaQuery(DESKTOP_CHAT_MEDIA_QUERY);
  const [isChatOpen, setIsChatOpen] = useState(false);
  const isHome = pathname === '/now';
  const onChatPage = isChatRoute(pathname);
  // At most one chat view (JAN-248): the panel while open, none on /chat itself.
  const showChat = isWide && isChatOpen && !onChatPage;

  const handleLogout = useLogout();

  return (
    <div className="flex min-h-dvh flex-col bg-v4-bg font-owl text-v4-ink">
      <div className={`flex flex-1 flex-col ${showChat ? 'pr-[calc(var(--janus-side-chat)+1.5rem)]' : ''}`}>
        {!isHome && (
          <header className="mx-auto flex h-24 w-full max-w-[1440px] shrink-0 items-start justify-between gap-4 overflow-hidden px-6 lg:px-12">
            <OwlLine owl={owl} className="self-center text-xl font-semibold leading-tight sm:text-2xl" />
            <SecretOwl mood={owl.mood} className="block mt-2 w-32 shrink-0">
              {(mood) => <Owl mood={mood} time={owl.now} count={owl.count} peeking className="block w-full" />}
            </SecretOwl>
          </header>
        )}
        <main
          className={
            isHome
              ? 'mx-auto flex w-full max-w-[1440px] flex-1 flex-col lg:pb-28'
              : `relative w-full flex-1 rounded-t-[36px] bg-v4-sheet px-3 pt-5 sm:px-6 lg:mx-auto lg:max-w-[1440px] lg:px-10 ${onChatPage ? 'pb-24' : 'pb-24 lg:pb-32'}`
          }
        >
          {children}
        </main>
      </div>

      {showChat && <ChatPanel line={owl.line} onClose={() => setIsChatOpen(false)} />}

      <div className={`pointer-events-none fixed bottom-0 left-0 z-40 p-3 lg:p-5 ${showChat ? 'right-[calc(var(--janus-side-chat)+1.5rem)]' : 'right-0'}`}>
        <div className="pointer-events-auto mx-auto flex max-w-[1360px] flex-col-reverse gap-2.5 lg:flex-row lg:items-center">
          <AppNavV4 items={navItems} pathname={pathname} currentUser={currentUser} isWide={isWide} onLogout={handleLogout} />
          {!onChatPage && !showChat && (isWide || isHome) && (
            <TalkBar isHome={isHome} onOpen={() => (isWide ? setIsChatOpen(true) : navigate('/chat'))} />
          )}
        </div>
      </div>
    </div>
  );
};

export default LayoutV4;
