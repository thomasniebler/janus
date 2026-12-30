import React, { useEffect, useId, useRef, useState } from 'react';
import { LogOut, Menu, X } from 'lucide-react';
import { Link, useLocation } from 'react-router-dom';

import { useLogout } from '../../hooks/useLogout';
import { NavBadge } from './NavBadge';
import { isNavItemActive, useNavItems } from './useNavItems';

const ROW =
  'flex min-h-12 w-full items-center gap-3 rounded-xl px-3 text-left text-base font-medium hover:bg-gray-100 aria-[current=page]:bg-primary/10 aria-[current=page]:text-primary dark:hover:bg-gray-800 uiv2:rounded-none uiv2:font-terminal uiv2:text-sm uiv2:aria-[current=page]:text-v2-accent uiv3:rounded-md uiv3:aria-[current=page]:text-v3-accent-bright uiv4:rounded-full uiv4:hover:bg-v4-surface-strong uiv4:aria-[current=page]:bg-v4-yellow uiv4:aria-[current=page]:text-v4-ink uiv5:rounded-md uiv5:hover:bg-v5-raised';

interface PhoneMenuProps {
  /** Further entries, above Logout; pressing one closes the menu. */
  children?: (rowClass: string) => React.ReactNode;
}

/** The way from a phone's full-screen chat to the other pages: one button with the number of what waits there. */
export const PhoneMenu: React.FC<PhoneMenuProps> = ({ children }) => {
  const [isOpen, setIsOpen] = useState(false);
  const { pathname } = useLocation();
  const items = useNavItems();
  const logout = useLogout();
  const menuId = useId();
  const rootRef = useRef<HTMLDivElement>(null);
  // What is new in the chat already shows there.
  const elsewhere = items.filter((item) => item.badge && !isNavItemActive(item, pathname));

  useEffect(() => {
    if (!isOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setIsOpen(false);
    };
    document.addEventListener('pointerdown', onPointerDown);
    return () => document.removeEventListener('pointerdown', onPointerDown);
  }, [isOpen]);

  const Icon = isOpen ? X : Menu;
  return (
    <div
      ref={rootRef}
      onKeyDown={(event) => {
        if (event.key === 'Escape') setIsOpen(false);
      }}
    >
      <button
        type="button"
        aria-label={isOpen ? 'Close menu' : 'Menu'}
        aria-expanded={isOpen}
        aria-controls={menuId}
        onClick={() => setIsOpen((open) => !open)}
        className="relative flex h-10 w-10 items-center justify-center rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800 uiv4:hover:bg-v4-surface-strong uiv5:rounded-md uiv5:hover:bg-v5-raised"
      >
        <Icon size={22} aria-hidden="true" />
        {!isOpen && (
          <span className="absolute -right-1 -top-0.5">
            <NavBadge
              count={elsewhere.reduce((sum, item) => sum + (item.badge ?? 0), 0)}
              label={elsewhere.map((item) => item.badgeLabel).join(', ')}
            />
          </span>
        )}
      </button>
      {isOpen && (
        <nav
          id={menuId}
          aria-label="Primary"
          onClick={() => setIsOpen(false)}
          className="absolute left-0 top-full z-50 mt-1 max-h-[75dvh] w-72 max-w-[85vw] overflow-y-auto rounded-2xl border border-gray-200 bg-white p-2 shadow-2xl dark:border-gray-700 dark:bg-gray-900 uiv2:rounded-none uiv2:border-v2-border-bright uiv2:bg-v2-bg uiv3:rounded-md uiv3:border-v3-border-bright uiv3:bg-v3-bg uiv4:rounded-[26px] uiv4:border-0 uiv4:bg-v4-sheet uiv5:rounded-md uiv5:border-v5-line uiv5:bg-v5-panel"
        >
          {items.map((item) => (
            <Link key={item.path} to={item.path} aria-current={isNavItemActive(item, pathname) ? 'page' : undefined} className={ROW}>
              <item.icon size={20} aria-hidden="true" />
              {item.name}
              <NavBadge count={item.badge} label={item.badgeLabel ?? ''} />
            </Link>
          ))}
          {children?.(ROW)}
          <button type="button" onClick={() => void logout()} className={ROW}>
            <LogOut size={20} aria-hidden="true" />
            Logout
          </button>
        </nav>
      )}
    </div>
  );
};
