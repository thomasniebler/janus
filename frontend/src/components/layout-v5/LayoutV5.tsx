import React, { useState } from 'react';
import { LogOut, PanelRightClose, PanelRightOpen } from 'lucide-react';
import { Link, useLocation, useNavigate } from 'react-router-dom';

import { authApi } from '../../api';
import { DESKTOP_CHAT_MEDIA_QUERY, useMediaQuery } from '../../hooks/useMediaQuery';
import type { User } from '../../types';
import { BriefingChat } from '../features/BriefingChat';
import { useOwlStatus } from '../features/now/useOwlStatus';
import { OwlLine } from '../features/waiting/OwlLine';
import { NavBadge } from '../layout/NavBadge';
import { SearchButton } from '../layout/SearchButton';
import { isChatRoute, isNavItemActive, useNavItems, type NavItem } from '../layout/useNavItems';
import { ErrorBoundary } from '../ui/ErrorBoundary';
import { FacetOwl } from '../ui/FacetOwl';
import { JanusMark } from '../ui/JanusMark';
import { SecretOwl } from '../ui/SecretOwl';

interface LayoutV5Props {
  children: React.ReactNode;
  currentUser: User;
}

const QUIET = 'text-v5-muted hover:text-v5-text';

/** The pages down the left edge of a wide screen, with who is signed in at the bottom. */
const SideNav: React.FC<{ items: NavItem[]; pathname: string; currentUser: User; onLogout: () => void }> = ({ items, pathname, currentUser, onLogout }) => (
  <aside className="sticky top-0 hidden h-dvh w-48 shrink-0 flex-col border-r border-v5-line px-3 py-4 lg:flex">
    <Link to="/chat" className="mb-5 flex items-center gap-2 px-2 text-sm font-bold tracking-[0.2em] text-v5-accent">
      <JanusMark size={22} />
      JANUS
    </Link>
    <nav aria-label="Primary" className="space-y-0.5">
      {items.map((item) => {
        const isActive = isNavItemActive(item, pathname);
        return (
          <Link
            key={item.path}
            to={item.path}
            aria-current={isActive ? 'page' : undefined}
            className={`flex items-center gap-2.5 rounded-md px-2 py-1.5 text-sm ${isActive ? 'bg-v5-raised text-v5-text' : QUIET}`}
          >
            <item.icon size={15} aria-hidden="true" />
            {item.name}
            <NavBadge count={item.badge} label={item.badgeLabel ?? ''} />
          </Link>
        );
      })}
    </nav>
    <div className="mt-auto flex items-center justify-between gap-2 border-t border-v5-line px-2 pt-3 text-xs text-v5-muted">
      <span className="min-w-0 flex-1 truncate">{currentUser.username}</span>
      <SearchButton size={15} className={QUIET} />
      <button type="button" onClick={onLogout} aria-label="Logout" title="Logout" className={QUIET}>
        <LogOut size={15} aria-hidden="true" />
      </button>
    </div>
  </aside>
);

/** The pages in one row under the top bar of a phone or tablet: nothing to scroll sideways. */
const TopNav: React.FC<{ items: NavItem[]; pathname: string }> = ({ items, pathname }) => (
  <nav aria-label="Primary" className="flex h-12 items-stretch border-b border-v5-line px-1 lg:hidden">
    {items.map((item) => {
      const isActive = isNavItemActive(item, pathname);
      return (
        <Link
          key={item.path}
          to={item.path}
          title={item.name}
          aria-current={isActive ? 'page' : undefined}
          className={`relative flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 text-[9px] leading-none ${isActive ? 'text-v5-accent' : 'text-v5-muted'}`}
        >
          <item.icon size={18} aria-hidden="true" />
          <span aria-hidden="true" className="max-w-full truncate">
            {item.shortName ?? item.name}
          </span>
          <span className="sr-only">{item.name}</span>
          <span className="absolute right-0 top-0.5">
            <NavBadge count={item.badge} label={item.badgeLabel ?? ''} />
          </span>
        </Link>
      );
    })}
  </nav>
);

/**
 * UIv5 app shell, "Plain": one dark ground, hairlines instead of boxes, one calm accent, and the
 * owl looking over the top edge. Pages on the left of a wide screen, the chat as a broad column on
 * the right. On a phone the chat is a page of its own and is not repeated under the other pages.
 */
const LayoutV5: React.FC<LayoutV5Props> = ({ children, currentUser }) => {
  const location = useLocation();
  const navigate = useNavigate();
  const navItems = useNavItems();
  const owl = useOwlStatus();
  const [isChatOpen, setIsChatOpen] = useState(true);
  const isDesktop = useMediaQuery(DESKTOP_CHAT_MEDIA_QUERY);
  const onChatPage = isChatRoute(location.pathname);
  // Exactly one chat view: the column beside the page on a wide screen, else only the Chat page.
  const showChatColumn = isDesktop && isChatOpen && !onChatPage;

  const handleLogout = async () => {
    try {
      await authApi.logout();
    } catch {
      // Ignore logout errors
    }
    navigate('/login');
  };

  return (
    <div className="flex min-h-dvh bg-v5-bg font-plain text-v5-text">
      <SideNav items={navItems} pathname={location.pathname} currentUser={currentUser} onLogout={handleLogout} />

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 bg-v5-bg">
          <div data-testid="owl-band" className="flex h-12 items-end justify-between gap-3 border-b border-v5-line pl-3 pr-2 lg:h-14 lg:pl-6">
            <Link to="/chat" aria-label="Janus" className="self-center lg:hidden">
              <JanusMark size={24} />
            </Link>
            <OwlLine owl={owl} className="min-w-0 flex-1 self-center truncate text-sm lg:text-base" />
            <SecretOwl mood={owl.mood} className="block w-[72px] shrink-0 lg:w-[84px]">
              {(mood) => <FacetOwl shell="v5" mood={mood} time={owl.now} count={owl.count} className="block w-full" />}
            </SecretOwl>
            {isDesktop && !onChatPage && (
              <button
                type="button"
                onClick={() => setIsChatOpen((open) => !open)}
                aria-pressed={isChatOpen}
                aria-label={isChatOpen ? 'Hide the chat' : 'Show the chat'}
                title={isChatOpen ? 'Hide the chat' : 'Show the chat'}
                className={`self-center rounded-md p-2 ${QUIET}`}
              >
                {isChatOpen ? <PanelRightClose size={17} aria-hidden="true" /> : <PanelRightOpen size={17} aria-hidden="true" />}
              </button>
            )}
            <SearchButton size={17} className={`self-center rounded-md p-2 lg:hidden ${QUIET}`} />
            <button type="button" onClick={handleLogout} aria-label="Logout" title="Logout" className={`self-center rounded-md p-2 lg:hidden ${QUIET}`}>
              <LogOut size={17} aria-hidden="true" />
            </button>
          </div>
          <TopNav items={navItems} pathname={location.pathname} />
        </header>

        <div className="flex min-h-0 flex-1 items-start">
          <main className="min-w-0 flex-1 px-3 py-3 md:px-6 md:py-6">{children}</main>
          {showChatColumn && (
            <aside
              aria-label="Chat with Janus"
              data-janus-chat=""
              className="sticky top-14 flex h-[calc(100dvh-3.5rem)] w-(--janus-side-chat) shrink-0 flex-col overflow-hidden border-l border-v5-line p-4"
            >
              <ErrorBoundary title="The chat panel crashed">
                <BriefingChat variant="compactSidebar" />
              </ErrorBoundary>
            </aside>
          )}
        </div>
      </div>
    </div>
  );
};

export default LayoutV5;
