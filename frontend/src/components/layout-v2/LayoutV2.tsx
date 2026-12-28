import React, { useMemo, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';

import { authApi } from '../../api';
import { BriefingChat } from '../features/BriefingChat';
import { ErrorBoundary } from '../ui/ErrorBoundary';
import { OwlBand } from '../layout/OwlBand';
import { isChatRoute, useNavItems } from '../layout/useNavItems';
import { DESKTOP_CHAT_MEDIA_QUERY, useMediaQuery } from '../../hooks/useMediaQuery';
import { AppTopNav } from './AppTopNav';
import { ShellRailsContext } from './shellRailsContext';
import type { User } from '../../types';

interface LayoutV2Props {
  children: React.ReactNode;
  currentUser: User;
}

/** Width from which the page-level sidebars (conversations, settings sections, plan steps) appear. */
const WIDE_RAILS_MEDIA_QUERY = '(min-width: 1280px)';

/** Content stops growing here (1800px of content plus the 2rem gutters), so line lengths stay readable. */
const CONTENT_MAX = 'max-w-[1864px]';

/** Height of the sticky top bar with the owl's band, which the sidebars sit beneath. */
const RAIL_TOP = 'top-[9.125rem]';
const RAIL_HEIGHT = 'h-[calc(100dvh-9.125rem)]';

/**
 * UIv2 app shell: a "terminal" HUD — near-black CRT ground with a faint lime grid
 * and scanline wash, a monospaced command bar on top, and an optional right-hand
 * chat drawer. It renders exactly the same pages and feature components as the
 * classic shell — only the chrome differs.
 */
const LayoutV2: React.FC<LayoutV2Props> = ({ children, currentUser }) => {
  const location = useLocation();
  const navigate = useNavigate();
  const navItems = useNavItems();
  const [isChatOpen, setIsChatOpen] = useState(true);
  // Exactly one chat view per shell (JAN-248): the drawer at `lg`+ (when open),
  // inline below the page content on narrower screens, and none on /chat itself.
  const isDesktop = useMediaQuery(DESKTOP_CHAT_MEDIA_QUERY);
  const onChatPage = isChatRoute(location.pathname);
  const showDrawerChat = isDesktop && isChatOpen && !onChatPage;
  const showInlineChat = !isDesktop && !onChatPage;
  // Page-level sidebars: conversations (chat) or sections (settings) on the left, the plan steps
  // on the right of /chat. Pages portal into them; narrower than `xl` they render inline as before.
  const isWide = useMediaQuery(WIDE_RAILS_MEDIA_QUERY);
  const onSettingsPage = location.pathname === '/settings' || location.pathname.startsWith('/settings/');
  const showLeftRail = isWide && (onChatPage || onSettingsPage);
  const showRightRail = isWide && onChatPage;
  const [leftSlot, setLeftSlot] = useState<HTMLElement | null>(null);
  const [rightSlot, setRightSlot] = useState<HTMLElement | null>(null);
  const railSlots = useMemo(
    () => ({ left: showLeftRail ? leftSlot : null, right: showRightRail ? rightSlot : null }),
    [showLeftRail, showRightRail, leftSlot, rightSlot]
  );

  const handleLogout = async () => {
    try {
      await authApi.logout();
    } catch {
      // Ignore logout errors
    }
    navigate('/login');
  };

  return (
    <div className="relative flex min-h-screen flex-col bg-v2-bg font-sans text-v2-text">
      {/* Decorative CRT backdrop: grid, bloom and scanlines. */}
      <div aria-hidden="true" className="uiv2-layer uiv2-grid" />
      <div aria-hidden="true" className="uiv2-bloom" />
      <div aria-hidden="true" className="uiv2-layer uiv2-scanlines" />

      <div className="relative z-10 flex min-h-screen flex-col">
        <AppTopNav
          items={navItems}
          pathname={location.pathname}
          currentUser={currentUser}
          isChatOpen={isChatOpen}
          onToggleChat={onChatPage ? undefined : () => setIsChatOpen((open) => !open)}
          onLogout={handleLogout}
        >
          <OwlBand place="bar" shell="v2" rowClassName="max-w-[2500px]" />
        </AppTopNav>
        <OwlBand place="page" shell="v2" rowClassName="max-w-[2500px]" />

        <ShellRailsContext.Provider value={railSlots}>
          {/* The sidebars sit next to the content and the whole group is centred, so on an
              ultrawide screen the free space ends up at the screen edges. */}
          <div className="flex w-full flex-1 items-start justify-center">
            {showLeftRail && (
              <aside
                ref={setLeftSlot}
                aria-label={onChatPage ? 'Conversations' : 'Settings sections'}
                className={`sticky ${RAIL_TOP} ${RAIL_HEIGHT} w-[220px] shrink-0 overflow-y-auto border-r border-v2-border bg-[rgba(5,9,12,0.92)] p-3`}
              />
            )}

            <main className={`min-w-0 flex-1 px-3 py-4 sm:px-6 md:py-8 lg:px-8 ${CONTENT_MAX}`}>
              <div className="min-w-0">
                {children}

                {showInlineChat && (
                  <section className="mt-8" aria-label="Chat with Janus" data-janus-chat="">
                    <ErrorBoundary title="The chat panel crashed">
                      <BriefingChat />
                    </ErrorBoundary>
                  </section>
                )}
              </div>
            </main>

            {showRightRail && (
              <aside
                ref={setRightSlot}
                aria-label="Beside the chat"
                className={`sticky ${RAIL_TOP} ${RAIL_HEIGHT} w-[20rem] shrink-0 overflow-y-auto border-l border-v2-border bg-[rgba(5,9,12,0.92)] p-3`}
              />
            )}

            {showDrawerChat && (
              <aside
                aria-label="Chat with Janus" data-janus-chat=""
                className={`sticky ${RAIL_TOP} ${RAIL_HEIGHT} flex w-[23rem] shrink-0 flex-col border-l border-v2-border bg-[rgba(5,9,12,0.92)] backdrop-blur-[2px] xl:w-[26rem]`}
              >
                <div className="flex items-center gap-2 border-b border-v2-border bg-black/40 px-4 py-2 uiv2-meta text-[10px] text-v2-text-muted">
                  <span aria-hidden="true" className="uiv2-beacon h-1.5 w-1.5 rounded-full bg-v2-accent" />
                  Channel · Janus
                </div>
                <div className="flex min-h-0 flex-1 flex-col overflow-hidden p-4">
                  <ErrorBoundary title="The chat panel crashed">
                    <BriefingChat variant="compactSidebar" />
                  </ErrorBoundary>
                </div>
              </aside>
            )}
          </div>
        </ShellRailsContext.Provider>

        <footer
          className={`mt-auto border-t border-v2-border bg-black/50 py-4 ${onChatPage ? 'max-md:hidden' : ''}`}
        >
          <div className="mx-auto flex w-full max-w-[1280px] flex-wrap items-center justify-center gap-x-3 gap-y-1 px-4 uiv2-meta text-[10px] text-v2-text-muted sm:px-6 lg:px-8">
            <span aria-hidden="true" className="text-v2-accent">
              &gt;_
            </span>
            <span>&copy; 2026 Janus AI · Local · Private · Passive</span>
            <span aria-hidden="true" className="text-v2-border-bright">
              //
            </span>
            <a
              href="https://thomasniebler.github.io/janus/"
              target="_blank"
              rel="noopener noreferrer"
              className="border-b border-v2-accent/40 text-v2-accent hover:border-v2-accent"
            >
              Documentation
            </a>
          </div>
        </footer>
      </div>
    </div>
  );
};

export default LayoutV2;
